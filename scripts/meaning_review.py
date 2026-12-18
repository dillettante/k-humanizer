"""Paired reading aids for an editor. Never decide whether a claim is true."""

from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
import re

from protected_spans import protected_spans
from temporal_review import LABELS as TIME_LABELS, compare_time, connected_steps, same_dated_counts
from scan_style import MAIL_PROHIBITION, QUESTION_SKIP, mail_view, mask_preserving_offsets, non_prose_mask


# These are visible clues, not a Korean parser. In particular a topic is not
# necessarily the actor. Keep its sentence attached for the reviewer.
CUES = {
    "의사 표시": r"(?<![가-힣])(?:(?:비|부|미)[ \t]*)?(?:동의|찬성|승낙|수락)(?:합니다|드립니다|했습니다|입니다|하겠습니다)|"
                r"(?:이견|다른\s*의견|이의|별다른\s*말씀)(?:이|은)?\s*없|반대합니다",
    "파일 형식": r"(?i:(?<![A-Za-z0-9])(?:PDF|HWPX?|DOCX?|XLSX?|PPTX?|CSV|TXT|PNG|JPE?G|ZIP)(?![A-Za-z0-9]))",
    "전달 대상": r"(?:대외|내부|외부|사내|개별|전체)\s*(?:협의|설명|사용|활용|발표|공유|전달|회람|배포|참고|검토|공개|열람|용)|비공개|공유\s*금지",
    "문서·위치": r"초안|(?<![가-힣])시안(?!화|계|산|[을이]?\s*검출)|체결본|최종안|개정안|발송본|검토본|원안|첨부본|앞표지|뒤표지|본문|별첨|서명란|"
                r"신청서|신고서|확인서|검토서|보고서|의견서|제안서|답변서|준비서면|백서|계약서|합의서|청구서|위임장|성적서|증명서|보정서|별지|붙임",
    "근거·재량": r"임의로|재량(?:으로|에)|(?:말씀|지시|요청|협의|합의)(?:해)?\s*(?:주신|하신|한|된)?\s*대로",
    "판본": r"(?:새|기존|이전|종전|지난번|최신|교체한|수정한|수정된|변경된|바뀐|직전|초기)\s*(?:파일|첨부|서류|자료|도면|문안|원고|문서|버전|초안|계약서)",
    "병렬 조건": r"(?<![가-힣])(?:또는|혹은|각각|공동으로|함께|동시에|번갈아)(?![가-힣])|(?:둘|양쪽)\s*(?:다|모두|중)|(?<=[가-힣])거나(?=$|[ ,.]|는)|양자택일",
    "나열 방식": r"(?:[월화수목금토일]요일|이메일|문자|우편|방문|전화|팩스|사본|원본)(?:이나|나|과|와|또는)(?=[ \t])",
    "한글 수량": r"(?<![가-힣])(?:(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)[ \t]*(?:개|명|가지|건|곳|번|부|통|장|대|시간|분|박|달|차례|쪽|권|회|줄|페이지)(?:[ \t]*(?:가량|정도|쯤))?"
                r"|(?:하나|둘|셋|넷)(?=[ \t]+(?:골라|고르|선택|정해|보내|제출|부탁)))(?=$|[ \t,.]|씩|만|을|를|도|입니다|으로|로|이야|이에요|예요|에|간|은|는|이|가|동안|부터|까지)",
    "비용 범위": r"(?:가격|요금|금액|비용|견적)(?:에|에는)[ \t]+[가-힣]{1,12}(?:이|가|도|는|를|을)[ \t]*(?:들어|포함|빠지|빠져)"
                r"|(?:[가-힣]{1,10}(?:비|료)|운임|세금|부가세)(?:이|가|은|는|를|을)?[ \t]*(?:따로|별도|별개|포함|제외)",
    "중단·철회": r"중단(?:했|합|하|한|된)|멈추(?:었|겠|고)|멈췄|정지했|잠정[ \t]*보류|마무리(?:했|됐|합|하)|"
                r"거두어들[이였]|거둬들[이였입]|철회(?:합|하|했|됐|된)|취소(?:합|하|했|됐|된)|취하(?:합|하|했|됐|된)",
    "수신 범위": r"(?<![가-힣])(?:제게|저에게|저희에게|[가-힣A-Za-z]{1,10}[ \t]*님께(?!서)|"
                r"[가-힣A-Za-z]{1,10}에게|(?:전체|개별)\s*(?:회신|회람)|"
                r"[가-힣A-Za-z]{1,10}(?:팀|부서|공장|센터|지점|본부|지사)(?:에(?!서)|으로|로)|본사(?:에(?!서)|로))(?:만|도)?",
    "한정": r"(?:신청서|신고서|보고서|계약서|제안서|증명서|보정서|확인서|위임장|장부|합의서|의견서|청구서|명세서|영수증|증빙|목록|내역|"
            r"협의|열람|참조|참고|내부|외부|부서|검토|설명|사내|회의|용도)(?:에|으로|로)?만(?=$|[ \t,.;:!?)\]】]|을|이|으로)"
            r"|(?:문안|초안|의견|사본|원본|명세|자료|수정본|표지|내용|이력|항목|부분|변경점|안건|쪽|사람|여부|것|내용물|내역|요지|요청|수정|보완|회람|검토|참고|확인|점)만(?=$|[ \t.,?!]|을|이|으로|이라도)"
            r"|(?:경우|때)에?(?:만|도)|(?:것|항목|자료|문안|시안|초안|사본|원본|의견|수정본)부터|(?<![가-힣])(?:전부|일부|모두)(?=$|[ \t.,?!]|를|만|는|가|에|도|의)|포함|제외",
    "자료 구분": r"(?:최신|수정|변경|서명|정정|최종|날인|수령|제출|검토|회람|기존|첨부|원|사|정|등)본(?=$|으로|[로의은는이가을를만과도에\s.,!?)])",
    "시간대": r"(?<![가-힣])(?:오전|오후|새벽|정오|자정|저녁)(?=$|[\s.,\d~)]|으로|부터|까지|에|이|만|중|도|쯤|경|로|은|나|와)",
    "기준 유지": r"동일(?=하|한|합|해|할|$|[\s),.])|같게|같은\s*(?:규격|조건|사양)|다르게|달라(?:졌|짐|진|지|져|질)|"
                 r"그대로|(?:규격|수량|사양|단가|쪽수|날짜|금액|일정)(?:의|을|를|에)?\s*(?:변경|유지|동결)",
    "요일·시점": r"(?:[월화수목금토일]요일|주말|(?:이번|다음|지난)[ \t]*주(?=$|[ \t,.]|부터|까지|에|중|는|말|로|내))"
                r"(?:[ \t]*(?:부터|까지|전에|이전|이후|중으로|중|내로)(?:만)?)?|(?:오전|오후)[ \t]*(?:부터|까지|전에|이전|이후|중으로|중|내로)(?:만)?",
    "일정 조건": r"가능하면|가능하시다면|가급적|늦어도|목표(?:일|로)|(?:(?:제출|회신|신청|최종)\s*)?기한|마감(?:일|시각)",
    "조건": r"(?:있|없)(?:더라도|어도|으면|다면|을\s*경우)|(?:계시|받으시|받으|되시|되|남으|이루어지|다르)면|맞(?:으면|는\s*경우)|(?:올|갈|할|줄|받을|보낼)\s*수\s*있다면"
            r"|(?:계신|된|받은|주신|하는|하신|다른|해당하는)\s*경우|(?<!저 )(?<!제 )(?<!나 )같은\s*경우"
            r"|(?:신청|회신|확인|동의|승인|제출|접수|전달|발송)하(?:시)?면|(?:서명|입금|납부|검토|합의|허락|동의|승인|결재|요청|도착)(?:하(?:시)?|되|했으|됐으)면"
            r"|(?<![가-힣])(?:[가-힣]{1,14}이(?:라)?면|[가-힣]{1,12}(?:일|인)\s*경우|[가-힣]{1,10}(?:해|하|되)더라도)|(?:라|한|된|했|됐|하신|하셨|받았|보냈)다면|전제(?:로|의|하에|가|를|는|에서|인)|전제조건"
            r"|(?<![가-힣])(?:나|나오|비|생기|열리|끝나|마치|돌아오|알리|정해지|들어오|확보되|정리되|해결되|풀리|닿으|도착하)면(?=$|[ \t,.])"
            r"|(?:승인|결재|결정|허가|허락|동의|확정|결론|결과|답변|회신|통보|입금|자료|서류|공문|요청|연락|소식|문서)(?:이|가|은|는)?[ \t]*(?:있어야|오면|되면|돼야)",
    "금지": MAIL_PROHIBITION,
    "기억·추측": r"기억(?:에|엔|으로|상|이\s*나|하기로)|(?:것|듯)(?:도|만)?\s*같(?:습니다|아(?:서)?|은데|고)",
    "성명·직함": r"(?<![가-힣])[가-힣]{1,4}[ \t]+(?:[가-힣]{1,6}(?:장|사|관|원)|대표|담당|교수|선임|주임|프로|대리|책임|고문)[ \t]*님"
                r"(?:께서는|께서|께|에게|과의|과|이|은|의|도|만)(?:만|도)?(?=[ \t,.)]|$)",
    "담당자": r"(?<!\w)[가-힣]{1,4}[ \t]+(?:팀장|실장|부장|과장|대표|차장|주임|사원|대리|이사|변호사|교수|위원|국장)"
               r"(?:[ \t]*님)?(?=이[ \t,]|가[ \t,]|은[ \t,]|는[ \t,]|께서)",
    "주체": r"(?<![가-힣\w])(?:제(?=가(?:[ \t]|$))|저(?=는(?:[ \t]|$)|[ \t]+같은[ \t]*경우)|당사|귀사|본사|저희|우리|고객|담당자|[가-힣]{1,8}님(?=이|은|께서)|임대인|임차인|대리인|"
            r"매도인|매수인|채무자|채권자|상대방|위원회|회사|은행|법원|원고|피고|발주자|발주처|공급처|수급인|의뢰인|근로자|직원|제\d+자|[A-Z]{1,8}사?|"
            r"[가-힣A-Za-z]{1,12}(?:회사|법인|업체|사))(?=께서|에서|에게|[이가은는의에]|[ \t]|$)",
    "부담 주체": r"(?:보내는|받는|신청한|신청하는|주문한|배송한|이용하는|구입한)[ \t]*(?:쪽|분|사람|측|곳)(?:이[ \t]+직접|이|의|께서|은|에서|가)?[ \t]*(?:부담|지급|결제|정산|내십|냅니|냅니다|냅시다|납부|내야|내기로|내는|냄|낼)",
    "송수신": r"(?:전달|안내|통지|송달|발급|지급|공급|요청|보고)(?:을|를)?[ \t]*(?:받[았으는을지아]|받다|받습|받은|하[지였는겠고며신]|합니|했|해|드[렸리린립릴]|보[내냅낸냈낼])(?=[가-힣 \t,.]|$)",
    "행위": r"중단|정지|취하|재개|폐지|서명|날인|발급|보완|폐기|공유|고치|고쳐|짚어|(?<![가-힣])(?:받은|받는|받았|보낸|보낼|보내(?![ \t]*드린)|보냈)|첨부|회람|착수|진행|참고|수정|작성|발송|수령|수신|도달|접수|동의|"
            r"연장|갱신|체결|해지|지급|반환|청구|추심|확인|제출|회신|통지|약속|해제|보관|입증|검토|승인|거절|신청|취소|철회|배상|공탁",
    "수량 기준": r"(?:실제(?:[ \t]*(?:이용|사용|구매|계약|구독))?|신청|확정|예정|계획|예산|한도|견적|승인|신고|지급|청구|원금)"
                 r"(?:[ \t]*(?:금액|인원수|인원|수량|규모|한도|계획|대상|기준|산출|액|분|량|안|금|수)){0,2}"
                 r"(?:은|는|이|가|상|으로|에)?[ \t]*(?:총[ \t]*)?\d+(?:,\d{3})*(?:\.\d+)?"
                 r"(?:[ \t]*(?:명|건|석|개|부|회|대|시간|[만억]?[ \t]*원))?",
    "시점·선후": r"(?:사전|사후)(?=[ \t]*(?:승인|검토|보고|심사|확인|동의|허가|신청|통지|통보|조치|안내|신고))|현재로서는|현재|지금은|지금|당시|그때|이미|아직|미리|오늘|어제|내일|모레|당일|익일|이튿날|먼저|비로소|"
                r"곧바로|바로|즉시|전부터|이전|이후|다음\s*날|(?<![가-힣])(?:뒤|후|전)에(?:는)?",
    "기간 표현": r"(?<![가-힣])(?:하루|이틀|사흘|나흘|닷새|엿새|이레|여드레|아흐레|열흘|보름|"
               r"(?:한|두|세|네)\s*(?:달|주))(?=$|[\s.,?!]|이내|안에|동안|입니다|[을은는간만이로에후전])",
    "범위·유보": r"범위[ \t]*(?:내|안)(?:에서|에|로)?|(?:가능|합리적|필요|허용|인정)(?:하|한|되는|인)[ \t]*범위|만으로(?:는)?|에\s*한해|한정|뿐|수는\s*(?:있|없)[가-힣]*|"
                r"알았거나\s*알\s*수\s*있[가-힣]*|가능성[이가을은도]?\s*(?:높|낮|크|큽|작)[가-힣]*"
                r"(?:\s*않[가-힣]*)?|(?:단정|판단|인정|배제|보)(?:하기|기)[는도]?\s*어렵[가-힣]*"
                r"(?:\s*않[가-힣]*)?|듯합니다|보입니다|봅니다|추정|단정|예상",
    "표시·확인": r"(?:보이|찾|확인되|확인하|기재되|나타나|작성하|서명하|찍)지(?:는|도)?\s*(?:않|못)[가-힣]*",
    "부정": r"(?<![가-힣])(?:비|부|미)[ \t]*동의|(?<![가-힣])(?:안|못)\s+(?=보내|하|받|쓰|가|내|되|드리|들었)|지(?:는|도)?\s*(?:않|못|아니)[가-힣]*|몰랐[가-힣]*|아닙니다|없을\s*경우|없[가-힣]*|어렵[가-힣]*",
    "의무·권고": r"(?:해|하셔|어|아|여|돼|려|빼|내|서|봐|줘)야\s*(?:[하합할한다되됩겠][가-힣]*)?|의무|필요|"
                 r"권고|권합니다|좋겠습니다|바랍니다|금지|반드시|(?:(?<![가-힣])|(?<=[을할갈볼될릴줄낼]))수(?:는|도)?\s*(?:있|없)[가-힣]*",
    "결정·진행": r"예정|계획|보류|확정|미정|완료|진행 중|결정했|결정하지|예고|예상|생각입니다|끝냈|합의했|약속했",
    "전언·근거": r"(?:다|라|자|냐)는[ \t]*(?:연락|통보|안내|보고|답변|회신|소식|설명|전언|이야기|얘기)(?:을|를|이|가)?(?:[ \t]*들었습니다)?"
                r"|(?:전해\s*|(?<![가-힣]))들었[가-힣]*|전해\s*들[가-힣]*|(?:라|다|냐|자)고\s*(?:하셨|하신|하셔|합니다|했습니다|들었|말씀하)[가-힣]*"
                r"|(?:설명|답변|말씀|전언)에\s*따르(?:면|자면)|주장|전언|증거|기록|설명했[가-힣]*",
}
CUES = {name: re.compile(pattern) for name, pattern in CUES.items()}
HIDDEN = {"user", "quotation", "protected_block", "blockquote", "role_marker", "forwarded", "signature"}
END = re.compile(r"[!?？！。]+(?:\*\*)?|(?<!\d)\.(?:\*\*)?(?=\s|$)")
STRIP = re.compile(r"[\s*_#]+")


