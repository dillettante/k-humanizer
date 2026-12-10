"""Synthetic paragraph regressions; no customer prose or automatic rewriting."""
from __future__ import annotations
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from scan_style import scan
import style_select


def endings(text):
    return [item for item in scan(text)["findings"] if item["rule_id"] == "KH-S55"]


class ParagraphEndingTests(unittest.TestCase):
    def test_two_recommendations_are_found_before_the_old_three_sentence_threshold(self):
        text = "초안을 먼저 읽어 보면 좋겠습니다. 빠진 근거도 확인하면 좋겠습니다."
        hits = endings(text)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["repeat_count"], 2)
        self.assertEqual(text[hits[0]["start"]:hits[0]["end"]], "좋겠습니다")
        self.assertEqual(hits[0]["paragraph"], 1)

    def test_nonadjacent_repetition_with_wrapped_lines_is_in_the_same_paragraph(self):
        hits = endings("범위를 확인하면 좋겠습니다.\n관련 자료는 별도로 있습니다.\n출처도 남기면 좋겠습니다.")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["repeat_count"], 2)
        self.assertEqual(hits[0]["line"], 3)

    def test_blank_line_is_a_hard_boundary(self):
        self.assertEqual(endings("범위를 확인하면 좋겠습니다.\n\n출처도 남기면 좋겠습니다."), [])

    def test_plain_formal_endings_are_not_the_target(self):
        for text in ("자료를 보냅니다. 접수를 기다립니다. 답을 받습니다.",
                     "자료를 본다. 범위를 정한다. 차이를 적는다."):
            with self.subTest(text=text):
                self.assertEqual(endings(text), [])

    def test_each_formula_family_reports_repetition_without_changing_the_input(self):
        for formula in ("필요합니다", "필요가 있습니다", "바람직합니다", "권장합니다", "할 수 있습니다", "것입니다", "확인하겠습니다"):
            text = "첫 확인은 " + formula + ". 두 번째 확인도 " + formula + "."
            before = text
            with self.subTest(formula=formula):
                self.assertEqual(len(endings(text)), 1)
                self.assertEqual(text, before)

    def test_quotes_code_tables_and_separate_list_items_are_not_shared_prose(self):
        cases = (
            '"확인하면 좋겠습니다." "보내면 좋겠습니다."',
            '> 확인하면 좋겠습니다. 보내면 좋겠습니다.',
            '```text\n확인하면 좋겠습니다. 보내면 좋겠습니다.\n```',
            '<!-- 확인하면 좋겠습니다. 보내면 좋겠습니다. -->',
            '소개\n\n- 확인하면 좋겠습니다.\n- 보내면 좋겠습니다.',
            '| 첫째 | 둘째 |\n| --- | --- |\n| 확인하면 좋겠습니다. | 보내면 좋겠습니다. |',
            '<!-- k-humanizer:protect-start -->\n확인하면 좋겠습니다. 보내면 좋겠습니다.\n<!-- k-humanizer:protect-end -->',
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(endings(text), [])

    def test_a_protected_quote_does_not_create_a_second_hit(self):
        self.assertEqual(endings('"확인하면 좋겠습니다." 보내면 좋겠습니다.'), [])

    def test_numbers_elsewhere_do_not_hide_prose_endings(self):
        hits = endings("1건을 확인하면 좋겠습니다. 다른 2건도 보내면 좋겠습니다.")
        self.assertEqual(len(hits), 1)

    def test_heading_and_list_after_blank_line_are_not_prose(self):
        for text in ("앞말입니다.\n\n## 좋겠습니다 좋겠습니다",
                     "앞말입니다.\n\n1. 확인하면 좋겠습니다.\n2. 보내면 좋겠습니다."):
            with self.subTest(text=text):
                self.assertEqual(endings(text), [])

    def test_inline_markdown_and_note_references_do_not_hide_an_ending(self):
        self.assertEqual(len(endings("확인하면 **좋겠습니다**. 보내면 좋겠습니다[^note].\n\n[^note]: 참고 자료입니다.")), 1)

    def test_a_formula_in_the_middle_of_a_clause_is_not_a_sentence_ending(self):
        self.assertEqual(endings("확인하면 좋겠습니다만 자료가 없습니다. 보내면 좋겠습니다만 기다립니다."), [])

    def test_combining_the_two_recommendations_removes_only_the_repeat(self):
        before = "초안을 먼저 읽어 보면 좋겠습니다. 빠진 근거도 확인하면 좋겠습니다."
        after = "초안을 먼저 읽고 빠진 근거도 확인하면 좋겠습니다."
        self.assertEqual(len(endings(before)), 1)
        self.assertEqual(endings(after), [])
        self.assertTrue(all(term in after for term in ("초안", "먼저", "빠진 근거", "확인", "좋겠습니다")))

    def test_single_anchor_and_occurrence_offsets_are_exact(self):
        text = "앞말입니다.\n\n확인하면 좋겠습니다. 보내면 좋겠습니다. 남기면 좋겠습니다."
        hit = endings(text)[0]
        self.assertEqual(hit["paragraph"], 2)
        self.assertEqual(hit["repeat_count"], 3)
        self.assertEqual(len(hit["occurrences"]), 3)
        for item in hit["occurrences"]:
            self.assertEqual(text[item["start"]:item["end"]], "좋겠습니다")


class StyleCompatibilityTests(unittest.TestCase):
    def test_legacy_names_select_w_but_the_menu_and_selected_label_are_generic(self):
        for choice in ("W", "w", "복합체", "백서 통합형", "백서통합형", "백서 복합체", "백서복합체"):
            with self.subTest(choice=choice):
                plan = style_select.build_plan(choice)
                self.assertEqual(plan["selection"]["id"], "W")
                self.assertEqual(plan["selection"]["label"], "복합체")
                self.assertEqual(plan["options"][-1]["label"], "복합체")
                self.assertIsNone(plan["question"])

    def test_no_style_choice_waits_even_for_review_only_and_an_explicit_apply_request(self):
        for execution in ("review_only", "apply"):
            for task in ("revise", "draft"):
                with self.subTest(task=task, execution=execution):
                    plan = style_select.build_plan(task=task, execution=execution)
                    self.assertEqual(plan["next_action"], "ask_user")
                    self.assertEqual(plan["status"], "awaiting_user_choice")
                    self.assertIn("문체 변경 없음", plan["question"])
                    self.assertEqual(len(plan["options"]), 6)

    def test_explicit_existing_review_continues_without_choosing_a_style(self):
        actions = {("revise", "review_only"): "review_without_style_change",
                   ("revise", "apply"): "revise_without_style_change",
                   ("draft", "review_only"): "prepare_authoring_brief_only",
                   ("draft", "apply"): "draft_then_edit_without_selected_style"}
        for (task, execution), action in actions.items():
            with self.subTest(task=task, execution=execution):
                plan = style_select.build_plan("문체 변경 없음", task, execution)
                self.assertEqual(plan["status"], "no_style_change")
                self.assertEqual(plan["next_action"], action)
                self.assertEqual(plan["execution"], execution)
                self.assertIsNone(plan["selection"])
                self.assertIsNone(plan["question"])
                self.assertIn("문체 변경 없음", style_select.render_text(plan))
                self.assertEqual(len(plan["options"]), 6)

    def test_explicit_review_only_answer_cannot_authorize_edits_or_new_body(self):
        for choice in ("기존 검수만", "기존 검수만(문체 변경 없음)", "수정 없이 검수만"):
            for task in ("revise", "draft"):
                with self.subTest(choice=choice, task=task):
                    plan = style_select.build_plan(choice, task, "apply")
                    self.assertEqual(plan["execution"], "review_only")
                    self.assertEqual(plan["next_action"], "review_without_style_change" if task == "revise" else "prepare_authoring_brief_only")

    def test_cancelling_and_choosing_no_style_change_are_distinct(self):
        cancel = style_select.build_plan("취소")
        base = style_select.build_plan("문체 변경 없음")
        self.assertEqual(cancel["next_action"], "stop_requested_work")
        self.assertNotEqual(base["next_action"], cancel["next_action"])

    def test_paragraph_guard_is_in_every_selected_style_not_only_w(self):
        for choice in style_select.STYLE_IDS:
            with self.subTest(choice=choice):
                plan = style_select.build_plan(choice)
                guards = " ".join(plan["selection"]["guardrails"])
                self.assertIn("같은 문단", guards)
                self.assertIn("권고·가능성·의무", guards)


class ReviewDefectRegressions(unittest.TestCase):
    def test_plain_register_formulas_are_checked_without_banning_plain_endings(self):
        for formula in ("좋겠다", "필요하다", "필요가 있다", "바람직하다", "권장한다", "알 수 있다", "받을 수 있다", "줄일 수 있다", "것이다", "확인하겠다"):
            with self.subTest(formula=formula):
                self.assertEqual(len(endings("첫 판단은 " + formula + ". 다음 판단도 " + formula + ".")), 1)

    def test_date_prefix_is_prose_but_a_numbered_item_remains_a_list(self):
        for prefix in ("2026. 12. 10.까지 ", "2026. 1. 1. ", "2026. 12.경 ", "2026. 12. 중 "):
            with self.subTest(prefix=prefix):
                self.assertEqual(len(endings(prefix + "확인하면 좋겠습니다. 보내면 좋겠습니다.")), 1)
        self.assertEqual(endings("1. 확인하면 좋겠습니다.\n2. 보내면 좋겠습니다."), [])

    def test_need_and_unnecessary_are_not_the_same_ending(self):
        self.assertEqual(endings("첫 확인은 필요합니다. 두 번째는 불필요합니다."), [])

    def test_other_ability_verbs_and_unpunctuated_lines_are_candidates(self):
        for text in ("누락을 알 수 있습니다. 차이를 줄일 수 있습니다.",
                     "확인하면 좋겠습니다\n보내면 좋겠습니다",
                     "확인하면 좋겠습니다(필요 시). 보내면 좋겠습니다…"):
            with self.subTest(text=text):
                self.assertEqual(len(endings(text)), 1)

    def test_displayed_choices_and_no_change_variants_are_accepted(self):
        for label, style_id in (("W 복합체", "W"), ("w복합체", "W"), ("P1 설명형", "P1"), ("W 백서 통합형", "W")):
            with self.subTest(label=label):
                self.assertEqual(style_select.build_plan(label)["selection"]["id"], style_id)
        for choice in ("기존 검수만(문체 변경 없음)", "기존검수만", "선택하지 않음", "문체 변경 없음"):
            with self.subTest(choice=choice):
                self.assertEqual(style_select.build_plan(choice)["status"], "no_style_change")
        cancelled = style_select.build_plan("취소")
        self.assertIn("중단", style_select.render_text(cancelled))
        self.assertIn("문체 변경 없음 |", style_select.render_text(style_select.build_plan()))

    def test_taxonomy_ids_are_unique_and_executable_rules_have_matching_rows(self):
        import json, re
        from build_quick_rules import build
        ids = re.findall(r"^\|\s*(KH-S\d+)\s*\|", (ROOT / "references/ai-style-taxonomy.md").read_text(), re.MULTILINE)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("KH-S52", ids)  # Existing editorial rule retains its identity.
        self.assertIn("KH-S55", ids)
        self.assertEqual(build(ROOT / "references/quick-rules.json")["status"], "valid")

    def test_a_duplicate_taxonomy_id_is_rejected_by_the_builder(self):
        import json, tempfile
        from build_quick_rules import build
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rules = {"rules": [{"id": "KH-S55", "anchor_type": "paragraph_endings", "minimum_count": 2}]}
            (root / "quick-rules.json").write_text(json.dumps(rules))
            (root / "ai-style-taxonomy.md").write_text("| KH-S55 | first |\n| KH-S55 | second |\n")
            with self.assertRaises(ValueError):
                build(root / "quick-rules.json")

    def test_mechanical_gates_do_not_certify_editorial_evasion_or_changed_modality(self):
        from verify_style_gate import gate
        before = "초안을 확인하면 좋겠습니다. 근거도 보내면 좋겠습니다."
        afters = ("초안을 확인하면 좋겠습니다. 근거도 보내는 것이 바람직합니다.",
                  "초안을 확인하면 좋겠습니다.\n\n근거도 보내면 좋겠습니다.",
                  "초안을 반드시 확인해야 합니다. 근거도 반드시 보내야 합니다.")
        for after in afters:
            with self.subTest(after=after):
                result = gate(before, after, ["KH-S55"], translation_source=False)
                self.assertEqual(result["editorial_status"], "not_assessed")

    def test_overlap_with_the_old_run_rule_is_observation_not_an_error_total(self):
        result = scan("확인하면 좋겠습니다. 보내면 좋겠습니다. 남기면 좋겠습니다.")
        self.assertIn("KH-S08", result["counts"])
        self.assertIn("KH-S55", result["counts"])
        self.assertIn("품질 점수", result["limit"])


if __name__ == "__main__":
    unittest.main()
