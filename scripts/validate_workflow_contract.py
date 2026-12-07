#!/usr/bin/env python3
"""Validate deterministic K-humanizer workflow invariants without judging prose."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


HASH_RE = re.compile(r"^[0-9a-f]{64}$")
CONTRACT_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
EVENT_KEYS = {
    "claim": "claim_key",
    "style_decision": "style_decision_key",
    "structural_change": "structural_change_key",
    "release_event": "release_event_key",
}
COMPLETION = {"complete_all", "complete_in_scope", "partial", "blocked", "not_run"}
ASSET_ROLES = {
    "source_text",
    "generator_template",
    "editable_asset",
    "rendered_asset",
    "embedded_output",
    "release",
}
CHANGE_INTENTS = {
    "unchanged",
    "new",
    "fact_update",
    "term_migration",
    "structural_move",
    "author_edit",
    "style_edit",
}
SEMANTIC_ROLES = {
    "claim",
    "preview",
    "definition",
    "example_evidence",
    "qualification",
    "decision_aid",
    "lookup",
    "payoff_return",
}


def _required(mapping: dict[str, Any], fields: set[str], prefix: str) -> list[str]:
    return [f"{prefix}.{field}: missing" for field in sorted(fields) if mapping.get(field) in (None, "", [], {})]


def _present(mapping: dict[str, Any], fields: set[str], prefix: str) -> list[str]:
    return [f"{prefix}.{field}: missing" for field in sorted(fields) if field not in mapping]


def _valid_time(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return "T" in value and parsed.tzinfo is not None and parsed.utcoffset() is not None


def _contains_float(value: Any) -> bool:
    if isinstance(value, float):
        return True
    if isinstance(value, dict):
        return any(_contains_float(key) or _contains_float(item) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(_contains_float(item) for item in value)
    return False


def _canonical_bytes(value: Any) -> bytes:
    """Canonical JSON for this repository's explicitly defined profile."""
    if _contains_float(value):
        raise ValueError("floating-point values are forbidden in canonical contract payloads")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _sha256(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _event_payload(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key not in {"event_hash", "record_hash", "acknowledgements"}}


def _record_payload(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "record_hash"}


def _ack_payload(ack: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in ack.items() if key not in {"ack_event_hash", "binding_status"}}


def _validate_manifest_snapshot(event: dict[str, Any], snapshot: Any) -> list[str]:
    """Bind formal completion to the exact active scope, not a caller's path claim."""
    errors: list[str] = []
    if not isinstance(snapshot, dict):
        return ["event.manifest_snapshot: object required"]
    if _contains_float(snapshot):
        return ["event.manifest_snapshot: floating-point values are forbidden"]
    errors.extend(_required(snapshot, {"manifest_id", "surfaces"}, "event.manifest_snapshot"))
    manifest_ref = event.get("manifest_ref")
    manifest_ref = manifest_ref if isinstance(manifest_ref, dict) else {}
    if _sha256(snapshot) != manifest_ref.get("sha256"):
        errors.append("event.manifest_snapshot: canonical hash mismatch")
    surfaces = snapshot.get("surfaces")
    if not isinstance(surfaces, list):
        return errors + ["event.manifest_snapshot.surfaces: array required"]
    active: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(surfaces):
        prefix = f"event.manifest_snapshot.surfaces[{index}]"
        if not isinstance(row, dict):
            errors.append(prefix + ": object required")
            continue
        errors.extend(_required(row, {"surface_id", "path", "anchor", "asset_role", "applicability"}, prefix))
        for field in ("historical", "active"):
            if not isinstance(row.get(field), bool):
                errors.append(prefix + f".{field}: boolean required")
        if row.get("applicability") not in {"applicable", "not_applicable"}:
            errors.append(prefix + ".applicability: invalid")
        if row.get("active") is True and row.get("applicability") == "applicable":
            ident = row.get("surface_id")
            if not isinstance(ident, str):
                errors.append(prefix + ".surface_id: string required")
            elif ident in active:
                errors.append(prefix + ".surface_id: duplicate active surface")
            else:
                active[ident] = row
    scope = event.get("scope") or {}
    scoped = {}
    for kind in ("included", "excluded"):
        rows = scope.get(kind, []) if isinstance(scope, dict) else []
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("surface_id"), str):
                continue
            applies = row.get("applicability") == "applicable" if kind == "included" else row.get("active") is True
            if applies:
                scoped[row["surface_id"]] = row
    if set(scoped) != set(active):
        errors.append("event.scope: must exactly cover active applicable manifest surfaces")
    for ident in scoped.keys() & active.keys():
        for field in ("path", "anchor", "asset_role", "historical"):
            if field in scoped[ident] and scoped[ident][field] != active[ident].get(field):
                errors.append(f"event.scope[{ident}].{field}: does not match manifest snapshot")
    roles = manifest_ref.get("required_asset_roles", [])
    if not isinstance(roles, list) or any(not isinstance(role, str) for role in roles):
        errors.append("event.manifest_ref.required_asset_roles: string array required")
    elif set(roles) != {row.get("asset_role") for row in active.values() if isinstance(row.get("asset_role"), str)}:
        errors.append("event.manifest_ref.required_asset_roles: must match active applicable manifest roles")
    return errors


