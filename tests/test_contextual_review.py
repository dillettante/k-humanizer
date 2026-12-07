from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protected_spans import protected_spans
from review_packet import build_packet, verify_response
from review_packet import verify_style_profile, digest


def profile_text():
    return json.dumps({"scope": "project-A", "approved_by_user": True,
        "contrastive_voice": {"differences": [{
            "style_decision_key": "pref-1", "genres": ["client_reply"],
            "condition": "고객에게 자료를 요청할 때", "feature": "ending",
            "positive": "정중한 요청", "negative": "확인 없는 일괄 치환",
            "source": "explicit_user_registration", "authority_ref": "D-1",
        }]}}, ensure_ascii=False)


def test_profile_matches_genre_without_certifying_approval():
    text = profile_text()
    for genre, keys in [("client_reply", ["pref-1"]), ("book_prose", [])]:
        result = verify_style_profile(text, digest(text), "project-A", genre)
        assert result["status"] == "통과"
        assert result["genre_match_keys"] == keys
        assert result["authority_link_check"] == "not_run"
        assert result["approval_status"] == "not_certified"


def test_profile_rejects_other_project_and_stale_version():
    text = profile_text()
    assert verify_style_profile(text, digest(text), "project-B", "client_reply")["status"] == "보류"
    assert verify_style_profile(text, "old-hash", "project-A", "client_reply")["status"] == "보류"


def test_profile_rejects_missing_scope_fields_and_duplicates():
    base = json.loads(profile_text())
    for field in ["genres", "condition", "source", "authority_ref", "style_decision_key"]:
        data = json.loads(profile_text())
        data["contrastive_voice"]["differences"][0].pop(field)
        text = json.dumps(data)
        assert verify_style_profile(text, digest(text), "project-A", "client_reply")["status"] == "보류"
    base["contrastive_voice"]["differences"] *= 2
    text = json.dumps(base)
    assert verify_style_profile(text, digest(text), "project-A", "client_reply")["status"] == "보류"


def test_profile_provenance_links_do_not_treat_pending_as_approval():
    text = profile_text()
    for status, expected in [("accepted", "통과"), ("modified", "통과"), ("pending", "보류"), ("rejected", "보류")]:
        result = verify_style_profile(text, digest(text), "project-A", "client_reply", [{"id": "pref-1", "status": status, "authority_ref": "D-1"}])
        assert result["status"] == expected
    assert verify_style_profile(text, digest(text), "project-A", "client_reply", [])["status"] == "보류"
    assert verify_style_profile(text, digest(text), "project-A", "client_reply", [{"id": "pref-1", "status": "accepted", "authority_ref": "other"}])["status"] == "보류"
from scan_style import scan
from verify_protected_spans import verify
from verify_style_gate import gate
from compare_candidates import compare


def box(text):
    return '<!-- k-humanizer:editable-box-start -->\n> ' + text + '\n<!-- k-humanizer:editable-box-end -->\n'


def decisions():
    return [{"id": "author-1", "units": ["ch1"], "status": "accepted",
             "anchor": "작은 바다", "reason": "저자가 중심 비유로 채택", "authority_ref": "feedback:7"},
            {"id": "author-2", "units": ["ch2"], "status": "pending",
             "reason": "사실 확인 보류", "authority_ref": "feedback:8"}]


def response(packet):
    return {"unit": packet["unit"], "input_sha256": packet["input_sha256"], "status": "complete",
            "packet_sha256": packet["packet_sha256"],
            "author_decision_ids": [r["id"] for r in packet["author_decisions"]],
            "coverage": [{"start_line": 1, "end_line": packet["line_count"], "note": "비유를 유지하고 설명으로 넘어간다."}]}


def adjudicate(text, verdict="preserve", before=None):
    # Synthetic receipts exercise binding only; no human/model comprehension is claimed.
    return {"before_sha256": hashlib.sha256((text if before is None else before).encode()).hexdigest(),
            "after_sha256": hashlib.sha256(text.encode()).hexdigest(), "reviews": [
        {"rule_id": f["rule_id"], "start": f["start"], "end": f["end"],
         "verdict": verdict, "reason": "서로 다른 기능을 연결한 설명", "reviewer": "synthetic-test", "reviewer_type": "model"}
        for f in scan(text)["findings"] if not f.get("allowed")]}