# Bind short, visible Korean clauses. All matches are made on masked text.
# Limit the intervening phrase and never infer a remote subject across commas.
_TOPIC_STATE = re.compile(
    r"(?<!\w)(?P<topic>[\w·-]{1,24}?)(?P<particle>은|는|이|가|도|만|을|를)"
    r"(?:[ \t]+(?!\w*(?:은|는|만|을|를|므로|지만|니까|고|면)[ \t])[\w().%/-]{1,20}){0,3}?[ \t]*"
    r"(?<![가-힣])(?P<state>그대로|같습니다|같고|동일|유지|동결|변경|바뀌|바뀐|바꿨|달라|다릅니다|변동|수정|조정|인상|인하|증가|감소)"
)
_DESTINATION = re.compile(
    r"(?<!\w)(?P<who>[\w·-]{1,20}?(?:[ \t]+(?:[가-힣]{1,8}님|님))?)"
    r"(?:에게|한테|께(?!서)|에(?!서)|으로|로)(?:는|도|만)?[ \t]+"
    r"(?:(?:새|종전|기존|최종|수정한|추가)[ \t]+)?(?P<what>[\w·-]{1,30}?)(?:을|를|만|부터)(?=$|[ \t,.])"
)
_COORDINATION = re.compile(r"(?<!\w)([\w·-]{1,28}?)(이나|나|과|와)(?=[ \t]+[\w])")
_LIMITS = re.compile(r"(?<!\w)([\w·-]{1,30}?)(부터|만)(?=$|[ \t,.!?)])")
# For unlisted places compare named pairs, only when the same destinations
# and objects occur in both passages. Include short qualifiers like a floor.
_ROUTE = re.compile(
    r"(?<!\w)((?:[\w·-]{1,12}[ \t]+)?[\w·-]{1,20}?)"
    r"(?:에게|한테|께(?!서)|에(?!서)|으로|로)(?:는|도|만)?[ \t]+([\w·-]{1,30}?)(?:을|를|만|부터)(?=$|[ \t,.])"
)
_OBJECT = re.compile(r"(?<!\w)([\w·-]{1,32}?)(?:은|는|을|를|만|도|가|이)(?=[ \t,]|$)")
_AMOUNT_LABEL = re.compile(
    r"(?<!\w)([가-힣A-Za-z·]{2,18}?)(?:은|는|가|이|을|를)?[ \t]+(?:각[ \t]+|총[ \t]*)?"
    r"(\d+(?:,\d{3})*(?:\.\d+)?[ \t]*(?:[천만억]?[ \t]*원|명|대|건|개|장|부|회|시간))"
)
_SEQUENCE = re.compile(
    r"(?<!\w)([\w·-]{1,24}?)(?:을|를|부터)[ \t]+"
    r"(?:\w+기[ \t]+(?:전|후)에|먼저|(?:마친|끝낸|한|받은|확인한|보낸|거친|완료한|마무리한)[ \t]+(?:뒤|후|다음))"
)


