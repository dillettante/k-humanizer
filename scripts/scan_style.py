#!/usr/bin/env python3
"""Find deterministic Korean style-candidate anchors; never infer authorship."""

from __future__ import annotations

import argparse
import hashlib
from bisect import bisect_right
import json
import re
from statistics import median
import sys
from pathlib import Path

from protected_spans import custom_values, overlaps_protected, protected_spans


SCRIPT_DIR = Path(__file__).resolve().parent
RULES_PATH = SCRIPT_DIR.parent / "references" / "quick-rules.json"
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FENCED_CODE = re.compile(r"(?ms)^ {0,3}(?P<fence>(?P<marker>`|~)(?P=marker){2,})(?!(?P=marker))[^\n]*\n.*?^ {0,3}(?P=fence)(?P=marker)*[ \t]*\r?$")
PROTECT_START = re.compile(r"<!--\s*k-humanizer:protect-start\s*-->", re.IGNORECASE)
PROTECT_END = re.compile(r"<!--\s*k-humanizer:protect-end\s*-->", re.IGNORECASE)
PROVENANCES = ("raw_ai", "ai_edited", "human_draft", "rule_guided_draft", "human_polished", "unknown")
ALLOW_SCOPES = ("all", "heading", "body", "first_sentence")
HEADING = re.compile(r"^[ \t]*(#{1,6})[ \t]+(.+?)\s*$")
SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+(?:\*\*)?|$)")
BOLD = re.compile(r"\*\*([^*\n]{1,72})\*\*")
BLOCKQUOTE = re.compile(r"^\s*>")
LIST_ITEM = re.compile(r"^\s*(?:[-+*]|\d+[.)])\s+")
TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
HORIZONTAL_RULE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")


def document_structure(text: str) -> list[dict[str, object]]:
    """Return offset-preserving prose blocks and sentence positions for Markdown text."""

    paragraphs: list[dict[str, object]] = []
    offset = 0
    start: int | None = None
    chunks: list[str] = []

    def finish(end: int) -> None:
        nonlocal start, chunks
        if start is None:
            return
        raw = "".join(chunks)
        heading = HEADING.match(raw.strip()) if "\n" not in raw.rstrip("\n") else None
        sentences = [
            {"start": start + match.start(), "end": start + match.end()}
            for match in SENTENCE.finditer(raw)
            if match.group(0).strip()
        ]
        if not sentences:
            sentences = [{"start": start, "end": end}]
        paragraphs.append(
            {
                "start": start,
                "end": end,
                "kind": "heading" if heading else "body",
                "heading": heading.group(2).strip() if heading else "",
                "heading_level": len(heading.group(1)) if heading else 0,
                "sentences": sentences,
            }
        )
        start = None
        chunks = []

    for line in text.splitlines(keepends=True):
        if line.strip():
            if start is None:
                start = offset
            chunks.append(line)
        else:
            finish(offset)
        offset += len(line)
    finish(offset)

    heading_stack: list[str] = []
    body_indexes = [index for index, paragraph in enumerate(paragraphs) if paragraph["kind"] == "body"]
    body_tail_rank = {index: len(body_indexes) - position for position, index in enumerate(body_indexes)}
    last_body = body_indexes[-1] if body_indexes else -1
    for index, paragraph in enumerate(paragraphs):
        if paragraph["kind"] == "heading":
            level = int(paragraph["heading_level"])
            heading_stack = heading_stack[: level - 1]
            heading_stack.append(str(paragraph["heading"]))
        paragraph["paragraph"] = index + 1
        paragraph["section_heading"] = " > ".join(heading_stack)
        paragraph["is_document_last"] = index == last_body
        paragraph["body_paragraphs_to_end"] = body_tail_rank.get(index, 0)
    return paragraphs


def location_metadata(structure: list[dict[str, object]], index: int) -> dict[str, object]:
    starts = [int(paragraph["start"]) for paragraph in structure]
    paragraph_index = bisect_right(starts, index) - 1
    if paragraph_index < 0:
        return {"paragraph": 0, "sentence_in_paragraph": 0, "is_paragraph_first": False, "is_paragraph_last": False, "paragraph_kind": "unknown", "section_heading": "", "is_document_last": False, "body_paragraphs_to_end": 0}
    paragraph = structure[paragraph_index]
    sentences = list(paragraph["sentences"])
    sentence_index = next((position for position, sentence in enumerate(sentences) if int(sentence["start"]) <= index < int(sentence["end"])), len(sentences) - 1)
    return {
        "paragraph": int(paragraph["paragraph"]),
        "sentence_in_paragraph": sentence_index + 1,
        "is_paragraph_first": sentence_index == 0,
        "is_paragraph_last": sentence_index == len(sentences) - 1,
        "paragraph_kind": str(paragraph["kind"]),
        "section_heading": str(paragraph["section_heading"]),
        "is_document_last": bool(paragraph["is_document_last"]),
        "body_paragraphs_to_end": int(paragraph["body_paragraphs_to_end"]),
    }


def line_column(text: str, index: int) -> tuple[int, int]:
    return text.count("\n", 0, index) + 1, index - text.rfind("\n", 0, index)


def context(text: str, start: int, end: int) -> str:
    return " ".join(text[max(0, start - 24) : min(len(text), end + 24)].split())


def finding(
    rule_id: str,
    text: str,
    start: int,
    end: int,
    evidence: str,
    *,
    structure: list[dict[str, object]],
    shape: str | None = None,
) -> dict[str, object]:
    line, column = line_column(text, start)
    result = {
        "rule_id": rule_id,
        "start": start,
        "end": end,
        "line": line,
        "column": column,
        "evidence": evidence,
        "context": context(text, start, end),
        **location_metadata(structure, start),
    }
    if shape:
        result["shape"] = shape
    return result


def mask_preserving_offsets(text: str, pattern: re.Pattern[str]) -> tuple[str, int]:
    """Mask non-prose without changing offsets or line numbers."""

    matches = 0

    def replacement(match: re.Match[str]) -> str:
        nonlocal matches
        matches += 1
        return "".join("\n" if character == "\n" else " " for character in match.group(0))

    return pattern.sub(replacement, text), matches


def non_prose_mask(text: str) -> tuple[str, dict[str, int]]:
    masked, comments = mask_preserving_offsets(text, HTML_COMMENT)
    masked, code_blocks = mask_preserving_offsets(masked, FENCED_CODE)
    return masked, {"html_comments": comments, "fenced_code_blocks": code_blocks}


# KH-S31 is a contextual judgement. Locations are reading aids, not gate findings.
QUESTION_END = re.compile(r"[가-힣]{1,32}[.…]*[ \t]*[?？]+")
QUESTION_SKIP = re.compile(
    r"`+[^\n`]*`+|https?://\S+|\]\([^\n)]*\)|'[^'\n]+'|"
    r"<(pre|code)\b[^>]*>.*?</\1\s*>|^(?: {4}|\t)[^\n]*",
    re.IGNORECASE | re.DOTALL | re.MULTILINE,
)


def question_locations(scan_text: str, protected: list[dict[str, object]]) -> list[dict]:
    visible, _ = mask_preserving_offsets(scan_text, QUESTION_SKIP)
    hits = []
    offset = 0
    for line_no, line in enumerate(visible.splitlines(keepends=True), 1):
        for match in QUESTION_END.finditer(line):
            start, end = offset + match.start(), offset + match.end()
            if overlaps_protected(start, end, protected):
                continue
            kind = "heading" if HEADING.match(line) else "table" if TABLE_ROW.match(line) else "body"
            hits.append({"line": line_no, "kind": kind, "start": start, "end": end,
                         "evidence": match.group()})
        offset += len(line)
    return hits