def validate_editorial_change(event: dict[str, Any], *, manifest_snapshot: dict[str, Any] | None = None) -> list[str]:
    errors = _required(
        event,
        {
            "contract_version",
            "event_type",
            "project_id",
            "change_id",
            "event_id",
            "event_chain",
            "issuer",
            "authority_ref",
            "decided_at",
            "basis_artifact",
            "target_artifact",
            "manifest_ref",
            "ledger_ref",
            "scope",
            "impact_ledger",
            "verification",
            "event_hash",
            "record_hash",
        },
        "event",
    )
    errors.extend(_present(event, {"supersedes", "linked_keys", "acknowledgements"}, "event"))
    if event.get("contract_version") != "1.0":
        errors.append("event.contract_version: must be 1.0")
    if not _valid_time(event.get("decided_at")):
        errors.append("event.decided_at: timezone-qualified timestamp required")
    if _contains_float(event):
        errors.append("event: floating-point values are forbidden by canonical profile")
    else:
        if event.get("event_hash") and event.get("event_hash") != _sha256(_event_payload(event)):
            errors.append("event.event_hash: does not match canonical immutable event payload")
        if event.get("record_hash") and event.get("record_hash") != _sha256(_record_payload(event)):
            errors.append("event.record_hash: does not match canonical materialized record")
    event_type = event.get("event_type")
    key_field = EVENT_KEYS.get(event_type)
    if not key_field:
        errors.append("event.event_type: unknown")
        return errors
    errors.extend(_required(event, {key_field}, "event"))
    present_keys = [field for field in EVENT_KEYS.values() if event.get(field)]
    if present_keys != [key_field]:
        errors.append(f"event: expected only {key_field} for event_type {event_type}")
    if event.get(key_field) != event.get("change_id"):
        errors.append(f"event.{key_field}: must equal change_id")

    for artifact_name in ("basis_artifact", "target_artifact"):
        artifact = event.get(artifact_name)
        if isinstance(artifact, dict):
            errors.extend(_required(artifact, {"path", "sha256"}, f"event.{artifact_name}"))
            if artifact.get("sha256") and not CONTRACT_HASH_RE.fullmatch(str(artifact["sha256"])):
                errors.append(f"event.{artifact_name}.sha256: must use sha256:<64 lowercase hex>")
        elif artifact is not None:
            errors.append(f"event.{artifact_name}: must be object")

    event_chain = event.get("event_chain")
    if isinstance(event_chain, dict):
        errors.extend(_present(event_chain, {"previous_event_id", "previous_event_hash"}, "event.event_chain"))
        previous_id = event_chain.get("previous_event_id")
        previous_hash = event_chain.get("previous_event_hash")
        if (previous_id is None) != (previous_hash is None):
            errors.append("event.event_chain: previous id and hash must both be null or both be set")
        if previous_hash is not None and not CONTRACT_HASH_RE.fullmatch(str(previous_hash)):
            errors.append("event.event_chain.previous_event_hash: invalid")
    elif event_chain is not None:
        errors.append("event.event_chain: must be object")

    issuer = event.get("issuer")
    if isinstance(issuer, dict):
        errors.extend(_required(issuer, {"kind", "id"}, "event.issuer"))
    elif issuer is not None:
        errors.append("event.issuer: must be object")

    authority = event.get("authority_ref")
    if isinstance(authority, dict):
        errors.extend(_required(authority, {"kind", "ref", "sha256"}, "event.authority_ref"))
        if authority.get("kind") not in {"user_approved", "project_rule"}:
            errors.append("event.authority_ref.kind: invalid")
        if authority.get("sha256") and not CONTRACT_HASH_RE.fullmatch(str(authority["sha256"])):
            errors.append("event.authority_ref.sha256: invalid")
    elif authority is not None:
        errors.append("event.authority_ref: must be object")

    manifest = event.get("manifest_ref")
    if isinstance(manifest, dict):
        errors.extend(_required(manifest, {"path", "sha256", "required_asset_roles"}, "event.manifest_ref"))
        if manifest.get("sha256") and not CONTRACT_HASH_RE.fullmatch(str(manifest["sha256"])):
            errors.append("event.manifest_ref.sha256: invalid")
    elif manifest is not None:
        errors.append("event.manifest_ref: must be object")

    ledger = event.get("ledger_ref")
    if isinstance(ledger, dict):
        errors.extend(_required(ledger, {"path", "sha256"}, "event.ledger_ref"))
        if ledger.get("sha256") and not CONTRACT_HASH_RE.fullmatch(str(ledger["sha256"])):
            errors.append("event.ledger_ref.sha256: invalid")
    elif ledger is not None:
        errors.append("event.ledger_ref: must be object")

    scope = event.get("scope")
    included: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    if isinstance(scope, dict):
        errors.extend(_present(scope, {"included", "excluded"}, "event.scope"))
        included = scope.get("included", [])
        excluded = scope.get("excluded", [])
        if not isinstance(included, list):
            errors.append("event.scope.included: must be array")
            included = []
        if not isinstance(excluded, list):
            errors.append("event.scope.excluded: must be array")
            excluded = []
        included_ids: set[str] = set()
        for index, row in enumerate(included):
            if not isinstance(row, dict):
                errors.append(f"event.scope.included[{index}]: must be object")
                continue
            errors.extend(_required(row, {"surface_id", "path", "anchor", "asset_role", "applicability"}, f"event.scope.included[{index}]"))
            errors.extend(_present(row, {"historical"}, f"event.scope.included[{index}]"))
            if row.get("surface_id") in included_ids:
                errors.append(f"event.scope.included[{index}].surface_id: duplicate")
            elif row.get("surface_id"):
                included_ids.add(row["surface_id"])
            if row.get("applicability") not in {"applicable", "not_applicable"}:
                errors.append(f"event.scope.included[{index}].applicability: invalid")
            if not isinstance(row.get("historical"), bool):
                errors.append(f"event.scope.included[{index}].historical: boolean required")
        excluded_ids: set[str] = set()
        for index, row in enumerate(excluded):
            if not isinstance(row, dict):
                errors.append(f"event.scope.excluded[{index}]: must be object")
                continue
            errors.extend(_required(row, {"surface_id", "path", "anchor", "asset_role", "reason", "owner"}, f"event.scope.excluded[{index}]"))
            errors.extend(_present(row, {"active"}, f"event.scope.excluded[{index}]"))
            if row.get("surface_id") in excluded_ids or row.get("surface_id") in included_ids:
                errors.append(f"event.scope.excluded[{index}].surface_id: duplicate or also included")
            elif row.get("surface_id"):
                excluded_ids.add(row["surface_id"])
            if not isinstance(row.get("active"), bool):
                errors.append(f"event.scope.excluded[{index}].active: boolean required")
    elif scope is not None:
        errors.append("event.scope: must be object")

    declared_roles = {row.get("asset_role") for row in included + excluded if isinstance(row, dict)}
    required_roles = set(manifest.get("required_asset_roles", [])) if isinstance(manifest, dict) else set()
    for role in sorted(required_roles - declared_roles):
        errors.append(f"event.scope: required asset role not declared: {role}")

    impact = event.get("impact_ledger")
    impact_by_surface: dict[str, list[dict[str, Any]]] = {}
    if isinstance(impact, list):
        for index, row in enumerate(impact):
            if not isinstance(row, dict):
                errors.append(f"event.impact_ledger[{index}]: must be object")
                continue
            errors.extend(
                _required(
                    row,
                    {"surface_id", "path", "anchor", "asset_role", "source_or_derivative", "verdict", "reason", "checked_by", "checked_at"},
                    f"event.impact_ledger[{index}]",
                )
            )
            errors.extend(_present(row, {"historical"}, f"event.impact_ledger[{index}]"))
            if row.get("surface_id"):
                impact_by_surface.setdefault(row["surface_id"], []).append(row)
            if row.get("source_or_derivative") not in {"source", "derivative", "external"}:
                errors.append(f"event.impact_ledger[{index}].source_or_derivative: invalid")
            if row.get("verdict") not in {"updated", "checked_unchanged", "intentionally_different", "history_preserved", "checked_absent", "unreviewed", "blocked", "conflict"}:
                errors.append(f"event.impact_ledger[{index}].verdict: invalid")
            if row.get("verdict") == "history_preserved" and row.get("historical") is not True:
                errors.append(f"event.impact_ledger[{index}].verdict: history_preserved requires historical surface")
            if not isinstance(row.get("historical"), bool):
                errors.append(f"event.impact_ledger[{index}].historical: boolean required")
            if not _valid_time(row.get("checked_at")):
                errors.append(f"event.impact_ledger[{index}].checked_at: timezone-qualified timestamp required")

    terminal = {"updated", "checked_unchanged", "intentionally_different", "history_preserved", "checked_absent"}
    included_by_id = {row.get("surface_id"): row for row in included if isinstance(row, dict) and row.get("surface_id")}
    applicable_ids = {surface_id for surface_id, row in included_by_id.items() if row.get("applicability") == "applicable"}
    unclosed: set[str] = set()
    for surface_id in applicable_ids:
        rows = impact_by_surface.get(surface_id, [])
        if len(rows) != 1:
            errors.append(f"event.impact_ledger: applicable surface {surface_id} requires exactly one row")
            unclosed.add(surface_id)
            continue
        row = rows[0]
        declared = included_by_id[surface_id]
        for field in ("path", "anchor", "asset_role", "historical"):
            if row.get(field) != declared.get(field):
                errors.append(f"event.impact_ledger[{surface_id}].{field}: does not match included surface")
        if row.get("verdict") not in terminal:
            unclosed.add(surface_id)
    for surface_id, rows in impact_by_surface.items():
        if surface_id not in included_by_id:
            errors.append(f"event.impact_ledger: undeclared surface {surface_id}")
        if len(rows) > 1 and surface_id not in applicable_ids:
            errors.append(f"event.impact_ledger: surface {surface_id} has duplicate rows")

    verification = event.get("verification")
    if isinstance(verification, dict):
        errors.extend(_required(verification, {"status", "checked_by", "checked_at", "checks"}, "event.verification"))
        if not _valid_time(verification.get("checked_at")):
            errors.append("event.verification.checked_at: timezone-qualified timestamp required")
        status = verification.get("status")
        if status == "blocked":
            reason = verification.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                errors.append("event.verification.reason: nonempty reason required for blocked status")
        if manifest_snapshot is not None:
            errors.extend(_validate_manifest_snapshot(event, manifest_snapshot))
        elif status in {"complete_all", "complete_in_scope"}:
            errors.append("event.manifest_snapshot: complete status requires the referenced manifest snapshot")
        if status not in COMPLETION:
            errors.append("event.verification.status: invalid")
        if status in {"complete_all", "complete_in_scope"}:
            if unclosed:
                errors.append(f"event.verification.status: applicable surfaces not terminal: {sorted(unclosed)}")
            if any(row.get("verdict") in {"unreviewed", "blocked", "conflict"} for row in impact or [] if isinstance(row, dict)):
                errors.append("event.verification.status: complete status cannot contain nonterminal impact")
            if status == "complete_all" and any(row.get("active") is True for row in excluded if isinstance(row, dict)):
                errors.append("event.verification.status: complete_all cannot contain active exclusions")
    elif verification is not None:
        errors.append("event.verification: must be object")

    acknowledgements = event.get("acknowledgements")
    matching_accept = False
    matching_conflict = False
    if isinstance(acknowledgements, list):
        current_hashes = (
            (event.get("target_artifact") or {}).get("sha256"),
            (event.get("manifest_ref") or {}).get("sha256"),
            (event.get("ledger_ref") or {}).get("sha256"),
        )
        for index, ack in enumerate(acknowledgements):
            if not isinstance(ack, dict):
                errors.append(f"event.acknowledgements[{index}]: must be object")
                continue
            errors.extend(_required(ack, {"ack_event_id", "ack_event_hash", "change_id", "event_id", "change_event_hash", "receiver", "status", "binding_status", "checked_by", "checked_at", "target_sha256", "manifest_sha256", "ledger_sha256"}, f"event.acknowledgements[{index}]"))
            if ack.get("status") not in {"accepted", "conflict", "pending"}:
                errors.append(f"event.acknowledgements[{index}].status: invalid")
            if ack.get("binding_status") not in {"current", "stale"}:
                errors.append(f"event.acknowledgements[{index}].binding_status: invalid")
            if ack.get("change_id") != event.get("change_id"):
                errors.append(f"event.acknowledgements[{index}].change_id: wrong change")
            if not _contains_float(ack) and ack.get("ack_event_hash") and ack.get("ack_event_hash") != _sha256(_ack_payload(ack)):
                errors.append(f"event.acknowledgements[{index}].ack_event_hash: canonical payload mismatch")
            if not _valid_time(ack.get("checked_at")):
                errors.append(f"event.acknowledgements[{index}].checked_at: timezone-qualified timestamp required")
            bound_hashes = (ack.get("target_sha256"), ack.get("manifest_sha256"), ack.get("ledger_sha256"))
            hashes_match = (
                bound_hashes == current_hashes
                and ack.get("event_id") == event.get("event_id")
                and ack.get("change_event_hash") == event.get("event_hash")
            )
            expected_binding = "current" if hashes_match else "stale"
            if ack.get("binding_status") != expected_binding:
                errors.append(f"event.acknowledgements[{index}].binding_status: expected {expected_binding}")
            matching_accept = matching_accept or (hashes_match and ack.get("status") == "accepted")
            matching_conflict = matching_conflict or (hashes_match and ack.get("status") == "conflict")
    elif acknowledgements is not None:
        errors.append("event.acknowledgements: must be array")

    if isinstance(verification, dict) and verification.get("status") in {"complete_all", "complete_in_scope"}:
        if not matching_accept:
            errors.append("event.acknowledgements: current target/manifest/ledger hashes require accepted ACK")
        if matching_conflict:
            errors.append("event.acknowledgements: current hashes have conflict ACK")

    if event_type == "style_decision":
        style = event.get("style_decision")
        if not isinstance(style, dict):
            errors.append("event.style_decision: missing")
        else:
            errors.extend(_required(style, {"condition", "before_example", "after_example", "preserved_meaning"}, "event.style_decision"))
    elif event_type == "claim":
        claim = event.get("claim_change")
        if not isinstance(claim, dict):
            errors.append("event.claim_change: missing")
        else:
            errors.extend(_required(claim, {"before", "after", "evidence_effect"}, "event.claim_change"))
    elif event_type == "structural_change":
        structural = event.get("structural_change")
        if not isinstance(structural, dict):
            errors.append("event.structural_change: missing")
        else:
            errors.extend(
                _required(
                    structural,
                    {"operation", "target", "before_state", "after_state", "inbound_reference_check", "parallel_balance", "local_sufficiency"},
                    "event.structural_change",
                )
            )
            target = structural.get("target")
            if isinstance(target, dict):
                errors.extend(_required(target, {"path", "anchor", "asset_role"}, "event.structural_change.target"))
            elif target is not None:
                errors.append("event.structural_change.target: must be object")
            for state_name in ("before_state", "after_state"):
                state = structural.get(state_name)
                if isinstance(state, dict):
                    errors.extend(_required(state, {"parent", "order", "title_or_number", "reader_function"}, f"event.structural_change.{state_name}"))
                elif state is not None:
                    errors.append(f"event.structural_change.{state_name}: must be object")
            inbound = structural.get("inbound_reference_check")
            if isinstance(inbound, dict):
                errors.extend(_required(inbound, {"search_terms", "checked_by", "checked_at"}, "event.structural_change.inbound_reference_check"))
                errors.extend(_present(inbound, {"references"}, "event.structural_change.inbound_reference_check"))
                if not _valid_time(inbound.get("checked_at")):
                    errors.append("event.structural_change.inbound_reference_check.checked_at: timezone-qualified timestamp required")
                references = inbound.get("references", [])
                if not isinstance(references, list):
                    errors.append("event.structural_change.inbound_reference_check.references: must be array")
                elif not references and inbound.get("checked_absent") is not True:
                    errors.append("event.structural_change.inbound_reference_check.checked_absent: required when references are empty")
                else:
                    for index, reference in enumerate(references):
                        if not isinstance(reference, dict):
                            errors.append(f"event.structural_change.inbound_reference_check.references[{index}]: must be object")
                            continue
                        errors.extend(_required(reference, {"path", "anchor", "disposition"}, f"event.structural_change.inbound_reference_check.references[{index}]"))
                        if reference.get("disposition") not in {"updated", "retargeted", "removed", "intentionally_preserved"}:
                            errors.append(f"event.structural_change.inbound_reference_check.references[{index}].disposition: invalid")
            elif inbound is not None:
                errors.append("event.structural_change.inbound_reference_check: must be object")
            for check_name in ("parallel_balance", "local_sufficiency"):
                check = structural.get(check_name)
                if isinstance(check, dict):
                    errors.extend(_required(check, {"status", "reason", "checked_by"}, f"event.structural_change.{check_name}"))
                    allowed_statuses = (
                        {"preserved", "updated", "not_applicable", "conflict"}
                        if check_name == "parallel_balance"
                        else {"sufficient", "updated", "not_applicable", "insufficient", "conflict"}
                    )
                    if check.get("status") not in allowed_statuses:
                        errors.append(f"event.structural_change.{check_name}.status: invalid")
                elif check is not None:
                    errors.append(f"event.structural_change.{check_name}: must be object")
            if isinstance(verification, dict) and verification.get("status") in {"complete_all", "complete_in_scope"}:
                blocked_statuses = {
                    (structural.get("parallel_balance") or {}).get("status"),
                    (structural.get("local_sufficiency") or {}).get("status"),
                }
                if blocked_statuses & {"conflict", "insufficient"}:
                    errors.append("event.verification.status: structural conflict/insufficiency blocks completion")
    elif event_type == "release_event":
        release = event.get("release_event")
        if not isinstance(release, dict):
            errors.append("event.release_event: missing")
        else:
            errors.extend(_required(release, {"from_status", "to_status", "content_version", "layout_version", "release_id", "current_pointer"}, "event.release_event"))
            release_statuses = {"candidate", "internal_qa_pass", "external_values_pending", "production_approved", "superseded"}
            if release.get("from_status") not in release_statuses:
                errors.append("event.release_event.from_status: invalid")
            if release.get("to_status") not in release_statuses:
                errors.append("event.release_event.to_status: invalid")
            pointer = release.get("current_pointer")
            if isinstance(pointer, dict):
                errors.extend(_required(pointer, {"path", "target", "sha256", "release_id"}, "event.release_event.current_pointer"))
                if pointer.get("sha256") and not CONTRACT_HASH_RE.fullmatch(str(pointer["sha256"])):
                    errors.append("event.release_event.current_pointer.sha256: invalid")
                if pointer.get("release_id") != release.get("release_id"):
                    errors.append("event.release_event.current_pointer.release_id: must match release_id")
            elif pointer is not None:
                errors.append("event.release_event.current_pointer: must be object")
    return errors


