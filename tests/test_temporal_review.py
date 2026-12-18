"""Synthetic business correspondence. Never infer the legally correct date."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_style_gate import gate, meaning_brief


def compare(a, b, **kwargs):
    return gate(a, b, [], provenance="ai_edited", translation_source=False, **kwargs)


@pytest.mark.parametrize("a,b,key,expected", [
    ("통지를 받은 날부터 셉니다.", "통지를 보낸 날부터 셉니다.", "기산 기준", ("받은 날", "보낸 날")),
    ("수신일을 기준으로 합니다.", "발송일을 기준으로 합니다.", "기산 기준", ("받은 날", "보낸 날")),
    ("도달일로부터 계산합니다.", "발송일로부터 계산합니다.", "기산 기준", ("도달한 날", "보낸 날")),
    ("접수한 다음 영업일부터 셉니다.", "접수일 다음 날부터 셉니다.", "기산 기준", ("다음 영업일", "다음 날")),
    ("송달받은 날의 다음 날부터 셉니다.", "송달받은 날부터 셉니다.", "기산 기준", ("송달받은 날", "다음 날")),
    ("통화 직후 메일을 보냅니다.", "메일을 보낸 직후 통화합니다.", "작업 순서", ("통화 → 메일", "메일 → 통화")),
    ("서명 전 공증합니다.", "서명 후 공증합니다.", "작업 순서", ("서명 → 공증", "공증 → 서명")),
    ("우선 촬영합니다. 그다음에 녹음합니다.", "우선 녹음합니다. 그다음에 촬영합니다.", "작업 순서", ("촬영", "녹음")),
    ("토요일은 쉬고 일요일은 엽니다.", "토요일은 열고 일요일은 쉽니다.", "요일별 업무", ("토요일 휴무", "일요일 휴무")),
    ("금요일엔 접수하지 않습니다.", "금요일엔 접수합니다.", "요일별 업무", ("금요일 접수", "불가")),
    ("화요일에는 검토, 수요일에는 발송합니다.", "화요일에는 발송, 수요일에는 검토합니다.", "요일별 업무", ("화요일 검토", "수요일 검토")),
])
def test_time_pairs_in_both_directions(a, b, key, expected):
    for old, new in ((a, b), (b, a)):
        prefix = "현장 기록입니다.\r\n"
        g = compare(prefix + old, prefix + new)
        m = g["meaning_review"]
        pair = next(p for p in m["pairs"] if key in p["focus"])
        assert pair["priority"] == "first"
        assert pair["changes"][key]["before"] != pair["changes"][key]["after"]
        assert all(term in pair["question"] for term in expected)
        assert pair["before"][0]["line"] == pair["after"][0]["line"] == 2
        assert m["status"] == g["editorial_status"] == "not_assessed"
        brief = meaning_brief(g)
        assert "2행 → 2행" in brief and "현장 기록" not in brief and "미판정" in brief


@pytest.mark.parametrize("a,b", [
    ("등기를 받은 날부터 셉니다.", "등기를 수령한 날부터 셉니다."),
    ("접수일로부터 계산합니다.", "접수일부터 계산합니다."),
    ("검수 후에 발송합니다.", "발송하기 전에 검수합니다."),
    ("결재 후 회람합니다.", "결재한 뒤 회람합니다."),
    ("화요일에는 영업합니다.", "화요일은 문을 엽니다."),
    ("월요일은 휴무, 목요일은 정상 운영입니다.", "목요일은 정상 운영, 월요일은 휴무입니다."),
])
def test_equivalent_time_rewordings(a, b):
    for old, new in ((a, b), (b, a)):
        assert not any(p["focus"] for p in compare(old, new)["meaning_review"]["pairs"])


def test_equivalent_time_does_not_erase_other_changes():
    g = compare("받은 날부터 3일입니다. 회람하지 마세요.", "수령한 날부터 4일입니다. 회람하세요.")
    assert g["protected"]["missing"] and g["status"] == "보류"
    assert any("금지" in p["focus"] for p in g["meaning_review"]["pairs"])


def test_hidden_quotes_signatures_and_custom_phrases():
    a = '검토 중입니다.\r\n“통화 직후 메일을 보냅니다.”\r\n내부문서 수령일\r\n-- \r\n월요일 휴무'
    b = a.replace("통화 직후 메일을 보냅니다", "메일을 보낸 뒤 통화합니다").replace("수령일", "발송일").replace("휴무", "영업")
    g = compare(a, b, extra_values=["내부문서 수령일", "내부문서 발송일"])
    assert not g["meaning_review"]["pairs"]
    assert g["protected"]["missing"]
    assert "내부문서" not in json.dumps(g["meaning_review"], ensure_ascii=False)


def test_short_review_uses_fixed_vocabulary_only():
    g = compare("가람연구실은 실험동에서 통화 직후 메일을 보냅니다.",
                "가람연구실은 실험동에서 메일을 보낸 직후 통화합니다.")
    brief = meaning_brief(g)
    assert "가람" not in brief and "실험동" not in brief and "통화 → 메일" in brief


@pytest.mark.parametrize("a,b,key", [
    ("일정이 맞으면 참석하겠습니다.", "감사합니다. 참석하겠습니다.", "조건"),
    ("확인했습니다.", "확인했습니다. 오전에 방문하겠습니다. 자료도 챙기겠습니다.", "부탁·제안·약속"),
    ("검토 결과 신청을 승인합니다.", "검토 결과 신청을 거절합니다.", "행위"),
    ("검토한 물품은 보관합니다.", "검토한 물품은 폐기합니다.", "행위"),
    ("검토 후 계약을 연장합니다.", "검토 후 계약을 해제합니다.", "행위"),
    ("안내를 받았습니다.", "안내를 드렸습니다.", "송수신"),
    ("월별 내역부터 부탁드립니다.", "월별 내역만 부탁드립니다.", "한정"),
    ("현재 사용하지 않습니다.", "사용합니다.", "부정"),
    ("내부 참고용 문서입니다.", "외부 배포용 문서입니다.", "전달 대상"),
    ("신청하시거나 방문해 주세요.", "신청하시고 방문해 주세요.", "병렬 조건"),
    ("선금 10만 원, 잔금 20만 원입니다.", "잔금 10만 원, 선금 20만 원입니다.", "항목별 수치"),
    ("동부센터로 옷을, 서부센터로 책을 보냅니다.", "동부센터로 책을, 서부센터로 옷을 보냅니다.", "수신처별 자료"),
    ("PDF를 보내 주세요.", "HWP를 보내 주세요.", "파일 형식"),
    ("당사가 감사를 진행하고, 귀사가 승인을 맡습니다.", "귀사가 감사를 진행하고, 당사가 승인을 맡습니다.", "주체별 행위·기한"),
    ("이견 없습니다.", "수락합니다.", "의사 표시"),
    ("작성한 날부터입니다.", "접수한 날부터입니다.", "기산 기준"),
    ("계정 회수 후에 발급합니다.", "계정 발급 후에 회수합니다.", "작업 순서"),
    ("화요일은 전화 상담, 수요일은 현장 접수입니다.", "화요일은 현장 접수, 수요일은 전화 상담입니다.", "요일별 업무"),
])
def test_first_in_either_direction(a, b, key):
    for old, new in ((a, b), (b, a)):
        pairs = compare(old, new)["meaning_review"]["pairs"]
        assert any(key in p["focus"] and p["priority"] == "first" for p in pairs)


def test_hidden_values_compare_order_without_repeating_literals():
    protected = ["동부센터", "서부센터", "봉투", "서류", "센터"]
    a = "동부센터에 봉투를, 서부센터에 서류를 보냅니다."
    b = "동부센터에 서류를, 서부센터에 봉투를 보냅니다."
    for left, right in [(a, b), (b, a)]:
        g = compare(left, right, extra_values=protected)
        result = g["meaning_review"]
        assert result["pairs"][0]["focus"] == ["보호어 배치"]
        assert not g["protected"]["missing"]
        for literal in protected:
            assert literal not in json.dumps(result, ensure_ascii=False) + meaning_brief(g)
        for pattern in ("“{}”", "'{}'", "> {}", "\x60{}\x60", "-- \n{}", "본문\n\x60\x60\x60\n{}\n\x60\x60\x60"):
            masked = compare(pattern.format(left), pattern.format(right), extra_values=protected)
            assert not masked["meaning_review"]["pairs"]


def test_clause_reordering_and_different_duties():
    a = "윤 과장은 접수하고, 차 과장은 발송합니다."
    b = "차 과장은 발송하고, 윤 과장은 접수합니다."
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])
    c = "차 과장은 접수하고, 윤 과장은 발송합니다."
    assert "담당자" in compare(a, c)["meaning_review"]["pairs"][0]["focus"]


def test_quote_status_is_visible_without_calling_it_a_new_instruction():
    a = "안녕하세요.\r\n> 월요일은  영업하지 않습니다.\r\n감사합니다."
    b = a.replace("> ", "").replace("  ", " ")
    for old, new in ((a, b), (b, a)):
        g = compare(old, new)
        assert g["meaning_review"]["quotation_lines"] == [(2, 2)]
        assert "인용 표시" in meaning_brief(g)
        assert not g["meaning_review"]["pairs"]
    assert compare(a, b)["protected"]["missing"]
    assert compare(a, b.replace("월요일", "금요일"))["meaning_review"]["pairs"]


def test_same_words_reordered_must_not_hide_another_change():
    left = "지금은 바꾸지 않아도 됩니다. 일정이 같다고 하셨기 때문입니다."
    right = "일정이 같다고 하셨기에, 지금은 바꾸지 않아도 됩니다."
    assert not compare(left, right)["meaning_review"]["pairs"]
    assert compare(left, right.replace("지금은 ", ""))["meaning_review"]["pairs"]


def test_specific_advice():
    for a, b, phrase in [
        ("이견 없습니다.", "찬성합니다.", "명시적인 동의"),
        ("내역부터 부탁드립니다.", "내역만 부탁드립니다.", "‘부터’를 ‘만’"),
        ("내부 검토용입니다.", "외부 배포용입니다.", "외부"),
        ("검토 결과 승인합니다.", "검토 결과 거절합니다.", "거절"),
    ]:
        assert phrase in meaning_brief(compare(a, b))


def test_attribution_survives_connective_and_differs_from_direct_knowledge():
    a = "변동이 없다고 하셨기에 일정을 유지합니다."
    b = a.replace("하셨기에", "하셨기 때문에")
    c = a.replace("없다고 하셨기에", "없음을 확인했기에")
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])
    assert "전언·근거" in compare(a, c)["meaning_review"]["pairs"][0]["focus"]


def test_timing_of_a_separate_clause_must_not_disappear():
    for a, b, key in [
        ("확인 후에 제출하고, 외출 전에 창을 닫습니다.", "확인 후에 제출하고, 외출 후에 창을 닫습니다.", "시점·선후"),
        ("검수 후 발송하고, 설명서를 열기 전에 목록을 봅니다.",
         "검수 후 발송하고, 목록을 열기 전에 설명서를 봅니다.", "선후 대상"),
    ]:
        assert any(key in r["focus"] for r in compare(a, b)["meaning_review"]["pairs"])


def test_sequence_survives_new_introduction():
    a = "안내드립니다. 먼저 촬영합니다. 그다음 녹음합니다."
    b = "알려드립니다. 먼저 녹음합니다. 그다음 촬영합니다."
    assert "작업 순서" in compare(a, b)["meaning_review"]["pairs"][0]["focus"]


def test_separate_reasons_in_the_same_sentence():
    a, b = "통지를 받은 날부터 내부 참고용입니다.", "통지를 보낸 날부터 외부 배포용입니다."
    brief = meaning_brief(compare(a, b))
    assert all(v in brief for v in ("받은 날", "보낸 날", "외부"))
    a = "당사가 발표를 시작하기 전에 음량을 점검해 주세요."
    for ending in ("시작하세요.", "시작해 주세요."):
        b = "먼저 음량을 점검해 주세요. 그다음 귀사가 발표를 " + ending
        brief = meaning_brief(compare(a, b))
        assert "별도 부탁" in brief and "담당자" in brief


def test_signature_quote_and_new_action_are_not_the_same_thing():
    a = "안녕하세요.\n-- \n> 바로 진행합니다."
    b = "안녕하세요.\n바로 진행합니다.\n-- "
    for x, y in [(a, b), (b, a)]:
        m = compare(x, y)["meaning_review"]
        assert not m["quotation_lines"]
        assert any("실행 통지" in p["focus"] for p in m["pairs"])


@pytest.mark.parametrize("word", ["휴관", "휴진", "휴점", "휴업", "휴무"])
def test_business_open_despite_negative(word):
    g = compare(f"월요일은 {word}하지 않습니다.", f"화요일은 {word}합니다.")
    assert "월요일 운영" in meaning_brief(g) and "화요일 휴무" in meaning_brief(g)


def test_objections_are_distinct_from_consent_in_both_outputs():
    from scan_style import scan, mail_brief
    s = scan("이견 없습니다.")
    assert [p["cue"] for p in s["structural_summary"]["mail_actions"]] == ["이견없음"]
    assert "이견" in mail_brief(s)
    g = compare("이견 없습니다.", "검토해 보겠습니다.")
    assert "동의" not in g["meaning_review"]["pairs"][0]["changes"]["부탁·제안·약속"]["before"]


@pytest.mark.parametrize("a,b,label", [
    ("정기전 입장 기간은 개막일 다음 날부터입니다.", "정기전 입장 기간은 개막일부터입니다.", "기산 기준"),
    ("작업이 끝난 날의 다음 영업일부터입니다.", "작업이 끝난 날의 다음 날부터입니다.", "기산 기준"),
    ("먼저 상자에 색을 칠합니다. 그다음 바퀴를 답니다.", "먼저 바퀴를 답니다. 그다음 상자에 색을 칠합니다.", "작업 순서"),
    ("전시대에 꽃을 꽂고 나서 탁자를 닦습니다.", "탁자를 닦고 나서 전시대에 꽃을 꽂습니다.", "작업 순서"),
    ("목요일은 정원을 가꾸고 금요일은 강당을 청소합니다.", "목요일은 강당을 청소하고 금요일은 정원을 가꿉니다.", "요일별 업무"),
])
def test_new_event_and_work_labels(a, b, label):
    assert label in compare(a, b)["meaning_review"]["pairs"][0]["focus"]


@pytest.mark.parametrize("prefix", [
    "다음으로", "그 후에", "그다음에", "이후에", "이어서", "이어", "둘째,", "두 번째로",
])
def test_connectives_use_the_same_boundary_for_unlisted_verbs(prefix):
    x, y = "상자를 칠합니다.", "바퀴를 답니다."
    a, b = f"첫째, {x} {prefix} {y}", f"첫째, {y} {prefix} {x}"
    for u, v in ((a, b), (a.split(", ", 1)[1], b.split(", ", 1)[1])):
        assert any("작업 순서" in p["focus"] for p in compare(u, v)["meaning_review"]["pairs"])


@pytest.mark.parametrize("link", ["고 나서,", "고 나서", "자마자,", "자마자"])
def test_punctuation_in_a_reversed_pair(link):
    a = f"창문을 열{link} 난방을 끕니다."
    b = f"난방을 끄{link} 창문을 엽니다."
    assert "작업 순서" in compare(a, b)["meaning_review"]["pairs"][0]["focus"]


def test_joint_speech_and_time_questions():
    a = "발표를 시작하기 전에 음량을 점검해 주세요."
    b = "먼저 음량을 점검해 주세요. 그다음 발표를 시작하겠습니다."
    assert "새로 약속" in meaning_brief(compare(a, b))
    x = "통지를 받은 날부터 적용하며 이견 없습니다."
    y = "통지를 보낸 날부터 적용하며 반대합니다."
    brief = meaning_brief(compare(x, y))
    assert "이견이 없다는 답" in brief and "반대" in brief and "보낸 날" in brief


def test_parallel_deadline_and_weekday_scope():
    for a, b, label in [
        ("접수일부터 진행하고 개강일 다음 날부터 계산합니다.", "접수일부터 진행하고 개강일부터 계산합니다.", "기산 기준"),
        ("수요일은 별관만 열고 금요일은 신관만 엽니다.", "수요일과 금요일에는 별관과 신관을 엽니다.", "요일별 업무"),
    ]:
        assert any(label in row["focus"] for row in compare(a, b)["meaning_review"]["pairs"])
    for x in ("월요일에는 휴무가 아닙니다.", "월요일에는 안 쉽니다."):
        assert "월요일 운영" in meaning_brief(compare(x, "화요일에는 쉽니다."))


@pytest.mark.parametrize("a,b", [
    ("개강일부터 7일 이내에 제출합니다.", "개강일 이후 7일 이내에 제출합니다."),
    ("개강일 기준으로 계산합니다.", "개강일 이후로 계산합니다."),
    ("접수일부터 진행하고 개강일부터 계산합니다.", "접수일 이후 진행하고 개강일부터 계산합니다."),
])
def test_other_dates_do_not_erase_a_changed_time_link(a, b):
    for x, y in ((a, b), (b, a)):
        m = compare(x, y)["meaning_review"]
        assert any("기산 기준" in p["focus"] and "이후" in p["question"] for p in m["pairs"])


@pytest.mark.parametrize("time", ["오전에", "오후에", "사전에", "예전에", "추후에"])
@pytest.mark.parametrize("comma", [",", ""])
def test_time_adverb_is_not_a_connective(time, comma):
    x = f"{time}, 바닥을 닦고 나서{comma} 쓰레기를 버립니다."
    y = f"{time}, 쓰레기를 버리고 나서{comma} 바닥을 닦습니다."
    assert "작업 순서" in compare(x, y)["meaning_review"]["pairs"][0]["focus"]


@pytest.mark.parametrize("word", ["과", " 및", "·"])
def test_repeated_same_site_and_same_days(word):
    a = f"수요일{word} 금요일에는 본관만 엽니다."
    b = "수요일은 본관만 열고, 금요일은 본관만 엽니다."
    for x, y in ((a, b), (b, a)):
        assert not any("요일별 업무" in p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    c = "수요일은 본관만 열고, 금요일은 별관과 본관을 엽니다."
    assert any("요일별 업무" in p["focus"] for p in compare(a, c)["meaning_review"]["pairs"])


@pytest.mark.parametrize("start,finish", [("접수일", "승인일"), ("개강일", "종강일")])
def test_link_belongs_to_the_correct_event(start, finish):
    a = f"{start}부터 처리하고, {finish} 이후 마감합니다."
    b = f"{finish} 이후 마감하고, {start}부터 처리합니다."
    c = f"{finish}부터 마감하고, {start} 이후 처리합니다."
    for x, y in ((a, b), (b, a)):
        assert not any("기산 기준" in p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    for x, y in ((a, c), (c, a)):
        assert "기산 기준" in compare(x, y)["meaning_review"]["pairs"][0]["focus"]
        assert start not in meaning_brief(compare(x, y))


def test_shared_restriction_vs_separate_places():
    a = "수요일과 금요일에는 본관과 별관만 엽니다."
    b = "수요일은 본관만 열고, 금요일은 별관만 엽니다."
    c = "수요일은 별관과 본관만 열고, 금요일은 본관과 별관만 엽니다."
    for x, y in ((a, b), (b, a)):
        assert "요일별 업무" in compare(x, y)["meaning_review"]["pairs"][0]["focus"]
    assert not any("요일별 업무" in p["focus"] for p in compare(a, c)["meaning_review"]["pairs"])
    swapped = a.replace("수요일과 금요일", "금요일과 수요일")
    assert not any(p["focus"] for p in compare(swapped, c)["meaning_review"]["pairs"])
    early = c.replace("금요일은 본관과", "금요일은 오전에 본관과")
    assert any(p["focus"] for p in compare(swapped, early)["meaning_review"]["pairs"])


@pytest.mark.parametrize("when", ["3일 후", "1주 전", "10분 뒤", "그 후", "그 다음", "두 달 후에"])
@pytest.mark.parametrize("sep", [" ", ", "])
def test_date_prefix_does_not_consume_the_next_two_steps(when, sep):
    a = f"{when}, 바닥을 닦고 나서{sep}쓰레기를 버립니다."
    b = f"{when}, 쓰레기를 버리고 나서{sep}바닥을 닦습니다."
    assert any("작업 순서" in p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])


@pytest.mark.parametrize("verb", ["운영", "개방", "개관", "사용", "접수"])
def test_shared_selection_with_a_following_verb(verb):
    both = f"수요일과 금요일에는 본관과 별관만 {verb}합니다."
    separate = f"수요일은 본관만 {verb}하고, 금요일은 별관만 {verb}합니다."
    same = f"수요일은 본관 · 별관만 {verb}하고, 금요일은 별관·본관만 {verb}합니다."
    for a, b in ((both, separate), (separate, both)):
        assert any("요일별 업무" in p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])
    assert not any(p["focus"] for p in compare(both, same)["meaning_review"]["pairs"])


def test_tasks_with_the_same_marker_can_swap_dates():
    a = "개강일부터 처리하고, 종강일부터 마감합니다."
    b = "종강일부터 처리하고, 개강일부터 마감합니다."
    c = "종강일부터 마감하고, 개강일부터 처리합니다."
    assert "기산 기준" in compare(a, b)["meaning_review"]["pairs"][0]["focus"]
    assert not any(p["focus"] for p in compare(a, c)["meaning_review"]["pairs"])


def test_relative_time_is_not_an_action():
    a = "3일 전, 바닥을 닦습니다."
    b = "3일 후, 바닥을 닦습니다."
    m = compare(a, b)["meaning_review"]
    assert "시점·선후" in m["pairs"][0]["focus"]
    assert "작업 순서" not in m["pairs"][0]["focus"]
    assert not any(p["focus"] for p in compare(b, b.replace("후", "뒤"))["meaning_review"]["pairs"])
    a = "1주일 후, 바닥을 닦고 나서 쓰레기를 버립니다."
    b = "1주일 후, 쓰레기를 버리고 나서 바닥을 닦습니다."
    assert "작업 순서" in compare(a, b)["meaning_review"]["pairs"][0]["focus"]


@pytest.mark.parametrize("prefix", ["좁지만", "공간이 좁지만", "오전만"])
@pytest.mark.parametrize("open_first, open_last", [("열고", "엽니다"), ("운영하고", "운영합니다")])
def test_a_prefix_does_not_hide_the_scope_of_the_later_selection(prefix, open_first, open_last):
    a = f"수요일과 금요일에는 {prefix} 본관과 별관만 {open_last}."
    b = f"수요일은 {prefix} 본관만 {open_first}, 금요일은 {prefix} 별관만 {open_last}."
    c = f"수요일은 {prefix} 별관과 본관만 {open_first}, 금요일은 {prefix} 본관 · 별관만 {open_last}."
    for x, y in ((a, b), (b, a)):
        assert any("요일별 업무" in p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    for x, y in ((a, c), (c, a)):
        assert not any(p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    if prefix == "오전만":
        d = c.replace("금요일은 오전만", "금요일은 오후만")
        assert any("시간대" in p["focus"] for p in compare(a, d)["meaning_review"]["pairs"])


@pytest.mark.parametrize("first, second, rest", [
    ("1회", "1회", "를 점검합니다."),
    ("1회", "2회", "를 점검합니다."),
    ("두 번", "두 번", " 점검합니다."),
])
def test_moving_a_date_and_count_with_a_shared_predicate(first, second, rest):
    a = f"접수일부터 {first}, 승인일부터 {second}{rest}"
    b = f"승인일부터 {second}, 접수일부터 {first}{rest}"
    for x, y in ((a, b), (b, a)):
        assert not any(p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    if first != second:
        c = f"승인일부터 {first}, 접수일부터 {second}{rest}"
        assert "기산 기준" in compare(a, c)["meaning_review"]["pairs"][0]["focus"]


def test_separate_predicates_and_changed_quantities_are_not_suppressed():
    a = "접수일부터 1회 점검하고, 승인일부터 1회 기록합니다."
    b = "승인일부터 1회 점검하고, 접수일부터 1회 기록합니다."
    assert "기산 기준" in compare(a, b)["meaning_review"]["pairs"][0]["focus"]
    a = "접수일부터 1회, 승인일부터 2회를 점검합니다."
    b = "승인일부터 3회, 접수일부터 1회를 점검합니다."
    assert "값·기한" in compare(a, b)["meaning_review"]["pairs"][0]["focus"]


@pytest.mark.parametrize("unit, sep, tail", [
    ("회씩", ",", " 점검합니다."),
    ("회", ";", "를 점검합니다."),
    ("회", ",", "를 점검하고, 나중에 확인합니다."),
    ("회씩", ";", " 점검하고, 결과를 알립니다."),
])
def test_same_date_count_pairs_with_an_unchanged_ending(unit, sep, tail):
    a = f"접수일부터 1{unit}{sep} 승인일부터 2{unit}{tail}"
    b = f"승인일부터 2{unit}{sep} 접수일부터 1{unit}{tail}"
    c = f"승인일부터 1{unit}{sep} 접수일부터 2{unit}{tail}"
    for x, y in ((a, b), (b, a), (a.replace("2", "1"), b.replace("2", "1"))):
        assert not any(p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    assert "기산 기준" in compare(a, c)["meaning_review"]["pairs"][0]["focus"]


def test_count_reorder_does_not_hide_scope_or_trailing_changes():
    a = "매월 접수일부터 1회, 승인일부터 1회를 점검합니다."
    b = "매월 승인일부터 1회, 접수일부터 1회를 점검합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "매월" in p["question"]
    a = "접수일부터 1회씩, 승인일부터 2회씩 점검하고, 결과는 3일 안에 알립니다."
    b = "승인일부터 2회씩, 접수일부터 1회씩 점검하고, 결과는 5일 안에 알립니다."
    assert "값·기한" in compare(a, b)["meaning_review"]["pairs"][0]["focus"]


@pytest.mark.parametrize("a,b", [
    ("매월 접수일부터 서류를 확인하고, 매월 승인일부터 서류를 제출합니다.",
     "매월 승인일부터 서류를 확인하고, 매월 접수일부터 서류를 제출합니다."),
    ("매월 접수일부터 서류를 확인하고, 승인일부터 서류를 제출합니다.",
     "매월 접수일부터 서류를 제출하고, 승인일부터 서류를 확인합니다."),
    ("매월 접수일부터 1회, 승인일부터 2회를 점검합니다.",
     "매월 승인일부터 1회, 접수일부터 2회를 점검합니다."),
])
def test_monthly_does_not_replace_an_actual_swap(a, b):
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"]
    assert "두 업무" in p["question"] and "매월" not in p["question"]


@pytest.mark.parametrize("prefix", ["매월", "앞으로 매월"])
@pytest.mark.parametrize("second", ["1회", "2회"])
def test_month_scope_across_moved_count_pairs(prefix, second):
    a = f"{prefix} 접수일부터 1회, 승인일부터 {second}를 점검합니다."
    b = f"{prefix} 승인일부터 {second}, 접수일부터 1회를 점검합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "매월" in p["question"]


def test_same_explicit_frequency_and_same_groups():
    a = "매월 접수일부터 1회, 매월 승인일부터 2회를 점검합니다."
    b = "매월 승인일부터 2회, 매월 접수일부터 1회를 점검합니다."
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])
    a = "접수일부터 1회; 승인일부터 2회, 확정일부터 3회 점검합니다."
    b = "확정일부터 3회; 승인일부터 2회, 접수일부터 1회 점검합니다."
    c = "접수일부터 1회; 확정일부터 3회, 승인일부터 2회 점검합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "묶은 항목" in p["question"]
    assert not any(p["focus"] for p in compare(a, c)["meaning_review"]["pairs"])


@pytest.mark.parametrize("tail", [", 후자만 보고합니다.", " 전자만 보고합니다.",
                                  ", 첫 번째 항목은 생략합니다.", ", 마지막 항목을 보고합니다."])
def test_an_ordinal_reference_follows_the_item_order(tail):
    a = "접수일부터 1회, 승인일부터 1회를 점검하고"
    b = "승인일부터 1회, 접수일부터 1회를 점검하고"
    p = compare(a+tail, b+tail)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "순서로 가리킨" in p["question"]
    mail = ", 전자우편으로 보고합니다."
    assert not any(p["focus"] for p in compare(a+mail, b+mail)["meaning_review"]["pairs"])


@pytest.mark.parametrize("prefix", ["당사는", "앞으로"])
def test_changing_the_subject_or_adverb_does_not_move_the_monthly_marker(prefix):
    rest = " 매월 접수일부터 1회, 승인일부터 2회를 점검합니다."
    pairs = compare(prefix+rest, ("귀사는" if prefix == "당사는" else "향후")+rest)["meaning_review"]["pairs"]
    assert not any("기산 기준" in p["focus"] or "매월" in p["question"] for p in pairs)
    if prefix == "당사는":
        assert any("주체" in p["focus"] for p in pairs)


def test_shared_monthly_with_an_introductory_adverb():
    a = "앞으로 매월 접수일부터 1회, 매월 승인일부터 2회를 점검합니다."
    b = "앞으로 매월 승인일부터 2회, 매월 접수일부터 1회를 점검합니다."
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])


@pytest.mark.parametrize("word", ["전자 파일로", "전자 문서로", "전자 우편으로", "마지막 날에"])
def test_a_space_is_not_enough_to_make_a_positional_reference(word):
    a = f"접수일부터 1회, 승인일부터 2회를 점검하고, {word} 보고합니다."
    b = f"승인일부터 2회, 접수일부터 1회를 점검하고, {word} 보고합니다."
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])


@pytest.mark.parametrize("word", ["앞의 항목", "뒤의 항목", "앞의 것", "뒤의 것"])
def test_positional_reference_with_a_possessive_particle(word):
    a = f"접수일부터 1회, 승인일부터 2회를 점검하고, {word}만 보고합니다."
    b = f"승인일부터 2회, 접수일부터 1회를 점검하고, {word}만 보고합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "순서로 가리킨" in p["question"]


@pytest.mark.parametrize("suffix", [
    "첫 번째 점검만", "두 번째 결과만", "첫 번째 기준만", "마지막 점검만", "후자 기준으로", "마지막만",
])
def test_an_ordinal_can_modify_the_name_of_the_work(suffix):
    a = f"접수일부터 1회, 승인일부터 2회를 점검하고, {suffix} 보고합니다."
    b = f"승인일부터 2회, 접수일부터 1회를 점검하고, {suffix} 보고합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "순서로 가리킨" in p["question"]


@pytest.mark.parametrize("suffix", ["마지막 날에", "마지막 영업일에", "첫 번째 월요일에"])
def test_an_ordinal_can_also_modify_a_date(suffix):
    a = f"접수일부터 1회, 승인일부터 2회를 점검하고, {suffix} 보고합니다."
    b = f"승인일부터 2회, 접수일부터 1회를 점검하고, {suffix} 보고합니다."
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])


@pytest.mark.parametrize("a,b", [
    ("접수일부터 1회, 승인일부터 2회를 점검합니다.", "승인일부터 2회, 접수일부터 1회를 점검합니다."),
    ("접수일부터 1회, 승인일부터 1회, 확정일부터 2회를 점검합니다.",
     "승인일부터 1회, 접수일부터 1회, 확정일부터 2회를 점검합니다."),
])
def test_reordering_and_changing_the_introduction_together(a, b):
    p = compare("앞으로 매월 "+a, "향후 매월 "+b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "매월" in p["question"]


def test_an_introductory_word_does_not_hide_independent_concerns():
    a = "앞으로 매월 접수일부터 1회; 승인일부터 2회, 확정일부터 3회 점검하고, 후자만 보고합니다."
    b = "향후 매월 확정일부터 3회; 승인일부터 2회, 접수일부터 1회 점검하고, 후자만 보고합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert all(x in p["question"] for x in ["매월", "순서로 가리킨", "묶은 항목"])


@pytest.mark.parametrize("ending", [
    "마지막 영업일로 정합니다.", "첫 번째 월요일로 정합니다.", "마지막 날로부터 셉니다.",
    "마지막 주가 지나면 알립니다.", "첫 번째 분기가 끝나면 보고합니다.", "마지막 날엔 보고합니다.",
    "마지막 영업일과 대조합니다.", "첫 번째 분기와 비교합니다.", "마지막 달로 잡습니다.",
    "마지막 시점으로 정합니다.",
])
def test_date_particle_does_not_create_an_ordinal_reference(ending):
    a = f"접수일부터 1회, 승인일부터 2회를 점검하고, {ending}"
    b = f"승인일부터 2회, 접수일부터 1회를 점검하고, {ending}"
    for x, y in ((a, b), (b, a)):
        assert not any(p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    c = f"승인일부터 1회, 접수일부터 2회를 점검하고, {ending}"
    assert "기산 기준" in compare(a, c)["meaning_review"]["pairs"][0]["focus"]


@pytest.mark.parametrize("target", ["마지막항목", "첫 번째항목", "마지막일정", "첫 번째것"])
def test_missing_space_before_an_explicit_referent(target):
    a = f"접수일부터 1회, 승인일부터 2회를 점검하고, {target}만 보고합니다."
    b = f"승인일부터 2회, 접수일부터 1회를 점검하고, {target}만 보고합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert "기산 기준" in p["focus"] and "순서로 가리킨" in p["question"]


def test_added_negation_is_not_a_whole_list_move():
    a = "접수일부터 1회, 승인일부터 2회를 점검하고, 분기가 끝나면 보고합니다."
    b = "승인일부터 2회, 접수일부터 1회를 점검하고, 분기가 끝나면 보고하지 않습니다."
    assert any("부정" in p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])


def test_reordered_date_labels_remain_available_as_context():
    a = "접수일부터 1회, 승인일부터 2회를 점검하고, 첫 번째 분기가 끝나면 보고합니다."
    b = "승인일부터 2회, 접수일부터 1회를 점검하고, 첫 번째 분기가 끝나면 보고합니다."
    p = compare(a, b)["meaning_review"]["pairs"][0]
    assert p["priority"] == "context" and p["changes"]["행위"]["before"] == ["접수", "승인"]


@pytest.mark.parametrize("a,b", [("회신을 부탁드립니다.", "도움을 부탁드립니다."),
                                 ("확인해 주세요.", "읽어 주세요.")])
def test_a_one_sided_action_cue_does_not_require_a_count(a, b):
    for x, y in ((a, b), (b, a)):
        review = compare(x, y)["meaning_review"]
        assert review["status"] == "not_assessed"
        assert any("행위" in p["focus"] for p in review["pairs"])


@pytest.mark.parametrize("tail", [
    "점검하고, 마지막일정으로 정합니다.", "점검하고, 마지막항목으로 정합니다.",
    "점검하고, 첫 번째것으로 정합니다.", "점검하고, 마지막항목엔 표시합니다.",
    "점검하고, 앞의 점검이 끝나면 보고합니다.", "점검하고, 뒤의 점검이 끝나면 보고합니다.",
])
def test_implicit_referents_still_need_their_original_target(tail):
    a = f"접수일부터 1회, 승인일부터 2회를 {tail}"
    b = f"승인일부터 2회, 접수일부터 1회를 {tail}"
    for x, y in ((a, b), (b, a)):
        assert "순서로 가리킨" in compare(x, y)["meaning_review"]["pairs"][0]["question"]


@pytest.mark.parametrize("directive", [
    "순서대로", "적힌 순서대로", "나열된 순서대로", "차례대로", "차례로", "반드시 순서대로",
    "명시된 순서대로", "이 순서대로", "순서대로만", "각각 순서대로",
])
def test_an_explicit_order_instruction_makes_the_list_order_material(directive):
    a = f"접수일부터 1회, 승인일부터 2회를 {directive} 점검해 주세요."
    b = f"승인일부터 2회, 접수일부터 1회를 {directive} 점검해 주세요."
    for x, y in ((a, b), (b, a)):
        p = compare(x, y)["meaning_review"]["pairs"][0]
        assert "기산 기준" in p["focus"] and "순서대로" in p["question"]
        x, y = (z.replace(directive+" ", "") for z in (x, y))
        assert not any(p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])


def test_a_later_sort_instruction_does_not_reorder_dates():
    a = "접수일부터 1회, 승인일부터 2회를 점검하고, 결과를 번호 순서대로 정리합니다."
    b = "승인일부터 2회, 접수일부터 1회를 점검하고, 결과를 번호 순서대로 정리합니다."
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])


@pytest.mark.parametrize("when", ["마지막에", "마지막엔", "마지막에는", "마지막에도", "마지막으로", "마지막에,"])
def test_a_closing_adverb_is_not_an_item_reference(when):
    a = f"접수일부터 1회, 승인일부터 2회를 점검하고, {when} 보고합니다."
    b = f"승인일부터 2회, 접수일부터 1회를 점검하고, {when} 보고합니다."
    for x, y in ((a, b), (b, a)):
        assert not any(p["focus"] for p in compare(x, y)["meaning_review"]["pairs"])
    c = f"승인일부터 1회, 접수일부터 2회를 점검하고, {when} 보고합니다."
    assert "기산 기준" in compare(a, c)["meaning_review"]["pairs"][0]["focus"]