# Separate reading list for customer correspondence. A title can be appropriate as is.
MAIL_NUMBER = re.compile(r"^(?:\d{1,2}[.)]|[가나다라마바사아자차카타파하]\.)[ \t]+")
MAIL_STRONG = re.compile(r"^(\*\*|__)((?:(?!\1).)+)\1$")
MAIL_HEADER = re.compile(
    r"(?im)^[ \t]*(?:보낸 사람|보낸 날짜|받는 사람|제목|참조|수신|발신|from|sent|to|cc|subject)"
    r"[ \t]*[:：][^\n]*"
)
MAIL_SKIP = re.compile(r"^(?:[-+*]\s|[>|])")
# A negative ending may be separated from its predicate by a space. Keep the
# whole qualification in the reading aid, including double negatives.
_NEG = r"(?:[ \t]+(?:않|아니|못|없)[가-힣]*)?"
_KNOW = (
    r"(?:몰랐|모르셨|알았|알고\s*있었|(?:인식|인지|예견)(?:했|하였)|"
    r"(?:알|인식하|인지하|예견하)지\s*못(?:했|하였))"
    r"(?:거나\s*알\s*수\s*있[가-힣]*"
    r"|다고(?:는)?\s*(?:(?:보기|하기|단정하기|인정하기)[는가도]?\s*어렵[가-힣]*"
    r"|(?:볼|단정할|인정할)\s*수[는도]?\s*없[가-힣]*)"
    r"|(?:다고\s*볼|을)\s*가능성(?:이\s*(?:높|낮|크|큽|작)[가-힣]*"
    r"|을\s*배제하기[는도]?\s*어렵[가-힣]*))"
)
MAIL_WORDING = re.compile(
    r"(?P<assumption>당연한\s*(?:말씀이지만|얘기지만|이야기지만)|(?:이미|잘|다들)\s*아시(?:겠지만|다시피)"
    r"|알고\s*계시리라\s*(?:믿|생각)[가-힣]*)"
    r"|(?P<subject_link>(?<!\w)[가-힣A-Za-z0-9]{1,18}[이가은는]\s+[가-힣A-Za-z0-9]{1,18}에(?:게)?)"
    r"(?=[^.!?。|]{1,36}(?:지급|송금|납부|제공|인도|발송)할[^.!?。|]{1,40}(?:사정|사실|점)"
    r"(?:을|이|에)\s*(?:알|몰|인식|인지))"
    r"|(?P<task_link>(?:확인|검토|점검)하(?:되|고))(?=[^.!?。|]{1,65}(?:하시|해\s*주|하셔|십시오))"
    r"|(?P<no_reply>아직\s*(?:전해\s*)?(?:듣|받|전달받|확인하)지\s*못(?:했|하였)습니다)(?=[.。]|$)"
    rf"|(?P<knowledge_judgment>{_KNOW}{_NEG})"
    r"|(?P<qualification>단정할\s*수[는도]?\s*없[가-힣]*)"
    r"|(?P<prompt>(?:그렇다면[ \t]+)?(?:왜[ \t]+(?:중요|그럴)|어떻게[ \t]+(?:될|할)"
    r"|무엇을[ \t]+해야|무엇이[ \t]+달라질)[가-힣]*까요[?？]?)"
    r"|(?P<lead_in>참고로\s*말씀드리(?:자면|면)|다시\s*한번\s*강조드리면)"
    r"|(?P<conversational>(?:얘기|이야기)(?:였|입|이|를|가)[가-힣]*|(?:거|건)잖(?:아요|습니까)|인\s*셈이죠)"
    r"|(?P<referent>(?<![가-힣])(?:(?:이|그|저|해당)\s+(?:돈|금액|부분|건|일)|(?:받은|보낸|빌린|맡긴)\s+돈)"
    r"(?=$|[\s.,?!|]|으로|에서|까지|[은는이가을를에만도과와의로]))"
)


def mail_view(scan_text: str, protected: list[dict]) -> str:
    """Hide envelope fields and quoted tails without moving any offsets."""
    visible, _ = mask_preserving_offsets(scan_text, MAIL_HEADER)
    for span in protected:
        if span["kind"] in {"forwarded", "signature"}:
            start = span["start"]
            visible = visible[:start] + re.sub(r"[^\r\n]", " ", visible[start:])
    return visible


# Reading aids, not a parser or a verdict. Compare the function of a polite
# ending while retaining the original expression and its exact offsets.
# Shared with the before/after reader. Capture the full prohibition before
# looking for the shorter imperative or a positive pledge.
MAIL_PROHIBITION = (
    r"지\s*마(?:시기를|시고|세요|십시오|시기|시길|실|시오)|지\s*말(?:고|아|도록)|지\s*맙시다"
    r"|불가(?=입니다|합니다|하므로|하겠습니다|[ .,]|$)"
)
_MAIL_ACT = re.compile(
    r"(?P<허용>(?:않(?:으)?셔도|주셔도|셔도|어도|아도|해도|여도|빼도|내도|봐도|줘도)\s*"
    r"(?:좋(?:겠)?습니다|됩니다|되겠습니다|괜찮습니다|무방합니다|될\s*것\s*같습니다))"
    r"|(?P<부탁>주(?:시(?:겠(?:습니까|어요|는지요)|지요|기\s*바랍니다|면\s*(?:감사하|고맙|좋)겠습니다)"
    r"|십시오|세요|심\s*좋겠습니다)|(?:부탁|요청)(?:을\s*)?(?:드립|합)니다"
    r"|(?:참고|확인|검토)\s*바랍니다|주셨으면\s*(?:합니다|좋겠습니다)"
    r"|주실\s*수\s*있(?:을까요|으실까요|으시겠습니까))"
    r"|(?P<제안>(?:하면|보면|시면|으면|다면)\s*(?:어떨까요|어떨까\s*합니다|어떻겠습니까|좋겠습니다)"
    r"|(?:는|은)\s*편이\s*좋겠습니다|(?:할|릴|볼)까요|어떨까요|어떻겠습니까|하시지요|보시지요)"
    r"|(?P<문의>가능하(?:신가요|실까요|십니까)|(?:면|해도)\s*될(?:지요|까요)|괜찮을(?:지요|까요))"
    r"|(?P<공동>합시다|봅시다|둡시다|냅시다|받읍시다|맡읍시다|보냅시다)"
    r"|(?P<약속>(?:하|보|고치|다듬|옮기|쓰|맡|잡|두|보내|받|내|알리|돕|뵙|올리|말씀드리|드리)겠습니다"
    r"|(?<![가-힣])가겠습니다|(?:하|보|맡|드리|보내|알리)기로\s*했습니다"
    r"|(?:할|볼|드릴|맡을|보낼|말씀드릴)게요)"
    r"|(?P<부정표현>(?:동의|찬성|반대|승낙|수락)하(?:지|지는)\s*(?:않|못)[가-힣]*|"
    r"(?<![가-힣])(?:안|못)[ \t]+(?:동의|찬성|반대|승낙|수락)[가-힣]*)"
    r"|(?P<반대>(?<![가-힣])(?:비|부)[ \t]*동의(?:합니다|하겠습니다|했습니다|드립니다|입니다)|반대(?:합니다|하겠습니다|했습니다))"
    r"|(?P<미확정>(?<![가-힣])미[ \t]*동의(?:입니다|합니다|했습니다)?|(?:동의|승낙|수락)(?:\s*여부)?(?:가|는)?\s*미정)"
    r"|(?P<동의>(?<![가-힣])(?:동의|찬성|승낙|수락)(?:합니다|하겠습니다|했습니다|드립니다))"
    r"|(?P<이견없음>(?:이견|다른\s*의견|이의)(?:이|은)?\s*없(?:으십니다|습니다|었습니다))"
    r"|(?P<이해>이해(?:했습니다|하였습니다))"
    r"|(?P<완료>(?:다듬었|나눴|옮겼|고쳤|보냈|썼|맡았|드렸)습니다|(?:첨부|작성|제출|요청|발송|회람|수정|접수|처리|전달|공유)(?:했|하였)(?:습니다|어요)|잡았습니다|끝냈습니다)"
    rf"|(?P<금지>{MAIL_PROHIBITION})"
    r"|(?P<기한>늦어도|(?:(?:제출|신청|회신|최종)\s*)?기한|마감(?:일|시각))"
    r"|(?P<희망시점>가능하면|가능하시다면|가급적|목표(?:일|로))"
    r"|(?P<지시>(?:하|보|내)십시오|(?:하|보)세요)"
)
_MAIL_EXCLUDE = re.compile(
    r"(?:감사|고맙|고생|불가|수고|유념|행복|건강|안녕|평안|조심|다행이|가능|타당|적절|곤란|어렵|위험|필요|다행|바람직|중요|좋아|[어아해]야\s*)$"
)