def _bindings(sentence, start, cues):
    """Save a local binding, not a bag of possible nouns or a legal verdict."""
    state_spans = []
    for hit in _TOPIC_STATE.finditer(sentence):
        noun, state = hit["topic"], hit["state"]
        if noun in {"저", "제", "우리", "이", "그", "것", "말씀"}:
            continue
        state_spans.append((hit.start("state"), hit.end("state")))
        # Do not equate directional changes or an exclusive topic with others.
        if state in {"그대로", "같습니다", "같고", "동일", "유지"}:
            state = "유지"
        elif state in {"바뀌", "바뀐", "바꿨", "달라", "다릅니다", "변경"}:
            state = "변경"
        particle = hit["particle"] if hit["particle"] in {"만", "도"} else ""
        cues.setdefault("유지·변경 대상", []).append((start + hit.start(), f"{noun}{particle} · {state}"))
    if state_spans and "기준 유지" in cues:
        # Keep other independent state changes in the same sentence.
        rest = [(p, word) for p, word in cues["기준 유지"] if not any(a <= p-start < b for a, b in state_spans)]
        if rest:
            cues["기준 유지"] = rest
        else:
            del cues["기준 유지"]
    if state_spans:
        cues.setdefault("기준 유지", []).extend(
            (p, word.split(" · ")[-1]) for p, word in cues["유지·변경 대상"])
    for hit in _DESTINATION.finditer(sentence):
        if (not hit["who"].endswith(("팀", "부", "본부", "부서", "님", "공장", "본사", "고객", "점", "청", "센터", "법원",
                                      "대리인", "처", "회사", "사", "회", "국", "실", "은행", "측", "기관", "원"))
                and not re.search(r"(?:에게|한테|께)", hit[0])):
            continue
        dest = re.sub(r"[ \t]", "", hit["who"])
        cues.setdefault("수신처별 자료", []).append((start + hit.start(), dest+" · "+hit["what"]))
    for hit in _SEQUENCE.finditer(sentence):
        cues.setdefault("선후 대상", []).append((start + hit.start(), hit[1]))


def _local_pairs(rows, regex):
    return sorted((m[1], m[2]) for row in rows for m in regex.finditer(row["text"]))


def _particle_change(old, new, groups):
    """Compare the particles of a noun only if it occurs once on both sides."""
    counts = Counter(w for w, _ in old)
    other = Counter(w for w, _ in new)
    after = dict(new)
    swapped = {w for w, p in old if counts[w] == other[w] == 1 and groups[p] != groups[after[w]]}
    if swapped:
        return {"before": [w + p for w, p in old if w in swapped],
                "after": [w + p for w, p in new if w in swapped]}
    return None


def _paired_changes(left, right, changes):
    old, new = _local_pairs(left, _LIMITS), _local_pairs(right, _LIMITS)
    swapped = _particle_change(old, new, {"만": "only", "부터": "first"})
    if swapped:
        # Keep both particles even if the general list recognised only one.
        limits = changes.setdefault("한정", {"before": [], "after": []})
        for side, values in swapped.items():
            limits[side].extend(v for v in values if v not in limits[side])
    elif "한정" not in changes:
        prior = sorted(w for w, p in old if p == "부터")
        later = sorted(w for w, p in new if p == "부터")
        if prior and later and prior != later and "선후 대상" not in changes:
            changes["선후 대상"] = {"before": prior, "after": later}
    if "나열 방식" not in changes:
        swapped = _particle_change(_local_pairs(left, _COORDINATION), _local_pairs(right, _COORDINATION),
                                   {"이나": "or", "나": "or", "과": "and", "와": "and"})
        if swapped:
            changes["나열 방식"] = swapped
    if "수신처별 자료" not in changes:
        old, new = _local_pairs(left, _ROUTE), _local_pairs(right, _ROUTE)
        if (len(old) > 1 and old != new and [a for a, _ in old] == [a for a, _ in new]
                and sorted(v for _, v in old) == sorted(v for _, v in new)):
            changes["수신처별 자료"] = {"before": [" · ".join(kv) for kv in old],
                                  "after": [" · ".join(kv) for kv in new]}


def _amount_bindings(rows):
    return sorted((m[1], "".join(m[2].split())) for row in rows
                  for m in _AMOUNT_LABEL.finditer(row["text"]))


def _forbidden_objects(rows):
    # Only compare named objects when both drafts contain the same inventory.
    # Swapping two objects often also changes their topic/object particles.
    nouns, targets = [], []
    for row in rows:
        text = row["text"]
        nouns.extend(m[1] for m in _OBJECT.finditer(text))
        for p, word in row["cues"].get("금지", []):
            end = p - row["start"]
            head = text[:end].rsplit(",", 1)[-1]
            candidates = list(_OBJECT.finditer(head))
            if candidates:
                targets.append(candidates[-1][1])
    return sorted(nouns), sorted(targets)