def _has_source_ancestor(asset_id: str, by_id: dict[str, dict[str, Any]], trail: set[str] | None = None) -> bool:
    trail = set() if trail is None else trail
    if asset_id in trail:
        return False
    asset = by_id.get(asset_id)
    if not asset:
        return False
    if asset.get("asset_role") in {"source_text", "generator_template", "editable_asset"} and not asset.get("parent_ids"):
        return True
    return any(_has_source_ancestor(parent, by_id, trail | {asset_id}) for parent in asset.get("parent_ids", []))


def _feeds_visible_descendant(asset_id: str, by_id: dict[str, dict[str, Any]], trail: set[str] | None = None) -> bool:
    trail = set() if trail is None else trail
    if asset_id in trail:
        return False
    children = [asset for asset in by_id.values() if asset_id in asset.get("parent_ids", [])]
    return any(
        child.get("reader_visible") is True
        or _feeds_visible_descendant(child.get("asset_id", ""), by_id, trail | {asset_id})
        for child in children
    )


def validate_asset_manifest(manifest: dict[str, Any]) -> list[str]:
    errors = _required(manifest, {"review_scope", "assets"}, "asset_manifest")
    if manifest.get("review_scope") not in {"prose_only", "all_reader_visible_text"}:
        errors.append("asset_manifest.review_scope: invalid")
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        return errors + ["asset_manifest.assets: must be array"]
    by_id: dict[str, dict[str, Any]] = {}
    all_visible = manifest.get("review_scope") == "all_reader_visible_text"
    if all_visible:
        errors.extend(_required(manifest, {"required_asset_roles"}, "asset_manifest"))
    for index, asset in enumerate(assets):
        if not isinstance(asset, dict):
            errors.append(f"asset_manifest.assets[{index}]: must be object")
            continue
        errors.extend(_required(asset, {"asset_id", "path", "asset_role", "sha256"}, f"asset_manifest.assets[{index}]"))
        if all_visible:
            errors.extend(_present(asset, {"parent_ids", "reader_visible"}, f"asset_manifest.assets[{index}]"))
            if not isinstance(asset.get("parent_ids"), list):
                errors.append(f"asset_manifest.assets[{index}].parent_ids: array required")
            if not isinstance(asset.get("reader_visible"), bool):
                errors.append(f"asset_manifest.assets[{index}].reader_visible: boolean required")
            if asset.get("reader_visible") is False and not asset.get("visibility_reason"):
                errors.append(f"asset_manifest.assets[{index}].visibility_reason: required for non-visible asset")
        asset_id = asset.get("asset_id")
        if asset_id in by_id:
            errors.append(f"asset_manifest.assets[{index}].asset_id: duplicate")
        elif asset_id:
            by_id[asset_id] = asset
        if asset.get("asset_role") not in ASSET_ROLES:
            errors.append(f"asset_manifest.assets[{index}].asset_role: invalid")
        if asset.get("sha256") and not HASH_RE.fullmatch(str(asset["sha256"])):
            errors.append(f"asset_manifest.assets[{index}].sha256: must be lowercase sha256")

    if all_visible:
        present_roles = {asset.get("asset_role") for asset in assets if isinstance(asset, dict)}
        for role in sorted(set(manifest.get("required_asset_roles", [])) - present_roles):
            errors.append(f"asset_manifest.required_asset_roles: missing asset role {role}")

    for asset_id, asset in by_id.items():
        for parent_id in asset.get("parent_ids", []):
            if parent_id not in by_id:
                errors.append(f"asset_manifest.{asset_id}.parent_ids: unknown {parent_id}")
        if asset.get("asset_role") in {"rendered_asset", "embedded_output", "release"}:
            if not _has_source_ancestor(asset_id, by_id):
                errors.append(f"asset_manifest.{asset_id}: no source lineage")
            feeds_visible = _feeds_visible_descendant(asset_id, by_id)
            needs_derived_evidence = asset.get("reader_visible") is True or (all_visible and feeds_visible)
            if needs_derived_evidence and asset.get("visual_review_status") != "reviewed":
                errors.append(f"asset_manifest.{asset_id}.visual_review_status: visible derived chain requires visual review")
            if needs_derived_evidence and not asset.get("visual_review_evidence"):
                errors.append(f"asset_manifest.{asset_id}.visual_review_evidence: visible derived chain requires evidence")
            if needs_derived_evidence and not asset.get("expected_text_digest"):
                errors.append(f"asset_manifest.{asset_id}.expected_text_digest: visible derived chain requires expected digest")
            if needs_derived_evidence and not asset.get("observed_text_digest"):
                errors.append(f"asset_manifest.{asset_id}.observed_text_digest: visible derived chain requires observed digest")
            if asset.get("raster_text") and asset.get("text_extraction_certifies_visual") is not False:
                errors.append(f"asset_manifest.{asset_id}.text_extraction_certifies_visual: raster text cannot be certified by extraction")
        upstream_text = asset.get("asset_role") in {"source_text", "generator_template", "editable_asset"} and _feeds_visible_descendant(asset_id, by_id)
        if all_visible and upstream_text:
            if asset.get("text_review_status") != "reviewed":
                errors.append(f"asset_manifest.{asset_id}.text_review_status: visible descendant requires upstream text review")
            if not asset.get("observed_text_digest"):
                errors.append(f"asset_manifest.{asset_id}.observed_text_digest: visible descendant requires upstream digest")
            if not asset.get("text_scan_evidence"):
                errors.append(f"asset_manifest.{asset_id}.text_scan_evidence: visible descendant requires upstream scan evidence")
        elif asset.get("reader_visible") and all_visible:
            text_status = asset.get("text_review_status")
            if text_status not in {"reviewed", "not_applicable"}:
                errors.append(f"asset_manifest.{asset_id}.text_review_status: all visible text must be reviewed")
            elif text_status == "reviewed":
                if not asset.get("observed_text_digest"):
                    errors.append(f"asset_manifest.{asset_id}.observed_text_digest: reviewed visible text requires digest")
                if asset.get("asset_role") in {"source_text", "generator_template", "editable_asset"} and not asset.get("text_scan_evidence"):
                    errors.append(f"asset_manifest.{asset_id}.text_scan_evidence: source visible text requires evidence")
                if asset.get("asset_role") in {"rendered_asset", "embedded_output", "release"} and not asset.get("expected_text_digest"):
                    errors.append(f"asset_manifest.{asset_id}.expected_text_digest: rendered visible text requires expected digest")
            elif not asset.get("text_not_applicable_reason"):
                errors.append(f"asset_manifest.{asset_id}.text_not_applicable_reason: required")
        expected = asset.get("expected_text_digest")
        observed = asset.get("observed_text_digest")
        if expected and observed != expected:
            errors.append(f"asset_manifest.{asset_id}.observed_text_digest: rendered/embedded text mismatch")
    return errors


