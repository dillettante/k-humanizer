#!/usr/bin/env python3
"""문체 선택용 메뉴와 적용 브리프만 만든다. 원문·설정은 수정하지 않는다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


STYLE_IDS = ("L", "P1", "P2", "P3", "P4", "W")
CATALOG_PATH = Path(__file__).resolve().parents[1] / "references" / "style-presets.json"
STYLE_FIELDS = {"id", "label", "purpose", "suitable_for", "opening", "development", "ending", "guardrails"}
LIST_FIELDS = {"suitable_for", "development", "guardrails"}


def validate_catalog(data: object) -> dict:
    if not isinstance(data, dict) or set(data) != {"schema_version", "styles"}:
        raise ValueError("문체 목록의 필드가 올바르지 않습니다.")
    if data["schema_version"] != "1.0" or not isinstance(data["styles"], list):
        raise ValueError("지원하지 않는 문체 목록 형식입니다.")
    ids = []
    for style in data["styles"]:
        if not isinstance(style, dict) or set(style) != STYLE_FIELDS:
            raise ValueError("문체 항목에는 정해진 공통 필드만 사용할 수 있습니다.")
        for field, value in style.items():
            if field in LIST_FIELDS:
                if not isinstance(value, list) or not value or not all(isinstance(s, str) and s.strip() for s in value):
                    raise ValueError("문체 항목의 목록 값이 올바르지 않습니다.")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError("문체 항목의 문자열 값이 올바르지 않습니다.")
        ids.append(style["id"])
    if tuple(ids) != STYLE_IDS:
        raise ValueError("문체 선택지는 L·P1·P2·P3·P4·W 여섯 가지여야 합니다.")
    return data


def load_catalog(path: Path = CATALOG_PATH) -> dict:
    return validate_catalog(json.loads(path.read_text(encoding="utf-8")))


def build_plan(choice: str | None = None, task: str = "revise", execution: str = "review_only", catalog: dict | None = None) -> dict:
    if task not in {"revise", "draft"} or execution not in {"review_only", "apply"}:
        raise ValueError("지원하지 않는 작업 또는 실행 방식입니다.")
    data = load_catalog() if catalog is None else validate_catalog(catalog)
    options = [{"id": s["id"], "label": s["label"], "purpose": s["purpose"]} for s in data["styles"]]
    plan = {"schema_version": "1.0", "workflow": "style_selection", "task": task, "execution": execution,
            "scope": "current_request_only", "options": options, "selection": None,
            "status": "awaiting_user_choice", "next_action": "ask_user",
            "question": "어떤 문체를 사용할까요? L·P1·P2·P3·P4·W 중 하나를 골라 주세요. 선택을 취소할 수도 있습니다."}
    if choice is None or not choice.strip():
        return plan
    selected = choice.strip()
    if selected.casefold() in {"cancel", "취소", "기존 검수만", "선택하지 않음"}:
        plan.update(status="cancelled", next_action="stop_style_selection", question=None)
        return plan
    matches = [s for s in data["styles"] if s["id"] == selected.upper() or s["label"] == selected]
    if len(matches) != 1:
        raise ValueError("선택이 분명하지 않습니다. 여섯 문체 중 하나를 사용자에게 확인하세요.")
    # 입력값 검증일 뿐, 실제 사용자의 선택·승인을 증명하는 기능은 아니다.
    plan.update(status="selected", selection=matches[0], question=None)
    actions = {("revise", "review_only"): "review_without_editing",
               ("revise", "apply"): "revise_with_selected_style",
               ("draft", "review_only"): "prepare_authoring_brief_only",
               ("draft", "apply"): "draft_then_edit"}
    plan["next_action"] = actions[(task, execution)]
    return plan


def render_text(plan: dict) -> str:
    lines = ["문체 선택 — 기존 검수와 별도", ""]
    lines.extend(f"{s['id']} | {s['label']} | {s['purpose']}" for s in plan["options"])
    lines.append("")
    if plan["status"] == "awaiting_user_choice":
        lines.append(plan["question"])
    elif plan["status"] == "cancelled":
        lines.append("문체 선택을 취소했습니다. 새 문체를 적용하지 않습니다.")
    else:
        style = plan["selection"]
        lines.extend([f"전달된 선택: {style['id']} {style['label']}", f"목적: {style['purpose']}",
                      f"도입: {style['opening']}", "전개:"])
        lines.extend("- " + s for s in style["development"])
        lines.append("종결: " + style["ending"])
        lines.append("보호:")
        lines.extend("- " + s for s in style["guardrails"])
        lines.append("다음 단계: " + plan["next_action"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--choice", help="실제 사용자 답변의 ID 또는 문체명. 생략하면 선택을 묻는 메뉴만 반환")
    parser.add_argument("--task", choices=["revise", "draft"], default="revise")
    parser.add_argument("--execution", choices=["review_only", "apply"], default="review_only")
    parser.add_argument("--format", choices=["json", "text"], default="json")
    args = parser.parse_args(argv)
    try:
        plan = build_plan(args.choice, args.task, args.execution)
    except OSError:
        print("문체 목록을 읽을 수 없습니다. 설치 상태를 확인하세요.", file=sys.stderr)
        return 2
    except (ValueError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(render_text(plan) if args.format == "text" else json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