def _remove_exact_moves(old, new):
    """Recognise only unambiguous one-to-one moves in a pure permutation.
    Never erase an inserted or omitted copy, or a rewritten sentence."""
    left, right = [r["text"] for r in old], [r["text"] for r in new]
    if left == right or Counter(left) != Counter(right):
        return None
    if any(n > 1 for n in Counter(left).values()):
        return None
    position = {key: j for j, key in enumerate(right)}
    return [{"before": r["line"], "after": new[position[r["text"]]]["line"],
             "from_sentence": i+1, "to_sentence": position[r["text"]]+1}
            for i, r in enumerate(old) if i != position[r["text"]]]


def _canonical(name, value):
    if name == "행위" and value == "보낼":
        return "보내"
    if name == "파일 형식":
        return value.upper()
    if name == "담당자":
        return "".join(value.split()).removesuffix("님")
    if name == "부담 주체":
        return "".join(value.split())
    if name == "의사 표시":
        value = value.strip()
        if value.startswith("별다른"):
            return "의견을 밝히지 않음"
        if re.fullmatch(r"(?:동의|찬성|승낙|수락)(?:합니다|드립니다)", value):
            return "동의"
        if re.match(r"이견|다른\s*의견|이의", value):
            return "이견 없음"
    if name == "전언·근거":
        # The matched span can end just before a space in '하셨기 때문에'.
        value = re.sub(r"(하셨|했|말씀하셨)기에$", r"\1기", value)
        if value.endswith("들었습니다"):
            return "들었습니다"
    if name == "시점·선후" and value == "그때":
        return "당시"
    if name == "한글 수량":
        return re.sub(r"(?:가량|정도|쯤)$", "가량", "".join(value.split()))
    if name == "나열 방식":
        return "선택" if value.endswith(("나", "또는")) else "병렬"
    if name == "비용 범위":
        return "별도" if re.search(r"따로|별도|별개|제외|빠지|빠져", value) else "포함"
    if name == "송수신":
        return value[:2] + (" 받음" if "받" in value else " 함")
    if name == "주체" and value == "제":
        return "저"
    if name in {"기준 유지", "근거·재량", "요일·시점", "수량 기준", "수신 범위", "전달 대상", "판본", "일정 조건"}:
        return value.replace(" ", "").replace("\t", "")
    if name == "조건":
        value = re.sub(r"이라면$", "이면", value)
    if name in {"조건", "부정"}:
        value = re.sub(r"(있|없)(?:다면|을\s*경우)$", r"\1으면", value)
    return value


def _combined_question(focus, changes, timing):
    """Show interacting speech acts together and retain independent warnings."""
    if not focus:
        return _question(set(changes), changes)
    speech = {"부탁·제안·약속", "의사 표시", "부정", "시점·선후"}
    acts = changes.get("부탁·제안·약속", {})
    old, new = (Counter(acts.get(k, [])) for k in ("before", "after"))
    roles = set(old-new) | set(new-old)
    specific = bool(roles & {"약속", "허용", "부정표현", "미확정", "동의", "반대", "이견없음"})
    questions = list(timing)
    if specific:
        context = focus & speech
        if "아직" not in changes.get("시점·선후", {}).get("before", []):
            context.discard("시점·선후")
        # A change of sequence may also add a commitment. Read the
        # combination before considering remaining clues individually.
        questions.append(_question(context, changes))
    if not timing:
        if not specific or focus - speech - {"선후 대상"}:
            questions.insert(0, _question(focus, changes))
    else:
        covered = TIME_LABELS | {"시점·선후", "선후 대상", "요일·시점", "행위"}
        if specific:
            covered.update({"부탁·제안·약속", "의사 표시"})
            if "의사 표시" in focus:
                covered.add("부정")
        if _outcome_change(changes):
            covered.discard("행위")
        for name in sorted(focus - covered):
            if name == "부탁·제안·약속" and not focus & TIME_LABELS:
                continue
            questions.append(_question({name}, changes))
    return " ".join(dict.fromkeys(questions))


def _quotation_lines(before, after, old, new):
    """Separate changes of quote status from newly written instructions.

    Match only a unique complete line whose wording and numbers survived.
    Ignore indentation and runs of spaces only. The protected-span check remains independent.
    """
    if ">" not in before and ">" not in after:
        return [], old, new

    def index(text, rows):
        quoted = set()
        spans = protected_spans(text)
        masked, _ = non_prose_mask(text)
        body = mail_view(masked, spans)
        for span in spans:
            if span["kind"] == "blockquote" and body[span["start"]:span["end"]] == span["value"]:
                line = text.count("\n", 0, span["start"]) + 1
                quoted.update(range(line, line + len(span["value"].splitlines())))
        visible = {row["line"] for row in rows}
        found = {}
        for number, raw in enumerate(text.splitlines(), 1):
            is_quote = number in quoted
            phrase = (raw.removeprefix(">") if is_quote else raw).strip()
            phrase = re.sub(r"[ \t]+", " ", phrase)
            if phrase:
                found.setdefault(phrase, []).append((number, is_quote, number in visible))
        return found

    a, b = index(before, old), index(after, new)
    locations = []
    for line, matches in a.items():
        if len(matches) != 1 or len(b.get(line, [])) != 1:
            continue
        (i, quoted, shown), (j, other, seen) = matches[0], b[line][0]
        if quoted != other and (seen if quoted else shown):
            locations.append((i, j))
    if not locations:
        return [], old, new
    left, right = map(set, zip(*locations))
    return (locations, [r for r in old if r["line"] not in left],
            [r for r in new if r["line"] not in right])


def _same_explanation(left, right):
    """Match a conclusion followed by its stated reason in the opposite order.
    Keep the full source attribution, qualifiers, subject and negation intact.
    """
    if sorted([len(left), len(right)]) != [1, 2]:
        return False
    split, single = (left, right) if len(left) == 2 else (right, left)
    conclusion, reason = [r["text"].strip("* ") for r in split]
    if not reason.endswith("기 때문입니다."):
        return False
    expected = reason.removesuffix(" 때문입니다.") + "에"
    return single[0]["text"] in {expected + sep + conclusion for sep in (" ", ", ")}


def _layout(visible, spans, text):
    """Locate visible non-overlapping protected literals, longest match first.
    Values are compared only in memory. Never put them or identifiers in output.
    """
    chars = list(visible)
    for span in spans:
        if span["kind"] in HIDDEN - {"user"}:
            start, end = span["start"], span["end"]
            chars[start:end] = " " * (end - start)
    clean = "".join(chars)
    last = line = 0
    users = sorted((s for s in spans if s["kind"] == "user"),
                   key=lambda s: (s["start"], -s["end"]))
    for span in users:
        a, b = span["start"], span["end"]
        if a < last or a == b or not clean[a:b].strip() or clean[a:b] != text[a:b]:
            continue
        line += text.count("\n", last, a)
        yield span["value"], line + 1
        line += text.count("\n", a, b)
        last = b


def _changed_layout(old, new):
    a, b = [value for value, _ in old], [value for value, _ in new]
    if a == b or Counter(a) != Counter(b):
        return None
    indices = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]

    def lines(rows):
        return [{"line": line, "start": None, "end": None, "text": ""}
                for line in sorted({rows[i][1] for i in indices})]

    return {"before": lines(old), "after": lines(new),
            "changes": {"보호어 배치": {"before": [], "after": []}},
            "focus": ["보호어 배치"], "priority": "first", "whole_passage": True,
            "question": "지정한 보호어의 순서가 바뀌었습니다. 문장만 옮겼는지, 받는 곳이나 담당자별로 연결된 내용도 바뀌었는지 대조합니다."}


