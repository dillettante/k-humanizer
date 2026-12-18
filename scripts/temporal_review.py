"""Compare visible time relationships, never determine legal deadlines.

Inputs are already masked sentence rows. Only labels from fixed vocabularies
may be used in the short review, which does not reproduce message text.
"""
from __future__ import annotations

import re
from collections import Counter


ORIGIN = "기산 기준"
ORDER = "작업 순서"
WEEK = "요일별 업무"
LABELS = {ORIGIN, ORDER, WEEK}

# A date is not just a number. Keep the event and any offset together.
_EVENTS = {
    "설치를 마친": r"설치(?:가|를)?[ \t]*(?:완료[된한]|마친|끝난)",
    "보완 서류를 접수한": r"(?:서류[ \t]*)?보완(?:[ \t]*서류)?(?:이|가|를)?[ \t]*접수[된한]",
    "최초 신청서를 접수한": r"최초[ \t]*신청서(?:가|를)?[ \t]*접수[된한]",
    "게시한": r"게시(?:한|된)?",
    "확정한": r"확정(?:한|된)?",
    "출고한": r"출고(?:한|된)?",
    "작성한": r"작성(?:한|된)?",
    "지급한": r"지급(?:한|된)?|납부(?:한)?|치른",
    "검수한": r"검수(?:한|된)?",
    "송달받은": r"송달[ \t]*받은",
    "받은": r"인도[ \t]*받은|전달[ \t]*받은|수령(?:한|하신)?|수신(?:한|하신)?|받으신|받은",
    "보낸": r"발송(?:한|하신)?|송부(?:한|하신)?|보내신|보낸|부친|발신(?:한)?",
    "도달한": r"도달(?:한|된)?|도착(?:한|된)?",
    "접수한": r"접수(?:한|된)?",
    "송달한": r"송달(?:한|된)?",
    "통지한": r"통지(?:한|된)?",
    "교부한": r"교부(?:한|된)?",
    "발급한": r"발급(?:한|된)?",
    "제출한": r"제출(?:한|된)?",
    "체결한": r"체결(?:한|된)?",
    "승인한": r"승인(?:한|된)?",
}
_ORIGIN = re.compile(
    "(?P<event>" + "|".join(_EVENTS.values()) + ")"
    r"[ \t]*(?:(?P<day>당일|날짜|날|일|때|시점)(?:의)?[ \t]*)?"
    r"(?P<offset>(?:그[ \t]*)?다음[ \t]*(?:영업일|날|일)|익일|이튿날)?"
    r"(?P<link>[ \t]*(?:로?부터|이후|기준|[을를][ \t]*(?:기준|기산|시작으로(?:[ \t]*하여)?)|에[ \t]*기산))?"
)
_EVENT_RX = [(label, re.compile(pattern)) for label, pattern in _EVENTS.items()]


def _origins(text):
    for m in _ORIGIN.finditer(text):
        # An isolated verb does not define the start of a period.
        if not (m["day"] or m["offset"] or m["link"]):
            continue
        if not m["link"] and not m["offset"] and re.match(r"[가-힣]", text[m.end():]) and not re.match(
                r"의|[은는을를이만에와과도]|(?:으)?로|까지|입니다|입니다만|부터", text[m.end():]):
            continue
        event = next(label for label, rx in _EVENT_RX if rx.fullmatch(m["event"]))
        offset = m["offset"] or ""
        day = "때" if m["day"] in {"때", "시점"} else "날"
        if offset:
            day = "다음 영업일" if "영업" in offset else "다음 날"
        yield m, event + " " + day


# Read the nearest actions on either side of a directional connective.
# "A 전 B" has the same order as "B 후 A".
_ACTIONS = {
    "이동": r"옮긴|옮깁|옮기|이동",
    "메일": r"(?:이?메일|전자우편)(?:을|로)?(?:[ \t]*(?:발송|송부|전송|보내|보낸|보냅|드리|드린))?",
    "통화": r"통화|전화(?:를)?(?:[ \t]*(?:걸|드리|한|건))?",
    "발송": r"발송|송부|전송|보낸|보냅|보내",
    "수령": r"수령|수신|받은|받고|받습",
}
_STEPS = ("회의", "협의", "협상", "검토", "승인", "결재", "결제", "확인", "작성", "서명", "날인",
          "검수", "납품", "제출", "접수", "공유", "촬영", "편집", "녹음", "발급", "신청", "입금",
          "지급", "송금", "지출", "회람", "배포", "공고", "공증", "등록", "보고", "통지", "공지",
          "방문", "예약", "인쇄", "발주", "출고", "배송", "회신", "정산", "발행", "첨부", "연락",
          "상담", "공개", "계약", "체결", "제작", "교정", "제본", "스캔", "전달", "보관", "폐기",
          "안내", "회수", "포장", "검사", "확정", "재부팅", "시작", "점검", "정리", "설치",
          "교체", "취합", "완성", "교열", "기록", "배치", "통보", "가공", "운송",
          "반납", "반환", "취소", "이체", "반송", "해지", "입고", "보완", "승낙", "정지", "해제")
