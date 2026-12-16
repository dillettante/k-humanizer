"""Behavior tests for selection, review cues, and preserving claim context."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from scan_style import scan, scan_manifest
from style_select import build_plan, render_text
from verify_protected_spans import verify


def test_round_trip_including_no_change_and_stop():
    rows = [s for s in render_text(build_plan()).splitlines() if " | " in s]
    assert len(rows) == 8
    for row, expected in zip(rows, build_plan()["options"]):
        for label in (row, f"{expected['id']} {expected['label']} — {expected['purpose']}"):
            plan = build_plan(label)
            assert plan["selection"]["id"] == expected["id"]
            assert plan["next_action"] == "review_without_editing"
    assert build_plan(rows[6], execution="apply")["next_action"] == "revise_without_style_change"
    assert build_plan(rows[7], execution="apply")["status"] == "cancelled"
    assert build_plan("W(백서 통합형)", task="draft")["next_action"] == "prepare_authoring_brief_only"


@pytest.mark.parametrize("choice", ["W 복합체 — 취소", "W 말고 P1", "‘W 복합체’", "W 복합체 — 검수만", "W 복합체 — L로 변경"])
def test_no_guessing_from_prefix(choice):
    with pytest.raises(ValueError):
        build_plan(choice, execution="apply")


def test_reading_cues_are_not_gate_findings():
    text = ("어디에 보관할까요? 누가 관리합니까?\r\n\r\n### 계약은 유효한가요？\r\n"
            "| 검토 | 누가 봅니까? |\r\n“보내실까요?” [링크](https://example.org/갈까요?)\r\n"
            "> 보내실까요?\r\n\r\n~~~\r\n설치할까요?\r\n~~~\r\n"
            "도착했나요? " + chr(96) + "반복할까요?" + chr(96))
    result = scan(text, extra_values=["도착했나요?"])
    hits = result["structural_summary"]["question_locations"]
    assert [(h["line"], h["kind"]) for h in hits] == [(1, "body"), (1, "body"), (3, "heading"), (4, "table")]
    assert all(text[h["start"]:h["end"]] == h["evidence"] for h in hits)
    assert "KH-S31" not in result["all_counts"]
    assert not scan("자료의 보관 장소와 관리 담당자")["structural_summary"]["question_locations"]


def test_receipt_identifies_exact_input_and_skips(tmp_path):
    raw = "어디에 보낼까요?\r\n".encode()
    (tmp_path / "a.md").write_bytes(raw)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"documents": [{"id": "a", "path": "a.md"},
        {"id": "b", "path": "b.md", "include": False, "reason": "부록"}]}))
    report = scan_manifest(path)
    assert report["documents_expected"] == 2
    assert report["documents_excluded"][0]["reason"] == "부록"
    doc, = report["documents_scanned"]
    assert doc["input_sha256"] == hashlib.sha256(raw).hexdigest()
    assert doc["question_locations"][0]["line"] == 1
    assert doc["scope_warnings"]
    run = subprocess.run([sys.executable, str(SCRIPTS / "scan_style.py"), "--input", str(tmp_path / "a.md"),
                          "--scope-note", "본문만"], capture_output=True, text=True, check=True)
    receipt = json.loads(run.stdout)
    assert receipt["scope_note"] == "본문만"
    assert receipt["input_sha256"] == doc["input_sha256"]
    assert receipt["provenance"] == "unknown"


def test_same_values_different_source_binding():
    base = "시범 운영은 일부 지점에서만 한다. [보고서]\n\n정식 운영은 미정이다."
    moved = "시범 운영은 일부 지점에서만 한다.\n\n정식 운영은 미정이다. [보고서]"
    pairs = [("시범 운영", "[보고서]"), ("시범 운영", "일부 지점")]
    assert verify(base, moved)["status"] == "통과"
    result = verify(base, moved, keep_together=pairs)
    assert result["status"] == "보류"
    assert [r["ok"] for r in result["binding_checks"]] == [False, True]
    wrapped = "일부 지점에서만 시범 운영을 한다.\r\n[보고서]\r\n\r\n정식 운영은 미정이다."
    assert verify(base, wrapped, keep_together=pairs)["status"] == "보류"
    joined = wrapped.replace("한다.\r\n[보고서]", "한다. [보고서]")
    assert verify(base, joined, keep_together=pairs)["status"] == "통과"


@pytest.mark.parametrize("text", ["시범 운영", "전체 지점", "시범 운영은 일부 지점. 시범 운영",
                                  "| 시범 운영 | 전체 |\n| 준비 | 일부 지점 |",
                                  "시범 운영\n\n일부 지점", "시범 운영\n- 일부 지점"])
def test_missing_or_ambiguous_binding_requires_review(text):
    ok = "일부 지점에서 시범 운영"
    for before, after in ((ok, text), (text, ok)):
        assert verify(before, after, keep_together=[("시범 운영", "일부 지점")])["status"] == "보류"


def test_binding_failure_affects_cli_exit_status(tmp_path):
    before, after = tmp_path / "before.md", tmp_path / "after.md"
    before.write_text("시범 운영 [근거]")
    after.write_text("시범 운영\n\n[근거]")
    run = subprocess.run([sys.executable, str(SCRIPTS / "verify_protected_spans.py"),
                          "--before", str(before), "--after", str(after),
                          "--keep-together", "시범 운영", "[근거]"], text=True, capture_output=True)
    assert run.returncode == 2
    assert json.loads(run.stdout)["status"] == "보류"


@pytest.mark.parametrize("changed", [
    "시범 운영\n다른 문단 [보고서]",
    "<p>시범 운영</p><p>다른 문단 [보고서]</p>",
    "~~~\n시범 운영 [보고서]\n~~~",
    "시범 운영 <code>[보고서]</code>",
    "    시범 운영 [보고서]",
    "     시범 운영 [보고서]",
    "        시범 운영 [보고서]",
    "  \t시범 운영 [보고서]",
    "    \t 시범 운영 [보고서]",
])
def test_do_not_infer_paragraphs_from_unstructured_input(changed):
    check = verify("시범 운영 [보고서]", changed, keep_together=[("시범 운영", "[보고서]")])
    assert check["status"] == "보류"
    assert check["binding_checks"][0]["reason"]


def test_questions_use_punctuation_not_a_list_of_endings():
    text = ("해야 해요? 왜 그런가? 어디에 있어요? 준비됐니? AI인가? 무엇일까요...?\n"
            "'볼까요?' <code>볼까요?</code> <pre>\n볼까요?\n</pre>\n    볼까요?\n")
    assert [h["evidence"] for h in scan(text)["structural_summary"]["question_locations"]] == [
        "해요?", "그런가?", "있어요?", "준비됐니?", "인가?", "무엇일까요...?"]