def _sentences(text, scan, extra_values, layout=None):
    spans = protected_spans(text, extra_values)
    masked, _ = non_prose_mask(text)
    visible, _ = mask_preserving_offsets(mail_view(masked, spans), QUESTION_SKIP)
    if extra_values and layout is not None:
        layout.extend(_layout(visible, spans, text))
    # Never reproduce a protected quote, private literal or code in this list.
    chars = list(visible)
    dates = []
    for s in spans:
        a, b = s["start"], s["end"]
        if s["kind"] in HIDDEN:
            chars[a:b] = re.sub(r"[^\r\n]", " ", visible[a:b])
        elif s["kind"] in {"date", "amount", "statute", "number"}:
            dates.append((a, b))
    titles = {h["line"] for h in scan["structural_summary"]["client_review"]["headings"]}
    links = {}
    for item in scan["structural_summary"]["client_review"]["wording"]:
        cue = {"subject_link": "행위자와 인식 주체", "task_link": "확인 담당자",
               "no_reply": "미회신 표현", "transition": "제목과 첫 문장"}.get(item["cue"])
        if cue:
            links.setdefault(item["line"], []).append((item["start"], cue, item["evidence"], item["evidence"]))
    for act in scan["structural_summary"]["mail_actions"]:
        if act["cue"] in {"기한", "희망시점", "금지"}:
            continue  # Compared separately with the exact qualification.
        links.setdefault(act["line"], []).append((act["start"], "부탁·제안·약속", act["evidence"], act["cue"]))
    offset = index = 0
    for line_no, line in enumerate("".join(chars).splitlines(keepends=True), 1):
        title = line_no in titles
        boundaries = [] if title else [m.end() for m in END.finditer(line)]
        pos = 0
        for end in boundaries + [len(line)]:
            chunk = line[pos:end]
            start = offset + pos + len(chunk) - len(chunk.lstrip())
            pos = end
            sentence = chunk.strip()
            if not any(c.isalnum() for c in sentence):
                continue
            stop = start + len(sentence)
            cues = {}
            for name, pattern in CUES.items():
                matches = [(start + m.start(), _canonical(name, m.group())) for m in pattern.finditer(sentence)]
                if name == "주체":
                    # File types, technical terms and ordinary nouns ending
                    # in 사 are often mistaken for organisations.
                    matches = [(pos, value) for pos, value in matches
                               if not CUES["파일 형식"].fullmatch(value)
                               and value not in {"URL", "API", "HTML", "HTTP", "감사", "조사", "복사", "행사", "공사",
                                                 "심사", "검사", "AI", "NDA"}]
                if matches:
                    cues[name] = matches
            for p, label, word, value in links.get(line_no, []):
                if start <= p < stop and sentence[p-start:p-start+len(word)] == word:
                    cues.setdefault(label, []).append((p, value))
                    # Avoid treating a polite question as a change of modality.
                    # Keep independent obligations and negations in the same sentence.
                    if value in {"부탁", "허용"} and "의무·권고" in cues:
                        keep = [(pos, token) for pos, token in cues["의무·권고"]
                                if not (p <= pos < p + len(word) and
                                        ((value == "부탁" and (token in {"바랍니다", "좋겠습니다"} or token.startswith("수"))) or
                                         (value == "허용" and token == "좋겠습니다")))]
                        if keep:
                            cues["의무·권고"] = keep
                        else:
                            del cues["의무·권고"]
            _bindings(sentence, start, cues)
            if title:
                cues["제목"] = [(start, sentence)]
            while index < len(dates) and dates[index][0] < stop:
                a, b = dates[index]
                if start <= a < b <= stop and sentence[a-start:b-start] == text[a:b]:
                    cues.setdefault("값·기한", []).append((a, text[a:b]))
                index += 1
            yield {"line": line_no, "start": start, "end": stop, "text": sentence,
                   "key": STRIP.sub("", sentence), "cues": cues}
        offset += len(line)


def _headings(old, new):
    """Keep titles with matching neighbors. Compare the prose independently."""
    old_heads = [r for r in old if "제목" in r["cues"]]
    new_heads = [r for r in new if "제목" in r["cues"]]
    # Reworded titles can share no words at all. Do not pair unrelated
    # headings by ordinal if a whole section may have been inserted.
    if len(old_heads) == len(new_heads):
        for a, b in zip(old_heads, new_heads):
            yield [a], [b]
    else:
        yield old_heads, new_heads
    yield from _pairs([r for r in old if "제목" not in r["cues"]],
                      [r for r in new if "제목" not in r["cues"]])


def _pairs(old, new):
    """Match unchanged sentences first. Split a long rewrite at similar
    sentences, retaining insertions and deletions rather than forcing a zip."""
    a = [s["key"] for s in old]
    b = [s["key"] for s in new]
    for tag, i, j, k, l in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            # Keep section labels apart from a rewritten paragraph, even
            # when a heading and the following sentence have both changed.
            titles_a = any("제목" in r["cues"] for r in old[i:j])
            titles_b = any("제목" in r["cues"] for r in new[k:l])
            if titles_a or titles_b:
                yield from _headings(old[i:j], new[k:l])
                continue
        if tag != "replace" or min(j-i, l-k) == 1 or (j-i)*(l-k) > 2500:
            yield old[i:j], new[k:l]
            continue
        # A monotone sequence of anchors avoids mispairing everything after
        # an inserted sentence. Weak matches stay together for manual review.
        scores = []
        linked_a, linked_b = connected_steps(old[i:j]), connected_steps(new[k:l])
        for x in range(i, j):
            if x-i in linked_a:
                continue
            for y in range(k, l):
                if y-k in linked_b:
                    continue
                score = SequenceMatcher(None, a[x][:320], b[y][:320]).ratio()
                if score >= 0.43:
                    scores.append((score, x, y))
        anchors = []
        for _, x, y in sorted(scores, reverse=True):
            if all((x-u)*(y-v) > 0 for u, v in anchors):
                anchors.append((x, y))
        for x, y in sorted(anchors):
            if i < x or k < y:
                yield old[i:x], new[k:y]
            yield old[x:x+1], new[y:y+1]
            i, k = x+1, y+1
        if i < j or k < l:
            yield old[i:j], new[k:l]


def _summary(rows):
    labels = {}
    for row in rows:
        for name, hits in row["cues"].items():
            labels.setdefault(name, []).extend(word for _, word in hits)
    for name in ("수량 기준", "유지·변경 대상", "수신처별 자료"):
        if name in labels:
            labels[name].sort()
    return labels


def _associations(rows):
    """Pair nearby clues only in simple clauses with one overt subject.
    Preserve duplicate bindings. A comma in a number is not a separator."""
    result = []
    for row in rows:
        c = row["cues"]
        if "주체" not in c:
            continue
        for clause in re.finditer(r"(?:[^,]|(?<=\d),(?=\d))+", row["text"]):
            a, b = row["start"] + clause.start(), row["start"] + clause.end()
            actors = [(p, word) for p, word in c["주체"] if a <= p < b]
            if len(actors) != 1:
                continue
            p, actor = actors[0]
            tail = row["text"][p-row["start"]+len(actor):]
            if not tail.startswith(("은", "는", "이", "가", "께서", "에서")):
                continue
            words = [word for _, word in sorted(
                hit for name in ("값·기한", "행위", "부정", "시점·선후", "범위·유보", "의무·권고") for hit in c.get(name, []) if a <= hit[0] < b)]
            if any(a <= index < b for name in ("값·기한", "행위") for index, _ in c.get(name, [])):
                result.append(" · ".join([actor, *words]))
    return sorted(result)


def _same_assignments(left, right):
    """Compare full titled clauses, keeping duties, qualifiers and numbers."""
    def clauses(rows):
        result = []
        for row in rows:
            for part in re.split(r"(?<!\d),|,(?!\d)", row["text"]):
                part = part.strip(" .!?")
                if len(list(CUES["담당자"].finditer(part))) != 1:
                    return []
                result.append(re.sub(r"(?:하고|합니다|하며)$", "하다", part))
        return sorted(result)
    a = clauses(left)
    return len(a) >= 2 and a == clauses(right)


def _order(rows):
    return [word for row in rows for _, word in sorted(
        entry for name in ("주체", "값·기한", "행위") for entry in row["cues"].get(name, []))]


def _words(rows):
    return Counter(token for row in rows for token in re.findall(r"\w+", row["text"]))


