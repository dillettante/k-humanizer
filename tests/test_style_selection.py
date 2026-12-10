"""합성 자료로 선택값 검증과 계획 전용 출력의 경계를 확인한다."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "style_select.py"
CATALOG_PATH = ROOT / "references" / "style-presets.json"
spec = importlib.util.spec_from_file_location("style_selection_under_test", MODULE_PATH)
selector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selector)

EXPECTED_CHOICES = (
    ("L", "법률의견서형"),
    ("P1", "설명형"),
    ("P2", "장면형"),
    ("P3", "성찰형"),
    ("P4", "정밀비평형"),
    ("W", "백서 통합형"),
)
ACTIONS = (
    ("revise", "review_only", "review_without_editing"),
    ("revise", "apply", "revise_with_selected_style"),
    ("draft", "review_only", "prepare_authoring_brief_only"),
    ("draft", "apply", "draft_then_edit"),
)
PRIVATE_FIELDS = (
    "personal_profile", "author_name", "company", "customer",
    "source_text", "research_notes", "source_path",
)


def synthetic_catalog():
    return {
        "schema_version": "1.0",
        "styles": [
            {
                "id": style_id,
                "label": label,
                "purpose": f"fixture purpose {index}",
                "suitable_for": ["fixture use"],
                "opening": "fixture opening",
                "development": ["fixture step"],
                "ending": "fixture ending",
                "guardrails": ["fixture boundary"],
            }
            for index, (style_id, label) in enumerate(EXPECTED_CHOICES)
        ],
    }


def directory_snapshot(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


# CLI 자식 프로세스에서만 부작용을 차단한다. 예외를 내부에서 잡더라도
# 시도를 기록하고 현재 폴더 밖의 파일 쓰기도 차단한다.
GUARDED_CLI = r"""
import os
import runpy
import sys

violations = []
blocked_events = {
    "subprocess.Popen", "os.system", "os.posix_spawn", "os.fork", "os.forkpty",
    "os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.link", "os.symlink",
    "os.truncate", "os.chmod", "os.chown", "os.utime",
}
write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def guard(event, args):
    blocked = event in blocked_events or event.startswith(("socket.", "os.exec", "os.spawn"))
    if event == "open":
        mode, flags = args[1:3]
        blocked = (
            isinstance(mode, str) and any(char in mode for char in "wax+")
        ) or (isinstance(flags, int) and bool(flags & write_flags))
    if blocked:
        violations.append(event)
        raise RuntimeError("CLI side effect blocked: " + event)


sys.argv = sys.argv[1:]
sys.addaudithook(guard)
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    if violations:
        print("CLI side effect attempted: " + ", ".join(violations), file=sys.stderr)
        raise SystemExit(97)