_ACTION = re.compile("|".join(f"(?P<{k}>{v})" for k, v in _ACTIONS.items())
                     + r"|(?<![가-힣])(?:" + "|".join(_STEPS) + r")(?!서|증|인|자|팀|처|용|일|금)")
_REL = re.compile(
    r"(?<![가-힣])(?P<before>직전|이전|전|앞서)(?=에|[ \t,]|$)|"
    r"(?<![가-힣])(?:직후|이후|뒤|후|그[ \t]*다음|그[ \t]*후|다음|이어)(?=에|[ \t,]|$)"
    r"|끝나면[ \t]*(?:곧바로|바로|즉시)|고[ \t]*(?:나서|난[ \t]*뒤)|(?<![가-힣])그[ \t]*뒤"
)
_FIRST = re.compile(r"(?:먼저|우선|첫째|첫[ \t]*번째)(?:로)?(?:[ \t]*,[ \t]*|[ \t]+|$)")
_NEXT = re.compile(r"(?:(?:그[ \t]*(?:다음|뒤|후)|이후)(?:에)?|다음으로|이어(?:서)?|둘째|두[ \t]*번째(?:로)?)"
                   r"(?:[ \t]*,[ \t]*|[ \t]+|$)")


def _sequence(text):
    steps = list(_ACTION.finditer(text))
    for a, b in zip(steps, steps[1:]):
        if a[0] == b[0] or b.start() - a.end() > 64:
            continue
        link = text[a.end():b.start()]
        marker = _REL.search(link) or _FIRST.search(link)
        if not marker and not _FIRST.search(text[max(0, a.start()-10):a.start()]):
            continue
        x, y = a.lastgroup or a[0], b.lastgroup or b[0]
        if x == y:
            continue
        if marker and marker.re is _REL and marker["before"]:
            x, y = y, x
        yield x, y


_DAY = r"[월화수목금토일]요일"
_WEEKDAY = re.compile(_DAY + r"|공휴일|주말")
_CLOSED = re.compile(r"휴무|휴점|휴관|휴업|휴진|쉽니|쉬[고는며어겠지]|닫[고는습으며]|열지[ \t]*않")
_OPEN = re.compile(r"영업|운영|근무|개관|개점|진료|엽니|열[고어며지]|문을[ \t]*열")
_SERVICE = re.compile(r"(?:온라인|방문|우편|현장|인터넷)[ \t]*접수|전화[ \t]*상담|야간[ \t]*당직|"
                      r"운행|소독|보수|개방|접수|수령|제출|상담|발송|출고|배송|배달|방문|신청|처리|회신|지급|검토|예약|수업|발급|교부|점검|정리")
_NEGATIVE = re.compile(r"불가|불가능|중단|금지|지[ \t]*(?:않|못)|안[ \t]+(?:합|열|받|하)|없[습어는]")
_JOIN = {"", "과", "와", "및", "·", "/"}