def _prohibition_context(rows):
    phrases = []
    for row in rows:
        for pos, word in row["cues"].get("금지", []):
            end = pos + len(word) - row["start"]
            phrases.append(row["text"][:end].rsplit(",", 1)[-1].strip()[-60:])
    return sorted(phrases)


def _evidence(rows):
    return [{k: row[k] for k in ("line", "start", "end", "text")} for row in rows]


# Classify work for the editor, not whether the edited passage is correct.
# Restrict the first pass to a concrete reversal or loss of a qualification.
_CORE = {"부담 주체", "중단·철회", "비용 범위", "나열 방식", "한글 수량", "담당자", "송수신", "항목별 수치", "요일·시점", "부정", "금지", "의사 표시", "조건", "의무·권고", "범위·유보", "전언·근거",
         "기억·추측", "주체", "수신 범위", "전달 대상", "성명·직함", "한정", "병렬 조건",
         "금지 대상의 순서", "수신처별 자료", "유지·변경 대상", "선후 대상", "수량 기준",
         "주체별 행위·기한", "주체와 행위·기한의 순서", "부탁·제안·약속", "일정 조건",
         "행위자와 인식 주체", "확인 담당자", "미회신 표현", "제목과 첫 문장"}
_QUESTIONS = (
    ({"파일 형식"}, "첨부하거나 요청한 파일의 형식을 원문에 맞춥니다."),
    ({"중단·철회"}, "잠시 멈춘 일인지, 마쳤는지, 요청 자체를 거두었는지 봅니다. 기존 지시를 취소한 대목을 남깁니다."),
    ({"비용 범위"}, "해당 비용이 견적에 들어 있는지 별도로 받는지 확인하고 원문의 금액과 부담 범위를 유지합니다."),
    ({"나열 방식"}, "제시한 항목을 하나만 선택해도 되는지, 모두 해당하는지 원문에 맞춥니다."),
    ({"한글 수량"}, "한글로 적은 수량과 시간을 대조합니다. 대략적인 값인지도 확인합니다."),
    ({"부담 주체"}, "누가 비용을 내기로 했는지 대조합니다. 받는 사람과 보내는 사람을 구분합니다."),
    ({"선후 대상"}, "여러 대상 중 무엇부터 처리할지, 다음에 할 일이 무엇인지 원문과 맞춥니다."),
    ({"송수신"}, "자료를 받은 쪽과 보낸 쪽이 바뀌었는지 봅니다. 원문에서 누가 누구에게 전달했는지 확인합니다."),
    ({"의사 표시"}, "누가 어떤 의견을 밝혔는지 원문과 대조합니다. 답이 없었다고 해서 동의한 것으로 쓰지 않습니다."),
    ({"항목별 수치"}, "숫자가 같아도 항목이 바뀔 수 있습니다. 원문에서 각 항목에 해당하는 금액이나 수량을 찾아 맞춥니다."),
    ({"담당자", "주체별 행위·기한"}, "사람마다 맡은 일과 기한을 원문에 맞춥니다. 직함이 같으면 이름까지 대조합니다."),
    ({"요일·시점"}, "주와 요일을 대조합니다. 언제까지 하기로 했는지 원문과 맞춥니다."),
    ({"병렬 조건"}, "둘 중 하나를 택해도 되는지, 두 가지를 모두 해야 하는지 원문과 맞춥니다."),
    ({"조건"}, "어떤 경우에만 요청하거나 약속했는지 확인하고 그 조건을 해당 문장에 남깁니다."),
    ({"한정"}, "일부만 요청했는지, 여러 항목 중 먼저 요청한 것인지 대조합니다."),
    ({"범위·유보"}, "어느 범위에서 내린 판단인지, 유보한 부분까지 단정했는지 원문과 대조합니다."),
    ({"전언·근거", "기억·추측"}, "전해 들은 사실과 직접 확인한 사실을 구분하고 원문의 유보를 대조합니다."),
    ({"수신처별 자료"}, "어디에 무엇을 보낼지 원문과 맞춥니다. 같은 목록이라도 받는 곳이 바뀔 수 있습니다."),
    ({"수신 범위", "전달 대상"}, "수신인별로 받을 자료와 보내는 범위를 다시 맞춥니다."),
    ({"금지", "금지 대상의 순서"}, "할 수 없는 일과 하지 말라는 일을 구분합니다. 무엇에 관한 말인지도 원문과 맞춥니다."),
    ({"부정"}, "무엇을 부정하는지, 부정이 한 번 더 붙거나 빠졌는지 확인합니다."),
    ({"수량 기준", "유지·변경 대상"}, "항목마다 유지한 값과 바꾼 값을 원문과 맞춥니다."),
    ({"주체", "성명·직함", "주체별 행위·기한", "주체와 행위·기한의 순서", "확인 담당자", "행위자와 인식 주체"},
     "작성자·담당자·결정권자별로 맡은 일과 기한을 원문에서 확인합니다."),
    ({"부탁·제안·약속", "의무·권고", "결정·진행"}, "부탁이 선택으로, 의견이 약속으로, 할 일이 이미 한 일로 바뀌지 않았는지 확인합니다."),
    ({"자료 구분"}, "정본·사본·제출본 가운데 어느 자료를 주고받기로 했는지 원문에 맞춥니다."),
    ({"시간대"}, "오전과 오후가 뒤바뀌지 않았는지, 날짜와 시각도 원문과 맞는지 봅니다."),
    ({"값·기한", "일정 조건", "시점·선후", "기간 표현"},
     "희망한 때와 최종 기한을 구별하고 무엇을 먼저 하기로 했는지 확인합니다."),
)


def _outcome_change(changes):
    """Return only fixed verb labels. A shared action like 검토 proves little."""
    acts = changes.get("행위")
    if not acts:
        return None
    a, b = Counter(acts["before"]), Counter(acts["after"])
    for left, right in (({"승인"}, {"거절", "철회", "취소"}), ({"보관"}, {"폐기"}),
                        ({"연장", "갱신", "체결"}, {"해제", "해지", "취소"}),
                        ({"재개", "착수"}, {"중단", "정지", "폐지"})):
        for old in a - b:
            for new in b - a:
                if (old in left and new in right) or (old in right and new in left):
                    return old, new
    return None


def _priority(left, right, changes, focus):
    if focus & TIME_LABELS:
        return "first"
    if "시점·선후" in focus and any(
            v in {"전", "후"} for side in changes["시점·선후"].values() for v in side):
        return "first"
    # Test the actual change before looking at paragraph size. A second
    # sentence or an additional weak clue cannot cancel an important one.
    direct = {"부담 주체", "중단·철회", "비용 범위", "나열 방식", "한글 수량", "담당자", "송수신",
              "항목별 수치", "요일·시점", "금지", "의사 표시", "조건", "전언·근거", "수신 범위",
              "주체별 행위·기한", "주체와 행위·기한의 순서", "금지 대상의 순서", "수신처별 자료",
              "수량 기준", "유지·변경 대상", "선후 대상", "행위자와 인식 주체", "확인 담당자",
              "부정", "의무·권고", "범위·유보", "병렬 조건", "전달 대상", "파일 형식"}
    if focus & direct or "실행 통지" in focus or _outcome_change(changes):
        return "first"
    acts = changes.get("부탁·제안·약속", {})
    if any("약속" in words for words in acts.values()):
        return "first"
    if any(changes[k]["before"] and changes[k]["after"]
           for k in focus & {"부탁·제안·약속", "주체", "성명·직함", "일정 조건", "한정", "값·기한"}):
        return "first"
    if len(left) != 1 or len(right) != 1:
        if focus & {"일정 조건", "미회신 표현", "제목과 첫 문장"}:
            return "first"
        return "scope"
    if not focus:
        return "context"
    if focus == {"주체"}:
        return "first"
    # A date or an action can be critical in a small local rewrite. Where
    # passages do not even share a clause, compare the whole passage first.
    if not (focus & _CORE) and not (_words(left).keys() & _words(right).keys()):
        if not any(changes[k]["before"] and changes[k]["after"] for k in focus):
            return "context"
    return "compare"


