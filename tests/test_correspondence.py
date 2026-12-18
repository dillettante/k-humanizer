"""Only fictional correspondence. No source documents or account access."""
from pathlib import Path
import subprocess
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from scan_style import scan, mail_brief
from style_select import build_plan, render_text
from verify_style_gate import gate


def compare(a, b, **kw):
    result = gate(a, b, [], translation_source=False, provenance="ai_edited", **kw)
    assert result["editorial_status"] == result["meaning_review"]["status"] == "not_assessed"
    return result["meaning_review"]["pairs"]


@pytest.mark.parametrize("a,b,key", [
    ("발주서만 회람해 주세요.", "발주서만 회람하셔도 됩니다.", "부탁·제안·약속"),
    ("제가 고치겠습니다.", "저희가 고치겠습니다.", "주체"),
    ("한번 의논할까요?", "한번 의논하겠습니다.", "부탁·제안·약속"),
    ("모집 공고를 준비합시다.", "모집 공고를 준비해 주세요.", "부탁·제안·약속"),
    ("제게만 초안을 보내 주세요.", "제게 초안을 보내 주세요.", "수신 범위"),
    ("전체 회람 부탁합니다.", "개별 회람 부탁합니다.", "수신 범위"),
    ("배포하지 마세요.", "배포하세요.", "금지"),
    ("동의하시면 제가 신청하겠습니다.", "제가 신청하겠습니다.", "조건"),
    ("표는 다른 경우에만 보내 주세요.", "표는 같은 경우에도 보내 주세요.", "조건"),
    ("전액 회수를 전제로 썼습니다.", "전액 회수를 반영했습니다.", "조건"),
    ("공문이 있으면 부탁드립니다.", "공문을 부탁드립니다.", "조건"),
    ("원본을 부탁드립니다.", "사본을 부탁드립니다.", "자료 구분"),
    ("가급적 목요일에 뵙겠습니다.", "늦어도 목요일에 뵙겠습니다.", "일정 조건"),
    ("자료는 늦어도 토요일까지 보내 주세요.", "자료는 늦어도 토요일 이후 보내 주세요.", "요일·시점"),
    ("할인액 포함, 배송료 제외", "할인액 제외, 배송료 포함", "한정"),
    ("등록은 두 분 중 한 분 또는 양쪽 모두 가능합니다.", "등록은 두 분 중 한 분만 가능합니다.", "병렬 조건"),
    ("예산은 8명, 실제 사용은 6명입니다.", "실제 사용은 8명, 예산은 6명입니다.", "수량 기준"),
    ("내부 검토용입니다.", "외부 배포용입니다.", "전달 대상"),
    ("기존 자료는 버려 주세요.", "새 자료는 버려 주세요.", "판본"),
    ("제가 예약할게요.", "제가 예약했어요.", "부탁·제안·약속"),
    ("담당자님이 정하십니다.", "대표님이 정하십니다.", "주체"),
    ("안건만 정리합시다.", "안건을 정리합시다.", "한정"),
    ("제 기억엔 오셨습니다.", "오셨습니다.", "기억·추측"),
    ("내용이 확인되지 않았습니다.", "내용을 확인하지 않았습니다.", "표시·확인"),
    ("파일을 주실 수 없습니다.", "파일을 주실 수 있습니다.", "의무·권고"),
])
def test_recheck_meaning_in_context(a, b, key):
    # Change both directions to include loss and addition of an obligation.
    for x, y in ((a, b), (b, a)):
        result = compare("본문입니다.\r\n" + x, "본문입니다.\r\n" + y)
        pair, = result
        assert key in pair["focus"]
        assert pair["before"][0]["text"] == x and pair["after"][0]["line"] == 2


