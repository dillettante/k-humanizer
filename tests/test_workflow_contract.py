from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from validate_workflow_contract import (
    _ack_payload,
    _event_payload,
    _record_payload,
    _sha256,
    validate_asset_manifest,
    validate_change_intent_ledger,
    validate_editorial_change as _validate_editorial_change,
    validate_register_propagation,
    validate_semantic_unit_ledger,
)


def bundle() -> dict:
    path = ROOT / "tests" / "fixtures" / "workflow_contract" / "valid_bundle.json"
    return json.loads(path.read_text(encoding="utf-8"))


def validate_editorial_change(event: dict) -> list[str]:
    return _validate_editorial_change(event, manifest_snapshot=bundle()["manifest_snapshot"])


def reseal(event: dict) -> None:
    event["event_hash"] = _sha256(_event_payload(event))
    for ack in event.get("acknowledgements", []):
        ack["change_id"] = event["change_id"]
        ack["event_id"] = event["event_id"]
        ack["change_event_hash"] = event["event_hash"]
        ack["binding_status"] = "current"
        ack["ack_event_hash"] = _sha256(_ack_payload(ack))
    event["record_hash"] = _sha256(_record_payload(event))


def event_for(event_type: str) -> dict:
    event = copy.deepcopy(bundle()["style_event"])
    event["verification"]["status"] = "partial"
    event["acknowledgements"] = []
    del event["style_decision_key"]
    del event["style_decision"]
    event["event_type"] = event_type
    key_field = {
        "claim": "claim_key",
        "structural_change": "structural_change_key",
        "release_event": "release_event_key",
    }[event_type]
    event["change_id"] = f"CHANGE-{event_type}"
    event["event_id"] = f"EVENT-{event_type}-1"
    event[key_field] = event["change_id"]
    if event_type == "claim":
        event["claim_change"] = {"before": "old claim", "after": "new claim", "evidence_effect": "scope narrowed"}
    elif event_type == "structural_change":
        event["structural_change"] = {
            "operation": "move",
            "target": {"path": "body.md", "anchor": "box-1", "asset_role": "box"},
            "before_state": {"parent": "chapter-1", "order": "3", "title_or_number": "Box 1", "reader_function": "example"},
            "after_state": {"parent": "chapter-2", "order": "1", "title_or_number": "Box 1", "reader_function": "example"},
            "inbound_reference_check": {"search_terms": ["Box 1"], "checked_by": "editor", "checked_at": "2026-09-08T11:00:00+09:00", "references": [], "checked_absent": True},
            "parallel_balance": {"status": "preserved", "reason": "parallel sections remain balanced", "checked_by": "editor"},
            "local_sufficiency": {"status": "sufficient", "reason": "decisive fact remains local", "checked_by": "editor"},
        }
    else:
        event["release_event"] = {
            "from_status": "candidate",
            "to_status": "internal_qa_pass",
            "content_version": "content-v2",
            "layout_version": "layout-v3",
            "release_id": "release-3",
            "current_pointer": {"path": "CURRENT", "target": "book-v3.pdf", "sha256": "sha256:ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", "release_id": "release-3"},
        }
    reseal(event)
    return event


def test_valid_workflow_bundle_passes_all_contracts() -> None:
    data = bundle()

    assert validate_editorial_change(data["style_event"]) == []
    assert validate_asset_manifest(data["asset_manifest"]) == []
    assert validate_change_intent_ledger(data["change_intent_ledger"]) == []
    assert validate_semantic_unit_ledger(data["semantic_unit_ledger"]) == []
    assert validate_register_propagation(data["register_decision"], data["asset_manifest"]) == []


def test_checked_unchanged_is_terminal_but_not_a_blank_reason() -> None:
    event = copy.deepcopy(bundle()["style_event"])
    event["impact_ledger"][0]["verdict"] = "checked_unchanged"
    event["impact_ledger"][0]["reason"] = "해당 표현을 대조했고 이미 같은 결정이 반영되어 있다"
    reseal(event)
    assert validate_editorial_change(event) == []
    event["impact_ledger"][0]["reason"] = ""
    reseal(event)
    assert validate_editorial_change(event)


def test_style_decision_completion_requires_exact_impact_and_ack() -> None:
    event = copy.deepcopy(bundle()["style_event"])
    del event["impact_ledger"][0]["anchor"]
    event["acknowledgements"] = []

    errors = validate_editorial_change(event)

    assert "event.impact_ledger[0].anchor: missing" in errors
    assert "event.acknowledgements: current target/manifest/ledger hashes require accepted ACK" in errors