def _question(keys, changes):
    """Describe an observed direction without printing names or guessing intent."""
    def delta(key):
        item = changes.get(key, {})
        a, b = item.get("before", []), item.get("after", [])
        return Counter(a) - Counter(b), Counter(b) - Counter(a)

    lost, added = delta("부탁·제안·약속") if "부탁·제안·약속" in keys else ({}, {})
    stance = changes.get("의사 표시", {}) if "의사 표시" in keys else {}
    if "의견을 밝히지 않음" in stance.get("before", []) and any(
            v.startswith(("동의", "찬성", "승낙", "수락")) for v in stance.get("after", [])):
        return "별다른 말씀이 없었다는 대목을 동의로 옮겼는지 봅니다. 상대방이 밝힌 의사만 적습니다."
    if "이견 없음" in stance.get("before", []) and not stance.get("after") and "반대" not in added:
        return "이견이 없다는 답이 빠졌습니다. 원문의 의사를 남기고 새로 검토하거나 찬성하겠다는 뜻을 덧붙이지 않습니다."
    if "이견 없음" in stance.get("before", []) and "반대" in added:
        return "이견이 없다는 답이 반대로 읽힙니다. 명시적인 찬성이나 반대를 보태지 않고 원문의 답을 남깁니다."
    if ("동의" in lost and "반대" in added) or ("반대" in lost and "동의" in added):
        return "동의와 반대가 뒤바뀌었는지 원문을 봅니다. 누가 어떤 안에 찬반을 밝혔는지 그대로 옮깁니다."
    if "약속" in added and "아직" in delta("시점·선후")[0] and "부정" in keys:
        return "아직 정하지 않았던 일을 하겠다고 약속했는지 확인합니다. 원문에서 결정하지 않은 일은 미정으로 둡니다."
    if "동의" in added and ("미확정" in lost or "부정표현" in lost):
        return "아직 결정하지 않았거나 동의를 부정한 말을 찬성으로 바꾸지 않았는지 확인합니다."
    specific = keys.intersection({"부담 주체", "선후 대상", "송수신", "항목별 수치", "담당자", "나열 방식", "중단·철회", "비용 범위", "한글 수량"})
    if "이견 없음" in stance.get("before", []) and any(
            word.startswith(("동의", "찬성", "승낙", "수락")) for word in stance.get("after", [])):
        return "이견이 없다는 답을 명시적인 동의로 넓혔는지 봅니다. 원문이 유보한 판단은 그대로 둡니다."
    if "금지" in keys and not changes["금지"]["after"]:
        return "금지 또는 불가 표현이 빠졌습니다. 하지 않기로 한 일을 하자는 말로 바꿨는지 봅니다. 금지한 대상까지 원문에 맞춥니다."
    if "금지" in keys and not changes["금지"]["before"]:
        return "금지 또는 불가 표현이 생겼습니다. 원문에 같은 제한이 있는지, 누구에게 어떤 일을 금했는지 봅니다."
    outcome = _outcome_change(changes) if "행위" in keys else None
    if outcome:
        return (f"행위가 달라졌습니다(원문 ‘{outcome[0]}’, 수정안 ‘{outcome[1]}’). "
                "실제로 결정한 일과 그 대상을 원문에 맞춥니다.")
    if "전달 대상" in keys and "금지" in changes.get("의무·권고", {}).get("after", []):
        return "자료를 나누어도 되는 범위와 금지한 일을 구별합니다. 공유를 금한 말을 허락으로 옮기지 않습니다."
    if "전달 대상" in keys and "금지" not in changes:
        original, edited = delta("전달 대상")
        if any(v.startswith(("사내", "내부")) for v in original) and any(
                v.startswith(("대외", "외부")) for v in edited):
            return "내부에서만 볼 자료를 외부에 배포해도 된다는 뜻으로 넓혔는지 봅니다. 원문의 용도와 공개 범위를 남깁니다."
    if "실행 통지" in keys and not keys & {"조건", "금지", "부정", "담당자", "의사 표시"}:
        return "실행을 알리는 문장이 본문에 들어오거나 빠졌습니다. 실제로 하기로 한 일인지, 인용이나 이전 메일에만 있던 말인지 확인합니다."
    if specific:
        keys = specific
    elif "전언·근거" in keys and not changes["전언·근거"]["after"] and any(
            k not in {"기록", "증거", "주장"} for k in changes["전언·근거"]["before"]):
        return "전해 들었거나 근거를 밝힌 표현이 빠졌습니다. 직접 확인한 것처럼 읽히면 원문의 출처를 되살립니다."
    elif "조건" in keys and not changes["조건"]["after"]:
        return "조건 표현이 빠졌습니다. 조건이 충족된 것으로 단정했는지 보고, 원래 조건을 해당 요청이나 결론에 붙입니다."
    elif "조건" in keys and not changes["조건"]["before"]:
        return "조건 표현이 새로 생겼습니다. 원문에도 같은 제약이 있는지 보고, 근거가 없다면 덜어 냅니다."
    elif "부정" in keys and "의사 표시" in keys:
        return "동의를 안 했다는 말과 반대했다는 말을 구분합니다. 원문에서 실제로 밝힌 의견만 남깁니다."
    elif "시점·선후" in keys and any(t in {"전에", "후에", "뒤에", "이전", "이후"}
                                     for part in delta("시점·선후") for t in part):
        return "어떤 일을 하기 전과 마친 뒤를 구별합니다. 먼저 할 일과 그 뒤에 할 일을 원문 순서로 맞춥니다."
    elif "시점·선후" in keys and {"사전", "사후"}.issubset(
            set(changes["시점·선후"]["before"] + changes["시점·선후"]["after"])):
        return "사전에 할 일과 사후에 할 일이 바뀌었는지 봅니다. 승인이나 보고가 필요한 시점을 그대로 둡니다."
    elif "한정" in keys:
        old, new = delta("한정")
        if any(k.endswith("부터") for k in old) and any(k.endswith("만") for k in new):
            return "‘부터’를 ‘만’으로 바꾸면 나머지를 제외할 수 있습니다. 순서를 정한 말이라면 ‘부터’를 살립니다."
        if any(k.endswith("만") for k in old) and any(k.endswith("부터") for k in new):
            return "‘만’을 ‘부터’로 바꾸면 다른 항목도 요청한 듯 읽힙니다. 범위를 한정했다면 ‘만’을 살립니다."
        if any(k.endswith("만") for k in old) and not new:
            return "‘만’이 한정하던 범위가 넓어졌는지 봅니다. 용도나 항목을 제한했다면 그 말을 남깁니다."
        if any(k.endswith("만") for k in new) and not old:
            return "‘만’을 붙여 다른 용도나 항목을 제외했는지 봅니다. 원문이 요청한 항목을 빠뜨리지 않습니다."
    elif "금지" in keys or "금지 대상의 순서" in keys:
        keys = keys.intersection({"금지", "금지 대상의 순서"})
    elif "허용" in lost and ("부탁" in added or "지시" in added):
        return "해도 된다는 말이 해 달라는 요청으로 읽힙니다. 원문에서 선택을 맡겼다면 ‘하셔도 됩니다’로 둡니다."
    elif "허용" in added and ("부탁" in lost or "지시" in lost):
        return "부탁한 일을 선택에 맡긴 듯 읽힙니다. 원문이 부탁이라면 그 부탁을 분명히 남깁니다."
    elif "완료" in lost and "약속" in added:
        return "마친 일을 앞으로 할 일로 고쳤는지 확인합니다. 이미 처리했다면 완료한 시제로 씁니다."
    elif "약속" in lost and "완료" in added:
        return "앞으로 하기로 한 일을 마쳤다고 썼는지 확인합니다. 아직 맡은 단계라면 원래 약속만 남깁니다."
    elif ("부탁" in lost and "약속" in added) or ("약속" in lost and "부탁" in added):
        return "부탁한 쪽과 맡은 쪽을 대조합니다. 발신자가 맡은 일을 상대방에게 넘기거나 그 반대로 쓰지 않습니다."
    elif "약속" in added:
        return "약속으로 읽히는 표현이 늘었습니다. 발신자가 맡지 않은 일은 새로 약속하지 않습니다."
    elif "약속" in lost:
        return "발신자가 하기로 한 일과 시점을 다른 문장에 옮겼는지 봅니다. 빠진 약속은 되살립니다."
    elif "시점·선후" in keys and "아직" in delta("시점·선후")[0]:
        return "‘아직’이 빠졌습니다. 회신이나 확인이 없었다는 말이 거절 또는 확인이 끝났다는 뜻으로 읽히는지 봅니다."
    elif "주체" in keys and not changes["주체"]["after"]:
        return "누가 맡았는지 앞뒤 문장에서도 알 수 없다면 원문에 있던 주어를 남깁니다."
    for names, text in _QUESTIONS:
        if names.intersection(keys):
            return text
    return "원문과 고친 문장을 이어 읽고 요청 대상과 내용이 같은지 확인합니다."