def validate_change_intent_ledger(ledger: dict[str, Any]) -> list[str]:
    errors = _required(ledger, {"manifest_ref", "regions"}, "change_intent_ledger")
    errors.extend(_present(ledger, {"converged_before"}, "change_intent_ledger"))
    if not isinstance(ledger.get("converged_before"), bool):
        errors.append("change_intent_ledger.converged_before: boolean required")
    manifest = ledger.get("manifest_ref")
    expected_region_ids: list[str] = []
    if isinstance(manifest, dict):
        errors.extend(_required(manifest, {"path", "sha256", "included_region_ids"}, "change_intent_ledger.manifest_ref"))
        if manifest.get("sha256") and not CONTRACT_HASH_RE.fullmatch(str(manifest["sha256"])):
            errors.append("change_intent_ledger.manifest_ref.sha256: invalid")
        if isinstance(manifest.get("included_region_ids"), list):
            expected_region_ids = manifest["included_region_ids"]
            if len(expected_region_ids) != len(set(expected_region_ids)):
                errors.append("change_intent_ledger.manifest_ref.included_region_ids: duplicate")
        else:
            errors.append("change_intent_ledger.manifest_ref.included_region_ids: array required")
    elif manifest is not None:
        errors.append("change_intent_ledger.manifest_ref: must be object")
    regions = ledger.get("regions")
    if not isinstance(regions, list):
        return errors + ["change_intent_ledger.regions: must be array"]
    observed_region_ids: list[str] = []
    for index, region in enumerate(regions):
        prefix = f"change_intent_ledger.regions[{index}]"
        if not isinstance(region, dict):
            errors.append(f"{prefix}: must be object")
            continue
        errors.extend(_required(region, {"region_id", "path", "anchor", "intent"}, prefix))
        if region.get("region_id"):
            observed_region_ids.append(region["region_id"])
        intent = region.get("intent")
        if intent not in CHANGE_INTENTS:
            errors.append(f"{prefix}.intent: invalid")
            continue
        if intent == "unchanged":
            if region.get("lock_status") != "preserved":
                errors.append(f"{prefix}.lock_status: unchanged region lock must be preserved")
        else:
            errors.extend(_required(region, {"local_baseline_ref", "review_status"}, prefix))
            if region.get("review_status") not in {"reviewed", "ask", "blocked"}:
                errors.append(f"{prefix}.review_status: changed region must be reviewed")
            if ledger.get("converged_before") and not region.get("reopen_reason"):
                errors.append(f"{prefix}.reopen_reason: post-convergence change requires reason")
        if intent == "structural_move":
            errors.extend(_required(region, {"structural_change_key", "seam_check"}, prefix))
            seam = region.get("seam_check", {})
            seam_parts = ("before", "after", "entry_exit", "table", "note", "caption", "crossref")
            if not isinstance(seam, dict):
                errors.append(f"{prefix}.seam_check: must be object")
            else:
                for part in seam_parts:
                    row = seam.get(part)
                    if not isinstance(row, dict) or row.get("status") not in {"reviewed", "not_applicable"} or not row.get("evidence"):
                        errors.append(f"{prefix}.seam_check.{part}: reviewed/not_applicable status and evidence required")
    if len(observed_region_ids) != len(set(observed_region_ids)):
        errors.append("change_intent_ledger.regions: duplicate region_id")
    if set(observed_region_ids) != set(expected_region_ids):
        errors.append("change_intent_ledger.regions: manifest coverage mismatch")
    return errors