def test_packet_carries_only_relevant_decisions_with_reasons():
    p = build_packet("ch1", "내 책상은 작은 바다다.\n그 위에 지도가 놓였다.", decisions())
    assert [r["id"] for r in p["author_decisions"]] == ["author-1"]
    assert p["author_decisions"][0]["reason"]
    assert verify_response(p, response(p))["status"] == "통과"


def test_pending_and_global_decisions_are_not_dropped():
    rows = decisions()
    rows[1]["units"] = ["*"]
    p = build_packet("ch1", "작은 바다", rows)
    assert p["author_decisions"][1]["status"] == "pending"


@pytest.mark.parametrize("text", ["다른 표현", "작은 바다와 작은 바다"])
def test_stale_or_ambiguous_author_anchor_stops_packet(text):
    with pytest.raises(ValueError):
        build_packet("ch1", text, decisions())


def test_decision_needs_authority_not_model_agreement():
    rows = decisions()
    rows[0]["authority_ref"] = ""
    with pytest.raises(ValueError):
        build_packet("ch1", "작은 바다", rows)


@pytest.mark.parametrize("field,value", [("unit", "ch2"), ("input_sha256", "stale"),
    ("author_decision_ids", []), ("author_decision_ids", ["author-1", "author-1"]), ("status", "partial")])
def test_invalid_review_receipt_is_held(field, value):
    p = build_packet("ch1", "작은 바다\n설명", decisions())
    r = response(p)
    r[field] = value
    assert verify_response(p, r)["status"] == "보류"


@pytest.mark.parametrize("ranges", [[(1, 4)], [(1, 1)], [(2, 3)], [(1, 2), (2, 3)], [(2, 3), (1, 1)]])
def test_reading_gaps_overlaps_and_overruns_are_rejected(ranges):
    p = build_packet("ch1", "작은 바다\n설명\n끝", decisions())
    r = response(p)
    r["coverage"] = [{"start_line": a, "end_line": b, "note": "구간 요지"} for a, b in ranges]
    assert verify_response(p, r)["status"] == "보류"


def test_contiguous_multiple_ranges_pass_without_proving_comprehension():
    p = build_packet("ch1", "작은 바다\n설명\n끝", decisions())
    r = response(p)
    r["coverage"] = [{"start_line": 1, "end_line": 1, "note": "비유"}, {"start_line": 2, "end_line": 3, "note": "설명과 마무리"}]
    assert verify_response(p, r)["status"] == "통과"
    r["coverage"][0]["note"] = ""
    assert verify_response(p, r)["status"] == "보류"


def test_default_blockquote_stays_protected_but_explicit_box_can_be_edited():
    a, b = "개념이 도구를 움직인다.", "도구의 쓰임을 설명한다."
    assert verify("> " + a, "> " + b)["status"] == "보류"
    assert verify(box(a), box(b))["status"] == "통과"


@pytest.mark.parametrize("old,new", [("3개", "4개"), ('“기존 인용”', '“새 인용”'), ("AI 생성 이미지", "실물 사진")])
def test_editable_box_does_not_relax_facts_quotes_or_disclosure(old, new):
    assert verify(box(old), box(new), ["AI 생성 이미지"])["status"] == "보류"


def test_scanner_reads_editable_box_while_preserving_direct_quotes():
    text = "중요한 시사점을 제공한다."
    assert not scan("> " + text)["counts"]
    assert scan(box(text))["counts"]
    assert not scan(box('“' + text + '”'))["counts"]


def test_unclosed_and_nested_editable_markers_fail():
    for text in ("<!-- k-humanizer:editable-box-start -->", "<!-- k-humanizer:editable-box-end -->", box(box("설명"))):
        with pytest.raises(ValueError):
            protected_spans(text)


def test_explicit_protection_inside_editable_box_still_wins():
    a = box("<!-- k-humanizer:protect-start -->원문<!-- k-humanizer:protect-end -->")
    assert verify(a, a.replace("원문", "수정"))["status"] == "보류"


