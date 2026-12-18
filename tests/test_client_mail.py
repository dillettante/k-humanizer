"""Reading aids for professional mail must not change finding counts."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scan_style import scan, scan_manifest


def review(text, **kw):
    return scan(text, **kw)["structural_summary"]["client_review"]


def test_titles_survive_lost_formatting_and_crlf():
    mail = ("담당자님, 안녕하세요.\r\n\r\n상대방이 이의를 제기한 이유\r\n\r\n"
            "이유는 확인 중입니다.\r\n\r\n**결과를 통보받으셨다면**\r\n기한은 다음과 같습니다.\r\n"
            "2. 계약 해지 관련\r\n확인했습니다.\r\n## 자료는 어디에 제출할까요?\r\n"
            "접수처에 제출합니다.\r\n\r\n담당자 드림\r\n")
    rows = review(mail)["headings"]
    assert [(x["line"], x["kind"], x["cue"]) for x in rows] == [
        (3, "plain", "explanation"), (7, "bold", "conditional"),
        (9, "numbered", "related"), (11, "heading", "question")]
    assert all(mail[h["start"]:h["end"]] == h["evidence"] for h in rows)


def test_register_cues_are_not_facts_or_gate_findings():
    text = ("계약 해지와 대금 반환\n\n이미 아시겠지만, 받은 돈을 돌려달라는 얘기였습니다.")
    result = scan(text)
    mail = result["structural_summary"]["client_review"]
    assert [(x["cue"], x["evidence"]) for x in mail["wording"]] == [
        ("assumption", "이미 아시겠지만"), ("referent", "받은 돈"), ("conversational", "얘기였습니다")]
    assert mail["headings"][0]["cue"] == "topic"
    assert not any(x in result["all_counts"] for x in ("client_review", "headings", "wording"))
    assert not review("채무자는 계약금을 반환해야 합니다. 계약서 사본을 보내 주시겠습니까?")["wording"]


def test_excludes_protected_text_code_addresses_and_mail_headers():
    text = ("제목: 결과를 받으셨다면\n\n> **그 돈**\n\n## ‘그 돈’의 의미\n\n"
            "~~~\n# 이미 아시겠지만\n~~~\n\n"
            "## 사용자 지정\n\n<!-- k-humanizer:protect-start -->\n"
            "## 받은 돈\n<!-- k-humanizer:protect-end -->\n"
            "## https://example.org/그돈\n\n`받은 돈`\n\n| 항목 | 문구 |\n")
    assert review(text, extra_values=["사용자 지정"]) == {"headings": [], "wording": []}


def test_retains_actual_request_and_limits_each_receipt(tmp_path):
    mail = "1. 자료 요청\r\n서명한 계약서를 보내 주시겠습니까?\r\n"
    (tmp_path / "mail.md").write_bytes(mail.encode())
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"documents": [{"id": "a", "path": "mail.md"},
                                               {"id": "b", "path": "secret.md", "include": False}]}))
    result = scan_manifest(path)
    receipt, = result["documents_scanned"]
    assert receipt["client_review"] == review(mail)
    assert receipt["client_review"]["headings"][0]["evidence"] == "1. 자료 요청"
    assert receipt["question_locations"][0]["line"] == 2
    assert "client_review" not in result["documents_excluded"][0]


def test_separate_requests_do_not_become_untitled_sections():
    mail = ("*검토용*\n\n아직 접수 여부를 모릅니다. 접수하셨나요?\n\n"
            "수령증을 보내 주시겠습니까?\n\n통지는 언제까지 할까요?\n\n내일까지입니다.")
    assert [r["evidence"] for r in review(mail)["headings"]] == ["통지는 언제까지 할까요?"]
    assert len(scan(mail)["structural_summary"]["question_locations"]) == 3


def test_address_and_leading_questions_are_context_only():
    mail = ("**귀사가 검토하실 사항**\n\n그렇다면 왜 중요할까요? 이제 어떻게 될까요?\n\n"
            "그렇다면 기한은 월요일입니다. 원본을 보내 주시겠습니까?")
    rows = review(mail)
    assert rows["headings"][0]["cue"] == "address"
    assert [i["evidence"] for i in rows["wording"]] == ["그렇다면 왜 중요할까요?", "어떻게 될까요?"]
    assert len(scan(mail)["structural_summary"]["question_locations"]) == 3


def test_knowledge_qualification_is_not_a_lecture():
    text = ("잘 아시다시피, 상대방이 위험을 몰랐다고 보기는 어렵습니다. "
            "당시 알지 못했다고 단정하기는 어렵습니다. 참고로 말씀드리면 기한은 내일입니다.")
    cues = review(text)["wording"]
    assert [r["cue"] for r in cues] == [
        "assumption", "knowledge_judgment", "knowledge_judgment", "lead_in"]
    assert not review("직원의 잘못으로 지연됐습니다. 퇴직 후 돈을 받을 수 있습니다.")["wording"]
    assert not review("그 일정을 기다렸습니다. 그 업무를 맡았습니다.")["wording"]
    assert not review("‘알았다고 보기 어렵습니다’")["wording"]


def test_subject_without_following_blank_line():
    mail = ("발송 내용입니다.\n\n이의신청 절차\n신청서 사본을 첨부했습니다.\n\n"
            "납부 기한\n납부 예정일을 확인할 수 있을까요?\n\n담당자 드림")
    assert [row["evidence"] for row in review(mail)["headings"]] == ["이의신청 절차", "납부 기한"]


def test_knowledge_cues_include_both_sides_of_a_strength_change():
    original = "현재로서는 임대인이 하자를 몰랐다고는 보기 어렵습니다."
    variants = ["임대인이 이미 하자를 알고 있었다고 볼 가능성이 높습니다.",
                "임대인이 이미 하자를 알고 있었을 가능성이 높습니다."]
    for line in [original, *variants]:
        hit, = review(line)["wording"]
        assert hit["cue"] == "knowledge_judgment"
        assert line[hit["start"]:hit["end"]] == hit["evidence"]
    assert not review("제품이 이미 팔렸을 가능성이 높습니다.")["wording"]
    assert not review(variants[0], extra_values=[variants[0]])["wording"]