def test_changed_target_hash_makes_prior_ack_stale() -> None:
    event = copy.deepcopy(bundle()["style_event"])
    event["target_artifact"]["sha256"] = "sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"

    errors = validate_editorial_change(event)

    assert "event.acknowledgements[0].binding_status: expected stale" in errors
    assert "event.acknowledgements: current target/manifest/ledger hashes require accepted ACK" in errors


def test_rendered_text_mismatch_and_raster_shortcut_fail() -> None:
    manifest = copy.deepcopy(bundle()["asset_manifest"])
    rendered = next(asset for asset in manifest["assets"] if asset["asset_id"] == "render")
    rendered["observed_text_digest"] = "stale-text"
    rendered["text_extraction_certifies_visual"] = True

    errors = validate_asset_manifest(manifest)

    assert "asset_manifest.render.observed_text_digest: rendered/embedded text mismatch" in errors
    assert "asset_manifest.render.text_extraction_certifies_visual: raster text cannot be certified by extraction" in errors


def test_post_convergence_new_region_is_reviewed_without_reopening_unchanged_lock() -> None:
    ledger = copy.deepcopy(bundle()["change_intent_ledger"])
    assert validate_change_intent_ledger(ledger) == []

    ledger["regions"][1]["review_status"] = "not_run"
    errors = validate_change_intent_ledger(ledger)

    assert "change_intent_ledger.regions[1].review_status: changed region must be reviewed" in errors
    assert not any("regions[0]" in error for error in errors)


def test_structural_move_requires_handoff_and_three_seam_checks() -> None:
    ledger = {
        "converged_before": False,
        "manifest_ref": {"path": "scope.json", "sha256": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "included_region_ids": ["box-1"]},
        "regions": [
            {
                "region_id": "box-1",
                "path": "body.md",
                "anchor": "box-1",
                "intent": "structural_move",
                "local_baseline_ref": "box-v1",
                "review_status": "reviewed",
                "seam_check": {"before": "reviewed", "after": "reviewed", "entry_exit": "not_run"},
            }
        ],
    }

    errors = validate_change_intent_ledger(ledger)

    assert "change_intent_ledger.regions[0].structural_change_key: missing" in errors
    assert "change_intent_ledger.regions[0].seam_check.crossref: reviewed/not_applicable status and evidence required" in errors


def test_local_sufficiency_cannot_be_satisfied_by_appendix_occurrence_alone() -> None:
    ledger = copy.deepcopy(bundle()["semantic_unit_ledger"])
    del ledger["units"][1]["local_support"]

    errors = validate_semantic_unit_ledger(ledger)

    assert "semantic_unit_ledger.units[1].local_support: appendix/link alone cannot satisfy local sufficiency" in errors


def test_same_text_with_different_semantic_roles_is_not_automatic_duplicate() -> None:
    ledger = {
        "units": [
            {"unit_id": "u-1", "role": "preview", "occurrences": [{"surface": "body", "path": "body.md", "anchor": "a", "text_digest": "same"}]},
            {"unit_id": "u-2", "role": "payoff_return", "occurrences": [{"surface": "body", "path": "body.md", "anchor": "b", "text_digest": "same"}]},
        ]
    }

    assert validate_semantic_unit_ledger(ledger) == []


def test_register_decision_must_reach_rendered_and_embedded_surfaces() -> None:
    data = bundle()
    manifest = copy.deepcopy(data["asset_manifest"])
    rendered = next(asset for asset in manifest["assets"] if asset["asset_id"] == "render")
    rendered["register_surfaces"][0]["state"] = "stale-register"

    errors = validate_register_propagation(data["register_decision"], manifest)

    assert "register_decision.asset[render].register_surfaces[0].state: register not propagated" in errors


def test_common_envelope_rejects_empty_nested_values_and_unqualified_time() -> None:
    event = copy.deepcopy(bundle()["style_event"])
    event["issuer"]["id"] = ""
    event["authority_ref"] = {}
    event["decided_at"] = "version-2"
    reseal(event)

    errors = validate_editorial_change(event)

    assert "event.issuer.id: missing" in errors
    assert "event.authority_ref.kind: missing" in errors
    assert "event.authority_ref.sha256: missing" in errors
    assert "event.decided_at: timezone-qualified timestamp required" in errors


