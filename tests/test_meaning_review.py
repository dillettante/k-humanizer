"""Regression tests using fictional excerpts only."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protected_spans import protected_spans
from scan_style import scan
from verify_protected_spans import verify
from verify_style_gate import gate


def compare(a, b, extra_values=None):
    return gate(a, b, [], translation_source=False, provenance="ai_edited", extra_values=extra_values)


@pytest.mark.parametrize("old,new", [
    ("약 2억 원", "2억 원"), ("2억", "2만"), ("3억 원", "3만 원"), ("1억 2,000만 원", "1억 2,000원"),
    ("1.5억 원 이하", "1.5억 원 미만"), ("신청금 6천만 원", "신청금 6백만 원"),
    ("3월 1일과 4월 2일", "3월 2일과 4월 1일"), ("6. 10.", "10. 6."),
    ("2. 5. 및 8. 11.", "2. 11. 및 8. 5."), ("3월 4일 17시까지", "3월 4일 17시부터"),
    ("9. 5. 한국시간 업무 종료 전까지", "9. 5.까지"),
    ("6. 1. KST 17:30까지", "6. 1. UTC 17:30까지"), ("5영업일 이내", "5영업일 이후"),
    ("제1조 제2호와 제3조 제4호", "제1조 제4호와 제3조 제2호"),
    ("제7조의2 제1항 제2호 가목", "제7조의2 제1항 제2호 나목"),
    ("제8조제2항제1호 및 제9조제2항제2호", "제8조제2항제2호 및 제9조제2항제1호"),
])
def test_boundaries(old, new):
    result = compare(old, new)
    assert result["status"] == "보류"
    assert result["protected"]["missing"]
    assert not result["protected"]["notation_changes"]
    assert verify(old, old)["status"] == "통과"


@pytest.mark.parametrize("old,new", [
    ("5천만 원", "5,000만 원"), ("5천만", "5,000만"),
    ("약 2.5억 원", "약 2억 5천만 원"), ("3일 이내", "3일 안에"),
])
def test_equivalent_notation_remains_a_literal_change(old, new):
    verdict = verify(old + " 및 " + old, new + " 및 " + old)
    assert verdict["status"] == "보류"
    assert verdict["notation_changes"] == [{"before": old, "after": new, "count": 1}]
    assert verify(old, new, [old])["status"] == "보류"


def test_qualification_and_counts_are_not_waived():
    for a, b in [("약 5천만 원", "5,000만 원"), ("5천만 원 이하", "5천만 원 이상"),
                 ("3억 원과 3억 원", "3억 원과 3만 원")]:
        assert verify(a, b)["missing"] and not verify(a, b)["notation_changes"]
    assert not any(s["kind"] == "date" for s in protected_spans("v2.1.3 버전 2.1 참조"))
    assert not any("\n" in s["value"] for s in protected_spans("5억\n2일\n제2조\n제4항"))
    assert [s["value"] for s in protected_spans("제8조의2 제3항 제5호, 4월 1일")] == [
        "제8조의2 제3항 제5호", "4월 1일"]


@pytest.mark.parametrize("old,new,cue", [
    ("지금은 아직 결정할 수 없습니다.", "이미 결정했습니다.", "시점·선후"),
    ("먼저 확인할 수는 있습니다.", "확인할 수 있습니다.", "범위·유보"),
    ("당사는 6일 이내에 회신합니다.", "귀사는 6일 이내에 회신합니다.", "주체"),
    ("담당자는 보고할 예정입니다.", "담당자는 보고했습니다.", "결정·진행"),
    ("동의하지 않습니다.", "동의합니다.", "부정"),
    ("납부할 수 있습니다.", "납부해야 합니다.", "의무·권고"),
    ("의결했다고 전해 들었습니다.", "의결했습니다.", "전언·근거"),
    ("내용을 받은 다음 날입니다.", "내용을 보낸 다음 날입니다.", "행위"),
    ("## 자료 요청", "## 자료 제출 의무", "제목"),
])
def test_context_aids_retain_both_sentences_without_a_new_veto(old, new, cue):
    leading = "사전 설명입니다.\r\n\r\n"
    g = compare(leading + old, leading + new)
    assert g["status"] == "통과" and g["editorial_status"] == "not_assessed"
    pair, = g["meaning_review"]["pairs"]
    assert cue in pair["changes"]
    for key, s in [("before", old), ("after", new)]:
        hit, = pair[key]
        assert hit["text"] == s and hit["line"] == 3
        assert (leading + s)[hit["start"]:hit["end"]] == s


def test_distinguish_swapped_deadlines_from_reordering():
    before = "당사는 5일 안에 회신하고, 귀사는 8일 안에 검토합니다."
    changed = "귀사는 5일 안에 회신하고, 당사는 8일 안에 검토합니다."
    same = "귀사는 8일 안에 검토하고, 당사는 5일 안에 회신합니다."
    assert verify(before, changed, keep_together=[("당사", "5일")])["status"] == "통과"
    pair, = compare(before, changed)["meaning_review"]["pairs"]
    assert "주체별 행위·기한" in pair["focus"]
    assert not compare(before, same)["meaning_review"]["pairs"]
    assert not compare(before, before)["meaning_review"]["pairs"]
    assert not compare("사본을 보내 주시겠습니까?", "사본을 보내 주시면 감사하겠습니다.")["meaning_review"]["pairs"]


def test_hidden_parts_never_appear_in_changes():
    old = '당사가 “비공개”와 지정어를 먼저 확인합니다.\n> 임대인이 몰랐다고 보기 어렵습니다.\n'
    new = old.replace("당사", "귀사").replace("먼저 ", "")
    text = json.dumps(compare(old, new, ["지정어"])["meaning_review"]["pairs"], ensure_ascii=False)
    assert "귀사" in text and not any(w in text for w in ["비공개", "지정어", "임대인"])


def test_no_shift_after_insertion_or_deletion_and_no_broken_dates():
    a = "당사는 3. 5.까지 회신합니다.\n서류는 그대로입니다.\n추가 확인이 필요합니다."
    b = "귀사는 3. 5.까지 회신합니다.\n서류는 그대로입니다."
    pairs = compare(a, b)["meaning_review"]["pairs"]
    assert len(pairs) == 2
    assert any(not p["after"] and p["before"][0]["line"] == 3 for p in pairs)
    assert any(p["after"] and "3. 5.까지" in p["after"][0]["text"] for p in pairs)


@pytest.mark.parametrize("line", [
    "몰랐을 가능성이 높지 않습니다", "알고 있었다고 보기 어렵지는 않습니다",
    "알았을 가능성을 배제하기 어렵습니다", "인식하지 못했다고 단정할 수 없습니다",
    "알았거나 알 수 있었는지", "모르셨다고 보기는 어렵습니다",
])
def test_preserve_negative_and_qualified_endings_in_tables_and_lists(line):
    text = f"{line}.\r\n- {line}.\r\n| 쟁점 | {line}. |\r\n> {line}.\r\n"
    review = scan(text)["structural_summary"]["client_review"]
    assert not review["headings"]
    assert [(w["line"], w["evidence"]) for w in review["wording"]] == [(i, line) for i in (1, 2, 3)]
    assert all(text[w["start"]:w["end"]] == line for w in review["wording"])


@pytest.mark.parametrize("separator", [
    "-----Original Message-----", "---------- Forwarded message ---------", "-- ",
    "보낸 사람: 담당자\r\n받는 사람: 외부\r\n제목: 회신",
])
def test_protect_quoted_tail_and_report_its_boundary(separator):
    mail = "Subject: 접수\r\n확인하셨습니까?\r\n" + separator + "\r\n잘 아시다시피, 늦었나요?"
    summary = scan(mail)["structural_summary"]
    assert not summary["client_review"]["wording"]
    assert summary["mail_exclusions"][0]["line"] == 3
    assert len(summary["question_locations"]) == 1
    assert verify(mail, mail.replace("늦었나요", "늦었습니까"))["status"] == "보류"


def test_no_inferred_tail_in_fences_or_after_subject_only():
    text = "~~~\n-----Original Message-----\n~~~\n제목: 요청\n잘 아시다시피, 자료를 드립니다."
    summary = scan(text)["structural_summary"]
    assert not summary["mail_exclusions"] and len(summary["client_review"]["wording"]) == 1


def test_number_order_requests_and_crlf_referent():
    s = ("**1. 귀사의 검토 사항**\r\n1. **귀사의 검토 사항**\r\n"
         "만약 계약을 해지하신다면\r\n그 돈의 귀속은 달라집니다.\r\n"
         "3. 원본을 보내 주시겠습니까?\r\n받은 돈\r\n")
    review = scan(s)["structural_summary"]["client_review"]
    assert [item["cue"] for item in review["headings"]] == ["address", "address"]
    assert [item["evidence"] for item in review["wording"]] == ["그 돈", "받은 돈"]


def test_concrete_reading_aids_for_client_correspondence():
    original = ("납품사가 준비할 물품이 없다는 사실을 매수인이 알았는지 살핍니다.\n"
                "납품 여부는 확인이 필요합니다.\n"
                "아직 답장이 없어 발송 여부를 여쭙습니다.\n\n**기록 보관**\n\n자료 보관을 부탁드립니다.")
    draft = ("매수인이 납품사에 물품을 제공할 여력이 없다는 사실을 알았는지 살핍니다.\n"
             "납품 여부를 확인하되, 문제가 없으면 대금을 지급하시기 바랍니다.\n"
             "회신을 아직 받지 못했습니다. 발송하셨습니까?\n\n**기록 보관**\n\n별도로, 자료 보관을 부탁드립니다.")
    rows = scan(draft)["structural_summary"]["client_review"]["wording"]
    assert [r["cue"] for r in rows] == ["subject_link", "task_link", "no_reply", "transition"]
    pairs = compare(original, draft)["meaning_review"]["pairs"]
    focus = {key for pair in pairs for key in pair["focus"]}
    assert {"행위자와 인식 주체", "확인 담당자", "미회신 표현", "제목과 첫 문장"} <= focus
    assert not scan(original)["structural_summary"]["client_review"]["wording"]


def test_article_does_not_absorb_adjacent_amount():
    values = protected_spans("제1조 3억 원 및 제2조 7만 원")
    assert [s["value"] for s in values] == ["제1조", "3억 원", "제2조", "7만 원"]
    assert verify("제1조 3억 원", "제1조 3만 원")["status"] == "보류"


def test_distinguish_plan_status_and_reversed_decision():
    a = "인상 여부는 보류합니다. 담당자는 내일 서류를 보낼 예정입니다."
    b = "인상 여부는 확정합니다. 담당자는 내일 서류를 보냈습니다."
    pairs = compare(a, b)["meaning_review"]["pairs"]
    assert len(pairs) == 2
    assert all("결정·진행" in p["changes"] for p in pairs)


@pytest.mark.parametrize("old,new,label", [
    ("기한은 사흘입니다.", "기한은 나흘입니다.", "기간 표현"),
    ("담당자가 내일 송부합니다.", "담당자가 모레 송부합니다.", "시점·선후"),
])
def test_written_periods_are_aids_only(old, new, label):
    verdict = compare(old, new)
    assert verdict["protected"]["status"] == "통과"
    assert verdict["meaning_review"]["pairs"][0]["changes"][label]
    assert not compare("이레상회입니다.", "하루상회입니다.")["meaning_review"]["pairs"]