def mail_actions(masked: str, protected: list[dict]) -> list[dict]:
    """Index visible speech acts without identifying sender or addressee."""
    visible, _ = mask_preserving_offsets(masked, QUESTION_SKIP)
    items = []
    offset = 0
    for i, raw in enumerate(visible.splitlines(keepends=True), 1):
        for match in _MAIL_ACT.finditer(raw):
            start, end = offset + match.start(), offset + match.end()
            if overlaps_protected(start, end, protected):
                continue
            if match.lastgroup in {"약속", "지시"} and _MAIL_EXCLUDE.search(raw[max(0, match.start()-16):match.start()]):
                continue
            items.append({"line": i, "start": start, "end": end, "cue": match.lastgroup,
                          "evidence": match.group()})
        offset += len(raw)
    return items


def _title_type(title: str) -> str:
    if re.match(r"^(?:고객님|의뢰인|귀사|여러분|담당자님)(?:께서|에게|에서|이|가|은|는|의|[,，]|\s|$)", title):
        return "address"
    if title.endswith(("?", "？")):
        return "question"
    if title.endswith(("다면", "라면", "시면", "셨으면")):
        return "conditional"
    if title.endswith(("이유", "까닭", "어떻게", "어떨지", "하는 법")):
        return "explanation"
    if title.endswith("관련"):
        return "related"
    return "topic"


def client_review(text: str, masked: str, protected: list[dict[str, object]]) -> dict:
    """Index likely headings separately from prose. Never assign an error or edit."""
    headings, wording = [], []
    # Keep offsets into the original text even across CRLF and protected blocks.
    visible, _ = mask_preserving_offsets(masked, QUESTION_SKIP)
    blocks = [s for s in protected if s["kind"] in {"user", "quotation", "protected_block", "blockquote", "role_marker"}]
    lines = visible.splitlines(keepends=True)
    previous_content = None
    last_content = max((i for i, line in enumerate(lines) if line.strip()), default=-1)
    offset = 0
    for i, raw in enumerate(lines):
        pos = offset
        offset += len(raw)
        line = raw.strip()
        if not line:
            continue
        follows_heading = headings and headings[-1]["line"] == previous_content
        previous_content = i + 1
        if follows_heading and re.match(r"별도로(?:[,，]|\s|$)", line):
            a = pos + len(raw) - len(raw.lstrip())
            if not overlaps_protected(a, a + 3, protected):
                wording.append({"line": i + 1, "start": a, "end": a + 3,
                                "cue": "transition", "evidence": text[a:a+3]})
        # List and table cells can contain client-facing judgments.
        for match in MAIL_WORDING.finditer(raw.rstrip("\r\n")):
            a, b = pos + match.start(), pos + match.end()
            if not overlaps_protected(a, b, protected):
                wording.append({"line": i + 1, "start": a, "end": b, "cue": match.lastgroup,
                                "evidence": text[a:b]})
        if MAIL_SKIP.match(line) or "|" in line:
            continue
        start = pos + len(raw) - len(raw.lstrip())
        end = start + len(line)
        explicit = HEADING.match(line)
        title = explicit.group(2).strip() if explicit else line
        outer = MAIL_STRONG.fullmatch(title)
        if outer:
            title = outer.group(2).strip()
        number = MAIL_NUMBER.match(title)
        if number:
            title = title[number.end():].strip()
        bold = outer or MAIL_STRONG.fullmatch(title)
        if bold and not outer:
            title = bold.group(2).strip()
        if not explicit and re.search(r"(?:주시겠습니까|주실까요|가능하실까요|수 있을까요)[?？]$", title):
            continue
        if not (explicit or bold or number) and ("**" in title or "__" in title or title.startswith("만약 ") or re.search(r"(?:하신다면|하시면)$", title)):
            continue
        own_line = (i == 0 or not lines[i - 1].strip() or
                    (headings and headings[-1]["line"] == i)) and i < last_content
        isolated = own_line and (not lines[i + 1].strip() or re.search(
            r"(?:기한|절차|기간|사유|요건|책임|방법|범위|효력|여부|조건|방향|의무|관련|이유|경우|다면|회신|답변|요청|검토|금액|사항)$", title))
        # Plain mail loses Markdown markers. Include separate, short label-like lines.
        label = (0 < len(title) <= 64 and not title.endswith((".", "!", "。", "！", "니다", "세요", "드림", "올림"))
                 and not re.search(r"(?:님[,，]?|드림|올림|감사합니다)[.!。]?$", title)
                 and any(c.isalpha() for c in title) and not HORIZONTAL_RULE.fullmatch(title))
        # A short paragraph ending in a real request can look like a plain title.
        if not (explicit or bold or number):
            label = (label and not re.search(r"[.!?。！？]\s|(?:주시겠습니까|주실까요)[?？]$", title)
                     and not re.fullmatch(r"([*_])[^*_]+\1", title))
        intact = raw.rstrip("\r\n") == text[pos:offset].rstrip("\r\n")
        if intact and (explicit or (label and (number or bold or isolated))) and not overlaps_protected(start, end, blocks):
            kind = "heading" if explicit else "numbered" if number else "bold" if bold else "plain"
            headings.append({"line": i + 1, "start": start, "end": end, "kind": kind,
                             "cue": _title_type(title), "evidence": text[start:end]})
    return {"headings": headings, "wording": wording}


def input_warnings(text: str) -> list[str]:
    starts = len(PROTECT_START.findall(text))
    ends = len(PROTECT_END.findall(text))
    if starts != ends:
        return ["k-humanizer 보호 블록 시작·종료 표지 수가 맞지 않습니다. 해당 범위를 수동으로 확인하십시오."]
    return []