@pytest.mark.parametrize("a,b", [
    ("다음 주에 뵙겠습니다.", "다음 주에 뵙겠습니다!"),
    ("네, 이견 없습니다.", "이견 없습니다."),
    ("이력표를 보내 주시겠습니까?", "이력표를 보내 주시면 감사하겠습니다."),
    ("먼저 확인 바랍니다.", "먼저 확인해 주세요."),
    ("기한에 맞춰 주실 수 있을까요?", "기한에 맞춰 주시겠어요?"),
    ("제가 내일 접수하겠습니다.", "저는 내일 접수하겠습니다."),
    ("서류가 있으면 부탁드립니다.", "서류가 있다면 부탁드립니다."),
    ("의견이 없을 경우 회람합시다.", "의견이 없다면 회람합시다."),
    ("오후에 오세요.", "오후 오세요."),
    ("전체회람 부탁드립니다.", "전체 회람 부탁합니다."),
    ("다시 쓰셔도 됩니다.", "다시 쓰셔도 좋습니다."),
    ("제출 기한을 알려 주세요.", "제출기한을 알려 주세요."),
    ("의견을 주시면 좋겠습니다.", "의견을 주시면 좋겠습니다!"),
])
def test_equivalent_wording(a, b):
    assert not compare(a, b)


def test_unchanged_courtesy_does_not_hide_separate_duty():
    a = "원본은 보관해야 하니 사본을 보내 주실 수 있을까요?"
    b = "원본은 보관해도 되니 사본을 보내 주시겠어요?"
    assert "의무·권고" in compare(a, b)[0]["focus"]


def test_locations_and_masks():
    s = ('제목: 제출해 주세요.\r\n안녕하세요.\r\n원고는 보내 주시겠어요?\r\n'
         '“접수해 주세요.”\r\n> 제가 하겠습니다.\r\n'
         '제가 수정하겠습니다.\r\n내부 부탁드립니다.\r\n'
         '시안은 ' + chr(96) + '진행해 주세요' + chr(96) + '입니다.\r\n-- \r\n신청합시다.')
    result = scan(s, extra_values=["내부 부탁드립니다."])
    locations = result["structural_summary"]["mail_actions"]
    assert [(m["line"], m["cue"]) for m in locations] == [(3, "부탁"), (6, "약속")]
    assert all(s[e["start"]:e["end"]] == e["evidence"] for e in locations)
    brief = mail_brief(result)
    assert "3행" in brief and "9행" in brief and "내부" not in brief
    assert "약속" in brief and "부탁" in brief
    assert not compare(s, s.replace("내부 부탁드립니다.", "내부 합시다."), extra_values=["내부 부탁드립니다.", "내부 합시다."])


@pytest.mark.parametrize("text", ["건강하세요.", "감사하겠습니다.", "안녕하세요.", "검토해야 하겠습니다.",
                                  "꼭 필요하겠습니다.", "잘 알겠습니다.", "그렇게 하기는 어렵겠습니다."])
def test_no_mistaken_commitment(text):
    assert not scan(text)["structural_summary"]["mail_actions"]


def test_style_choice_precedes_brief():
    assert "mail_check" not in build_plan()
    assert "mail_check" not in build_plan("취소")
    for choice in ("L", "P1", "문체 변경 없음"):
        for task in ("draft", "revise"):
            for execution in ("review_only", "apply"):
                plan = build_plan(choice, task, execution)
                assert "correspondence.md" in render_text(plan)
                assert plan["execution"] == execution
    assert build_plan("수정 없이 검수만", execution="apply")["execution"] == "review_only"


def test_mail_cli_remains_optional():
    cmd = [sys.executable, "-B", str(ROOT / "scripts/scan_style.py"), "--text", "제가 말씀드리겠습니다."]
    ordinary = json.loads(subprocess.check_output(cmd, text=True))
    short = subprocess.check_output(cmd + ["--mail-brief"], text=True)
    assert mail_brief(ordinary) == short
    assert "1행" in short and "약속" in short and "말씀드리겠습니다" not in short
    assert subprocess.run(cmd + ["--mail-brief", "--scope-note", "확인"], capture_output=True).returncode != 0


