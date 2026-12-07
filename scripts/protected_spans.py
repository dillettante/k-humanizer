"""Shared extraction for values that a conservative edit must preserve exactly."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path


PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("protected_block", re.compile(r"<!--\s*k-humanizer:protect-start\s*-->.*?<!--\s*k-humanizer:protect-end\s*-->", re.DOTALL | re.IGNORECASE)),
    ("blockquote", re.compile(r"(?m)(?:^>[^\n]*(?:\n|$))+")),
    ("quotation", re.compile(r'"[^"]+"|“[^”]+”|‘[^’]+’|「[^」]+」|『[^』]+』|《[^》]+》')),
    ("date", re.compile(r"\b\d{4}[.-]\d{1,2}[.-]\d{1,2}\b|\d{4}년\s*\d{1,2}월(?:\s*\d{1,2}일)?")),
    ("statute", re.compile(r"제\s*\d+\s*조(?:의\s*\d+)?(?:\s*제\s*\d+\s*항)?")),
    ("identifier", re.compile(r"(?<![A-Za-z0-9_])(?:[A-Za-z]+[-_]?\d+[A-Za-z0-9_-]*|\d+[A-Za-z]+[A-Za-z0-9_-]*)(?![A-Za-z0-9_])")),
    ("number", re.compile(r"(?<!\d)(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s*(?:%|명|개|원|회|쪽|년|월|일|조|항|호))?")),
)

EDITABLE_MARKER = re.compile(r"(?m)^ {0,3}<!--\s*k-humanizer:editable-box-(start|end)\s*-->[ \t]*(?=\r?$)", re.IGNORECASE)


def role_markers(text: str):
    """Standalone directives outside code fences; literal examples do not activate."""
    fenced = []
    fence = None
    offset = 0
    start = 0
    for line in text.splitlines(keepends=True):
        m = re.match(r"^[ \t]*(`{3,}|~{3,})", line)
        if m:
            token = m.group(1)
            if fence is None:
                fence, start = token, offset
            elif token[0] == fence[0] and len(token) >= len(fence):
                fenced.append((start, offset + len(line)))
                fence = None
        offset += len(line)
    if fence is not None:
        fenced.append((start, len(text)))
    return [m for m in EDITABLE_MARKER.finditer(text) if not any(a <= m.start() < b for a, b in fenced)]


def editable_boxes(text: str) -> list[tuple[int, int]]:
    """Only explicit paired markers relax whole-blockquote protection."""
    ranges = []
    start = None
    for match in role_markers(text):
        if match.group(1).lower() == "start":
            if start is not None:
                raise ValueError("nested editable-box markers")
            start = match.end()
        else:
            if start is None:
                raise ValueError("unpaired editable-box end")
            ranges.append((start, match.start()))
            start = None
    if start is not None:
        raise ValueError("unclosed editable-box start")
    return ranges


def custom_values(path: Path | None) -> list[str]:
    if path is None:
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]


def protected_spans(text: str, extra_values: list[str] | None = None) -> list[dict[str, object]]:
    spans: list[dict[str, object]] = []
    seen: set[tuple[int, int, str]] = set()
    editable = editable_boxes(text)
    for kind, pattern in PATTERNS:
        for match in pattern.finditer(text):
            if kind == "blockquote" and any(start <= match.start() and match.end() <= end for start, end in editable):
                continue
            if kind == "number" and any(match.start() < int(span["end"]) and match.end() > int(span["start"]) for span in spans):
                continue
            key = (match.start(), match.end(), kind)
            if key not in seen:
                spans.append({"kind": kind, "start": match.start(), "end": match.end(), "value": match.group(0)})
                seen.add(key)
    # Markers themselves survive editing; numbers, direct quotes, explicit protect
    # blocks and user-protected strings inside editable boxes remain protected.
    for match in role_markers(text):
        spans.append({"kind": "role_marker", "start": match.start(), "end": match.end(), "value": match.group(0)})
    for value in extra_values or []:
        for match in re.finditer(re.escape(value), text):
            key = (match.start(), match.end(), "user")
            if key not in seen:
                spans.append({"kind": "user", "start": match.start(), "end": match.end(), "value": value})
                seen.add(key)
    return sorted(spans, key=lambda item: (int(item["start"]), int(item["end"])))


def overlaps_protected(start: int, end: int, spans: list[dict[str, object]]) -> bool:
    return any(start < int(span["end"]) and end > int(span["start"]) for span in spans)


def missing_values(before: str, after: str, extra_values: list[str] | None = None) -> list[dict[str, object]]:
    values = Counter(str(span["value"]) for span in protected_spans(before, extra_values))
    after_counts = Counter(str(span["value"]) for span in protected_spans(after, extra_values))
    return [
        {"value": value, "expected": expected, "actual": after_counts[value]}
        for value, expected in sorted(values.items())
        if after_counts[value] < expected
    ]
