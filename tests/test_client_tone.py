"""Customer-facing advice: locate cues without inferring a duty or editing text."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scan_style import scan


def cues(text, **kwargs):
    return [hit for hit in scan(text, **kwargs)["findings"] if hit["rule_id"] == "KH-S56"]


def test_requests_in_a_list_and_admonitions_have_separate_locations():
    text = ("안녕하세요.\n\n- **서류** 사본을 보내 주십시오. 누락됐다면 바로 추가하십시오.\n"
            "- 차이를 혼동하시면 안 됩니다. 서명란도 확인하시기 바랍니다.\n"
            "이 원칙을 숙지하셔야 합니다.")
    hits = cues(text)
    assert [hit["line"] for hit in hits] == [3, 3, 4, 4, 5]
    assert all(text[h["start"]:h["end"]] == h["evidence"] for h in hits)


def test_duty_and_recommendation_are_not_imperatives():
    assert not cues("계약상 매도인은 7일 안에 통지해야 합니다. 즉시 중단해야 합니다. "
                    "서면 통지를 권합니다. 사본을 보내 주시면 감사하겠습니다.")


def test_lecture_without_a_direct_order():
    assert cues("누차 말씀드렸듯이 서명일이 기준입니다.")
    assert cues("이 정도는 상식입니다.")
    assert cues("내용을 반드시 숙지해야 합니다.")


def test_quotes_protected_blocks_and_code_are_preserved():
    text = ('“확인하십시오.”\n> 회신하세요.\n\n'
            '<!-- k-humanizer:protect-start -->\n회신하십시오.\n<!-- k-humanizer:protect-end -->\n'
            '~~~\n회신하세요.\n~~~\n원본을 보내세요.\n요청서를 제출하세요.')
    hits = cues(text, extra_values=["원본을 보내세요."])
    assert [hit["line"] for hit in hits] == [11]


def test_short_fence_inside_code_does_not_expose_the_example():
    assert not cues("~~~~text\n~~~\n회신하세요.\n~~~~~\n")


def test_explanation_does_not_assume_the_reader_is_wrong():
    assert not cues("이 설정이 기본입니다. 상자를 어떻게 사용하세요? 신청일과 승인일은 다릅니다.")
    assert cues("이것은 기본입니다.")
    assert cues("두 날짜를 구별하셔야 합니다.")


def test_review_can_detect_a_new_instruction_in_the_rewrite():
    from verify_style_gate import gate
    result = gate("회신을 권합니다.", "회신하십시오.", ["KH-S56"], translation_source=False)
    assert "KH-S56" in result["target_regressions"]
    assert result["status"] == "보류"


def test_formal_variants_and_assumptions_about_knowledge():
    text = ("잘 아시겠지만, 검토 바랍니다.\n확인하시기를 바랍니다.\n"
            "확인하시길 바랍니다.\n제출하십시오; 회신하시기 바랍니다:")
    assert [h["line"] for h in cues(text)] == [1, 1, 2, 3, 4, 4]
    assert not cues("좋은 하루 보내세요. 새해 복 많이 받으세요. 안녕하세요. "
                    "계약에 따라 두 계정을 구분해야 합니다.")