def validate_allow_profile(profile: dict[str, object] | None, rule_ids: set[str]) -> dict[str, object] | None:
    """Validate declarative genre exceptions before they affect reported counts."""

    if profile is None:
        return None
    if not isinstance(profile, dict):
        raise ValueError("allow profile must be a JSON object")
    genre = profile.get("genre", "")
    if not isinstance(genre, str) or not genre.strip():
        raise ValueError("allow profile requires a non-empty genre")
    entries = profile.get("allow")
    if not isinstance(entries, list):
        raise ValueError("allow profile requires an allow list")
    normalized: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for position, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"allow profile entry {position} must be an object")
        rule_id = entry.get("rule_id")
        scope = entry.get("scope")
        reason = entry.get("reason")
        if not isinstance(rule_id, str) or rule_id not in rule_ids:
            raise ValueError(f"allow profile entry {position} has an unknown rule_id")
        if not isinstance(scope, str) or scope not in ALLOW_SCOPES:
            raise ValueError(f"allow profile entry {position} scope must be one of: {', '.join(ALLOW_SCOPES)}")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"allow profile entry {position} requires a non-empty reason")
        key = (rule_id, scope)
        if key in seen:
            raise ValueError(f"allow profile repeats rule_id and scope: {rule_id} / {scope}")
        seen.add(key)
        normalized.append({"rule_id": rule_id, "scope": scope, "reason": reason.strip()})
    return {"genre": genre.strip(), "allow": normalized}


def load_allow_profile(path: Path | None) -> dict[str, object] | None:
    """Load a JSON profile; rule IDs are checked by scan after the rule spec loads."""

    if path is None:
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("allow profile must be a JSON object")
    return payload


def allowance_for(item: dict[str, object], profile: dict[str, object] | None) -> dict[str, str] | None:
    """Return the first declared genre exception that fits a finding's location."""

    if profile is None:
        return None
    for entry in profile["allow"]:
        scope = str(entry["scope"])
        matches = (
            scope == "all"
            or (scope == "heading" and item["paragraph_kind"] == "heading")
            or (scope == "body" and item["paragraph_kind"] == "body")
            or (scope == "first_sentence" and item["paragraph_kind"] == "body" and bool(item["is_paragraph_first"]))
        )
        if matches and item["rule_id"] == entry["rule_id"]:
            return {"scope": scope, "reason": str(entry["reason"])}
    return None


def paragraph_rhythm(structure: list[dict[str, object]], scan_text: str) -> dict[str, object]:
    """Describe prose paragraph rhythm with an explicit, non-normative population."""

    excluded = {"heading": 0, "blockquote": 0, "list": 0, "table": 0, "horizontal_rule": 0}
    sentence_counts: list[int] = []
    for paragraph in structure:
        if paragraph["kind"] == "heading":
            excluded["heading"] += 1
            continue
        raw = scan_text[int(paragraph["start"]) : int(paragraph["end"])].strip()
        if BLOCKQUOTE.match(raw):
            excluded["blockquote"] += 1
            continue
        lines = [line for line in raw.splitlines() if line.strip()]
        if lines and all(LIST_ITEM.match(line) for line in lines):
            excluded["list"] += 1
            continue
        if lines and all(TABLE_ROW.match(line) for line in lines):
            excluded["table"] += 1
            continue
        if HORIZONTAL_RULE.match(raw):
            excluded["horizontal_rule"] += 1
            continue
        sentence_counts.append(len(paragraph["sentences"]))
    count = len(sentence_counts)
    single = sum(value == 1 for value in sentence_counts)
    return {
        "population": "Markdown body paragraphs excluding headings, blockquotes, lists, tables, and horizontal rules",
        "paragraph_count": count,
        "sentence_count": sum(sentence_counts),
        "single_sentence_paragraph_count": single,
        "single_sentence_paragraph_ratio": round(single / count, 4) if count else None,
        "mean_sentences_per_paragraph": round(sum(sentence_counts) / count, 4) if count else None,
        "median_sentences_per_paragraph": median(sentence_counts) if count else None,
        "excluded_paragraphs": excluded,
        "limit": "관찰용 리듬 지표다. 장르·문단 기능을 무시한 상한이나 통과 기준으로 쓰지 않는다.",
    }


def sentence_rule_distribution(findings: list[dict[str, object]]) -> dict[str, dict[str, int]]:
    """Show clustering inside a sentence, not only document-wide anchor totals."""

    slots: dict[str, dict[tuple[str, int, int], int]] = {}
    for item in findings:
        rule_id = str(item["rule_id"])
        slot = (str(item.get("document_id", "single-input")), int(item["paragraph"]), int(item["sentence_in_paragraph"]))
        by_slot = slots.setdefault(rule_id, {})
        by_slot[slot] = by_slot.get(slot, 0) + 1
    return {
        rule_id: {
            "sentences_with_findings": len(counts),
            "sentences_with_2plus": sum(value >= 2 for value in counts.values()),
            "max_per_sentence": max(counts.values()),
        }
        for rule_id, counts in sorted(slots.items())
    }