def _week(text):
    days = list(_WEEKDAY.finditer(text))
    pending = []
    previous = None
    for i, day in enumerate(days):
        end = days[i+1].start() if i+1 < len(days) else len(text)
        part = text[day.end():end].strip(" \t,:，")
        pending.extend(("토요일", "일요일") if day[0] == "주말" else (day[0],))
        if i+1 < len(days) and part in _JOIN:
            continue
        if i+1 < len(days) and part in {"부터", "~", "∼"}:
            pending[-1] += "부터 "
            continue
        if len(pending) > 1 and pending[-2].endswith("부터 "):
            pending[-2:] = [pending[-2] + pending[-1] + "까지"]
        # A negative in a later clause need not qualify the first service.
        clause = re.split(r"[,;]|지만|하며|하고[ \t]+|는데[ \t]+", part, maxsplit=1)[0]
        negative = bool(_NEGATIVE.search(clause))
        service = _SERVICE.search(clause)
        if service:
            previous = re.sub(r"[ \t]+", " ", service[0])
            state = previous + (" 불가" if negative else "")
        elif _CLOSED.search(clause):
            inverted = re.search(
                r"(?:쉬|닫|(?:휴무|휴점|휴업|휴관|휴진)(?:하)?)지[ \t]*않|"
                r"(?:휴무|휴점|휴업|휴관|휴진)(?:일)?[이가][ \t]*아(?:니|닙)|"
                r"(?<![가-힣])안[ \t]+(?:쉽|쉬|닫|휴무|휴점|휴업|휴관|휴진)", clause)
            state = "운영" if inverted else "휴무"
            previous = None
        elif _OPEN.search(clause):
            state = "휴무" if negative else "운영"
            previous = None
        elif previous and re.match(r"^(?:에만|에는|엔|은|도|에도|에)?[ \t]*(?:받|합니|하지|가능|불가)", clause):
            state = previous + (" 불가" if negative else "")
        else:
            state = None
            previous = None
        if state:
            for d in pending:
                yield d + " " + state
        pending.clear()


def _paired_steps(a, b):
    return _FIRST.match(a) or _NEXT.match(b)


def connected_steps(rows):
    """Only the interior links of a multi-step passage resist realignment."""
    connected = set()
    for i, (a, b) in enumerate(zip(rows, rows[1:])):
        if _paired_steps(a["text"], b["text"]):
            connected.update((i, i + 1))
    return connected


# Internal keys are never printed. They allow unknown activities to be
# compared without echoing customer text or expanding a list of trades.
_BOUNDARY = re.compile(
    r"(?P<before>[ \t]+(?:직전|이전|전)(?:에)?[ \t]+|[에][ \t]+앞서[ \t]+)|"
    r"[ \t]+(?:직후|이후|뒤|후|다음)(?:에)?[ \t]+|고[ \t]+나서[ \t]+|자마자[ \t]+"
)
_ENDING = re.compile(r"(?:하기|한|합니다|하며|하고|하|해[ \t]*주세요|하겠습니다|"
                     r"습니다|기|된|(?:을|를)[ \t]*(?:마친|끝낸|한))$")


def _step_text(value):
    value = value.strip(" \t,.!?")
    marker = _FIRST.match(value) or _NEXT.match(value)
    if marker:
        value = value[marker.end():]
    # Restore the common ㄹ that drops before the formal ending.
    value = re.sub(r"(?<![가-힣])엽니다$", "열", value)
    value = re.sub(r"(?<![가-힣])답니다$", "달", value)
    value = re.sub(r"만듭니다$", "만들", value)
    value = _ENDING.sub("", value)
    # Remove final ㅂ from polite endings, e.g. 붙입니다 → 붙이.
    if len(value) >= 3 and value.endswith("니다"):
        last = ord(value[-3])
        if 0xAC00 <= last <= 0xD7A3 and (last - 0xAC00) % 28 == 17:
            value = value[:-3] + chr(last - 17)
    return re.sub(r"\s+", " ", value).strip()


_AMOUNT_TIME = (r"(?:[0-9]+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)[ \t]*"
                r"(?:영업일|주일|개월|시간|일|주|달|년|분|초)")
_RELATIVE = re.compile(r"^(?P<duration>" + _AMOUNT_TIME + r")[ \t]*(?P<side>이?전|이?후|뒤)(?:에)?[ \t]*,[ \t]*")


def _relative_pairs(rows):
    for row in rows:
        m = _RELATIVE.match(row["text"])
        if m:
            yield "".join(m["duration"].split()), ("전" if m["side"].endswith("전") else "후")


def _ordered_clauses(rows):
    for row in rows:
        text = row["text"]
        # A date prefix is not the first action. Keep its comma as a
        # boundary if another step follows, including "3일 후, A하고 나서, B".
        prefix = _RELATIVE.match(text) or re.match(
            r"^(?:그[ \t]*(?:뒤|후|다음)|이후|이전)(?:에)?[ \t]*,[ \t]*", text)
        if prefix:
            text = text[prefix.end():]
        # Keep punctuation following a temporal connective inside the pair.
        text = re.sub(r"(고[ \t]+나서|자마자|(?<![가-힣])(?:(?:직|이)?[전후](?:에)?|뒤에?|다음에?|앞서))"
                      r"[ \t]*,[ \t]*",
                      r"\1 ", text)
        for clause in re.split(r"[,;]", text):
            refs = list(_BOUNDARY.finditer(clause))
            if len(refs) != 1:
                continue
            ref = refs[0]
            a, b = _step_text(clause[:ref.start()]), _step_text(clause[ref.end():])
            if a and b and a != b:
                yield (b, a) if ref["before"] else (a, b)
    for first, second in zip(rows, rows[1:]):
        x, y = first["text"], second["text"]
        if _paired_steps(x, y):
            yield _step_text(x), _step_text(y)


