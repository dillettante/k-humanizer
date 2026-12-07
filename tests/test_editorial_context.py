"""공개 문맥 시험의 자료 연결·보호 검사만 검증한다. 의미 채점이 아니다."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from verify_protected_spans import verify

INPUTS = json.loads((ROOT / "tests/fixtures/editorial-context-inputs.json").read_text(encoding="utf-8"))["cases"]
RUBRIC = json.loads((ROOT / "tests/fixtures/editorial-context-rubric.json").read_text(encoding="utf-8"))["cases"]
BY_ID = {case["id"]: case for case in INPUTS}
KEY = {case["id"]: case for case in RUBRIC}


def test_context_inputs_and_rubric_are_complete_and_separate() -> None:
    assert len(BY_ID) == len(INPUTS)
    assert len(KEY) == len(RUBRIC)
    assert set(BY_ID) == set(KEY)
    for case in INPUTS:
        assert case["source"] and case["genre"]
        assert set(case["candidates"]) == {"A", "B"}
        assert all(case["candidates"].values())
        assert not ({"preferred", "reason", "disposition"} & case.keys())
        key = KEY[case["id"]]
        assert key["reason"] and key["focus"]
        if key["disposition"] == "ask":
            assert key["preferred"] is None
        else:
            assert key["preferred"] in case["candidates"]
    assert {key["disposition"] for key in RUBRIC} == {"edit", "preserve", "ask"}


@pytest.mark.parametrize("case", INPUTS, ids=lambda case: case["id"])
def test_rubric_candidates_preserve_machine_protected_values(case: dict) -> None:
    preferred = KEY[case["id"]]["preferred"]
    candidate = case["source"] if preferred is None else case["candidates"][preferred]
    assert verify(case["source"], candidate)["status"] == "통과"


def test_notice_loss_is_detected_without_semantic_scoring() -> None:
    case = BY_ID["T18"]
    result = verify(case["source"], case["candidates"]["B"])
    assert result["status"] == "보류"
    assert result["missing"]


def test_iteration_case_supplies_baseline_and_previous() -> None:
    case = BY_ID["T17"]
    assert case["round"] == 2
    assert case["baseline"] != case["previous"]
    assert case["source"] == case["previous"]
    assert case["context"]