def meaning_review(before, after, before_scan, after_scan, extra_values=None):
    """Report positions and visible differences. No verdict or gate effect."""
    old_terms, new_terms = [], []
    old = list(_sentences(before, before_scan, extra_values, old_terms))
    new = list(_sentences(after, after_scan, extra_values, new_terms))
    result, other_lines, seen_lines = [], [], set()
    layout = _changed_layout(old_terms, new_terms)
    if layout:
        result.append(layout)
    quoted, body_a, body_b = _quotation_lines(before, after, old, new)
    moved = _remove_exact_moves(old, new) if not quoted else None
    for left, right in (() if moved else _pairs(body_a, body_b)):
        if _same_explanation(left, right):
            other_lines.append({"before": sorted({r["line"] for r in left}),
                                "after": sorted({r["line"] for r in right})})
            continue
        a, b = _summary(left), _summary(right)
        changes = {name: {"before": a.get(name, []), "after": b.get(name, [])}
                   for name in sorted(a.keys() | b.keys()) if a.get(name) != b.get(name)}
        if "나열 방식" in changes:
            words = a.get("나열 방식", []) + b.get("나열 방식", [])
            if "선택" not in words and not (a.get("나열 방식") and b.get("나열 방식")):
                changes.pop("나열 방식")
        if "송수신" in changes:
            # Only compare direction when both sides contain a cue.
            directions = [Counter(word.split()[1] for word in row.get("송수신", [])) for row in (a, b)]
            if not all(directions) or directions[0] == directions[1]:
                changes.pop("송수신")
        if not left or not right:
            # A new finite statement can announce an action even without
            # a future-tense promise. Never infer who took the decision.
            def notices(rows):
                return [m[1] for row in rows for m in re.finditer(
                    r"(진행|제출|착수|발송|처리|접수|공개|배포|지급)합니다(?=$|[.!? \t])", row["text"])]
            earlier, later = notices(left), notices(right)
            if earlier or later:
                changes["실행 통지"] = {"before": earlier, "after": later}
        x, y = _order(left), _order(right)
        if x != y and Counter(x) == Counter(y) and "주체" in a and ("값·기한" in a or "행위" in a):
            old_links, new_links = _associations(left), _associations(right)
            if old_links and new_links and old_links != new_links:
                changes["주체별 행위·기한"] = {"before": old_links, "after": new_links}
            elif old_links and old_links == new_links and len(old_links) == len(a["주체"]):
                # Same complete clauses in a different order. Other cues (e.g.
                # negation) may still require a close reading.
                for name in ("주체", "값·기한", "행위"):
                    changes.pop(name, None)
            else:
                changes["주체와 행위·기한의 순서"] = {"before": x, "after": y}
        if "담당자" in changes and _same_assignments(left, right):
            changes.pop("담당자")
            for name in ("성명·직함", "행위", "주체", "값·기한"):
                if Counter(a.get(name, [])) == Counter(b.get(name, [])):
                    changes.pop(name, None)
        _paired_changes(left, right, changes)
        # Check swapped assignments even when all numbers survive unchanged.
        if "값·기한" in a and "값·기한" in b:
            amounts_a, amounts_b = _amount_bindings(left), _amount_bindings(right)
            if (amounts_a and amounts_b and amounts_a != amounts_b
                    and (sorted(v for _, v in amounts_a) == sorted(v for _, v in amounts_b)
                         or sorted(k for k, _ in amounts_a) == sorted(k for k, _ in amounts_b))):
                changes["항목별 수치"] = {"before": [" · ".join(kv) for kv in amounts_a],
                                     "after": [" · ".join(kv) for kv in amounts_b]}
        # A prohibition can have exactly the same ending after the permitted
        # and forbidden objects trade places. Compare words on either side.
        if "금지" in a and a.get("금지") == b.get("금지"):
            first, second = _prohibition_context(left), _prohibition_context(right)
            old_nouns, old_target = _forbidden_objects(left)
            new_nouns, new_target = _forbidden_objects(right)
            if old_nouns == new_nouns and old_target and new_target and old_target != new_target:
                changes["금지 대상의 순서"] = {"before": old_target, "after": new_target}
            elif first != second and _words(left) == _words(right):
                changes["금지 대상의 순서"] = {"before": first, "after": second}
        time_questions = compare_time(left, right, changes)
        if changes:
            focus = set(changes) - {"행위", "주체", "제목"}
            if "주체" in changes and (a.get("주체") and b.get("주체") or
                                    {"저", "저희"}.intersection(a.get("주체", []) + b.get("주체", [])) or
                                    any(k in a or k in b for k in ("행위", "부탁·제안·약속", "의무·권고", "값·기한"))):
                focus.add("주체")
            if "행위" in changes and a.get("행위") and b.get("행위"):
                if (_outcome_change(changes) or not set(a["행위"]).intersection(b["행위"]) or
                        (Counter(a["행위"]) == Counter(b["행위"]) and
                         any(k in a for k in ("부정", "금지", "의무·권고", "조건")))):
                    focus.add("행위")
            if "행위" in changes and ("부탁·제안·약속" in changes or
                                    (a.get("부탁·제안·약속") == b.get("부탁·제안·약속")
                                     and set(a.get("부탁·제안·약속", ())) & {"부탁", "지시", "약속"}
                                     and len(left) == len(right) == 1)):
                focus.add("행위")
            # Keep the original evidence in context. An unchanged condition
            # after a moved list does not reverse the work named by its dates.
            if (focus == {"행위"} and len(changes) == 1
                    and a.get("행위") and b.get("행위") and Counter(a["행위"]) == Counter(b["행위"])
                    and same_dated_counts(left, right)):
                focus.discard("행위")
            priority = _priority(left, right, changes, focus)
            question = _combined_question(focus, changes, time_questions)
            result.append({"before": _evidence(left), "after": _evidence(right),
                           "changes": changes, "focus": sorted(focus) if priority in {"first", "compare"} else [],
                           "priority": priority, "question": question,
                           "whole_passage": len(left) != 1 or len(right) != 1})
        else:
            # Consecutive changes on one line can produce the same location.
            key = tuple(tuple(sorted({r["line"] for r in part})) for part in (left, right))
            if key not in seen_lines:
                seen_lines.add(key)
                other_lines.append({"before": list(key[0]), "after": list(key[1])})
    order = {"first": 0, "scope": 1, "compare": 2, "context": 3}
    result.sort(key=lambda pair: order[pair["priority"]])
    return {"status": "not_assessed", "quotation_lines": quoted, "pairs": result, "other_lines": other_lines, "moved": moved or [],
            "counts": {key: sum(p["priority"] == key for p in result) for key in order},
            "limit": "우선순위는 읽는 순서이며 모든 변경에 대한 판정이 아닙니다. 누가 무엇을 언제 해야 하는지와 판단 강도는 원문에서 확인합니다. "
                     "띄어쓰기와 강조 표시만 달라지면 목록에서 빠질 수 있습니다. 인용·보호 구간과 문장 이동은 원문에서 대조합니다."}