def _same_order_sentence(a, b):
    # A match in one clause is never a reason to silence a neighbouring one.
    if re.search(r"[,;]", a+b) or any(len(list(_BOUNDARY.finditer(s))) != 1 for s in (a, b)):
        return False
    x, y = (list(_ordered_clauses([{"text": s}])) for s in (a, b))
    return bool(x) and x == y


_PERIOD = re.compile(
    r"(?P<event>[가-힣]{2,24}(?:[ \t]+(?:끝난|마친|완료된|완료한|시작된))?)"
    r"(?:[ \t]+(?P<day>당일|날)|(?P<suffix>일))(?:의)?[ \t]*"
    r"(?P<offset>다음[ \t]*(?:영업일|날|일)|익일|이튿날)?[ \t]*(?P<link>로?부터|을[ \t]*시작으로|을?[ \t]*기준|이후)"
)


def _other_periods(text):
    """Only normalise the same spans that supplied the generic date clues."""
    known = [(m.start(), m.end()) for m, _ in _origins(text)]
    for m in _PERIOD.finditer(text):
        if any(m.start() < end and m.end() > start for start, end in known):
            continue
        offset = m["offset"] or ""
        day = "다음 영업일" if "영업" in offset else ("다음 날" if offset else "당일")
        link = m["link"]
        if link == "로부터" or "시작으로" in link:
            link = "부터"
        yield m, day, link


def _period_text(text):
    for m, day, link in reversed(list(_other_periods(text))):
        text = text[:m.start()] + m["event"] + " " + day + link + text[m.end():]
    return text


def _generic_origins(row):
    for m, day, _ in _other_periods(row["text"]):
        yield m["event"], day


def _period_links(rows):
    # Pair each marker with its own triggering event and offset. Ordering a
    # paragraph differently must not change the association. The unlisted
    # names in the keys stay local; only the marker is safe to display.
    for row in rows:
        text = row["text"]
        links = [(("known", label), m["link"]) for m, label in _origins(text)]
        links.extend((("other", m["event"], day), link)
                     for m, day, link in _other_periods(text))
        for event, token in links:
            if not token:
                continue
            if "부터" in token or "시작으로" in token:
                yield event, "부터"
            elif "기준" in token:
                yield event, "기준"
            elif "이후" in token:
                yield event, "이후"


def _date_assignments(rows):
    # Internal only. Keep the action with its date even where both dates
    # have the same suffix. Ignore incomplete and ambiguous clauses.
    for row in rows:
        for text in re.split(r"[,;]", row["text"]):
            spans = [(m.end(), ("known", label)) for m, label in _origins(text) if m["link"]]
            spans.extend((m.end(), ("other", m["event"], day)) for m, day, _ in _other_periods(text))
            if len(spans) == 1:
                end, event = spans[0]
                action = _step_text(text[end:])
                if action:
                    yield event, action


_COUNT = re.compile(r"(?:[0-9]+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)[ \t]*(?:회|번)(?:씩)?(?=$|[ \t을를])")


def _shared_counts(rows):
    """Exact date/count clauses with a single shared predicate at the end."""
    if len(rows) != 1:
        return None
    parts = re.split(r"([,;])", rows[0]["text"])
    if len(parts) < 3:
        return None
    items, monthly, prefixes = [], [], []
    for i in range(0, len(parts), 2):
        clause = parts[i].strip()
        markers = [m for m, _ in _origins(clause) if m["link"]]
        markers.extend(m for m, _, _ in _other_periods(clause))
        if len(markers) != 1:
            return None
        marker = markers[0]
        prefix = clause[:marker.start()].strip()
        if prefix and not re.search(r"(?:^|\s)매월$", prefix):
            return None
        monthly.append(bool(prefix))
        prefixes.append(prefix.removesuffix("매월").rstrip())
        date = marker[0]
        rest = clause[marker.end():].lstrip()
        count = _COUNT.match(rest)
        if not count:
            return None
        items.append((date, count[0]))
        predicate = rest[count.end():]
        if predicate or i == len(parts)-1:
            # Match the complete common ending, including later clauses.
            # Nothing after this predicate may be moved or normalised.
            if len(items) < 2:
                return None
            return items, monthly, prefixes, parts[1:i:2], predicate + "".join(parts[i+1:])
    return None


