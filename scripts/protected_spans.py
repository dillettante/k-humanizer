"""Shared extraction for values that a conservative edit must preserve exactly."""

from __future__ import annotations

import re
from collections import Counter
from fractions import Fraction
from pathlib import Path


# Keep each expression on one physical line. A change to a multiplier, the
# deadline condition or the lowest paragraph must change the protected key.
_WS = r"[ \t]*"
_DIGITS = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_PREFIX = r"(?:(?<![가-힣])(?:대략|약|최대|최소|이상|이하)[ \t]*)?"
_SUFFIX = r"(?:[ \t]*(?:이상|이하|미만|초과|가량|정도|내외))?"
_UNIT = r"(?:[십백천]?[조억만]|[십백천])"
_PART = rf"{_DIGITS}{_WS}{_UNIT}"
# Numeric pieces require a unit. Do not let adjacent unrelated amounts merge.
_AMOUNT = re.compile(
    rf"(?<![\dA-Za-z_]){_PREFIX}[+-]?(?:{_PART}(?:{_WS}{_PART}){{0,3}}"
    rf"(?:{_WS}(?:{_DIGITS}{_WS})?원)?|{_DIGITS}{_WS}원){_SUFFIX}"
)
_MONTH = r"(?:0?[1-9]|1[0-2])"
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_CALENDAR = (
    rf"(?<![\dA-Za-z_.])(?:\d{{4}}년{_WS}{_MONTH}월(?:{_WS}{_DAY}일)?"
    rf"|(?:\d{{4}}\.{_WS})?{_MONTH}\.{_WS}{_DAY}\.(?!\d)"
    rf"|\d{{4}}[.-]{_WS}{_MONTH}[.-]{_WS}{_DAY}(?!\d)|{_MONTH}월{_WS}{_DAY}일)"
)
_CLOCK = r"(?:(?:오전|오후)[ \t]*)?(?:[01]?\d|2[0-4])(?:시(?!간)(?:[ \t]*[0-5]?\d분)?|:[0-5]\d)"
_ZONE = r"(?:한국|서울|현지|미국[ \t]*(?:동부|서부)?)[ \t]*(?:시각|시간)|KST|UTC|GMT|EST|EDT|PST|PDT"
_BUSINESS = r"(?:영업|업무)[ \t]*(?:종료|마감|개시|시작)(?:[ \t]*시각?)?"
_TIME = rf"(?:(?:{_ZONE}){_WS})?(?:{_BUSINESS}|{_CLOCK})(?:{_WS}(?:{_ZONE}))?"
_BOUND = r"(?:(?:이전|이후|전|후)[ \t]*)?(?:까지|부터)|이내|안에|이전|이후|미만|초과|이상|이하|전(?=에|$)|후(?=에|$)"
_DURATION = r"(?<!\d)\d+[ \t]*(?:영업일|개월|시간|주일|일|주|년|분)"
_DATE = re.compile(
    rf"(?:{_CALENDAR}(?:{_WS}{_TIME})?|{_DURATION}(?={_WS}(?:{_BOUND}|{_TIME}))(?:{_WS}{_TIME})?"
    rf"|(?<![\dA-Za-z_]){_TIME})(?:{_WS}(?:{_BOUND}))?"
)
_ARTICLE = re.compile(
    r"제[ \t]*\d+[ \t]*조(?:의[ \t]*\d+)?"
    r"(?:[ \t]*(?:제[ \t]*)?\d+[ \t]*항)?"
    r"(?:[ \t]*(?:제[ \t]*)?\d+[ \t]*호(?:의[ \t]*\d+)?)?"
    r"(?:[ \t]*[가나다라마바사아자차카타파하]목)?"
)


PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("protected_block", re.compile(r"<!--\s*k-humanizer:protect-start\s*-->.*?<!--\s*k-humanizer:protect-end\s*-->", re.DOTALL | re.IGNORECASE)),
    ("blockquote", re.compile(r"(?m)(?:^>[^\n]*(?:\n|$))+")),
    ("quotation", re.compile(r'"[^"]+"|“[^”]+”|‘[^’]+’|「[^」]+」|『[^』]+』|《[^》]+》')),
    ("date", _DATE),
    ("statute", _ARTICLE),
    ("amount", _AMOUNT),
    ("identifier", re.compile(r"(?<![A-Za-z0-9_])(?:[A-Za-z]+[-_]?\d+[A-Za-z0-9_-]*|\d+[A-Za-z]+[A-Za-z0-9_-]*)(?![A-Za-z0-9_])")),
    ("number", re.compile(r"(?<!\d)(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[ \t]*(?:%|명|개|원|회|쪽|년|월|일|조|항|호|부))?")),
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


# Only a clear mail delimiter or a complete, embedded set of reply headers
# protects the remainder. A lone subject line must not swallow the answer.
_MAIL_MARK = re.compile(
    r"(?im)^[ \t]*-{2,}[ \t]*(?:original message|forwarded message|전달된 메시지|원본 메시지)"
    r"[ \t]*-{2,}[ \t]*\r?$|^-- [ \t]*\r?$"
)
_HEADERS = re.compile(
    r"(?im)^(?:From|보낸 사람)[ \t]*[:：][^\n]+\n"
    r"(?:(?:Sent|Date|보낸 날짜|날짜|To|받는 사람|Cc|참조)[ \t]*[:：][^\n]+\n){1,6}"
    r"(?:Subject|제목)[ \t]*[:：][^\n]+"
)