def validate_semantic_unit_ledger(ledger: dict[str, Any]) -> list[str]:
    errors = _required(ledger, {"units"}, "semantic_unit_ledger")
    units = ledger.get("units")
    if not isinstance(units, list):
        return errors + ["semantic_unit_ledger.units: must be array"]
    unit_ids: set[str] = set()
    for index, unit in enumerate(units):
        prefix = f"semantic_unit_ledger.units[{index}]"
        if not isinstance(unit, dict):
            errors.append(f"{prefix}: must be object")
            continue
        errors.extend(_required(unit, {"unit_id", "role", "occurrences"}, prefix))
        if unit.get("unit_id") in unit_ids:
            errors.append(f"{prefix}.unit_id: duplicate")
        elif unit.get("unit_id"):
            unit_ids.add(unit["unit_id"])
        if unit.get("role") not in SEMANTIC_ROLES:
            errors.append(f"{prefix}.role: invalid")
        occurrences = unit.get("occurrences", [])
        if not isinstance(occurrences, list):
            errors.append(f"{prefix}.occurrences: must be array")
            occurrences = []
        for occurrence_index, occurrence in enumerate(occurrences):
            occurrence_prefix = f"{prefix}.occurrences[{occurrence_index}]"
            if not isinstance(occurrence, dict):
                errors.append(f"{occurrence_prefix}: must be object")
                continue
            errors.extend(_required(occurrence, {"surface", "path", "anchor", "text_digest"}, occurrence_prefix))
        if len(occurrences) > 1:
            if unit.get("duplication_decision") not in {"preserve", "edit", "ask"} or not unit.get("duplication_reason"):
                errors.append(f"{prefix}.duplication_decision: repeated role requires disposition and reason")
        required_at = unit.get("required_at_anchor")
        if required_at:
            support = unit.get("local_support")
            if not isinstance(support, dict) or not support.get("decisive_fact_or_condition"):
                errors.append(f"{prefix}.local_support: appendix/link alone cannot satisfy local sufficiency")
            elif support.get("anchor") != required_at:
                errors.append(f"{prefix}.local_support.anchor: must support the argument anchor")
    return errors