# A space after "전자" often begins a compound ("전자 문서"). The
# other pronouns and ordinals can modify the work itself ("첫 번째 점검").
_ORDINAL = r"(?:첫째|둘째|셋째|(?:첫|두|세|네|[0-9]+)\s*번째)"
_DATE_NOUN = (r"(?:날|영업일|근무일|거래일|평일|주말|공휴일|[월화수목금토일]요일|"
              r"주|달|해|분기|연도|시점|시간|오전|오후)(?=$|[ \t,.;!?]|[에이은는을를의만도가와과엔]|부터|까지|(?:으)?로)")
_POS_END = r"(?=$|[ \t,.;!?]|[만도을를은는이가에와과의엔]|부터|까지|(?:으)?로|중)"
_POSITION = re.compile(
    r"(?<![가-힣])(?:전자(?=$|[,.;!?]|[만도을를은는이가에와과의]|부터|까지|로|중"
    r"|\s+(?:및|또는|중|대신))"
    r"|후자" + _POS_END +
    r"|(?:마지막(?!(?:에(?:는|도)?|엔)(?=[\s,.;!?]|$)|으로)|" + _ORDINAL + r")(?!\s+" + _DATE_NOUN + r")" + _POS_END +
    r"|[앞뒤]의\s+점검" + _POS_END +
    r"|(?:[앞뒤]의?\s*|마지막|" + _ORDINAL + r")(?:항목|것|쪽|경우|대상|사안|건|일정)" + _POS_END + r")")
# Restrict an instruction to follow the list to the shared predicate.
# An unrelated sorting instruction in a subsequent clause is not enough.
_IN_LIST_ORDER = re.compile(
    r"^[을를]?\s*(?:(?:반드시|각각)\s+)?"
    r"(?:(?:위|이|그|적힌|나열한|나열된|기재된|기재한|명시한|명시된)\s+)?"
    r"(?:순서대로|차례대로|차례로)(?:만)?(?=$|[\s,.;!?])")


def _count_groups(items, separators):
    groups = [[]]
    for i, item in enumerate(items):
        if i and separators[i-1] == ";":
            groups.append([])
        groups[-1].append(item)
    return [sorted(group) for group in groups]


def _count_reordering(left, right):
    """None if not the same list. Empty only for an unambiguous permutation."""
    before, after = _shared_counts(left), _shared_counts(right)
    if not before or not after:
        return None
    a, monthly, prefix, separators, tail = before
    b, frequency, other, delimiters, ending = after
    if sorted(a) != sorted(b) or separators != delimiters or tail != ending:
        return None
    concerns = []
    if monthly != frequency or (a != b and len(set(monthly)) > 1):
        concerns.append("‘매월’이 어느 항목에 걸리는지 확인합니다. 항목 순서를 바꿔도 매월 해야 하는 일은 같아야 합니다.")
    if a != b and _IN_LIST_ORDER.match(tail):
        concerns.append("나열한 순서대로 하기로 했다면 항목을 옮길 때 일의 순서도 달라집니다. 원문과 대조합니다.")
    if a != b and _POSITION.search(tail):
        concerns.append("앞의 항목을 순서로 가리킨 말이 있습니다. 순서를 바꾼 뒤에도 같은 항목을 뜻하는지 대조합니다.")
    if len(set(separators)) > 1 and _count_groups(a, separators) != _count_groups(b, separators):
        concerns.append("구분 기호를 기준으로 묶은 항목이 달라졌습니다. 각 기준일에 어느 조건이 적용되는지 대조합니다.")
    # Changing the introduction alone does not alter frequency. Check
    # every order-dependent condition before falling back to other clues.
    if not concerns and prefix != other:
        return None
    if not concerns and a != b and any(x not in {"", "앞으로", "향후"} for x in prefix):
        # A leading party or condition can qualify one item. In that
        # case do not assume that reordering the amounts is harmless.
        return None
    return concerns


def same_dated_counts(left, right):
    """Only the display order of complete date/count pairs has changed."""
    return _count_reordering(left, right) == []


def _swapped_assignments(a, b):
    return (len(a) > 1 and a != b
            and Counter(k for k, _ in a) == Counter(k for k, _ in b)
            and Counter(v for _, v in a) == Counter(v for _, v in b))