@pytest.mark.parametrize("a,b,cue", [
    ("남 과장님께서 윤 과장님과 상의해 주세요.", "윤 과장님께서 남 과장님과 상의해 주세요.", "성명·직함"),
    ("A 양식은 쓰지 마시고 B 양식은 쓰세요.", "B 양식은 쓰지 마시고 A 양식은 쓰세요.", "금지 대상의 순서"),
    ("공급 중단을 요청하고 폐지까지 요청할 필요는 없습니다.",
     "공급 폐지를 요청하고 중단까지 요청할 필요는 없습니다.", "행위"),
    ("뒤표지 사진입니다.", "앞표지 사진입니다.", "문서·위치"),
    ("합의한 대로 반영했습니다.", "임의로 반영했습니다.", "근거·재량"),
    ("늦을 것 같아서 여쭙습니다.", "늦어서 여쭙습니다.", "기억·추측"),
])
def test_unchanged_ending_different_meaning(a, b, cue):
    assert cue in compare(a, b)[0]["focus"]


def test_unclassified_lines_do_not_become_findings_or_reveal_text():
    a = "안녕하세요.\n장소는 연못입니다.\n감사합니다."
    b = a.replace("연못", "정원")
    r = gate(a, b, [], translation_source=False, provenance="unknown")["meaning_review"]
    assert r["other_lines"] == [{"before": [2], "after": [2]}] and not r["pairs"]
    assert not any(t in str(r) for t in ("연못", "정원"))
    assert not gate(a, a, [], translation_source=False, provenance="unknown")["meaning_review"]["other_lines"]


def test_explicitly_protected_data_is_also_absent_from_reordered_phrases():
    a = "비밀값 A 파일을 받지 마시고 B 파일부터 보세요."
    b = "비밀값 B 파일을 받지 마시고 A 파일부터 보세요."
    r = compare(a, b, extra_values=["비밀값"])
    assert r and "비밀값" not in str(r)


def test_scan_contains_observations_not_extra_findings():
    s = "가급적 일찍, 늦어도 마감일 전에 원고를 보내 주세요."
    r = scan(s)
    assert {"부탁", "희망시점", "기한"} <= {x["cue"] for x in r["structural_summary"]["mail_actions"]}
    assert "희망일과 확정 기한" in mail_brief(r)
    assert all(k.startswith("KH-") for k in r["counts"])


@pytest.mark.parametrize("a,b,key", [
    ("다음 회의는 오전으로 부탁드립니다.", "다음 회의는 오후로 부탁드립니다.", "시간대"),
    ("시간 되시면 참석 부탁드립니다.", "참석 부탁드립니다.", "조건"),
    ("생산 규격은 동일하게 해 주세요.", "생산 규격은 다르게 해 주세요.", "기준 유지"),
    ("매수는 동일", "매수가 달라짐", "기준 유지"),
])
def test_context_changes_even_when_no_number_changes(a, b, key):
    assert key in compare(a, b)[0]["focus"]


def test_permission_forms_do_not_imply_advice():
    assert not compare("전화 주셔도 좋겠습니다.", "전화 주셔도 좋습니다.")
    assert "의무·권고" in compare("통화하면 좋겠습니다.", "통화해야 합니다.")[0]["changes"]


def test_acknowledging_is_not_accepting():
    a = "설명하신 조건은 이해했습니다."
    b = "설명하신 조건에 동의합니다."
    assert "부탁·제안·약속" in compare(a, b)[0]["focus"]
    assert "동의" in mail_brief(scan(b))


def test_what_stayed_and_what_changed():
    a = "규격은 종전과 같습니다. 비용은 달라졌습니다."
    b = "비용은 종전과 같습니다. 규격은 달라졌습니다."
    assert any("유지·변경 대상" in p["focus"] for p in compare(a, b))
    assert not compare(a, a)