def test_each_applicable_surface_requires_one_matching_impact_row() -> None:
    duplicate = copy.deepcopy(bundle()["style_event"])
    duplicate["impact_ledger"].append(copy.deepcopy(duplicate["impact_ledger"][0]))
    reseal(duplicate)
    mismatch = copy.deepcopy(bundle()["style_event"])
    mismatch["impact_ledger"][0]["path"] = "wrong.md"
    reseal(mismatch)

    duplicate_errors = validate_editorial_change(duplicate)
    mismatch_errors = validate_editorial_change(mismatch)

    assert "event.impact_ledger: applicable surface body-1 requires exactly one row" in duplicate_errors
    assert "event.impact_ledger[body-1].path: does not match included surface" in mismatch_errors


def test_claim_structural_and_release_payloads_have_enforced_minima() -> None:
    for event_type, payload, field, expected in (
        ("claim", "claim_change", "evidence_effect", "event.claim_change.evidence_effect: missing"),
        ("structural_change", "structural_change", "inbound_reference_check", "event.structural_change.inbound_reference_check: missing"),
        ("release_event", "release_event", "current_pointer", "event.release_event.current_pointer: missing"),
    ):
        valid = event_for(event_type)
        assert validate_editorial_change(valid) == []
        del valid[payload][field]
        reseal(valid)
        assert expected in validate_editorial_change(valid)


def test_all_visible_asset_scope_cannot_omit_lineage_visibility_or_evidence() -> None:
    manifest = copy.deepcopy(bundle()["asset_manifest"])
    body = next(asset for asset in manifest["assets"] if asset["asset_id"] == "body")
    rendered = next(asset for asset in manifest["assets"] if asset["asset_id"] == "render")
    del body["parent_ids"]
    del body["reader_visible"]
    del rendered["visual_review_evidence"]
    del rendered["observed_text_digest"]

    errors = validate_asset_manifest(manifest)

    assert "asset_manifest.assets[0].parent_ids: missing" in errors
    assert "asset_manifest.assets[0].reader_visible: missing" in errors
    assert "asset_manifest.render.visual_review_evidence: visible derived chain requires evidence" in errors
    assert "asset_manifest.render.observed_text_digest: reviewed visible text requires digest" in errors


def test_event_and_ack_hashes_detect_mutation_without_rewriting_history() -> None:
    event = copy.deepcopy(bundle()["style_event"])
    event["style_decision"]["after_example"] = "silently changed"
    event["acknowledgements"][0]["receiver"] = "different receiver"

    errors = validate_editorial_change(event)

    assert "event.event_hash: does not match canonical immutable event payload" in errors
    assert "event.acknowledgements[0].ack_event_hash: canonical payload mismatch" in errors
    assert "event.record_hash: does not match canonical materialized record" in errors


def test_change_intent_regions_must_exactly_cover_manifest() -> None:
    ledger = copy.deepcopy(bundle()["change_intent_ledger"])
    ledger["manifest_ref"]["included_region_ids"].append("p-3")

    assert "change_intent_ledger.regions: manifest coverage mismatch" in validate_change_intent_ledger(ledger)


def test_semantic_occurrence_rows_require_path_anchor_and_digest() -> None:
    ledger = copy.deepcopy(bundle()["semantic_unit_ledger"])
    occurrence = ledger["units"][0]["occurrences"][0]
    del occurrence["path"]
    del occurrence["text_digest"]

    errors = validate_semantic_unit_ledger(ledger)

    assert "semantic_unit_ledger.units[0].occurrences[0].path: missing" in errors
    assert "semantic_unit_ledger.units[0].occurrences[0].text_digest: missing" in errors


def test_register_schema_covers_surface_classes_exceptions_roles_and_cli() -> None:
    data = bundle()
    exception_manifest = copy.deepcopy(data["asset_manifest"])
    exception_asset = next(asset for asset in exception_manifest["assets"] if asset["asset_id"] == "body")
    exception_surface = exception_asset["register_surfaces"][0]
    exception_surface["surface_class"] = "direct_quote"
    exception_surface["state"] = "preserved"
    exception_surface["endings"] = []

    errors = validate_register_propagation(data["register_decision"], exception_manifest)
    assert "register_decision.asset[body].register_surfaces[0]: exception class requires explicit exception and reason" in errors

    missing_role = copy.deepcopy(data["register_decision"])
    missing_role["asset_roles"].append("release")
    assert "register_decision.asset_roles: manifest has no asset for release" in validate_register_propagation(missing_role, data["asset_manifest"])

    fixture = ROOT / "tests" / "fixtures" / "workflow_contract" / "valid_bundle.json"
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_workflow_contract.py"), "--kind", "register-propagation", "--input", str(fixture)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_ack_binds_change_event_hash_even_when_event_id_is_reused() -> None:
    event = copy.deepcopy(bundle()["style_event"])
    event["style_decision"]["after_example"] = "new payload under improperly reused event id"
    event["event_hash"] = _sha256(_event_payload(event))
    event["record_hash"] = _sha256(_record_payload(event))

    errors = validate_editorial_change(event)

    assert "event.acknowledgements[0].binding_status: expected stale" in errors
    assert "event.acknowledgements: current target/manifest/ledger hashes require accepted ACK" in errors