def _direction_reversed(left, right):
    old, new = (Counter(_ordered_clauses(rows)) for rows in (left, right))
    extra = new-old
    return any(extra[y, x] for x, y in old-new)


def _facts(rows):
    origins, orders, weekdays = [], [], []
    for row in rows:
        text = row["text"]
        origins.extend(label for _, label in _origins(text))
        weekdays.extend(_week(text))
        orders.extend(_sequence(text))
    for first, second in zip(rows, rows[1:]):
        a, b = first["text"], second["text"]
        # Cross sentence boundaries only for explicit sequencing.
        if not _paired_steps(a, b):
            continue
        x, y = list(_ACTION.finditer(a)), _ACTION.search(b)
        if x and y:
            orders.append((x[-1].lastgroup or x[-1][0], y.lastgroup or y[0]))
    return {ORIGIN: sorted(origins), ORDER: sorted(orders), WEEK: sorted(weekdays, key=lambda s: ("월화수목금토일공".index(s[0]), s))}


def _hint(key, a, b):
    if len(a) == len(b) == 1:
        if key == ORIGIN:
            return (f"기간의 기준이 ‘{a[0]}’에서 ‘{b[0]}’로 바뀌었는지 봅니다. "
                    "기간을 세는 첫날이 달라질 수 있으므로 원문의 기준을 살립니다.")
        if key == ORDER:
            return (f"두 작업의 순서가 원문에서는 ‘{a[0]}’, 수정안에서는 ‘{b[0]}’입니다. "
                    "먼저 할 일과 그 뒤에 할 일을 원문 순서로 둡니다.")
    if key == WEEK:
        if a and b and len(a) <= 3 and len(b) <= 3:
            return (f"원문은 ‘{', '.join(a)}’, 수정안은 ‘{', '.join(b)}’입니다. "
                    "요일과 그날 할 일을 원문에 맞춥니다.")
        return "요일마다 운영 여부와 업무를 대조합니다. 원문의 요일과 그날 할 일을 한 쌍씩 옮깁니다."
    if key == ORDER:
        return "두 일을 어느 순서로 하기로 했는지 확인합니다. 먼저 할 일과 그 뒤의 일을 원문 순서로 둡니다."
    return "기간을 세는 기준이 되는 사건과 당일·다음 날의 구분을 원문대로 남깁니다."


def _origin_text(text):
    """Compare the rest of a sentence literally before ignoring a synonym."""
    for hit, label in reversed(list(_origins(text))):
        suffix = (hit["link"] or "").strip()
        if suffix == "로부터" or "시작으로" in suffix:
            suffix = "부터"
        text = text[:hit.start()] + label + suffix + text[hit.end():]
    return text


def _day_clauses(text):
    # Preserve restrictions and times; replace only complete equivalent endings.
    chunks = re.split(r"(?=[월화수목금토일]요일|주말|공휴일)", text)
    for chunk in chunks:
        phrase = chunk.strip(" \t,;.")
        phrase = re.sub(r"(?:하고|합니다|입니다)$", "", phrase).strip()
        phrase = re.sub(r"^(?P<d>[월화수목금토일]요일)(?:은|에는) (?:정기 )?(?:휴무|문을 열지 않습니다)$",
                        r"\g<d> 휴무", phrase)
        yield re.sub(r"(?:열고|엽니다)$", "열다", phrase)


def _order_text(text):
    return re.sub(r"[이가] 끝나면 (?:곧바로|바로|즉시)|[을를] 마친 직후", " 직후", text)


def _ignore_rephrasing(left, right, key, changes):
    if len(left) != 1 or len(right) != 1:
        return
    a, b = left[0]["text"], right[0]["text"]
    if key == ORIGIN and _origin_text(a) == _origin_text(b):
        for name in ("행위", "선후 대상", "시점·선후", "송수신"):
            changes.pop(name, None)
    if key == ORDER:
        equivalent = _same_order_sentence(a, b)
        if _order_text(a) == _order_text(b):
            changes.pop("시점·선후", None)
            changes.pop("조건", None)
        if "시점·선후" in changes and equivalent:
            delta = changes["시점·선후"]
            if set(delta["before"] + delta["after"]) <= {"전에", "후에", "뒤에", "먼저"}:
                changes.pop("시점·선후")
        if "선후 대상" in changes and equivalent:
            objects = r"(?<!\w)([\w·-]+?)(?:을|를|부터)(?=[ \t]+)"
            if sorted(re.findall(objects, a)) == sorted(re.findall(objects, b)):
                changes.pop("선후 대상")
    if key == WEEK and sorted(_day_clauses(a)) == sorted(_day_clauses(b)):
        changes.pop("요일·시점", None)
        changes.pop("부정", None)