def rule_cluster_findings(
    rule: dict[str, object],
    source_text: str,
    base_findings: list[dict[str, object]],
    structure: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Flag paragraphs where several distinct formula families co-occur.

    This is deliberately a co-occurrence signal, not a score. The finding points
    at the first member anchor instead of spanning the whole paragraph so that a
    report range never swallows protected prose between two anchors.
    """

    member_rules = {str(item) for item in rule.get("member_rules", [])}
    minimum = int(rule.get("minimum_distinct_rules", 3))
    by_paragraph: dict[int, list[dict[str, object]]] = {}
    for item in base_findings:
        if str(item["rule_id"]) not in member_rules or item.get("paragraph_kind") != "body":
            continue
        by_paragraph.setdefault(int(item["paragraph"]), []).append(item)

    results: list[dict[str, object]] = []
    for paragraph, items in sorted(by_paragraph.items()):
        distinct = sorted({str(item["rule_id"]) for item in items})
        if len(distinct) < minimum:
            continue
        first = min(items, key=lambda item: int(item["start"]))
        results.append(
            finding(
                str(rule["id"]),
                source_text,
                int(first["start"]),
                int(first["end"]),
                f"문단 {paragraph} 공식 군집 {len(distinct)}종: {', '.join(distinct)}",
                structure=structure,
                shape="문단 공식 3종 이상",
            )
        )
    return results


def sentence_run_findings(
    rule: dict[str, object],
    source_text: str,
    scan_text: str,
    protected: list[dict[str, object]],
    structure: list[dict[str, object]],
) -> list[dict[str, object]]:
    # A non-matching or protected sentence must remain a run boundary. Dropping it
    # would join matching endings across intervening prose or a protected block.
    sentences: list[tuple[int, int, str | None]] = []
    for match in re.finditer(r"[^.!?\n]+[.!?]", scan_text):
        ending = None
        if not overlaps_protected(match.start(), match.end(), protected):
            ending = re.search(r"(습니다|이다|한다|된다|있다)\.$", match.group(0).strip())
        sentences.append((match.start(), match.end(), ending.group(1) if ending else None))
    minimum = int(rule["minimum_run"])
    results: list[dict[str, object]] = []
    start = 0
    while start < len(sentences):
        if sentences[start][2] is None:
            start += 1
            continue
        end = start + 1
        while end < len(sentences) and sentences[end][2] == sentences[start][2]:
            end += 1
        if end - start >= minimum:
            first, last = sentences[start], sentences[end - 1]
            results.append(finding(str(rule["id"]), source_text, first[0], last[1], f"{first[2]} 종결 {end - start}문장 연속", structure=structure))
        start = end
    return results


def paragraph_ending_findings(
    rule: dict[str, object],
    source_text: str,
    scan_text: str,
    protected: list[dict[str, object]],
    structure: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Collect formula repetitions within one prose paragraph, never rewrite them."""

    # Only named formula families: plain 다/습니다 is deliberately not a rule.
    tail = r"(?=(?:\*\*|__)?(?:[ \t]*\[\^[^\]\n]+\])*[ \t\r]*(?:\([^()\n]{0,60}\)[ \t]*)?(?:[.!?。！？…]|$))"
    families = (
        ("좋다·좋겠다 계열", r"좋(?:겠)?(?:습니다|다)"),
        ("필요하다 계열", r"(?<![가-힣])(?:필요(?:합니다|하겠습니다|하다|하겠다)|필요가\s*있(?:습니다|다))"),
        ("바람직하다 계열", r"바람직(?:합니다|하겠습니다|하다|하겠다)"),
        ("권장하다 계열", r"권장(?:합니다|됩니다|한다|된다)"),
        ("수 있다 계열", r"(?:(?:할|볼|될|있을)\s*|[가-힣]+\s+)수(?:도)?\s*있(?:습니다|다)"),
        ("것이다 계열", r"것(?:입니다|이다)"),
        ("검토·확인하겠다 계열", r"(?:살펴보|확인하|검토하)겠(?:습니다|다)"),
    )
    results: list[dict[str, object]] = []
    minimum = int(rule["minimum_count"])
    for paragraph in structure:
        if paragraph["kind"] != "body":
            continue
        start, end = int(paragraph["start"]), int(paragraph["end"])
        raw = scan_text[start:end]
        for family, formula in families:
            hits = []
            for match in re.finditer(formula + tail, raw, re.MULTILINE):
                left, right = start + match.start(), start + match.end()
                # Distinct list items, quotes, headings and table rows are not a
                # shared prose paragraph even when Markdown omits blank lines.
                line_start = max(start, scan_text.rfind("\n", start, left) + 1)
                line_end = scan_text.find("\n", left, end)
                line = scan_text[line_start:end if line_end < 0 else line_end]
                date_prefix = re.match(r"^\s*\d{4}\.\s*(?:0?[1-9]|1[0-2])\.(?:\s*(?:0?[1-9]|[12]\d|3[01])\.)?", line)
                list_line = LIST_ITEM.match(line) and not date_prefix
                if (BLOCKQUOTE.match(line) or list_line or
                        TABLE_ROW.match(line) or HEADING.match(line) or
                        HORIZONTAL_RULE.match(line)):
                    continue
                if not overlaps_protected(left, right, protected):
                    hits.append({"start": left, "end": right})
            if len(hits) < minimum:
                continue
            # A single ending anchor does not span protected text between hits.
            anchor = hits[1]
            item = finding(str(rule["id"]), source_text, anchor["start"], anchor["end"],
                           f"같은 문단의 {family} 종결 {len(hits)}회 — 기능·양태를 문맥으로 확인",
                           structure=structure, shape="문단 내 상투 종결 반복")
            item.update(ending_family=family, repeat_count=len(hits), occurrences=hits)
            results.append(item)
    return results


def triadic_chain_findings(
    rule: dict[str, object],
    source_text: str,
    scan_text: str,
    protected: list[dict[str, object]],
    structure: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Collect three-part predicate chains; semantic redundancy remains a human decision."""

    connector = r"(?:(?<![다라냐자])고|(?<![다라냐자])며)(?:\s*,\s*|\s+)"
    pattern = re.compile(
        rf"[^.!?\n,]{{1,36}}?{connector}"
        rf"[^.!?\n,]{{1,28}}?{connector}"
        r"[^.!?\n]{1,40}(?=[.!?])"
    )
    results: list[dict[str, object]] = []
    for match in pattern.finditer(scan_text):
        if overlaps_protected(match.start(), match.end(), protected):
            continue
        results.append(
            finding(
                str(rule["id"]),
                source_text,
                match.start(),
                match.end(),
                f"삼항 병렬 후보—세 항목의 의미 기여도 확인: {match.group(0).strip()}",
                structure=structure,
                shape="삼항 병렬: -고/-며",
            )
        )
    return results


def structural_findings(
    rule: dict[str, object],
    source_text: str,
    scan_text: str,
    protected: list[dict[str, object]],
    structure: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Find post-editing structural candidates; every result requires human judgment."""

    rule_id = str(rule["id"])
    kind = str(rule["structural_kind"])
    results: list[dict[str, object]] = []

    def add(start: int, end: int, evidence: str, shape: str) -> None:
        if not overlaps_protected(start, end, protected):
            results.append(finding(rule_id, source_text, start, end, evidence, structure=structure, shape=shape))

    if kind == "meta_discourse":
        patterns = (
            (re.compile(r"(?:이|이런)\s*(?:글|장|절)(?:은|에서는?)\s*[^.!?\n]{0,60}(?:장이다|이야기다|다룬다|시작한다|핵심이다|쓴다)"), "장·절 선언", "이 장은 __다."),
            (re.compile(r"(?:이제|먼저|여기서)\s+[^.!?\n]{0,48}(?:하자|두자|정리하자|살펴보자|이야기하자|짚고\s*가자|말해\s*두자|시작하자|긋자|듣자|들자|넘어가자)"), "메타 청유형 도입", "메타 청유: __"),
            (re.compile(r"(?:이제|먼저|여기서)\s+[^.!?\n]{0,48}밝힌다"), "메타 평서", "메타 지시: __"),
            (re.compile(r"(?:전제|기준|뜻|범위)[^.!?\n]{0,24}(?:밝힌다|정리한다|정해\s*두자)"), "논지 예고", "논지 예고: __"),
        )
        for paragraph in structure:
            if paragraph["kind"] != "body":
                continue
            start = int(paragraph["start"])
            raw = scan_text[start : int(paragraph["end"])]
            for pattern, label, shape in patterns:
                for match in pattern.finditer(raw):
                    absolute_start = start + match.start()
                    if location_metadata(structure, absolute_start)["is_paragraph_first"] and "돌아가자" not in match.group(0):
                        add(absolute_start, start + match.end(), f"{label}: {match.group(0)}", shape)
    elif kind == "return_signal":
        # Location metadata tells the reviewer whether this is a genuine chapter
        # close. A hard "last paragraph" filter misses closes followed by a note,
        # checklist, or a later inserted section; the lexical signal itself is only
        # a review candidate, never an instruction to remove the return.
        pattern = re.compile(r"(?:이제\s+)?[^.!?\n]{2,40}?(?:으로|로)\s*(?:돌아가자|마무리하자)")
        for paragraph in structure:
            if paragraph["kind"] != "body":
                continue
            start = int(paragraph["start"])
            for match in pattern.finditer(scan_text[start : int(paragraph["end"])]):
                add(start + match.start(), start + match.end(), f"장면 회귀: {match.group(0)}", "__로 돌아가자.")
    elif kind == "advance_label":
        patterns = (
            (re.compile(r"[^.!?\n]{1,48}(?:은|는|이|가|지는)\s+(?:분명하다|분명해진다)"), "자명 선언", "__는 분명하다."),
            (re.compile(r"[^.!?\n]{1,40}(?:은|는|이|가)\s*(?:하나|둘|셋|넷|다섯|여섯|일곱|여덟|아홉|열|한|두|세|네|\d+)\s*(?:가지|개|뿐)(?:이?다)(?![가-힣])"), "열거 예고", "__는 N가지다."),
            (re.compile(r"[^.!?\n]{1,40}(?:은|는|이|가)\s*(?:하나|둘|셋|넷|다섯|여섯|일곱|여덟|아홉|열|한|두|세|네|\d+)\s*(?:가지|개|칸|층|단계|범주|갈래)(?:으?로)\s*(?:나눈다|나눠\s*본다|구분한다|분류한다)(?![가-힣])"), "분류 틀 예고", "__를 N개로 나눈다."),
            (re.compile(r"한\s*문장으로\s*(?:하면|말하면|요약하면|정리하면|이렇다|요약된다|정한다)[^.!?\n]{0,32}"), "한 문장 예고", "한 문장으로 __"),
        )
        for paragraph in structure:
            if paragraph["kind"] != "body":
                continue
            start = int(paragraph["start"])
            raw = scan_text[start : int(paragraph["end"])]
            for pattern, label, shape in patterns:
                for match in pattern.finditer(raw):
                    add(start + match.start(), start + match.end(), f"{label}: {match.group(0)}", shape)
    elif kind == "nominalization_echo":
        # 용언으로 쓴 것을 바로 뒤에서 「그 + 명사형(-ㅁ)」으로 되받는 자리다.
        # 「안목은 자라고 … 그 자람에」·「내가 틀린 것 … 그 틀림이」.
        #
        # 왜 정규식 하나로 안 되는가 — 결함의 조건이 「낱말의 꼴」이 아니라
        # 「앞에 같은 어간의 용언이 있었는가」라는 관계이기 때문이다. 그래서
        # ① 「그 X + 조사」로 후보를 모으고 ② X의 어간을 만들어 ③ 같은 문장 안에서 찾는다.
        #
        # 어간 만들기: 한글 음절은 (초성×21 + 중성)×28 + 종성으로 짜여 있다.
        # 종성만 0으로 돌리면 「람」→「라」가 된다(28로 나눈 나머지를 뺀다).
        # 그리고 「틀리」는 「틀린」과 글자가 달라 그대로는 못 찾으므로,
        # 마지막 음절을 「종성만 다른 28자」의 범위로 열어 둔다 — 그 28자가
        # 코드포인트 상 연속이라 정규식 문자 범위 하나로 표현된다.
        # 널리 정착한 명사는 단순한 형태 일치만으로 후보가 되면 안 된다. 이 목록은
        # 사전이 아니라 흔한 오탐을 막는 보수적 차단 목록이며, 나머지도 자동 수정하지 않는다.
        settled = {"사람", "마음", "다음", "처음", "이름", "때문", "삶", "다짐", "믿음",
                   "죽음", "웃음", "울음", "걸음", "도움", "쓰임", "살림", "즐거움", "아쉬움",
                   "다름", "부끄러움", "어려움", "두려움", "그리움", "느낌", "생각"}
        josa = r"(?:이|가|은|는|을|를|에|에서|으로|로|도|만|과|와|까지|부터|조차)"
        pattern = re.compile(rf"그\s+([가-힣]{{2,6}})\s*{josa}(?![가-힣])")

        def stem_pattern(noun: str) -> str | None:
            """명사형에서 종성 ㅁ을 떼어 어간을 만들고, 마지막 음절을 종성 무관으로 연다."""
            last = noun[-1]
            if not ("가" <= last <= "힣") or (ord(last) - 0xAC00) % 28 != 16:
                return None                                  # ㅁ 받침이 아니면 명사형이 아니다
            base = ord(last) - (ord(last) - 0xAC00) % 28     # 「람」 → 「라」
            head = noun[:-1]
            if not head:
                return None
            return re.escape(head) + f"[{chr(base)}-{chr(base + 27)}]"

        for paragraph in structure:
            if paragraph["kind"] != "body":
                continue
            start = int(paragraph["start"])
            for match in pattern.finditer(scan_text[start : int(paragraph["end"])]):
                noun = match.group(1)
                if noun in settled:
                    continue
                probe = stem_pattern(noun)
                if probe is None:
                    continue
                absolute = start + match.start()
                # 멀리 떨어진 동형어는 대개 다른 논점이다. 같은 문장 안의 가까운
                # 되받기만 위치 후보로 남겨 과도한 전역 어간 일치를 피한다.
                sentence_start = max(scan_text.rfind(marker, 0, absolute) for marker in ".!?\n") + 1
                window = scan_text[max(sentence_start, absolute - 64) : absolute]
                echo = re.search(probe, window)
                if echo:
                    add(absolute, start + match.end(),
                        f"명사형 되받기: 「{echo.group(0)}…」 → 「{match.group(0)}」",
                        "…Vㅁ … 그 Vㅁ")
    elif kind == "emphasis_run":
        minimum = int(rule.get("minimum_run", 3))
        # A Markdown essay normally puts each bold lead in its own paragraph.
        # Inspecting only sentences inside one paragraph misses that visual rhythm;
        # headings and list/table lines remain outside this body-paragraph run.
        run: list[dict[str, object]] = []
        for paragraph in [*structure, None]:
            if paragraph is not None and paragraph["kind"] == "body":
                start = int(paragraph["start"])
                end = int(paragraph["end"])
                raw = scan_text[start:end].strip()
                lead = BOLD.match(raw)
                navigation_heading = bool(
                    lead
                    and re.match(
                        r"(?:제\s*)?\d+\s*(?:장|부|절)|(?:프롤로그|에필로그|부록|후기|이\s*책을\s*사용하는\s*법)",
                        lead.group(1).strip(),
                    )
                )
                if lead and not navigation_heading and len(lead.group(1).strip()) <= 52:
                    run.append({"start": start, "end": end})
                    continue
            if len(run) >= minimum:
                add(int(run[0]["start"]), int(run[-1]["end"]), f"굵은 도입 라벨 {len(run)}문단 연속", "굵은 도입 라벨 연속")
            run = []
    return results


def distributions(findings: list[dict[str, object]]) -> tuple[dict[str, dict[str, object]], list[dict[str, object]]]:
    """Summarize repeated anchors without turning their count into a quality score."""

    by_rule: dict[str, dict[str, object]] = {}
    shapes: dict[tuple[str, str], list[dict[str, object]]] = {}
    for item in findings:
        rule_id = str(item["rule_id"])
        row = by_rule.setdefault(rule_id, {"occurrences": 0, "documents": {}, "evidence": {}})
        row["occurrences"] = int(row["occurrences"]) + 1
        document_id = str(item.get("document_id", "single-input"))
        documents = dict(row["documents"])
        documents[document_id] = int(documents.get(document_id, 0)) + 1
        row["documents"] = documents
        evidence = str(item["evidence"])
        evidence_counts = dict(row["evidence"])
        evidence_counts[evidence] = int(evidence_counts.get(evidence, 0)) + 1
        row["evidence"] = evidence_counts
        shape = item.get("shape")
        if isinstance(shape, str) and shape:
            shapes.setdefault((rule_id, shape), []).append(item)
    repeats: list[dict[str, object]] = []
    for (rule_id, shape), items in sorted(shapes.items()):
        document_ids = sorted({str(item.get("document_id", "single-input")) for item in items})
        if len(document_ids) < 2:
            continue
        repeats.append(
            {
                "rule_id": rule_id,
                "shape": shape,
                "documents": len(document_ids),
                "document_ids": document_ids,
                "occurrences": len(items),
                "examples": [{key: item[key] for key in ("document_id", "line", "paragraph", "context") if key in item} for item in items[:3]],
            }
        )
    return by_rule, repeats


def scan(
    text: str,
    *,
    translation_source: bool = False,
    provenance: str = "unknown",
    extra_values: list[str] | None = None,
    allow_profile: dict[str, object] | None = None,
) -> dict[str, object]:
    if provenance not in PROVENANCES:
        raise ValueError(f"provenance must be one of: {', '.join(PROVENANCES)}")
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))["rules"]
    profile = validate_allow_profile(allow_profile, {str(rule["id"]) for rule in rules})
    protected = protected_spans(text, extra_values)
    scan_text, masked = non_prose_mask(text)
    structure = document_structure(scan_text)
    findings: list[dict[str, object]] = []
    cluster_rules: list[dict[str, object]] = []
    skipped: list[dict[str, str]] = []
    scanned: list[str] = []
    for rule in rules:
        rule_id = str(rule["id"])
        if "translation_source" in rule.get("requires", []) and not translation_source:
            skipped.append({"rule_id": rule_id, "reason": "원문 대조가 확인되지 않아 번역투 앵커를 스캔하지 않음"})
            continue
        if "ai_edited" in rule.get("requires", []) and provenance not in {"ai_edited", "rule_guided_draft"}:
            skipped.append({"rule_id": rule_id, "reason": "후편집 수사·구조 후보는 ai_edited 또는 rule_guided_draft 입력에서만 스캔함"})
            continue
        scanned.append(rule_id)
        if rule["anchor_type"] == "rule_cluster":
            cluster_rules.append(rule)
            continue
        if rule["anchor_type"] == "regex":
            for match in re.finditer(str(rule["pattern"]), scan_text):
                if not overlaps_protected(match.start(), match.end(), protected):
                    findings.append(finding(rule_id, text, match.start(), match.end(), match.group(0), structure=structure))
        elif rule["anchor_type"] == "sentence_run":
            findings.extend(sentence_run_findings(rule, text, scan_text, protected, structure))
        elif rule["anchor_type"] == "paragraph_endings":
            findings.extend(paragraph_ending_findings(rule, text, scan_text, protected, structure))
        elif rule["anchor_type"] == "triadic_chain":
            findings.extend(triadic_chain_findings(rule, text, scan_text, protected, structure))
        elif rule["anchor_type"] == "structural":
            findings.extend(structural_findings(rule, text, scan_text, protected, structure))
    findings.sort(key=lambda item: (int(item["start"]), str(item["rule_id"])))
    active_findings: list[dict[str, object]] = []
    allowed_findings: list[dict[str, object]] = []
    for item in findings:
        allowance = allowance_for(item, profile)
        if allowance is None:
            item["allowed"] = False
            active_findings.append(item)
            continue
        item.update({"allowed": True, "allow_scope": allowance["scope"], "allow_reason": allowance["reason"]})
        allowed_findings.append(item)
    for rule in cluster_rules:
        for item in rule_cluster_findings(rule, text, active_findings, structure):
            findings.append(item)
            allowance = allowance_for(item, profile)
            if allowance is None:
                item["allowed"] = False
                active_findings.append(item)
            else:
                item.update({"allowed": True, "allow_scope": allowance["scope"], "allow_reason": allowance["reason"]})
                allowed_findings.append(item)
    findings.sort(key=lambda item: (int(item["start"]), str(item["rule_id"])))
    active_findings.sort(key=lambda item: (int(item["start"]), str(item["rule_id"])))
    allowed_findings.sort(key=lambda item: (int(item["start"]), str(item["rule_id"])))
    counts: dict[str, int] = {}
    allowed_counts: dict[str, int] = {}
    all_counts: dict[str, int] = {}
    for item in active_findings:
        rule_id = str(item["rule_id"])
        counts[rule_id] = counts.get(rule_id, 0) + 1
    for item in allowed_findings:
        rule_id = str(item["rule_id"])
        allowed_counts[rule_id] = allowed_counts.get(rule_id, 0) + 1
    for item in findings:
        rule_id = str(item["rule_id"])
        all_counts[rule_id] = all_counts.get(rule_id, 0) + 1
    distribution, repeats = distributions(active_findings)
    allowed_distribution, allowed_repeats = distributions(allowed_findings)
    scope_warnings = []
    if skipped:
        skipped_ids = ", ".join(item["rule_id"] for item in skipped)
        scope_warnings.append(f"{len(skipped)}개 규칙을 스캔하지 않았습니다 ({skipped_ids}). 이 결과는 해당 규칙군의 전수 진단이 아닙니다.")
    correspondence = mail_view(scan_text, protected)
    exclusions = [{"kind": s["kind"], "start": s["start"], "end": s["end"],
                   "line": line_column(text, s["start"])[0]}
                  for s in protected if s["kind"] in {"signature", "forwarded"}]
    return {
        "schema_version": "0.3",
        "kind": "style-candidate-scan",
        "translation_source": translation_source,
        "provenance": provenance,
        "input_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "characters": len(text),
        "scanned_rules": scanned,
        "skipped_rules": skipped,
        "scope_warnings": scope_warnings,
        "protected_spans_excluded": len(protected),
        "non_prose_masked": masked,
        "input_warnings": input_warnings(text),
        "counts": counts,
        "allowed_counts": allowed_counts,
        "all_counts": all_counts,
        "counts_by_evidence": {rule_id: row["evidence"] for rule_id, row in distribution.items()},
        "rule_distribution": distribution,
        "allowed_rule_distribution": allowed_distribution,
        "cross_document_repeats": repeats,
        "allowed_cross_document_repeats": allowed_repeats,
        "per_sentence_rule_distribution": sentence_rule_distribution(active_findings),
        "structural_summary": {
            "mail_exclusions": exclusions,
            "mail_actions": mail_actions(correspondence, protected),
            "client_review": client_review(text, correspondence, protected),
            "question_locations": question_locations(correspondence, protected),
            "paragraph_count": len(structure),
            "body_paragraph_count": sum(item["kind"] == "body" for item in structure),
            "paragraph_rhythm": paragraph_rhythm(structure, scan_text),
        },
        "allow_profile": None if profile is None else {"genre": profile["genre"], "entry_count": len(profile["allow"])},
        "findings": findings,
        "limit": "결정적 앵커의 위치 후보일 뿐, 저자 판별·품질 점수·자동 수정 지시가 아님",
    }