def test_rule_wide_exemption_cannot_hide_added_candidate():
    a = "면으로 만들었으며, 단추가 달렸다."
    b = a + "\n안감이 없으며, 주머니가 크다."
    assert gate(a, b, ["KH-S07"], translation_source=False, preserved_rules=["KH-S07"])["status"] == "보류"
    r = gate(a, b, ["KH-S07"], translation_source=False, adjudication=adjudicate(b, before=a))
    assert r["status"] == "통과" and r["delta"]["KH-S07"] == 1


def test_unchanged_other_candidates_need_no_new_blanket_review():
    a = "면으로 만들었으며, 단추가 달렸다.\n해설이다."
    b = "도입이다.\n" + a
    assert gate(a, b, [], translation_source=False)["status"] == "통과"


def test_equal_counts_do_not_hide_new_candidate_elsewhere():
    a = "면으로 만들었으며, 단추가 달렸다.\n안감이 없다."
    b = "면으로 만들었다.\n안감이 없으며, 주머니가 크다."
    r = gate(a, b, [], translation_source=False)
    assert r["delta"]["KH-S07"] == 0 and r["status"] == "보류"


@pytest.mark.parametrize("mutation", ["hash", "duplicate", "position", "reason", "reviewer", "edit", "ask"])
def test_bad_or_open_adjudications_do_not_pass(mutation):
    text = "면으로 만들었으며, 단추가 달렸다."
    ledger = adjudicate(text)
    row = ledger["reviews"][0]
    if mutation == "hash": ledger["after_sha256"] = "stale"
    elif mutation == "duplicate": ledger["reviews"].append(copy.deepcopy(row))
    elif mutation == "position": row["start"] += 1
    elif mutation in {"reason", "reviewer"}: row[mutation] = ""
    else: row["verdict"] = mutation
    assert gate(text, text, ["KH-S07"], translation_source=False, adjudication=ledger)["status"] == "보류"


def test_reduced_count_still_requires_remaining_candidate_review():
    a = "면으로 만들었으며, 단추가 달렸다.\n안감이 없으며, 주머니가 크다."
    b = "면으로 만들었으며, 단추가 달렸다."
    assert gate(a, b, ["KH-S07"], translation_source=False)["status"] == "보류"
    assert gate(a, b, ["KH-S07"], translation_source=False, adjudication=adjudicate(b, before=a))["status"] == "통과"


def test_comparison_accepts_only_candidate_bound_contextual_review():
    a = "면으로 만들었으며, 단추가 달렸다."
    b = a + "\n안감이 없으며, 주머니가 크다."
    r = compare(a, {"A": a, "B": b}, ["KH-S07"], translation_source=False,
                adjudications={"A": adjudicate(a), "B": adjudicate(a)})
    assert r["eligible_candidates"] == ["A"]


@pytest.mark.parametrize("old,new", [('‘원래 인용’','‘새 인용’'), ('《처음 제목》','《다른 제목》'),
    ('“첫째 줄\n> 둘째 줄”','“첫째 줄\n> 바꾼 줄”'), ('1950년대','1953년대'), ('AB04173','AB04199'), ('12345','12399')])
def test_explicit_box_protects_long_numbers_identifiers_and_quote_forms(old,new):
    assert verify(box(old), box(new))["status"] == "보류"


def test_marker_examples_inside_inline_or_fenced_code_do_not_activate():
    marker = '<!-- k-humanizer:editable-box-start -->'
    assert protected_spans('예: `' + marker + '`') is not None
    assert protected_spans('```html\n' + marker + '\n```\n') is not None


def test_global_anchor_absence_and_explicit_repeated_anchors_are_supported():
    rows = decisions()[:1]
    rows[0]['units'] = ['*']
    assert build_packet('ch2', '다른 내용', rows)['author_decisions'][0]['anchor_status'] == 'not_present_in_unit'
    rows[0]['all_occurrences'] = True
    p = build_packet('ch1', '작은 바다와 작은 바다', rows)
    assert len(p['author_decisions'][0]['resolved_anchors']) == 2
    rows[0].pop('all_occurrences')
    rows[0]['occurrence'] = 2
    p = build_packet('ch1', '작은 바다와 작은 바다', rows)
    assert len(p['author_decisions'][0]['resolved_anchors']) == 1


def test_mutating_decision_list_invalidates_packet_and_receipt():
    p = build_packet('ch1', '작은 바다', decisions())
    r = response(p)
    p['author_decisions'] = []
    r['author_decision_ids'] = []
    assert verify_response(p,r)['status'] == '보류'