def _same_steps_in_more_sentences(left, right, changes):
    # The order can be identical while a prerequisite becomes a second
    # request. Keep that difference visible to the editor.
    if sorted([len(left), len(right)]) != [1, 2]:
        return []
    acts = changes.get("부탁·제안·약속", {})
    if not acts or not set(acts["before"] + acts["after"]) <= {"부탁", "지시"}:
        return []
    if len(acts["before"]) == len(acts["after"]):
        return []
    return ["작업 순서는 같습니다. 시점을 설명하던 일이 별도 부탁으로 바뀌었는지, 두 부탁 중 하나가 빠졌는지 대조합니다."]


def _weekday_change(left, right, changes):
    """Check object changes even if both days are open or both jobs are new."""
    def assignments(rows):
        pairs, joined = [], False
        for row in rows:
            chunks = re.split(r"([월화수목금토일]요일)", row["text"])
            pending = []
            for day, tail in zip(chunks[1::2], chunks[2::2]):
                pending.append(day)
                if tail.strip() in {"과", "와", "및", "·"}:
                    joined = True
                    continue
                task = re.sub(r"^(?:에는|엔|은|에|도|만)?\s*", "", tail)
                task = re.sub(r"(?:합니다|하고|하며|엽니다|열고|열며)$", "", task.strip(" ,.!"))
                task = _step_text(task.removesuffix("고").strip())
                pairs.extend((d, task) for d in pending)
                pending = []
        return sorted(pairs), joined
    (a, group_a), (b, group_b) = assignments(left), assignments(right)
    if len(a) < 2 or [d for d, _ in a] != [d for d, _ in b]:
        return False
    if a != b and sorted(v for _, v in a) == sorted(v for _, v in b):
        return True
    # Separate exclusive sites/classes becoming a shared set, or vice versa.
    def restricted(pairs):
        # A prefix such as "좁지만" or "오전만" must not hide a later set.
        # Keep each segment separate, so that reordering sites never moves
        # the prefix to another item. Compare only within the same day.
        result = []
        for day, label in pairs:
            parts = re.split(r"(?<=\S)만(?=$|[ \t])", label)[:-1]
            if parts:
                groups = []
                for part in parts:
                    items = re.split(r"(?:과|와)[ \t]+|[ \t]+및[ \t]+|[ \t]*·[ \t]*", part.strip())
                    groups.append(tuple(sorted(x.strip() for x in items)))
                result.append((day, tuple(groups)))
        return sorted(result)
    old_sites, new_sites = restricted(a), restricted(b)
    if group_a != group_b and old_sites and new_sites:
        if old_sites != new_sites:
            return True
        # Only reordering of the very same unqualified weekdays. Never
        # dismiss another time (e.g. 오전), or a change of operation.
        dates = changes.get("요일·시점")
        if dates and len(old_sites) == len(a) == len(b):
            days = sorted(day for day, _ in a)
            if sorted(dates["before"]) == sorted(dates["after"]) == days:
                changes.pop("요일·시점")
        # "수·금 오전만" can become two occurrences of the *same* time.
        # Require the common time to be explicit on every expanded day.
        times = changes.get("시간대")
        if times and len(old_sites) == len(a) == len(b):
            values = set(times["before"] + times["after"])
            if len(values) == 1 and all(set(groups[0]) == values for _, groups in old_sites):
                if all(len(times[side]) == (1 if joined else len(a))
                       for side, joined in (("before", group_a), ("after", group_b))):
                    changes.pop("시간대")
    return len(old_sites) != len(new_sites) and (
        any(re.search(r"함께|같이|동시", v) for _, v in a+b)
        or group_a or group_b)