def scan_manifest(
    manifest_path: Path,
    *,
    translation_source: bool = False,
    provenance: str = "unknown",
    extra_values: list[str] | None = None,
    allow_profile: dict[str, object] | None = None,
) -> dict[str, object]:
    """Scan included documents and retain an auditable corpus receipt."""

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    documents = manifest.get("documents")
    if not isinstance(documents, list) or not documents:
        raise ValueError("manifest.documents must be a non-empty list")
    document_ids: set[str] = set()
    findings: list[dict[str, object]] = []
    counts: dict[str, int] = {}
    allowed_counts: dict[str, int] = {}
    all_counts: dict[str, int] = {}
    scanned_documents: list[dict[str, object]] = []
    excluded_documents: list[dict[str, object]] = []
    for position, document in enumerate(documents, start=1):
        if not isinstance(document, dict):
            raise ValueError(f"manifest document {position} must be an object")
        document_id = str(document.get("id", "")).strip()
        relative_path = str(document.get("path", "")).strip()
        if not document_id or not relative_path:
            raise ValueError(f"manifest document {position} requires id and path")
        if document_id in document_ids:
            raise ValueError(f"duplicate document id: {document_id}")
        document_ids.add(document_id)
        include = bool(document.get("include", True))
        receipt = {
            "document_id": document_id,
            "path": relative_path,
            "role": str(document.get("role", "prose")),
        }
        if not include:
            receipt["reason"] = str(document.get("reason", "manifest에서 제외됨"))
            excluded_documents.append(receipt)
            continue
        document_path = (manifest_path.parent / relative_path).resolve()
        if not document_path.is_file():
            raise ValueError(f"manifest document not found: {relative_path}")
        document_text = document_path.read_bytes().decode("utf-8")
        result = scan(
            document_text,
            translation_source=translation_source,
            provenance=provenance,
            extra_values=extra_values,
            allow_profile=allow_profile,
        )
        receipt.update(
            {
                "characters": result["characters"],
                "input_sha256": result["input_sha256"],
                "mail_exclusions": result["structural_summary"]["mail_exclusions"],
                "mail_actions": result["structural_summary"]["mail_actions"],
                "client_review": result["structural_summary"]["client_review"],
                "question_locations": result["structural_summary"]["question_locations"],
                "finding_count": len(result["findings"]),
                "candidate_finding_count": sum(result["counts"].values()),
                "allowed_finding_count": sum(result["allowed_counts"].values()),
                "protected_spans_excluded": result["protected_spans_excluded"],
                "non_prose_masked": result["non_prose_masked"],
                "input_warnings": result["input_warnings"],
                "scope_warnings": result["scope_warnings"],
                "paragraph_rhythm": result["structural_summary"]["paragraph_rhythm"],
            }
        )
        scanned_documents.append(receipt)
        for finding_item in result["findings"]:
            item = dict(finding_item)
            item["document_id"] = document_id
            findings.append(item)
            rule_id = str(item["rule_id"])
            all_counts[rule_id] = all_counts.get(rule_id, 0) + 1
            if bool(item.get("allowed")):
                allowed_counts[rule_id] = allowed_counts.get(rule_id, 0) + 1
            else:
                counts[rule_id] = counts.get(rule_id, 0) + 1
    findings.sort(key=lambda item: (str(item["document_id"]), int(item["start"]), str(item["rule_id"])))
    active_findings = [item for item in findings if not bool(item.get("allowed"))]
    allowed_findings = [item for item in findings if bool(item.get("allowed"))]
    distribution, repeats = distributions(active_findings)
    allowed_distribution, allowed_repeats = distributions(allowed_findings)
    scope_warnings = [
        {"document_id": item["document_id"], "warnings": item["scope_warnings"]}
        for item in scanned_documents
        if item.get("scope_warnings")
    ]
    return {
        "schema_version": "0.3",
        "kind": "style-candidate-scan",
        "translation_source": translation_source,
        "provenance": provenance,
        "manifest": str(manifest_path),
        "documents_expected": len(documents),
        "documents_scanned": scanned_documents,
        "documents_excluded": excluded_documents,
        "counts": counts,
        "allowed_counts": allowed_counts,
        "all_counts": all_counts,
        "counts_by_evidence": {rule_id: row["evidence"] for rule_id, row in distribution.items()},
        "rule_distribution": distribution,
        "allowed_rule_distribution": allowed_distribution,
        "cross_document_repeats": repeats,
        "allowed_cross_document_repeats": allowed_repeats,
        "per_sentence_rule_distribution": sentence_rule_distribution(active_findings),
        "scope_warnings": scope_warnings,
        "allow_profile": None if allow_profile is None else {"genre": str(allow_profile.get("genre", "")), "entry_count": len(allow_profile.get("allow", []))},
        "findings": findings,
        "limit": "결정적 앵커의 위치 후보일 뿐, 저자 판별·품질 점수·자동 수정 지시가 아님",
    }