def test_canonical_profile_rejects_nested_float_and_real_timestamp_parser_rejects_bad_date() -> None:
    event = copy.deepcopy(bundle()["style_event"])
    event["style_decision"]["score"] = 0.5
    event["decided_at"] = "2026-13-40T25:61:61+09:00"

    errors = validate_editorial_change(event)

    assert "event: floating-point values are forbidden by canonical profile" in errors
    assert "event.decided_at: timezone-qualified timestamp required" in errors


def test_nonvisible_upstream_template_still_requires_text_and_register_evidence() -> None:
    data = bundle()
    manifest = copy.deepcopy(data["asset_manifest"])
    template = next(asset for asset in manifest["assets"] if asset["asset_id"] == "template")
    template["reader_visible"] = False
    template["visibility_reason"] = "source template; rendered descendant is visible"
    del template["text_scan_evidence"]
    del template["observed_text_digest"]
    del template["register_surfaces"]

    asset_errors = validate_asset_manifest(manifest)
    register_errors = validate_register_propagation(data["register_decision"], manifest)

    assert "asset_manifest.template.text_scan_evidence: visible descendant requires upstream scan evidence" in asset_errors
    assert "asset_manifest.template.observed_text_digest: visible descendant requires upstream digest" in asset_errors
    assert "register_decision.asset[template].register_surfaces: nonempty array required" in register_errors


def test_mixed_file_register_surfaces_are_validated_individually() -> None:
    data = bundle()
    manifest = copy.deepcopy(data["asset_manifest"])
    body = next(asset for asset in manifest["assets"] if asset["asset_id"] == "body")
    body["register_surfaces"].append(
        {"path": "body.md", "anchor": "quote-1", "surface_class": "direct_quote", "state": "preserved", "endings": [], "exception": True}
    )

    errors = validate_register_propagation(data["register_decision"], manifest)

    assert "register_decision.asset[body].register_surfaces[1]: exception class requires explicit exception and reason" in errors


def test_structural_conflict_blocks_complete_and_release_status_is_enumerated() -> None:
    structural = event_for("structural_change")
    structural["verification"]["status"] = "complete_all"
    structural["structural_change"]["local_sufficiency"]["status"] = "insufficient"
    structural["acknowledgements"] = [copy.deepcopy(bundle()["style_event"]["acknowledgements"][0])]
    reseal(structural)
    release = event_for("release_event")
    release["release_event"]["to_status"] = "garbage"
    reseal(release)

    structural_errors = validate_editorial_change(structural)
    release_errors = validate_editorial_change(release)

    assert "event.verification.status: structural conflict/insufficiency blocks completion" in structural_errors
    assert "event.release_event.to_status: invalid" in release_errors


def test_nonvisible_rendered_intermediate_feeding_visible_output_needs_visual_and_digest_evidence() -> None:
    manifest = copy.deepcopy(bundle()["asset_manifest"])
    rendered = next(asset for asset in manifest["assets"] if asset["asset_id"] == "render")
    rendered["reader_visible"] = False
    rendered["visibility_reason"] = "intermediate raster embedded in visible release"
    del rendered["visual_review_status"]
    del rendered["visual_review_evidence"]
    del rendered["expected_text_digest"]
    del rendered["observed_text_digest"]

    errors = validate_asset_manifest(manifest)

    assert "asset_manifest.render.visual_review_status: visible derived chain requires visual review" in errors
    assert "asset_manifest.render.visual_review_evidence: visible derived chain requires evidence" in errors
    assert "asset_manifest.render.expected_text_digest: visible derived chain requires expected digest" in errors
    assert "asset_manifest.render.observed_text_digest: visible derived chain requires observed digest" in errors
