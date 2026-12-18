"""Checks for local meaning changes. All examples are fictional."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from scan_style import scan
from verify_style_gate import gate, meaning_brief


def compare(a, b, **kw):
    return gate(a, b, [], translation_source=False, provenance="ai_edited", **kw)


@pytest.mark.parametrize("old,new,category", [
    ("신고했다는 안내를 받았습니다.", "신고했습니다.", "전언·근거"),
    ("우편을 전달받지 못했습니다.", "우편을 전달하지 못했습니다.", "송수신"),
    ("점검할 때만 멈춥니다.", "점검할 때도 멈춥니다.", "한정"),
    ("허가를 받으면 개통합니다.", "허가를 받으러 개통합니다.", "조건"),
    ("출고했다면 연락합니다.", "출고했으니 연락합니다.", "조건"),
    ("고 과장은 접수하고 라 과장은 발송합니다.", "라 과장은 접수하고 고 과장은 발송합니다.", "담당자"),
    ("다음 주 월요일에 만나요.", "다음 주 화요일에 만나요.", "요일·시점"),
    ("회비는 2만 원, 경비는 5만 원입니다.", "경비는 2만 원, 회비는 5만 원입니다.", "항목별 수치"),
    ("회비 2만 원을 받았습니다.", "회비 2만 원을 받았습니다. 제가 발송하겠습니다.", "부탁·제안·약속"),
    ("결과가 나오면 다시 씁니다.", "다시 씁니다.", "조건"),
    ("우편이나 방문으로 신청합니다.", "우편과 방문으로 신청합니다.", "나열 방식"),
    ("부품 두 개 부탁합니다.", "부품 네 개 부탁합니다.", "한글 수량"),
    ("견적에 보험료가 들어갑니다.", "보험료는 별도입니다.", "비용 범위"),
    ("배치를 멈췄습니다.", "배치를 마무리했습니다.", "중단·철회"),
    ("고맙습니다. 요청을 거둬들입니다.", "고맙습니다.", "중단·철회"),
    ("회신이 오면 협의합니다.", "협의합니다.", "조건"),
    ("사후 보고를 합니다.", "사전 보고를 합니다.", "시점·선후"),
    ("사내 회의에만 씁니다.", "대외 발표에도 씁니다.", "한정"),
    ("세 시간 동안 진행합니다.", "두 시간 동안 진행합니다.", "한글 수량"),
    ("필요 서류(보고서와 도면)", "필요 서류(보고서만)", "한정"),
    ("회람하지 맙시다.", "회람합시다.", "금지"),
    ("세 시간쯤 걸립니다.", "세 시간 걸립니다.", "한글 수량"),
    ("빈방이 나면 문자하겠습니다.", "문자하겠습니다.", "조건"),
    ("시간이 생기면 연락합니다.", "연락합니다.", "조건"),
    ("촬영을 마친 뒤 편집합니다.", "편집을 마친 뒤 촬영합니다.", "선후 대상"),
    ("요금은 보내는 분 부담입니다.", "요금은 받는 분 부담입니다.", "부담 주체"),
    ("가격표부터 보여 주세요.", "가격표만 보여 주세요.", "한정"),
    ("제1 창구에 열쇠를, 제2 창구에 봉투를 둡니다.",
     "제1 창구에 봉투를, 제2 창구에 열쇠를 둡니다.", "수신처별 자료"),
    ("수수료는 인하합니다.", "수수료는 인상합니다.", "유지·변경 대상"),
    ("열차부터 예약합니다.", "숙소부터 예약합니다.", "선후 대상"),
    ("가방이나 모자를 가져오세요.", "가방과 모자를 가져오세요.", "나열 방식"),
    ("포장지나 끈을 준비합니다.", "포장지와 끈을 준비합니다.", "나열 방식"),
    ("다음에 올 수 있습니다.", "다음에 와야 합니다.", "의무·권고"),
    ("계획에 비동의합니다.", "계획에 동의합니다.", "의사 표시"),
    ("변경에 부동의합니다.", "변경에 동의합니다.", "부정"),
    ("협력사에서 들었습니다.", "협력사에서 확인했습니다.", "전언·근거"),
    ("배선이 끝났다고 하셨습니다.", "배선이 끝났습니다.", "전언·근거"),
    ("의견을 듣지 못했습니다.", "의견을 들었습니다.", "부정"),
    ("참석 날짜가 맞으면 갈게요.", "갈게요.", "조건"),
    ("공석이면 신청해 주세요.", "신청해 주세요.", "조건"),
    ("예산 범위 안에서 도와드립니다.", "도와드립니다.", "범위·유보"),
    ("전화하시거나 방문해 주세요.", "전화하시고 방문해 주세요.", "병렬 조건"),
    ("분기에는 귀사가 인수해야 합니다.", "분기에는 인수해야 합니다.", "주체"),
    ("설계팀에 부탁합니다.", "제작팀에 부탁합니다.", "수신 범위"),
    ("해솔 님께 알려 주세요.", "나래 님께 알려 주세요.", "수신 범위"),
    ("나 대리님께서는 참석합니다.", "고 대리님께서는 참석합니다.", "성명·직함"),
    ("초안부터 보내 주세요.", "초안만 보내 주세요.", "한정"),
    ("덧붙인 것만 보세요.", "덧붙인 것도 보세요.", "한정"),
    ("전부의 서명을 받습니다.", "일부의 서명을 받습니다.", "한정"),
    ("정본으로 청구합니다.", "등본으로 청구합니다.", "자료 구분"),
    ("발급 불가입니다.", "발급 가능합니다.", "금지"),
    ("명세를 고쳤습니다.", "명세를 고치겠습니다.", "부탁·제안·약속"),
    ("약관은 종전과 같습니다. 배차는 달라졌습니다.",
     "배차는 종전과 같습니다. 약관은 달라졌습니다.", "유지·변경 대상"),
    ("대금은 종전과 같고 시급만 인상합니다.", "시급은 종전과 같고 대금만 인상합니다.", "유지·변경 대상"),
    ("발표일은 3월안과 동일합니다.", "발표일은 3월안과 달라졌습니다.", "유지·변경 대상"),
    ("예산 산출 기준은 7명, 실제 계약은 3명입니다.", "실제 계약은 7명, 예산 산출 기준은 3명입니다.", "수량 기준"),
    ("차량은 이동하지 마시고 짐을 옮기세요.", "짐은 이동하지 마시고 차량을 옮기세요.", "금지 대상의 순서"),
    ("북부센터에 의자만, 남부센터에 책상만 보냅니다.",
     "남부센터에 의자만, 북부센터에 책상만 보냅니다.", "수신처별 자료"),
])
def test_directed_changes(old, new, category):
    for a, b in ((old, new), (new, old)):
        g = compare("앞말입니다.\r\n" + a, "앞말입니다.\r\n" + b)
        m = g["meaning_review"]
        assert any(category in p["focus"] for p in m["pairs"])
        assert sum(m["counts"].values()) == len(m["pairs"])
        assert g["editorial_status"] == m["status"] == "not_assessed"
        assert all(p["question"] and p["priority"] for p in m["pairs"])


@pytest.mark.parametrize("a,b", [
    ("그때 담당자는 출장 중이었습니다.", "당시 담당자는 출장 중이었습니다."),
    ("이미 왔다고 들었습니다.", "이미 왔다는 이야기를 들었습니다."),
    ("이미 왔다는 소식을 들었습니다.", "이미 왔다는 얘기를 들었습니다."),
    ("회의는 금요일입니다.", "회의는 금요일로 잡혔습니다."),
    ("드린 자료를 검토해 주세요.", "보내 드린 자료를 검토해 주세요."),
    ("두 시간가량 걸립니다.", "두 시간 정도 걸립니다."),
    ("사진을 보낼게요.", "사진을 보내겠습니다."),
    ("설계도를 확인했습니다.", "설계도를 확인하였습니다."),
    ("주소를 승인하였습니다.", "주소를 승인했습니다."),
    ("표본이 다수 있는데", "표본이 여럿 있는데"),
    ("회람할 수량은 같습니다.", "회람할 수량은 그대로입니다."),
    ("자료를 보내 주시면 좋겠습니다.", "자료를 보내 주시면 감사하겠습니다."),
    ("제안에 동의합니다.", "제안에 동의드립니다."),
    ("따로 이견 없습니다.", "따로 다른 의견 없습니다."),
    ("제가 직접 가겠습니다.", "제가 직접 가도록 하겠습니다."),
    ("원본이 보관 중이라면 알려 주세요.", "원본이 보관 중이면 알려 주세요."),
    ("안전에 유의해 주세요.", "안전을 유의해 주세요."),
    ("지난번에 끝났다고 들었습니다.", "지난번에 끝났다는 말을 들었습니다."),
])
def test_equivalence_is_not_a_priority(a, b):
    assert not any(p["focus"] for p in compare(a, b)["meaning_review"]["pairs"])


@pytest.mark.parametrize("text", [
    "비동의합니다.", "부동의합니다.", "미동의입니다.", "아직 동의하지 않습니다.",
    "동의하지 않을 수 없습니다.", "안 동의합니다.",
])
def test_negative_forms_not_reported_as_affirmative(text):
    acts = scan(text)["structural_summary"]["mail_actions"]
    assert acts and not any(m["cue"] == "동의" for m in acts)


def test_no_phantom_instruction_or_commitment():
    for s in ("고생하세요.", "개통이 불가하겠습니다.", "통과가 불가입니다."):
        assert not {"지시", "약속"} & {m["cue"] for m in scan(s)["structural_summary"]["mail_actions"]}
    acts = scan("누락하지 마시기를 바랍니다.")["structural_summary"]["mail_actions"]
    assert acts[0]["evidence"] == "지 마시기를"


def test_critical_changes_and_brief_do_not_reveal_body_or_claim_approval():
    a = "제안에 비동의합니다.\n북부센터에 서약서를, 남부센터에 봉투를 보냅니다."
    b = "제안에 동의합니다.\n북부센터에 봉투를, 남부센터에 서약서를 보냅니다."
    g = compare(a, b)
    assert g["meaning_review"]["counts"]["first"] == 2
    brief = meaning_brief(g)
    assert "미판정" in brief and "1행 → 1행" in brief and "2행 → 2행" in brief
    assert "북부센터" not in brief and "서약서" not in brief
    h = compare(a, b, extra_values=["북부센터", "서약서"])
    out = json.dumps(h["meaning_review"], ensure_ascii=False)
    assert "북부센터" not in out and "서약서" not in out


def test_same_line_deduplication_and_pure_moves():
    m = compare("달은 하얗다. 가운데. 풀은 푸르다.", "달이 하얗다. 가운데. 풀이 푸르다.")["meaning_review"]
    assert m["other_lines"] == [{"before": [1], "after": [1]}]
    x, y = "견본을 드리겠습니다.", "서명은 하지 마세요."
    g = compare(x+"\n"+y, y+"\n"+x)
    assert len(g["meaning_review"]["moved"]) == 2
    assert not g["meaning_review"]["pairs"]
    assert "문장 순서" in meaning_brief(g)
    # A changed commitment or extra copy must not disappear as a pure move.
    for edited in (y+"\n"+x+x, y+"\n견본을 드렸습니다."):
        z = compare(x+"\n"+y, edited)["meaning_review"]
        assert not z["moved"] and z["pairs"]


def test_separate_excluded_segments_and_lost_sentence():
    a = "소식 잘 들었습니다.\n승인되면 개통합니다.\n-- \n검토하지 마세요."
    b = "소식 잘 들었습니다.\n-- \n검토하세요."
    g = compare(a, b)
    assert g["status"] == "보류" and g["protected"]["missing"]
    m = g["meaning_review"]
    assert any(p["whole_passage"] and "조건" in p["focus"] for p in m["pairs"])
    assert "검토하지" not in str(m) and "검토하세요" not in str(m)


def test_brief_cli_uses_same_gate(tmp_path):
    left, right = tmp_path/"a", tmp_path/"b"
    left.write_text("비밀장소. 변경에 동의합니다.", encoding="utf-8")
    right.write_text("비밀장소. 변경에 비동의합니다.", encoding="utf-8")
    args = [sys.executable, "-B", str(ROOT/"scripts/verify_style_gate.py"),
            "--before", str(left), "--after", str(right)]
    base = subprocess.run(args, capture_output=True, text=True)
    brief = subprocess.run(args+["--meaning-brief"], capture_output=True, text=True)
    assert base.returncode == brief.returncode == 0
    assert brief.stdout == meaning_brief(json.loads(base.stdout))
    assert "비밀장소" not in brief.stdout and "미판정" in brief.stdout

@pytest.mark.parametrize("a,b,expected", [
    ("발송하지 맙시다.", "발송합시다.", "하지 않기로 한 일"),
    ("사후 승인입니다.", "사전 승인입니다.", "승인이나 보고"),
    ("이견 없습니다.", "동의합니다.", "명시적인 동의"),
    ("먼저 의견부터 주세요.", "먼저 의견만 주세요.", "‘부터’를 ‘만’"),
    ("먼저 의견만 주세요.", "먼저 의견부터 주세요.", "‘만’을 ‘부터’"),
    ("설계에 동의합니다.", "설계에 비동의합니다.", "동의와 반대"),
    ("보내셔도 됩니다.", "보내 주세요.", "선택"),
    ("날씨가 맞으면 출발합니다.", "출발합니다.", "조건 표현이 빠졌습니다"),
    ("입고됐다는 연락을 받았습니다.", "입고됐습니다.", "출처를 되살립니다"),
    ("시안을 보냈습니다.", "시안을 보내겠습니다.", "마친 일"),
    ("안내를 받지 못했습니다.", "안내하지 못했습니다.", "받은 쪽"),
    ("확인했습니다.", "확인했습니다. 제가 맡겠습니다.", "새로 약속"),
])
def test_guidance_addresses_the_direction(a, b, expected):
    assert expected in meaning_brief(compare(a, b))