def compare_time(left, right, changes):
    """Return fixed-vocabulary questions. Never quote arbitrary source text."""
    old, new = _facts(left), _facts(right)
    # Compare weekend and dispatch synonyms only with identical surroundings.
    if len(left) == len(right) == 1:
        def normalize(text):
            text = re.sub(r"토요일과[ \t]*일요일|일요일과[ \t]*토요일", "주말", text)
            text = re.sub(r"([가-힣]+)(?:을|를) (운영|발송|배송|접수|보내)", r"\1 \2", text)
            text = re.sub(r"(운영|배송|접수|발송)(?:을|를) 쉽니다", r"\1하지 않습니다", text)
            return re.sub(r"발송을 진행하지|발송하지|보내지", "발송하지", text)
        if normalize(left[0]["text"]) == normalize(right[0]["text"]) and (old[WEEK] or new[WEEK]):
            for name in ("요일·시점", "행위", "나열 방식", "부정"):
                changes.pop(name, None)
            return []
    questions = []
    if old[ORIGIN] == new[ORIGIN]:
        x, y = (sorted(event for row in rows for event in _generic_origins(row)) for rows in (left, right))
        if x and y and x != y:
            changes[ORIGIN] = {"before": [d for _, d in x], "after": [d for _, d in y]}
            if [d for _, d in x] == [d for _, d in y]:
                questions.append("기간이 시작되는 사건을 바꿨는지 봅니다. 원문이 기준으로 삼은 일을 그대로 적습니다.")
            else:
                questions.append(_hint(ORIGIN, [], []))
        elif x and x == y and len(left) == len(right) == 1:
            if _period_text(left[0]["text"]) == _period_text(right[0]["text"]):
                for name in ("선후 대상", "시점·선후"):
                    changes.pop(name, None)
    for key in (ORIGIN, ORDER, WEEK):
        a, b = old[key], new[key]
        if not a and not b:
            continue
        if a == b:
            _ignore_rephrasing(left, right, key, changes)
            if key == ORDER:
                questions.extend(_same_steps_in_more_sentences(left, right, changes))
            continue
        if key == ORDER:
            extra = Counter(b) - Counter(a)
            if not any(extra[y, x] for x, y in Counter(a) - Counter(b)):
                continue
            a, b = ([" → ".join(item) for item in group] for group in (a, b))
        if key == WEEK and not (a and b):
            continue
        removed, added = list((Counter(a)-Counter(b)).elements()), list((Counter(b)-Counter(a)).elements())
        changes[key] = {"before": a, "after": b}
        questions.append(_hint(key, removed, added))
    if ORIGIN not in changes:
        # Even for the same event the instruction may now refer to a
        # different point in time. Do not decide whether a day is included.
        links_a, links_b = (sorted(_period_links(rows)) for rows in (left, right))
        if links_a and len(links_a) == len(links_b) and links_a != links_b:
            changes[ORIGIN] = {"before": [label for _, label in links_a],
                               "after": [label for _, label in links_b]}
            questions.append("‘부터’, ‘기준’, ‘이후’ 중 원문에서 쓴 표현을 확인합니다. 기간의 첫날을 임의로 바꾸지 않습니다.")
        elif len(links_a) > 1:
            concerns = _count_reordering(left, right)
            if concerns:
                changes[ORIGIN] = {"before": ["기준일별 조건"], "after": ["적용 범위 확인"]}
                questions.extend(concerns)
            elif concerns == []:
                # Only whole, unqualified date/count pairs moved.
                changes.pop("값·기한", None)
            elif _swapped_assignments(sorted(_date_assignments(left)), sorted(_date_assignments(right))):
                changes[ORIGIN] = {"before": ["사건별 업무"], "after": ["배치 변경"]}
                questions.append("두 업무에 붙은 기간의 기준이 서로 바뀌었는지 확인합니다. 원문에서 각 일을 언제부터 하기로 했는지 봅니다.")
    old_when, new_when = (sorted(_relative_pairs(rows)) for rows in (left, right))
    if (old_when and old_when != new_when
            and [d for d, _ in old_when] == [d for d, _ in new_when]):
        timing = changes.setdefault("시점·선후", {"before": [], "after": []})
        timing["before"].extend(side for _, side in old_when)
        timing["after"].extend(side for _, side in new_when)
        questions.append("같은 기간이라도 기준 시점 전인지 후인지에 따라 시기가 달라집니다. 원문에서 정한 때를 확인합니다.")
    if ORDER not in changes and _direction_reversed(left, right):
        changes[ORDER] = {"before": ["두 작업"], "after": ["역순"]}
        questions.append("두 일의 순서가 달라졌는지 대조합니다. 원문에서 먼저 하기로 한 일을 확인합니다.")
    if WEEK not in changes and _weekday_change(left, right, changes):
        changes[WEEK] = {"before": ["요일별 범위"], "after": ["배치 변경"]}
        questions.append("요일에 따라 달라지는 업무나 장소를 원문에 맞춥니다. 어느 날에만 해당하는 일인지도 봅니다.")
    return questions