def test_numbered_lf_lines_do_not_treat_unicode_separator_as_new_line():
    p = build_packet('ch1', '작은 바다\r\n설명\u2028이음\r\n', decisions())
    assert p['line_count'] == 2
    assert p['input_sha256'] == hashlib.sha256(p['manuscript'].encode()).hexdigest()
    assert p['numbered_lines'][1]['line'] == 2


def test_structural_receipts_never_certify_comprehension_or_naturalness():
    p = build_packet('ch1', '작은 바다', decisions())
    r = response(p)
    r['coverage'][0]['note'] = '.'
    result = verify_response(p,r)
    assert result['editorial_status'] == 'not_assessed'
    text = '면으로 만들었으며, 단추가 달렸다.'
    ledger = adjudicate(text)
    ledger['reviews'][0]['reason'] = 'x'
    result = gate(text,text,['KH-S07'],translation_source=False,adjudication=ledger)
    assert result['editorial_status'] == 'not_assessed'


def test_wrong_baseline_cannot_reuse_adjudication_or_trusted_hash():
    a = '면으로 만들었으며, 단추가 달렸다.'
    b = a + '\n설명이다.'
    ledger = adjudicate(b, before=a)
    assert gate(b,b,['KH-S07'],translation_source=False,adjudication=ledger)['status'] == '보류'
    assert gate(b,b,[],translation_source=False,expected_before_sha256=hashlib.sha256(a.encode()).hexdigest())['status'] == '보류'


def test_crlf_cli_hash_and_offsets_match_original_utf8_bytes(tmp_path):
    scripts = Path(__file__).resolve().parents[1] / 'scripts'
    text = '도입이다.\r\n면으로 만들었으며, 단추가 달렸다.\r\n'
    path = tmp_path/'source.md'
    path.write_bytes(text.encode())
    ledger = tmp_path/'review.json'
    ledger.write_text(json.dumps(adjudicate(text), ensure_ascii=False))
    proc = subprocess.run([sys.executable, '-B', str(scripts/'verify_style_gate.py'),
        '--before', str(path), '--after', str(path), '--target-rule', 'KH-S07', '--adjudication', str(ledger)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result['after_sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
    proc = subprocess.run([sys.executable, '-B', str(scripts/'scan_style.py'), '--input', str(path)], capture_output=True, text=True)
    assert proc.returncode == 0
    assert json.loads(proc.stdout)['findings'][0]['start'] == scan(text)['findings'][0]['start']


@pytest.mark.parametrize('old,new', [('약1950년','약1953년'), ('시즌2','시즌3'),
    ('총12345장','총99999장'), ('제2차','제1차'), ('제3패턴','제4패턴')])
@pytest.mark.parametrize('wrapper', [str, box])
def test_hangul_adjacent_numbers_remain_protected(old, new, wrapper):
    assert verify(wrapper(old), wrapper(new))['status'] == '보류'


@pytest.mark.parametrize('indent', ['    ', '\t'])
def test_indented_code_marker_examples_do_not_activate(indent):
    text = indent + '<!-- k-humanizer:editable-box-start -->\n'
    assert not any(s['kind'] == 'role_marker' for s in protected_spans(text))


def test_global_occurrence_absent_from_unit_is_not_stale():
    rows = decisions()[:1]
    rows[0].update(units=['*'], occurrence=2)
    p = build_packet('ch2', '다른 내용', rows)
    assert p['author_decisions'][0]['anchor_status'] == 'not_present_in_unit'
    with pytest.raises(ValueError):
        build_packet('ch2', '작은 바다', rows)


def test_receipt_discloses_optional_trusted_binding_and_declared_reviewer_types():
    text = '면으로 만들었으며, 단추가 달렸다.'
    result = gate(text, text, ['KH-S07'], translation_source=False, adjudication=adjudicate(text))
    assert result['trusted_baseline_binding'] == 'not_requested'
    assert result['declared_reviewer_types'] == {'human': 0, 'model': 1}
    result = gate(text, text, ['KH-S07'], translation_source=False, adjudication=adjudicate(text),
                  expected_before_sha256=hashlib.sha256(text.encode()).hexdigest())
    assert result['trusted_baseline_binding'] == 'matched'