def mail_tail(text: str, protected: list[dict]) -> dict | None:
    """Do not infer boundaries from greetings or a person's name."""
    candidates = list(_MAIL_MARK.finditer(text))
    first = len(text) - len(text.lstrip())
    candidates.extend(m for m in _HEADERS.finditer(text) if m.start() > first)
    if not candidates:
        return None
    excluded = protected + [{"start": m.start(), "end": m.end()} for m in re.finditer(
        r"(?ms)^ {0,3}(\x60{3,}|~{3,})[^\n]*\n.*?^(?:\1)[ \t]*\r?$|<!--.*?-->", text)]
    for marker in sorted(candidates, key=lambda m: m.start()):
        if not overlaps_protected(marker.start(), marker.start() + 1, excluded):
            kind = "signature" if marker.group().strip() == "--" else "forwarded"
            return {"kind": kind, "start": marker.start(), "end": len(text), "value": text[marker.start():]}
    return None


def protected_spans(text: str, extra_values: list[str] | None = None) -> list[dict[str, object]]:
    spans: list[dict[str, object]] = []
    seen: set[tuple[int, int, str]] = set()
    editable = editable_boxes(text)
    for kind, pattern in PATTERNS:
        source = text
        if kind == "amount":
            # In "제1조 3억 원", the article ending must not consume the
            # following amount as though it started with a trillion.
            source = _ARTICLE.sub(lambda m: "#" * len(m.group()), text)
        for match in pattern.finditer(source):
            if kind == "blockquote" and any(start <= match.start() and match.end() <= end for start, end in editable):
                continue
            if kind == "number" and overlaps_protected(match.start(), match.end(), spans):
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
    tail = mail_tail(text, spans)
    if tail:
        spans.append(tail)
    return sorted(spans, key=lambda item: (int(item["start"]), int(item["end"])))


def overlaps_protected(start: int, end: int, spans: list[dict[str, object]]) -> bool:
    return any(start < int(span["end"]) and end > int(span["start"]) for span in spans)


def missing_values(before: str, after: str, extra_values: list[str] | None = None) -> list[dict[str, object]]:
    return missing_spans(protected_spans(before, extra_values), protected_spans(after, extra_values))


def missing_spans(before: list[dict], after: list[dict]) -> list[dict]:
    # An occurrence inside a user-protected literal cannot make up for a lost
    # amount, even if the literal still occurs as part of a different amount.
    values = Counter((s["kind"], s["value"]) for s in before)
    after_counts = Counter((s["kind"], s["value"]) for s in after)
    return [
        {"value": value, "expected": expected, "actual": after_counts[kind, value]}
        for (kind, value), expected in sorted(values.items())
        if after_counts[kind, value] < expected
    ]


_FACTORS = {"조": 10**12, "억": 10**8, "만": 10**4, "천": 1000, "백": 100, "십": 10}


def _won_key(value: str) -> tuple | None:
    """Compare only unambiguous decimal KRW pieces in descending order."""
    match = re.fullmatch(rf"({_PREFIX}[+-]?)((?:{_PART}{_WS}){{0,4}}(?:{_DIGITS})?){_WS}(원?)({_SUFFIX})", value)
    if not match:
        return None
    prefix, amount, won, suffix = match.groups()
    total, prev = 0, None
    for n, unit in re.findall(rf"({_DIGITS}){_WS}({_UNIT})?", amount):
        if len(n) > 48:
            return None
        scale = 1
        for letter in unit or "":
            scale *= _FACTORS[letter]
        if prev is not None and scale >= prev:
            return None
        total += Fraction(n.replace(",", "")) * scale
        prev = scale
    if prev is None or total.denominator != 1:
        return None
    return prefix.strip(), int(total), won, suffix.strip()


def notation_changes(before: list[dict], after: list[dict]) -> list[dict]:
    """An explanation for unmatched amounts and durations, never an exemption."""
    def literals(spans):
        return Counter(s["value"] for s in spans if s["kind"] in {"amount", "date"})

    def value_key(value):
        duration = re.fullmatch(r"(\d+)[ \t]*(영업일|일|개월|시간|주|분)[ \t]*(?:이내|안에)", value)
        return duration.groups() if duration else _won_key(value)

    old, new = literals(before), literals(after)
    surplus = {}
    for value, count in (new - old).items():
        key = value_key(value)
        if key is not None:
            surplus.setdefault(key, []).append([value, count])
    changes = []
    for value, count in (old - new).items():
        candidates = surplus.get(value_key(value), [])
        while candidates and count:
            other, available = candidates[-1]
            take = min(available, count)
            changes.append({"before": value, "after": other, "count": take})
            count -= take
            candidates[-1][1] -= take
            if take == available:
                candidates.pop()
    return changes