def mail_brief(result: dict) -> str:
    """A short index into a single draft. No free text or automatic findings."""
    s = result["structural_summary"]
    groups = {}
    for m in s["mail_actions"]:
        groups.setdefault(m["cue"], set()).add(m["line"])
    lines = ["상대의 마지막 질문과 답장의 첫 문장을 이어 읽습니다."]
    lines.extend(f"{cue} 후보  {', '.join(map(str, sorted(rows)))}행" for cue, rows in groups.items())
    if not groups:
        lines.append("표시된 표현이 없습니다. 답이 빠졌거나 달라진 곳은 직접 대조합니다.")
    if "이견없음" in groups:
        lines.append("이견이 없다는 말만으로 적극적인 찬성까지 단정하지 않습니다.")
    if {"동의", "반대", "부정표현", "미확정", "이해"}.intersection(groups):
        lines.append("취지를 이해했다는 말과 동의·반대 의사를 구별합니다. 부정 표현까지 읽습니다.")
    if {"약속", "공동", "완료"}.intersection(groups):
        lines.append("제안 단계에서 일을 맡거나 이미 끝냈다고 썼는지 봅니다.")
    if {"부탁", "지시", "허용", "금지"}.intersection(groups):
        lines.append("수신자가 실제로 해야 할 일과 선택할 수 있는 일을 나눠 읽습니다.")
    if {"기한", "희망시점"}.intersection(groups):
        lines.append("희망일과 확정 기한이 각각 어느 일에 붙는지 확인합니다.")
    for item in s["mail_exclusions"]:
        lines.append(f"{item['line']}행부터 서명·전달 이력으로 제외했습니다. 직접 쓴 답이 섞였는지 확인합니다.")
    lines.append("표시는 오류 판정이 아닙니다. 숫자의 기준과 근거, 제목, 마지막 부탁도 확인합니다.")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="검사할 UTF-8 텍스트 파일")
    source.add_argument("--text", help="검사할 텍스트")
    source.add_argument("--manifest", type=Path, help="다파일 검사 manifest JSON")
    parser.add_argument("--scope-note", help="이번 판본의 실제 검사 범위와 제외 부분을 기록 (자기 기재)")
    parser.add_argument("--translation-source", action="store_true", help="대조할 번역 원문이 제공되었음을 표시")
    parser.add_argument("--provenance", choices=PROVENANCES, default="unknown", help="입력의 작성·편집 내력")
    parser.add_argument("--protect-file", type=Path, help="줄마다 추가 보호할 문자열")
    parser.add_argument("--allow-profile", type=Path, help="규칙별 장르 예외를 선언한 JSON 파일")
    parser.add_argument("--mail-brief", action="store_true", help="단일 업무 메일의 재독용 행 번호와 질문을 텍스트로 출력")
    parser.add_argument("--output", type=Path, help="결과 파일. 생략하면 표준 출력")
    args = parser.parse_args()
    if args.mail_brief and (args.manifest or args.scope_note):
        parser.error("메일 요약은 한 원고만 읽습니다. 다파일·범위 기록에는 기본 JSON 출력을 사용하세요.")
    if args.manifest:
        result = scan_manifest(args.manifest, translation_source=args.translation_source, provenance=args.provenance, extra_values=custom_values(args.protect_file), allow_profile=load_allow_profile(args.allow_profile))
    else:
        text = args.input.read_bytes().decode("utf-8") if args.input else str(args.text)
        result = scan(text, translation_source=args.translation_source, provenance=args.provenance, extra_values=custom_values(args.protect_file), allow_profile=load_allow_profile(args.allow_profile))
    if args.scope_note:
        result["scope_note"] = args.scope_note
    rendered = mail_brief(result) if args.mail_brief else json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
