#!/usr/bin/env python3
"""Bind a unit and its author decisions; check returned reading ranges, not comprehension."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def lines_of(text: str) -> list[str]:
    """LF boundaries; a final LF terminates a line, not an extra empty line."""
    lines = text.split("\n")
    return lines[:-1] if text.endswith("\n") else lines


def packet_hash(packet: dict) -> str:
    payload = {k: v for k, v in packet.items() if k != "packet_sha256"}
    return digest(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def build_packet(unit: str, text: str, decisions: list[dict]) -> dict:
    if not unit or not text.strip():
        raise ValueError("unit and manuscript must be nonempty")
    selected = []
    seen = set()
    for row in decisions:
        if not isinstance(row, dict):
            raise ValueError("decision must be an object")
        for key in ("id", "reason", "authority_ref"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"decision requires {key}")
        if row["id"] in seen:
            raise ValueError("duplicate decision id")
        seen.add(row["id"])
        scopes = row.get("units")
        if not isinstance(scopes, list) or not scopes or any(not isinstance(x, str) or not x.strip() for x in scopes):
            raise ValueError("decision requires explicit units or ['*']")
        if row.get("status") not in {"accepted", "rejected", "modified", "pending"}:
            raise ValueError("invalid author decision status")
        if unit not in scopes and "*" not in scopes:
            continue
        anchor = row.get("anchor")
        resolved = dict(row)
        if anchor is not None:
            if not isinstance(anchor, str) or not anchor:
                raise ValueError("anchor must be nonempty text")
            hits = list(re.finditer(re.escape(anchor), text))
            if not hits and "*" not in scopes:
                raise ValueError(f"stale author decision: {row['id']}")
            occurrence = row.get("occurrence")
            if occurrence is not None:
                if type(occurrence) is not int or occurrence < 1 or (hits and occurrence > len(hits)):
                    raise ValueError("occurrence is a one-based existing match")
                if hits:
                    hits = [hits[occurrence - 1]]
            elif len(hits) > 1 and row.get("all_occurrences") is not True:
                raise ValueError(f"ambiguous author decision: {row['id']}")
            resolved["resolved_anchors"] = [{"start": m.start(), "end": m.end()} for m in hits]
            resolved["anchor_status"] = "present" if hits else "not_present_in_unit"
        selected.append(resolved)
    lines = lines_of(text)
    packet = {
        "schema_version": "1.0", "unit": unit, "input_sha256": digest(text),
        "line_count": len(lines), "author_decisions": selected,
        "line_convention": "LF boundaries; final LF is not an extra empty line; CR retained in source hash",
        "numbered_lines": [{"line": i, "text": line.rstrip('\r')} for i, line in enumerate(lines, 1)],
        "manuscript": text,
        "boundary": "저자 결정은 이 프로젝트의 범위에만 적용. 재검수 요청이나 모델 합의만으로 재개하지 않는다. 새 사실·의미 손실·구체적 저자 지시가 있으면 근거를 제시하고 재심 후보로 보고한다.",
    }
    packet["packet_sha256"] = packet_hash(packet)
    return packet


def verify_response(packet: dict, response: dict) -> dict:
    errors = []
    text = packet["manuscript"]
    total = len(lines_of(text))
    if packet.get("packet_sha256") != packet_hash(packet):
        errors.append("packet content/decisions hash mismatch")
    if packet.get("input_sha256") != digest(text) or packet.get("line_count") != total:
        errors.append("packet input mismatch")
    if response.get("unit") != packet["unit"] or response.get("input_sha256") != packet["input_sha256"]:
        errors.append("response unit/input hash mismatch")
    if response.get("packet_sha256") != packet.get("packet_sha256"):
        errors.append("response packet hash mismatch")
    if response.get("status") != "complete":
        errors.append("response is not complete")
    coverage = response.get("coverage")
    cursor = 1
    if not isinstance(coverage, list) or not coverage:
        errors.append("coverage missing")
    else:
        for row in coverage:
            if not isinstance(row, dict):
                errors.append("coverage row must be an object")
                continue
            start, end = row.get("start_line"), row.get("end_line")
            if type(start) is not int or type(end) is not int or start != cursor or not 1 <= start <= end <= total:
                errors.append("coverage gap, overlap, order or bounds error")
            else:
                cursor = end + 1
            if not isinstance(row.get("note"), str) or not row["note"].strip():
                errors.append("coverage reading note missing")
            elif not any(c.isalpha() for c in row["note"]):
                errors.append("coverage note is only punctuation or numbers")
        if cursor != total + 1:
            errors.append("coverage does not reach final line")
    expected = {row["id"] for row in packet["author_decisions"]}
    received = response.get("author_decision_ids")
    if not isinstance(received, list) or any(not isinstance(x, str) for x in received):
        errors.append("author decision receipt missing")
    elif len(received) != len(set(received)) or set(received) != expected:
        errors.append("author decision receipt mismatch")
    return {"status": "통과" if not errors else "보류", "check_scope": "receipt_structure_only",
            "editorial_status": "not_assessed", "unit": packet["unit"],
            "input_sha256": digest(text), "packet_sha256": packet.get("packet_sha256"), "failures": errors,
            "limit": "입력 식별·저자 결정 전달 기록·연속 범위의 형식 검사. 실제 이해나 문체 판단의 타당성은 증명하지 않는다."}


def verify_style_profile(text: str, expected_sha256: str, expected_scope: str,
                         genre: str, decisions: list[dict] | None = None) -> dict:
    """Check declared scope and provenance links, never infer taste or approval."""
    errors = []
    if digest(text) != expected_sha256:
        errors.append("profile version hash mismatch")
    profile = json.loads(text)
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    if not expected_scope or profile.get("scope") != expected_scope:
        errors.append("profile project scope mismatch")
    if not genre:
        errors.append("current genre required")
    if type(profile.get("approved_by_user")) is not bool:
        errors.append("approved_by_user must be boolean")
    voice = profile.get("contrastive_voice", {})
    rows = voice.get("differences", []) if isinstance(voice, dict) else None
    if not isinstance(rows, list):
        errors.append("contrastive_voice.differences must be an array")
        rows = []
    decision_map = {}
    if decisions is not None:
        for row in decisions:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                errors.append("invalid provenance decision")
                continue
            if row["id"] in decision_map:
                errors.append("duplicate provenance decision id")
            decision_map[row["id"]] = row
    seen = set()
    matches = []
    for row in rows:
        if not isinstance(row, dict):
            errors.append("voice decision must be an object")
            continue
        for field in ("style_decision_key", "condition", "feature", "positive", "negative", "authority_ref"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f"voice decision requires {field}")
        key = row.get("style_decision_key")
        if isinstance(key, str):
            if key in seen:
                errors.append("duplicate style_decision_key")
            seen.add(key)
        genres = row.get("genres")
        if not isinstance(genres, list) or not genres or any(not isinstance(g, str) or not g.strip() for g in genres):
            errors.append("voice decision requires explicit genres")
        elif genre in genres:
            matches.append(key)
        if not isinstance(row.get("source"), str) or row["source"] not in {"explicit_user_registration", "repeated_feedback"}:
            errors.append("invalid voice decision source")
        if decisions is not None:
            linked = decision_map.get(key) if isinstance(key, str) else None
            if not linked or linked.get("status") not in {"accepted", "modified"}:
                errors.append("voice authority reference missing or unresolved")
            elif not isinstance(linked.get("authority_ref"), str) or linked["authority_ref"] != row.get("authority_ref"):
                errors.append("voice authority reference mismatch")
    return {
        "status": "통과" if not errors else "보류", "failures": errors,
        "check_scope": "style_profile_structure_only", "editorial_status": "not_assessed",
        "profile_sha256": digest(text), "scope": expected_scope, "genre": genre,
        "genre_match_keys": matches if not errors else [],
        "authority_link_check": "checked" if decisions is not None else "not_run",
        "approval_status": "not_certified",
        "limit": "선언된 프로젝트·장르·판본·필드·결정 연결만 대조한다. 취향의 타당성·실제 승인·문체 품질은 인증하지 않는다. 장르 일치도 적용 승인 자체가 아니다.",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--unit", required=True)
    build.add_argument("--source", type=Path, required=True)
    build.add_argument("--decisions", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--packet", type=Path, required=True)
    check.add_argument("--response", type=Path, required=True)
    profile = sub.add_parser("profile")
    profile.add_argument("--profile", type=Path, required=True)
    profile.add_argument("--expected-sha256", required=True)
    profile.add_argument("--expected-scope", required=True)
    profile.add_argument("--genre", required=True)
    profile.add_argument("--decisions", type=Path)
    args = ap.parse_args()
    try:
        if args.command == "profile":
            decisions = json.loads(args.decisions.read_text()) if args.decisions else None
            if decisions is not None and not isinstance(decisions, list):
                raise ValueError("decisions must be an array")
            result = verify_style_profile(args.profile.read_bytes().decode("utf-8"),
                                          args.expected_sha256, args.expected_scope, args.genre, decisions)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "통과" else 2
        if args.command == "build":
            result = build_packet(args.unit, args.source.read_bytes().decode("utf-8"), json.loads(args.decisions.read_text()))
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
            print(json.dumps({"unit": result["unit"], "decisions": len(result["author_decisions"]), "input_sha256": result["input_sha256"], "packet_sha256": result["packet_sha256"]}))
            return 0
        result = verify_response(json.loads(args.packet.read_text()), json.loads(args.response.read_text()))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "통과" else 2
    except (ValueError, KeyError, TypeError) as error:
        ap.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
