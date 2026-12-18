#!/usr/bin/env python3
"""Combine protected-value verification with before/after candidate-anchor deltas."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
from pathlib import Path

from meaning_review import meaning_review
from protected_spans import custom_values
from scan_style import PROVENANCES, load_allow_profile, scan
from verify_protected_spans import verify


def gate(
    before: str,
    after: str,
    target_rules: list[str],
    *,
    translation_source: bool,
    provenance: str = "unknown",
    extra_values: list[str] | None = None,
    preserved_rules: list[str] | None = None,
    allow_profile: dict[str, object] | None = None,
    adjudication: dict[str, object] | None = None,
    expected_before_sha256: str | None = None,
) -> dict[str, object]:
    protected = verify(before, after, extra_values)
    before_scan = scan(before, translation_source=translation_source, provenance=provenance, extra_values=extra_values, allow_profile=allow_profile)
    after_scan = scan(after, translation_source=translation_source, provenance=provenance, extra_values=extra_values, allow_profile=allow_profile)
    all_rules = sorted(set(before_scan["counts"]) | set(after_scan["counts"]))
    delta = {rule_id: int(after_scan["counts"].get(rule_id, 0)) - int(before_scan["counts"].get(rule_id, 0)) for rule_id in all_rules}
    preserved = set(preserved_rules or [])
    regressions = [rule_id for rule_id in target_rules if delta.get(rule_id, 0) > 0]
    reduced = [rule_id for rule_id in target_rules if delta.get(rule_id, 0) < 0]
    unverifiable = [rule_id for rule_id in target_rules if int(before_scan["counts"].get(rule_id, 0)) == 0]
    eligible_legacy = {
        rule_id
        for rule_id in preserved.intersection(target_rules)
        if int(before_scan["counts"].get(rule_id, 0)) > 0
    }
    invalid_preserved = sorted(preserved - eligible_legacy)
    # Compare exact unchanged spans, not just counts: one removed candidate must
    # not hide another introduced elsewhere. Disabled/allowed findings stay out.
    old_lines, new_lines = before.splitlines(keepends=True), after.splitlines(keepends=True)
    def offsets(lines):
        values = [0]
        for line in lines:
            values.append(values[-1] + len(line))
        return values
    old_offsets, new_offsets = offsets(old_lines), offsets(new_lines)
    blocks = [(old_offsets[b.a], new_offsets[b.b], new_offsets[b.b + b.size] - new_offsets[b.b])
              for b in difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_matching_blocks()]
    old_keys = {(f["rule_id"], f["start"], f["end"]) for f in before_scan["findings"] if not f.get("allowed")}
    active = [f for f in after_scan["findings"] if not f.get("allowed")]
    def unchanged(f):
        return any(new <= f["start"] and f["end"] <= new + size and
                   (f["rule_id"], f["start"] - new + old, f["end"] - new + old) in old_keys for old, new, size in blocks)
    required = [f for f in active if f["rule_id"] in target_rules or not unchanged(f)]
    active_keys = {(f["rule_id"], f["start"], f["end"]) for f in active}
    reviewed = {}
    reviewer_types = {}
    review_errors = []
    before_hash = hashlib.sha256(before.encode("utf-8")).hexdigest()
    after_hash = hashlib.sha256(after.encode("utf-8")).hexdigest()
    if expected_before_sha256 is not None and expected_before_sha256 != before_hash:
        review_errors.append("before does not match expected_before_sha256")
    if adjudication is not None:
        if not isinstance(adjudication, dict) or adjudication.get("after_sha256") != after_hash or adjudication.get("before_sha256") != before_hash:
            review_errors.append("adjudication does not match before/after hashes")
        else:
            rows = adjudication.get("reviews")
            if not isinstance(rows, list):
                review_errors.append("reviews must be a list")
            else:
                for row in rows:
                    if not isinstance(row, dict) or not isinstance(row.get("rule_id"), str) or type(row.get("start")) is not int or type(row.get("end")) is not int:
                        review_errors.append("invalid review anchor")
                        continue
                    key = (row["rule_id"], row["start"], row["end"])
                    if key not in active_keys or key in reviewed:
                        review_errors.append("unknown or duplicate review anchor")
                    if row.get("verdict") not in {"preserve", "false_positive", "edit", "ask"} or any(not isinstance(row.get(k), str) or not row[k].strip() for k in ("reason", "reviewer")):
                        review_errors.append("review requires verdict, reason and reviewer")
                    if row.get("reviewer_type") not in {"human", "model"}:
                        review_errors.append("reviewer_type must disclose human or model")
                    reviewed[key] = row.get("verdict")
                    reviewer_types[key] = row.get("reviewer_type")
    unresolved_findings = [f for f in required if reviewed.get((f["rule_id"], f["start"], f["end"])) not in {"preserve", "false_positive"}]
    # Explicit edit/ask judgments cannot be hidden just because a finding was
    # unchanged or outside the requested rules.
    open_reviews = [key for key, verdict in reviewed.items() if verdict in {"edit", "ask"}]
    unresolved = sorted({f["rule_id"] for f in unresolved_findings} | set(unverifiable))
    valid_preserved = {r for r in target_rules if any(f["rule_id"] == r for f in active) and not any(f["rule_id"] == r for f in unresolved_findings)}
    introduced = [rule_id for rule_id, value in delta.items() if value > 0 and rule_id not in target_rules]
    status = "통과" if not protected["missing"] and not unresolved and not invalid_preserved and not review_errors and not open_reviews else "보류"
    return {
        "schema_version": "0.4",
        "kind": "style-gate",
        "before_sha256": before_hash,
        "after_sha256": after_hash,
        "trusted_baseline_binding": "not_requested" if expected_before_sha256 is None else ("matched" if expected_before_sha256 == before_hash else "mismatch"),
        "expected_before_sha256": expected_before_sha256,
        "declared_reviewer_types": {kind: sum(value == kind for value in reviewer_types.values()) for kind in ("human", "model")},
        "check_scope": "protected_values_and_adjudication_binding",
        "editorial_status": "not_assessed",
        "status": status,
        "meaning_check": "미판정. 문체·보호 항목 검사와 별도로 원문·요청·수정문을 대조합니다.",
        "target_rules": target_rules,
        "provenance": provenance,
        "protected": protected,
        "meaning_review": meaning_review(before, after, before_scan, after_scan, extra_values),
        "before_counts": before_scan["counts"],
        "after_counts": after_scan["counts"],
        "before_allowed_counts": before_scan["allowed_counts"],
        "after_allowed_counts": after_scan["allowed_counts"],
        "delta": delta,
        "target_reduced": reduced,
        "target_preserved": sorted(valid_preserved),
        "invalid_preserved_rules": invalid_preserved,
        "target_unverifiable": unverifiable,
        "target_unresolved": unresolved,
        "target_regressions": regressions,
        "introduced_candidates": introduced,
        "required_reviews": required,
        "unresolved_findings": unresolved_findings,
        "review_errors": review_errors,
        "open_reviews": open_reviews,
        "legacy_preserve_rules": sorted(preserved),
        "limit": "계수 증감은 후보 통계이며 결함 판정이 아니다. 남은 목표 후보와 변경 행의 후보는 현 판본의 위치별 문맥 판정이 필요하다. --preserve-rule 단독 면제는 폐기했다. 검사는 판정의 연결만 확인하며 의미·자연스러움을 보증하지 않는다.",
    }


def meaning_brief(result: dict) -> str:
    """Short location index. Never echo sentences or unclassified user data."""
    review = result["meaning_review"]
    lines = [
        "문체·보호 항목 검사 " + result["status"] + "  |  뜻과 발신 적합성은 미판정",
        "먼저 받은 요청과 답을 맞춰 봅니다. 바꿀 권한이 없는 약속과 조건은 원문을 따릅니다.",
    ]
    if review["counts"]["first"]:
        lines[0] = (f"뜻을 먼저 대조할 곳 {review['counts']['first']}곳  |  뜻과 발신 적합성은 미판정"
                    f"  |  문체·보호 항목 검사 {result['status']}")
    if result["protected"]["missing"]:
        lines.append("보호 항목 누락이 있습니다. 보호 항목 목록과 실제 두 원고를 대조합니다.")
    if review["quotation_lines"]:
        locations = ", ".join(f"{a}행 → {b}행" for a, b in review["quotation_lines"])
        lines.append(f"인용 표시가 바뀐 곳  {locations}")
        lines.append("문구가 같아도 인용 주체가 달라 보일 수 있습니다. 인용 부호와 출처를 대조합니다.")
    sections = {"first": "뜻이 바뀔 수 있는 곳", "scope": "추가·삭제 또는 문장 나눔·합침",
                "compare": "그 밖의 표현 변화", "context": "앞뒤 문맥"}

    def where(rows):
        values = sorted({r["line"] for r in rows})
        return ",".join(map(str, values)) + "행" if values else "없음"

    for key, title in sections.items():
        selected = [p for p in review["pairs"] if p["priority"] == key]
        if not selected:
            continue
        lines.append(f"{title} {len(selected)}곳")
        groups = {}
        for pair in selected:
            pos = f"{where(pair['before'])} → {where(pair['after'])}"
            if pair["whole_passage"]:
                pos += " (문장 범위)"
            groups.setdefault(pair["question"], set()).add(pos)
        for question, places in groups.items():
            lines.append(" / ".join(sorted(places)) + "  " + question)
    if review["moved"]:
        positions = ", ".join(f"{m['from_sentence']}→{m['to_sentence']}" for m in review["moved"])
        lines.append(f"문장 순서 {positions}  ‘먼저’나 ‘그 경우’가 가리키는 곳을 확인합니다.")
    if review["other_lines"]:
        def indices(key):
            numbers = {n for row in review["other_lines"] for n in row[key]}
            return ", ".join(map(str, sorted(numbers))) or "없음"
        lines.append(f"미분류 변경 행  원문 {indices('before')} / 수정문 {indices('after')}")
    if result["before_sha256"] != result["after_sha256"]:
        lines.append("표시 밖의 변경과 인용·서명·제목도 직접 읽습니다. 전체 위치와 단서는 기본 JSON에 있습니다.")
    else:
        lines.append("입력한 두 텍스트가 같습니다. 답이 충분한지는 받은 질문과 대조합니다.")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--target-rule", action="append", default=[], help="남은 후보까지 모두 문맥 판정할 KH-S ID; 여러 번 지정 가능")
    parser.add_argument("--preserve-rule", action="append", default=[], help="구형 입력 호환용; 이 옵션만으로 통과하지 않음")
    parser.add_argument("--adjudication", type=Path, help="before_sha256·after_sha256와 위치별 reviews JSON")
    parser.add_argument("--expected-before-sha256", help="프로젝트에서 고정한 기준본 해시")
    parser.add_argument("--translation-source", action="store_true")
    parser.add_argument("--provenance", choices=PROVENANCES, default="unknown")
    parser.add_argument("--protect-file", type=Path)
    parser.add_argument("--allow-profile", type=Path)
    parser.add_argument("--meaning-brief", action="store_true",
                        help="회신 대조용 행 번호와 읽을 질문만 표시 (종료 코드는 기존 문체·보호 항목 검사 기준)")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = gate(
        args.before.read_bytes().decode("utf-8"),
        args.after.read_bytes().decode("utf-8"),
        args.target_rule,
        translation_source=args.translation_source,
        provenance=args.provenance,
        extra_values=custom_values(args.protect_file),
        preserved_rules=args.preserve_rule,
        allow_profile=load_allow_profile(args.allow_profile),
        adjudication=json.loads(args.adjudication.read_text(encoding="utf-8")) if args.adjudication else None,
        expected_before_sha256=args.expected_before_sha256,
    )
    rendered = meaning_brief(result) if args.meaning_brief else json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0 if result["status"] == "통과" else 2


if __name__ == "__main__":
    raise SystemExit(main())