"""


class MenuAssertions:
    def assert_options(self, plan):
        self.assertEqual(
            tuple((option["id"], option["label"]) for option in plan["options"]),
            EXPECTED_CHOICES,
        )
        for option in plan["options"]:
            self.assertEqual(set(option), {"id", "label", "purpose"})
            self.assertTrue(option["purpose"].strip())

    def assert_text_menu(self, text):
        rows = [line.split(" | ") for line in text.splitlines()]
        self.assertEqual(
            tuple((parts[0], parts[1]) for parts in rows if len(parts) == 3),
            EXPECTED_CHOICES,
        )

    def assert_plan_only(self, plan):
        self.assertEqual(plan["workflow"], "style_selection")
        self.assertEqual(plan["scope"], "current_request_only")
        self.assertTrue(
            {"body", "draft", "rewritten_text", "profile_update"}.isdisjoint(plan)
        )


class CatalogTests(unittest.TestCase):
    def test_public_catalog_has_exactly_the_six_fixed_ids_and_labels(self):
        catalog = selector.load_catalog(CATALOG_PATH)
        self.assertEqual(catalog["schema_version"], "1.0")
        self.assertEqual(
            tuple((style["id"], style["label"]) for style in catalog["styles"]),
            EXPECTED_CHOICES,
        )

    def test_synthetic_catalog_is_accepted_without_mutation(self):
        catalog = synthetic_catalog()
        before = copy.deepcopy(catalog)
        self.assertEqual(selector.validate_catalog(catalog), before)
        self.assertEqual(catalog, before)

    def test_malformed_catalog_roots_are_rejected(self):
        for value in (None, [], "fixture", {}, {"styles": []}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                selector.validate_catalog(value)

    def test_unsupported_schema_versions_are_rejected(self):
        for value in (None, 1, "", "2.0", ["1.0"]):
            catalog = synthetic_catalog()
            catalog["schema_version"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                selector.validate_catalog(catalog)

    def test_styles_must_be_a_list(self):
        for value in (None, {}, "fixture", ()):
            catalog = synthetic_catalog()
            catalog["styles"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                selector.validate_catalog(catalog)

    def test_missing_extra_duplicate_unknown_and_reordered_ids_are_rejected(self):
        expected_ids = [pair[0] for pair in EXPECTED_CHOICES]
        invalid_ids = (
            [], expected_ids[:-1], expected_ids + ["P5"],
            ["L", "L", "P2", "P3", "P4", "W"],
            ["L", "P1", "P2", "P3", "P5", "W"],
            ["P1", "L", "P2", "P3", "P4", "W"],
        )
        for ids in invalid_ids:
            catalog = synthetic_catalog()
            template = catalog["styles"][0]
            catalog["styles"] = [dict(template, id=style_id) for style_id in ids]
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                selector.validate_catalog(catalog)

    def test_style_entries_must_be_objects_with_all_required_fields(self):
        for value in (None, [], "fixture", 1):
            catalog = synthetic_catalog()
            catalog["styles"][0] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                selector.validate_catalog(catalog)
        for field in synthetic_catalog()["styles"][0]:
            catalog = synthetic_catalog()
            del catalog["styles"][0][field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                selector.validate_catalog(catalog)

    def test_scalar_fields_require_nonempty_strings(self):
        for field in ("id", "label", "purpose", "opening", "ending"):
            for value in (None, "", " \t", 1, [], {}):
                catalog = synthetic_catalog()
                catalog["styles"][0][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    selector.validate_catalog(catalog)

    def test_list_fields_require_nonempty_lists_of_nonempty_strings(self):
        for field in ("suitable_for", "development", "guardrails"):
            for value in (None, [], "fixture", (), [None], [""], [" "], ["fixture", 1]):
                catalog = synthetic_catalog()
                catalog["styles"][0][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    selector.validate_catalog(catalog)

    def test_private_and_unregistered_fields_are_rejected_at_both_levels(self):
        for field in (*PRIVATE_FIELDS, "unregistered_field"):
            for level in ("catalog", "style"):
                catalog = synthetic_catalog()
                target = catalog if level == "catalog" else catalog["styles"][0]
                target[field] = "synthetic marker"
                with self.subTest(field=field, level=level), self.assertRaises(ValueError):
                    selector.validate_catalog(catalog)

    def test_load_catalog_reads_json_and_validates_its_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            expected = synthetic_catalog()
            path.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(selector.load_catalog(path), expected)
            invalid = synthetic_catalog()
            invalid["personal_profile"] = "synthetic marker"
            for content in ("{", json.dumps(invalid)):
                path.write_text(content, encoding="utf-8")
                with self.subTest(content=content), self.assertRaises(ValueError):
                    selector.load_catalog(path)

    def test_build_plan_rejects_invalid_injected_catalog_before_returning_a_plan(self):
        for choice in (None, "P1", "cancel"):
            catalog = synthetic_catalog()
            catalog["styles"][0]["source_text"] = "synthetic marker"
            with self.subTest(choice=choice), self.assertRaises(ValueError):
                selector.build_plan(choice, catalog=catalog)


class PlanTests(MenuAssertions, unittest.TestCase):
    def setUp(self):
        self.catalog = synthetic_catalog()

    def test_default_is_waiting_with_no_selection_and_ask_user(self):
        plan = selector.build_plan(catalog=self.catalog)
        self.assertEqual(plan["status"], "awaiting_user_choice")
        self.assertEqual(plan["next_action"], "ask_user")
        self.assertIsNone(plan["selection"])
        self.assertTrue(plan["question"].strip())
        self.assertEqual((plan["task"], plan["execution"]), ("revise", "review_only"))
        self.assert_options(plan)
        self.assert_plan_only(plan)

    def test_empty_choices_wait_even_when_apply_or_draft_is_requested(self):
        for choice in (None, "", " \n\t "):
            for task, execution, _ in ACTIONS:
                with self.subTest(choice=choice, task=task, execution=execution):
                    plan = selector.build_plan(choice, task, execution, self.catalog)
                    self.assertEqual(plan["status"], "awaiting_user_choice")
                    self.assertEqual(plan["next_action"], "ask_user")
                    self.assertIsNone(plan["selection"])
                    self.assertTrue(plan["question"].strip())
                    self.assert_options(plan)

    def test_ids_and_generic_labels_select_the_matching_entry_without_a_question(self):
        for index, (style_id, label) in enumerate(EXPECTED_CHOICES):
            for choice in (style_id, style_id.lower(), f" {style_id.lower()}\t", label, f"\n{label} "):
                with self.subTest(choice=choice):
                    plan = selector.build_plan(choice, catalog=self.catalog)
                    self.assertEqual(plan["status"], "selected")
                    self.assertEqual(plan["selection"], self.catalog["styles"][index])
                    self.assertIsNone(plan["question"])
                    self.assert_options(plan)

    def test_all_options_remain_visible_in_json_and_text_for_every_plan_state(self):
        for choice in (None, *(pair[0] for pair in EXPECTED_CHOICES), "cancel"):
            for task, execution, _ in ACTIONS:
                with self.subTest(choice=choice, task=task, execution=execution):
                    plan = selector.build_plan(choice, task, execution, self.catalog)
                    self.assert_options(json.loads(json.dumps(plan, ensure_ascii=False)))
                    self.assert_text_menu(selector.render_text(plan))

    def test_cancel_values_stop_selection_without_selecting_a_fallback(self):
        for choice in ("cancel", "CANCEL", " Cancel ", "취소", " 취소 ", "기존 검수만", "선택하지 않음"):
            for task, execution, _ in ACTIONS:
                with self.subTest(choice=choice, task=task, execution=execution):
                    plan = selector.build_plan(choice, task, execution, self.catalog)
                    self.assertEqual(plan["status"], "cancelled")
                    self.assertEqual(plan["next_action"], "stop_style_selection")
                    self.assertIsNone(plan["selection"])
                    self.assertIsNone(plan["question"])
                    self.assert_options(plan)

    def test_ambiguous_unknown_and_unregistered_mixed_choices_are_rejected(self):
        choices = (
            "알아서", "추천", "P", "P5", "설명", "P1/P3", "P1+P3",
            "P1 P3", "설명형+성찰형", "W/P1", "P1, P2",
        )
        for choice in choices:
            with self.subTest(choice=choice), self.assertRaises(ValueError):
                selector.build_plan(choice, catalog=self.catalog)

    def test_duplicate_label_matches_are_not_resolved_arbitrarily(self):
        self.catalog["styles"][0]["label"] = "중복형"
        self.catalog["styles"][1]["label"] = "중복형"
        with self.assertRaises(ValueError):
            selector.build_plan("중복형", catalog=self.catalog)

    def test_each_new_call_without_a_choice_does_not_inherit_a_previous_selection(self):
        for choice in ("P2", "W", "cancel"):
            with self.subTest(previous_choice=choice):
                previous = selector.build_plan(choice, catalog=self.catalog)
                previous_snapshot = copy.deepcopy(previous)
                fresh = selector.build_plan(catalog=self.catalog)
                self.assertEqual(fresh["status"], "awaiting_user_choice")
                self.assertEqual(fresh["next_action"], "ask_user")
                self.assertIsNone(fresh["selection"])
                self.assertEqual(previous, previous_snapshot)
                self.assert_options(fresh)

    def test_selected_plans_preserve_execution_and_only_describe_the_next_action(self):
        for task, execution, action in ACTIONS:
            with self.subTest(task=task, execution=execution):
                plan = selector.build_plan("P1", task, execution, self.catalog)
                self.assertEqual(plan["task"], task)
                self.assertEqual(plan["execution"], execution)
                self.assertEqual(plan["next_action"], action)
                self.assertEqual(plan["selection"]["id"], "P1")
                self.assertIsNone(plan["question"])
                self.assert_plan_only(plan)

    def test_building_and_rendering_plans_does_not_modify_the_catalog(self):
        before = copy.deepcopy(self.catalog)
        for choice in (None, "P1", "취소"):
            selector.render_text(selector.build_plan(choice, catalog=self.catalog))
        self.assertEqual(self.catalog, before)

    def test_unsupported_task_or_execution_is_rejected(self):
        for task, execution in (("unknown", "review_only"), ("revise", "unknown")):
            with self.subTest(task=task, execution=execution), self.assertRaises(ValueError):
                selector.build_plan("P1", task, execution, self.catalog)


class CliTests(MenuAssertions, unittest.TestCase):
    def run_cli(self, cwd, *args):
        return subprocess.run(
            [sys.executable, "-I", "-B", "-c", GUARDED_CLI, str(MODULE_PATH), *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def successful_json(self, completed):
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(completed.stderr, "")
        plan = json.loads(completed.stdout)
        self.assertIsInstance(plan, dict)
        self.assert_options(plan)
        self.assert_plan_only(plan)
        return plan

    def test_default_cli_returns_waiting_json_from_an_empty_temporary_cwd(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            plan = self.successful_json(self.run_cli(cwd))
            self.assertEqual(plan["status"], "awaiting_user_choice")
            self.assertEqual(plan["next_action"], "ask_user")
            self.assertIsNone(plan["selection"])
            self.assertTrue(plan["question"].strip())
            self.assertEqual(plan["execution"], "review_only")
            self.assertEqual(directory_snapshot(cwd), {})

    def test_cli_selected_plans_do_not_write_documents_or_profiles_or_call_out(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            (cwd / "draft.txt").write_bytes(b"synthetic draft marker\n")
            (cwd / "profile.json").write_text('{"fixture": "profile marker"}\n', encoding="utf-8")
            before = directory_snapshot(cwd)
            for choice in ("P2", "장면형"):
                for task, execution, action in ACTIONS:
                    with self.subTest(choice=choice, task=task, execution=execution):
                        completed = self.run_cli(
                            cwd, "--choice", choice, "--task", task,
                            "--execution", execution, "--format", "json",
                        )
                        plan = self.successful_json(completed)
                        self.assertEqual(plan["status"], "selected")
                        self.assertEqual(plan["selection"]["id"], "P2")
                        self.assertEqual(plan["execution"], execution)
                        self.assertEqual(plan["next_action"], action)
                        self.assertIsNone(plan["question"])
                        self.assertEqual(directory_snapshot(cwd), before)

    def test_cli_cancellation_returns_a_stop_plan_and_no_files(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            for choice in ("cancel", "취소", "기존 검수만", "선택하지 않음"):
                with self.subTest(choice=choice):
                    plan = self.successful_json(self.run_cli(
                        cwd, "--choice", choice, "--task", "draft", "--execution", "apply",
                    ))
                    self.assertEqual(plan["status"], "cancelled")
                    self.assertEqual(plan["next_action"], "stop_style_selection")
                    self.assertIsNone(plan["selection"])
                    self.assertIsNone(plan["question"])
                    self.assertEqual(directory_snapshot(cwd), {})

    def test_cli_invalid_choices_exit_two_without_a_plan_or_files(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            for choice in ("P5", "알아서", "P1+P3", "설명형+성찰형"):
                with self.subTest(choice=choice):
                    completed = self.run_cli(cwd, "--choice", choice)
                    self.assertEqual(completed.returncode, 2, completed.stdout + completed.stderr)
                    self.assertEqual(completed.stdout, "")
                    self.assertTrue(completed.stderr.strip())
                    self.assertEqual(directory_snapshot(cwd), {})

    def test_cli_rejects_unsupported_actions_and_output_profile_or_model_arguments(self):
        invalid_args = (
            ("--task", "unknown"), ("--execution", "unknown"),
            ("--output", "result.json"), ("--profile", "profile.json"),
            ("--model", "synthetic-model"),
        )
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            for args in invalid_args:
                with self.subTest(args=args):
                    completed = self.run_cli(cwd, *args)
                    self.assertEqual(completed.returncode, 2, completed.stdout + completed.stderr)
                    self.assertEqual(completed.stdout, "")
                    self.assertTrue(completed.stderr.strip())
                    self.assertEqual(directory_snapshot(cwd), {})

    def test_fresh_cli_calls_do_not_restore_a_previous_choice(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            for choice, status in (("P3", "selected"), ("cancel", "cancelled")):
                with self.subTest(previous_choice=choice):
                    previous = self.successful_json(self.run_cli(cwd, "--choice", choice))
                    self.assertEqual(previous["status"], status)
                    fresh = self.successful_json(self.run_cli(cwd))
                    self.assertEqual(fresh["status"], "awaiting_user_choice")
                    self.assertEqual(fresh["next_action"], "ask_user")
                    self.assertIsNone(fresh["selection"])
                    self.assertEqual(directory_snapshot(cwd), {})

    def test_cli_text_exposes_all_options_when_waiting_selected_or_cancelled(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            for args in ((), ("--choice", "P4"), ("--choice", "취소")):
                with self.subTest(args=args):
                    completed = self.run_cli(cwd, "--format", "text", *args)
                    self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
                    self.assertEqual(completed.stderr, "")
                    self.assert_text_menu(completed.stdout)
                    self.assertEqual(directory_snapshot(cwd), {})


if __name__ == "__main__":
    unittest.main()
