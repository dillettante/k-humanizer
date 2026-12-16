#!/usr/bin/env python3
"""Verify that baseline protected values survive an edit exactly."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from protected_spans import custom_values, missing_values, protected_spans


# A newline can separate Word paragraphs. Never infer soft wrapping from the text.
UNSUPPORTED = re.compile(
    r"(?m)^[ \t]*(?:~{3,}|>{1,3})|^(?: {4}| {0,3}\t)[ \t]*\S|`|<!--|</?[A-Za-z][\w:-]*(?=[\s/>])"
)


def binding_locations(text: str, anchor: str, companion: str) -> list[dict]:
    locations = []
    for number, line in enumerate(text.splitlines(), 1):
        for _ in re.finditer(re.escape(anchor), line):
            locations.append({"line": number, "together": companion in line})
    return locations


def verify(before: str, after: str, extra_values: list[str] | None = None,
           *, keep_together: list[tuple[str, str]] | None = None) -> dict[str, object]:
    missing = missing_values(before, after, extra_values)
    checks = []
    unsupported = keep_together and (UNSUPPORTED.search(before) or UNSUPPORTED.search(after))
    for anchor, companion in keep_together or []:
        if (not anchor.strip() or not companion.strip() or anchor in companion or companion in anchor
                or len(anchor.splitlines()) != 1 or len(companion.splitlines()) != 1):
            raise ValueError("서로 포함되지 않는 구체적인 두 문구를 지정하세요.")
        old = binding_locations(before, anchor, companion)
        new = binding_locations(after, anchor, companion)
        if unsupported:
            reason = "태그·코드·인용 블록·깊은 들여쓰기 등이 있습니다. 비교할 본문을 문단별 한 줄로 추출해 대조하세요."
        elif len(old) != 1 or len(new) != 1:
            reason = "고유 문구가 없거나 여러 번 나옵니다."
        elif not old[0]["together"] or not new[0]["together"]:
            reason = "같은 행에 두 문구가 없습니다. 줄바꿈과 출처의 귀속을 확인하세요."
        else:
            reason = ""
        checks.append({"anchor": anchor, "companion": companion, "before": old, "after": new, "ok": not reason,
                       "reason": reason})
    return {
        "schema_version": "0.1",
        "kind": "protected-span-verification",
        "status": "보류" if missing or any(not check["ok"] for check in checks) else "통과",
        "binding_checks": checks,
        "before_protected_span_count": len(protected_spans(before, extra_values)),
        "missing": missing,
        "limit": "보호값과 지정한 문구 쌍의 공존만 확인한다. 실제 귀속·의미·새 사실은 별도로 읽는다.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True, help="윤문 전 UTF-8 파일")
    parser.add_argument("--after", type=Path, required=True, help="윤문 후 UTF-8 파일")
    parser.add_argument("--protect-file", type=Path, help="줄마다 추가 보호할 문자열")
    parser.add_argument("--keep-together", nargs=2, action="append", metavar=("ANCHOR", "COMPANION"),
                        help="한 문단을 한 줄로 추출한 본문에서 같은 행에 둘 문구와 한정어·출처 (반복 가능)")
    parser.add_argument("--output", type=Path, help="JSON 결과 파일; 생략하면 표준 출력")
    args = parser.parse_args()
    try:
        result = verify(args.before.read_bytes().decode("utf-8"), args.after.read_bytes().decode("utf-8"),
                        custom_values(args.protect_file), keep_together=args.keep_together)
    except ValueError as exc:
        parser.error(str(exc))
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0 if result["status"] == "통과" else 2


if __name__ == "__main__":
    raise SystemExit(main())