def validate_register_propagation(decision: dict[str, Any], manifest: dict[str, Any]) -> list[str]:
    errors = _required(decision, {"style_decision_key", "surface_classes", "target_register", "allowed_endings", "asset_roles"}, "register_decision")
    errors.extend(_present(decision, {"exceptions"}, "register_decision"))
    roles = set(decision.get("asset_roles", []))
    target_classes = set(decision.get("surface_classes", []))
    exceptions = set(decision.get("exceptions", []))
    allowed_endings = set(decision.get("allowed_endings", []))
    if target_classes & exceptions:
        errors.append("register_decision: surface_classes and exceptions must not overlap")
    assets = [asset for asset in manifest.get("assets", []) if isinstance(asset, dict)]
    by_id = {asset.get("asset_id"): asset for asset in assets if asset.get("asset_id")}
    present_roles = {asset.get("asset_role") for asset in assets}
    for role in sorted(roles - present_roles):
        errors.append(f"register_decision.asset_roles: manifest has no asset for {role}")
    for asset in assets:
        prefix = f"register_decision.asset[{asset.get('asset_id', '?')}]"
        if asset.get("asset_role") not in roles:
            if (asset.get("reader_visible") or _feeds_visible_descendant(asset.get("asset_id", ""), by_id)) and not asset.get("register_not_applicable_reason"):
                errors.append(f"{prefix}: visible/upstream asset role is neither covered nor explicitly excluded")
            continue
        if asset.get("register_decision_key") != decision.get("style_decision_key"):
            errors.append(f"{prefix}: style decision key not propagated")
        surfaces = asset.get("register_surfaces")
        if not isinstance(surfaces, list) or not surfaces:
            errors.append(f"{prefix}.register_surfaces: nonempty array required")
            continue
        anchors: set[str] = set()
        for index, surface in enumerate(surfaces):
            surface_prefix = f"{prefix}.register_surfaces[{index}]"
            if not isinstance(surface, dict):
                errors.append(f"{surface_prefix}: must be object")
                continue
            errors.extend(_required(surface, {"path", "anchor", "surface_class", "state"}, surface_prefix))
            errors.extend(_present(surface, {"endings", "exception"}, surface_prefix))
            if surface.get("path") != asset.get("path"):
                errors.append(f"{surface_prefix}.path: must match asset path")
            if surface.get("anchor") in anchors:
                errors.append(f"{surface_prefix}.anchor: duplicate")
            elif surface.get("anchor"):
                anchors.add(surface["anchor"])
            if not isinstance(surface.get("endings"), list):
                errors.append(f"{surface_prefix}.endings: array required")
                observed_endings: list[str] = []
            else:
                observed_endings = surface["endings"]
            if not isinstance(surface.get("exception"), bool):
                errors.append(f"{surface_prefix}.exception: boolean required")
            surface_class = surface.get("surface_class")
            if surface_class in exceptions:
                if surface.get("exception") is not True or not surface.get("exception_reason"):
                    errors.append(f"{surface_prefix}: exception class requires explicit exception and reason")
                continue
            if surface_class not in target_classes:
                errors.append(f"{surface_prefix}.surface_class: not covered by surface_classes or exceptions")
                continue
            if surface.get("exception") is True:
                errors.append(f"{surface_prefix}: target surface cannot silently claim exception")
            if surface.get("state") != decision.get("target_register"):
                errors.append(f"{surface_prefix}.state: register not propagated")
            if not observed_endings and not surface.get("ending_not_applicable_reason"):
                errors.append(f"{surface_prefix}.ending_not_applicable_reason: required when endings are empty")
            for ending in sorted(set(observed_endings) - allowed_endings):
                errors.append(f"{surface_prefix}.endings: disallowed ending {ending}")
    return errors


VALIDATORS = {
    "editorial-change": validate_editorial_change,
    "asset-manifest": validate_asset_manifest,
    "change-intent": validate_change_intent_ledger,
    "semantic-units": validate_semantic_unit_ledger,
    "register-propagation": None,
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=sorted(VALIDATORS), required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--manifest-snapshot", type=Path, help="Exact manifest JSON required for formal completion")
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    if args.kind == "register-propagation":
        if not isinstance(payload.get("register_decision"), dict) or not isinstance(payload.get("asset_manifest"), dict):
            errors = ["input: register_decision and asset_manifest objects required"]
        else:
            errors = validate_register_propagation(payload["register_decision"], payload["asset_manifest"])
    else:
        validator = VALIDATORS[args.kind]
        assert validator is not None
        if args.kind == "editorial-change":
            snapshot = json.loads(args.manifest_snapshot.read_text(encoding="utf-8")) if args.manifest_snapshot else None
            errors = validate_editorial_change(payload, manifest_snapshot=snapshot)
        else:
            errors = validator(payload)
    print(json.dumps({"status": "pass" if not errors else "fail", "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
