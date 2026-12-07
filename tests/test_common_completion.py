"""Shared semantic fixtures; this validates closure controls, not prose quality."""
from pathlib import Path
import importlib.util
import json
import copy
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "validate_workflow_contract.py"
spec = importlib.util.spec_from_file_location("shared_completion_validator", MODULE_PATH)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)

class CommonCompletionTests(unittest.TestCase):
    def test_common_completion_matrix(self):
        fixture = json.loads((ROOT / "tests/fixtures/common-completion.json").read_text())
        for case in fixture["cases"]:
            with self.subTest(case=case["id"]):
                event = copy.deepcopy(fixture["event"])
                event["verification"]["status"] = case["status"]
                if case["status"] == "blocked":
                    event["verification"]["reason"] = "Current receiver confirmation pending; surface checks finished"
                if case.get("missing_reason"):
                    event["verification"].pop("reason", None)
                snapshot = copy.deepcopy(fixture["manifest"])
                if case.get("wrong_snapshot"):
                    snapshot["manifest_id"] = "different snapshot"
                if case.get("extra_surface"):
                    extra = copy.deepcopy(snapshot["surfaces"][0])
                    extra["surface_id"] = "uncovered"
                    snapshot["surfaces"].append(extra)
                    event["manifest_ref"]["sha256"] = validator._sha256(snapshot)
                    for ack in event.get("acknowledgements", []):
                        ack["manifest_sha256"] = event["manifest_ref"]["sha256"]
                if case.get("unreviewed"):
                    event["impact_ledger"][0]["verdict"] = "unreviewed"
                    event["impact_ledger"][0]["reason"] = "Surface not read yet"
                if case["ack"] is None:
                    event["acknowledgements"] = []
                else:
                    event["acknowledgements"][0]["status"] = case["ack"]
                event["event_hash"] = validator._sha256(validator._event_payload(event))
                for ack in event["acknowledgements"]:
                    ack["change_event_hash"] = event["event_hash"]
                    if case.get("stale"):
                        ack["target_sha256"] = "sha256:" + "f" * 64
                        ack["binding_status"] = "stale"
                    ack["ack_event_hash"] = validator._sha256(validator._ack_payload(ack))
                event["record_hash"] = validator._sha256(validator._record_payload(event))
                errors = validator.validate_editorial_change(event, manifest_snapshot=None if case.get("missing_snapshot") else snapshot)
                self.assertEqual(not errors, case["valid"], (case["id"], errors))

    def test_cli_requires_the_exact_completion_snapshot(self):
        import tempfile
        import subprocess
        import sys
        fixture = json.loads((ROOT / "tests/fixtures/common-completion.json").read_text())
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            event = directory / "change.json"
            snapshot = directory / "manifest.json"
            event.write_text(json.dumps(fixture["event"]))
            snapshot.write_text(json.dumps(fixture["manifest"]))
            command = [sys.executable, str(MODULE_PATH), "--kind", "editorial-change", "--input", str(event)]
            missing = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(missing.returncode, 2, missing.stdout + missing.stderr)
            self.assertIn("manifest_snapshot", missing.stdout)
            supplied = subprocess.run(command + ["--manifest-snapshot", str(snapshot)], capture_output=True, text=True)
            self.assertEqual(supplied.returncode, 0, supplied.stdout + supplied.stderr)
