# K-humanizer

> AI식 한국어를 해체하고 저자 목소리를 살리는 근거 기반 윤문 스킬

독자에게 기계적으로 느껴지는 한국어를 어휘·문장·문단·리듬·서식 층에서 진단합니다. 표준 인간화에서는 상투구를 지우는 데 멈추지 않고, 새 정보 없이 앞말을 되풀이하는 의미 메아리와 어떤 주제에도 붙는 범용 감성 채색까지 문단 단위로 해체합니다. 그러면서도 뜻·인용·수치·용어·저자 목소리는 보존합니다.

새 문서에서는 문체 또는 ‘문체 변경 없음’을 먼저 확인합니다. 편집 범위의 기본값은 **표준 인간화**이고, 실행 방식의 기본값은 **검수대장 제시**입니다. 별도 반영 지시 없이 스킬을 부르면 위치별 지적과 권장 문장을 담은 대장을 내놓고 원문은 고치지 않습니다. `반영해서 완성해줘`, `다듬어줘`, `AI 티를 없애 줘`처럼 결과 수정을 요청하면 문체 선택 뒤 직접 반영한 완성본을 먼저 주고 실행 방식은 다시 묻지 않습니다. 대장과 완성본을 함께 받거나, 대장의 특정 번호만 반영하게 할 수도 있습니다. 표준 인간화에서는 빼기·의미 메아리 끊기·다시 짜기·목소리 복원의 네 편집 기능 가운데 문단에 필요한 것을 골라 씁니다. 이 스킬은 AI 작성 여부를 판별하거나 탐지를 피하도록 돕지 않습니다.

> 상태: 개발·검증 중. 문체·구조 후보 수집, 위치별 판정 연결 검사, 저자 결정 전달, 의미·목소리 보존을 지원합니다. 자동 검사 통과는 한국어 품질이나 인간 감수 완료의 인증이 아닙니다. 이 저장소에서 확인할 수 있는 검증 범위는 `tests/`의 자동 시험과 [근거 상태](references/evidence-status.md)에 있습니다.

## 무엇을 하나요

| 작업 | K-humanizer의 기준 |
| --- | --- |
| AI식 문투 해체 | 결산형 전개·기계적 병렬·추상 명사화·번역투·균일한 리듬을 단어가 아닌 문단 단위로 다시 씁니다. |
| 의미 메아리 제거 | 인접 문장이 새 사실·관계·조건·시선을 보태는지 보고, 같은 명제를 유사어로 재포장한 문장은 흡수하거나 덜어 냅니다. |
| 범용 감성 채색 제거 | 여정·풍경·울림·거울 같은 표현을 금지하지 않고, 핵심 명사를 바꿔도 성립하는지와 지웠을 때 잃는 내용이 있는지 판정합니다. |
| 문단 공식 군집 | 한 문단에 서로 다른 AI식 문장 공식의 표지가 세 종류 이상 겹치면 낱말을 하나씩 바꾸지 않고 문단의 정보 순서를 다시 읽습니다. |
| 삼항 반복 검토 | `-고/-며`로 이어진 세 항의 위치를 찾고, 같은 평가의 유사어 반복인지 실제 단계·조건인지 사람이 판정합니다. 숫자 셋만으로 삭제하지 않습니다. |
| 한국어 산문 윤문 | 표준 인간화가 기본입니다. 진단만 하거나 최소 윤문으로 수정 범위를 좁힐 수 있고, 같은 저자의 표본을 문체 기준으로 주면 명시한 최소 윤문 제한이 없는 범위에서 목소리 복원을 적용합니다. |
| 번역투 검토 | 원문이 있으면 자연스러움보다 뜻·주체·부정·양태·논리 관계를 먼저 대조합니다. |
| 사람이 다듬은 원고 검토 | 억지로 문제를 만들지 않고, 의도한 반복·호흡·형식을 보존합니다. |
| 저자의 강점 보존 | 낯설지만 정확한 표현, 생산적인 거침, 뒤늦게 형성되는 감정·판단과 남겨 둔 긴장을 편집 전에 고정합니다. |
| 삭제와 구체화의 균형 | 새 정보 없는 자기해설은 문단 단위로 덜고, 논증을 떠맡은 빈 추상명사는 같은 문단의 내용으로 채웁니다. |
| 반복 저자 검토 | 채택·기각 이유를 프로젝트 내부 대장에 남겨 다음 제안의 경계를 좁히고, 낮은 확신의 후보로 목록을 채우지 않습니다. |
| AI 초안 후 편집본 | 장·파일을 가로지르는 메타 발화(장·절 선언), 앞 장면으로 되돌아가는 회귀 신호, 자명·열거·분류 틀을 미리 세우는 예고 문구, 굵은 도입 라벨의 연쇄를 위치·분포와 함께 따로 보고합니다. 단일 횟수만으로 결함이라 판정하지 않습니다. |
| 파일 형식 보존 | Markdown의 `#`·`**`는 구조로 보존하고, DOCX의 장식성 이모지·굵은 본문·가짜 제목만 따로 진단합니다. |
| 장문 원고 | 검사 대상 목록(manifest)과 검토 대장(review ledger)으로 실제 검사·판정 범위를 남기고, 요청이 있을 때만 독자 적합성·장면·논지의 전개를 선택적 대장으로 검토합니다. |
| 안전·비교 검사 | 인용·수치·날짜·조문을 보호하고, 윤문 후보는 같은 기준으로 비교합니다. |
| 반복 검수 수렴 | 최초본과 직전본을 함께 대조하고, 새 결함이 없으면 억지로 다시 쓰지 않습니다. |
| 용어 이관 감사 | 확정 용어를 잠근 뒤 기존어 잔존과 치환 후 동어반복·호응·연어 후보를 다시 검토합니다. |
| 문형·연구 조사 | KCI 조사 상태를 구분하고, 검증되지 않은 수치 규칙을 만들지 않습니다. |

특정 작가의 문체를 흉내 내거나, 입력에 없는 사실·예시·감정을 보태지 않습니다.

### 독립 실행

일반 진단과 표현 편집은 이 스킬의 대장과 전후 대조만으로 마칩니다. 다른 스킬이나 별도 확인 절차는 필요하지 않고, 맡긴 범위의 제목 수정도 직접 합니다. 다만 주장의 뜻이나 문서 구조를 바꾸거나, 여러 파일·자산에 함께 반영하거나, 현행판으로 승격하는 변경은 [편집 변경 계약](references/editorial-change-contract.md)의 기록·통제 절차를 따릅니다. 이런 변경은 프로젝트의 실제 승인자·검토 수신자가 계약과 영향 대장을 확인했다는 수신 확인(accepted ACK)을 남겨야 공식 완료로 봅니다. 이 확인은 변경 사건·대상 파일·범위 목록(manifest)·영향 대장의 해시에 묶이므로 그중 하나라도 바뀌면 다시 받아야 합니다. 스킬이나 자동화의 자체 확인은 수신 확인을 대신하지 못합니다.

## 빠른 사용

아래 사용·설치 안내는 [LICENSE](LICENSE)에 따라 저작권자의 사전 동의를 받은 이용자를 위한 것입니다.

설치 뒤 아래처럼 요청하면 됩니다.

```text
이 글의 AI식 문투를 벗겨 내고 사람이 쓴 것처럼 다듬어 줘.
상투구만 바꾸지 말고 문단의 논리와 호흡을 다시 짜되,
원문의 명제를 강화하거나 새 과정을 넣지 마.
```

윤문은 표준 인간화가 기본입니다. 별도 3단계 강도는 두지 않습니다. 최소 윤문은 수정 범위를 좁히는 선택이며, 의미와 사실을 지키는 기준은 같습니다. 저자 표본이 있어도 명시한 최소 윤문 범위가 우선합니다. 진단만 요청하면 원문 파일은 고치지 않고, 대안은 별도 제한이 없으면 표준 인간화 범위로 제시합니다.

```text
이 문단을 보수적으로 윤문해 줘. 숫자와 직접 인용은 그대로 두고,
각 수정에 짧게 이유를 붙여 줘.
```

```text
AI 티가 나는 상투적 전개·기계적 병렬·번역투만 진단해 줘.
의도한 반복과 직접 인용은 유지하고, 수정할 이유와 수정하지 않을 반례도 적어 줘.
```

번역문은 원문을 함께 주고, 원문이 없을 때에는 `자연스러움만 검토`라고 밝혀 달라고 요청하세요.

```text
원문과 번역문을 대조해 줘. 의미·주체·부정·양태·논리 관계를 먼저 확인하고,
확실한 번역투만 최소 수정해 줘.
```

## 문체 선택 — 기존 검수와 별도

새 문서의 검수·진단·일반 윤문·AI 문투 제거·새 글 작성에서는 여섯 선택지와 ‘문체 변경 없음(원래 요청한 작업 계속)’을 먼저 보여 주고 답을 기다립니다. 문체를 따로 요청하지 않아도 같습니다. 같은 문서에서 이미 명확히 고른 선택은 다시 묻지 않으며, 스킬 코드·설치·목록 자체를 다룰 때에는 문건용 선택을 묻지 않습니다.

| ID | 문체 | 우선하는 기능 |
| --- | --- | --- |
| L | 법률의견서형 | 사안과 질문에 맞는 답·근거·적용 범위 |
| P1 | 설명형 | 개념·근거·조건을 명료하게 설명 |
| P2 | 장면형 | 주어진 상황에서 질문을 발견해 설명으로 연결 |
| P3 | 성찰형 | 주체의 처지와 관계·맥락 설명 |
| P4 | 정밀비평형 | 실제 문구·구조의 차이와 해석 근거 |
| W | 복합체 | 설명형을 바탕으로 필요한 위치만 보완 |

선택 없이 임의로 적용하지 않습니다. 이미 `P1로 다듬어 줘`처럼 골랐다면 메뉴와 선택을 알리고 그대로 진행합니다. 새 문서에는 이전 선택을 자동으로 넘기지 않으며 취소도 가능합니다. ‘문체 변경 없음’을 고르면 새 문체를 적용하지 않고 원래 요청한 작업을 진행합니다. 실행 방식의 기본값을 문체 선택 답으로 간주하지 않습니다. 문체를 골랐어도 `검수만`이라는 수정 제한은 그대로입니다.

[업무 메일](references/correspondence.md)을 다듬을 때는 상대가 물은 내용과 답장을 먼저 맞춰 봅니다. 가령 ‘도면부터 보내 달라’는 부탁을 ‘도면만 보내 달라’로 고치면 나머지 자료는 보내지 않아도 된다고 읽힐 수 있습니다. 검수만 맡기면 이런 차이를 짚고 대안을 드립니다. 직접 반영을 맡기면 원래 부탁의 범위를 지켜 고친 문안을 먼저 드립니다. 짧은 동의나 정정은 그대로 둘 수 있습니다. 도구는 메일 계정에 접속하거나 메일을 보내지 않습니다.

한 통의 초안과 두 판본의 대조에 각각 다음 명령을 쓸 수 있습니다.

```sh
python3 scripts/scan_style.py --input draft.md --mail-brief
python3 scripts/verify_style_gate.py --before draft.md --after edited.md --meaning-brief
```

두 번째 명령은 먼저 볼 대목과 그 이유를 행 번호로 알려 줍니다. 자리만 옮긴 문장에는 원래 문장 번호와 옮긴 뒤의 문장 번호가 나옵니다. 원고와 수정문은 출력하지 않습니다. 기간의 기준, 일의 순서, 요일별 업무도 대조합니다. 문장이 나뉘거나 합쳐지면 조건이 빠지거나 새 약속이 생겼는지 확인합니다. 종료 코드가 0이어도 뜻이 달라졌을 수 있습니다. 상세한 문장과 단서를 보려면 `--meaning-brief`를 빼고 `meaning_review.pairs`를 봅니다. 상세 출력에는 본문이 들어갈 수 있습니다. 형식 검사가 통과해도 문장의 뜻과 발송 적합성은 별도로 확인해야 합니다.

```sh
python3 scripts/style_select.py --format text
python3 scripts/style_select.py --choice P1 --task revise --execution apply
```

이 스크립트는 메뉴와 브리프를 반환하며 실제 글 작성·수정이나 모델 호출은 하지 않습니다. 자세한 선택·적용 기준은 [문체 선택](references/style-selection.md)을 따릅니다. 여섯 문체는 일반적인 표현 원리이며 특정 작가의 고유한 목소리를 흉내 내지 않습니다.

고객에게 보낼 법률의견서나 설명문에서는 권고가 명령처럼 들리는 대목과 독자를 가르치듯 쓴 문장을 짚습니다. 예컨대 “두 날짜를 혼동하지 마십시오”라고 쓰는 대신 각 날짜가 무엇을 뜻하는지 설명합니다. 실제 의무와 기한은 분명히 밝힙니다. [교정 예시와 보존 기준](references/client-tone.md)을 참고하세요.

모든 문체에서 같은 문단의 ‘~좋겠습니다’ 같은 상투 종결 반복을 점검합니다. 권고·가능성·의무의 강도와 격식을 지키면서 문장을 연결하거나 다시 짜며, ‘다·습니다’ 자체를 금지하지 않습니다. [문단 종결 점검](references/paragraph-endings.md)을 참고하세요.

## 어떻게 작동하나요

- 새 문서라면 문체 또는 ‘문체 변경 없음’을 먼저 확인하고 답을 기다립니다.
- 모드·입력 내력·장르·파일 형식·번역 원문·보호 구간을 확인합니다.
- 문체 후보를 위치와 문맥 조건으로만 진단합니다.
- 표준 인간화에서는 빼기·의미 메아리 끊기·다시 짜기·목소리 복원 가운데 문단에 필요한 기능을 씁니다.
- 정보 증가·명사 교체·삭제 잔존 시험으로 유사어 치환 뒤에도 남는 범용 AI 문투를 확인합니다.
- 편집 전 강점 대장과 문단별 의미 명세를 만들고, 감정·판단의 누적과 정보 지연은 축약 불가 연쇄로 따로 보호합니다.
- 의미 명세에서 직접 확인·출처의 주장·전언·추정·유보·반대 심문의 지위를 구분합니다.
- 윤문본의 모든 명제를 원문에 대응시키고, 지나치게 매끈해져 강점과 긴장이 사라지지 않았는지 확인합니다.
- 보호값, 후보 위치의 변화와 문맥 판정, 의미·리듬을 전후 대조합니다.

## 결정적 안전 검사

스킬에는 모델의 문맥 판단을 대체하지 않는 작은 검사기가 함께 들어 있습니다. 직접 인용·날짜·수치·조문 보존과, 지정한 문체 표지의 전후 변화를 확인할 때 씁니다.

    python3 scripts/scan_style.py --input draft.txt
    python3 scripts/verify_style_gate.py --before draft.txt --after edited.txt --target-rule KH-S02
    python3 scripts/verify_strength_ledger.py --baseline draft.txt --candidate edited.txt --ledger strength-ledger.json

`verify_style_gate.py`에서 [보호값](references/protected-spans.md)이 빠지거나 표기가 달라지면 보류합니다. 같은 액수나 기간으로 읽히는 일부 변경은 `protected.notation_changes`에도 표시합니다. [바뀐 문장](references/contextual-verification.md#바뀐-문장을-읽는-순서)은 `meaning_review.pairs`에서 교정 전후를 나란히 볼 수 있습니다. 예를 들어 두 회사의 회신 기한이 서로 바뀌어도 숫자는 모두 남을 수 있습니다. 이런 문장은 편집자가 대조하며 자동 통과 여부에 반영하지 않습니다.

장르가 요구하는 제목의 대조·약어 병기처럼 반복 보존할 후보는 문단을 통째로 잠그지 말고 rule-level allowlist로 분리합니다. 후보는 결과에 남고, 일반 후보(`counts`)와 장르 예외(`allowed_counts`)만 나뉩니다.

    python3 scripts/scan_style.py --input draft.md --allow-profile genre-allow.json --output scan.json

아직 쓰지 않은 원고에는 [작성 전 점검](references/authoring-preflight.md)으로 측정·보존·과교정 경고를 먼저 만듭니다. 숫자 상한을 임의로 만들지 않고, 초고 뒤 `--provenance rule_guided_draft`로 구조 후보와 문단 리듬을 다시 읽습니다.

후보 수 감소만으로 품질이 좋아졌다고 보지 않습니다. 남은 목표 후보와 변경된 행의 후보는 `--adjudication`으로 현 판본의 위치별 문맥 판정과 이유를 함께 넘겨야 하며, 구형 `--preserve-rule`만으로는 통과하지 않습니다. Markdown 인용·설명 상자의 처리를 포함한 자세한 기준은 [상자 역할과 위치별 판정](references/contextual-verification.md)에 있습니다. 강점 대장 검사는 선언한 문자열과 연쇄의 순서만 확인하고, 표현의 성취를 점수로 매기지 않습니다.

DOCX에서는 Markdown 기호를 문자로 찾지 않고 실제 스타일·굵은 글씨·목록·이모지를 진단합니다.

    python3 scripts/scan_docx_format.py --input draft.docx

Markdown의 제목·굵은 표지·이모지·코드 펜스는 사용자가 서식 재설계를 요청하지 않았다면 그대로 둡니다. 아래 검사로 전후 구조가 같은지 확인합니다.

    python3 scripts/verify_markdown_structure.py --before draft.md --after edited.md

사용자가 볼드 제거를 명시했다면 제거 뒤 짧은 라벨이 맨몸으로 남거나 연속 나열의 구조가 흐려지지 않았는지 별도로 점검합니다.

    python3 scripts/audit_emphasis_removal.py --before draft.md --after edited.md

번역 원문을 실제로 받았을 때만 `scan_style.py`에 `--translation-source`를 붙입니다. 직접 만든 공개 시험 표본(fixture) 전체는 다음 명령으로 검증할 수 있습니다.

    python3 scripts/run_regression.py

AI 초안을 사람이 다시 편집한 장문은 작성 내력을 밝혀 구조 후보를 별도 스캔합니다. 결과의 `rule_distribution`과 `cross_document_repeats`는 반복이 어떤 기능을 하는지 먼저 읽을 곳을 알려 주는 우선순위 지표이며, 그대로 고치라는 지시로 쓰지 않습니다.

    python3 scripts/scan_style.py --manifest corpus.json --provenance ai_edited --output scan.json

확정 번역어·표준어를 책 전체에 이관했다면 기존어 잔존과 치환 후 동어반복 후보를 별도로 확인합니다.

    python3 scripts/audit_term_migration.py \
      --manifest migration-manifest.json --term-map term-map.json

term map에는 원어·기존어·확정어·적용 범위·예외를, manifest에는 전후 파일과 실제 검사 범위를 기록합니다. 이 검사는 연어·개념 범위·제목 기능을 자동 판정하지 않으므로, 보고된 모든 확정어 문맥은 사람이 다시 읽어야 합니다. 자세한 계약은 [용어 이관·후유증 검토 계약](references/terminology-migration.md)에 있습니다.

한 기존어가 서로 다른 개념을 가리키는 경우에는 전역 치환을 멈추고, 용례별 `replace·preserve·ask` 결정을 대장에 기록합니다. 변경 전·후 좌표를 함께 점검합니다.

    python3 scripts/audit_selective_terms.py \
      --manifest migration-manifest.json --sense-map sense-map.json

자세한 형식은 [다의어·선별 이관 계약](references/selective-terminology.md)을 따릅니다.

### 장문·다파일 검사 범위

장문에서 검사기가 후보 위치(앵커)를 찾았다는 사실과 모든 문맥을 읽었다는 사실은 다릅니다. 여러 파일은 manifest에 포함·제외와 이유를 먼저 적고, 스캔 뒤에는 모든 앵커의 review ledger를 만듭니다.

```json
{
  "documents": [
    {"id": "chapter-1", "path": "chapter-1.md", "role": "prose"},
    {"id": "bibliography", "path": "bibliography.md", "role": "bibliography", "include": false, "reason": "산문 검토 대상 아님"}
  ]
}
```

    python3 scripts/scan_style.py --manifest corpus.json --output scan.json
    python3 scripts/build_review_ledger.py --scan scan.json --output review-ledger.jsonl
    # review-ledger.jsonl에 실제 검토 방법·판정·이유를 기록한 뒤
    python3 scripts/verify_coverage.py --scan scan.json --ledger review-ledger.jsonl --mode sample

`sample`은 표본 경향만, `residual`은 전수 기계·규칙 분류만, `exhaustive`는 모든 앵커를 사람이 문맥 판정했을 때만 통과합니다. 따라서 결과가 “전수 문맥 검토”라고 말하려면 ledger의 모든 항목이 사람 판정이어야 합니다.

전수 문맥 검토를 마쳤다고 해서 전문을 처음부터 끝까지 읽었다는 뜻은 아닙니다. 전문 검토를 요청받으면 [전문 검토 범위 계약](references/full-corpus-review.md)에 따라 문서의 모든 연속 구간과 구간별 독해 메모를 남깁니다. 이를 끝낼 수 없으면 `부분 검토` 또는 `전수 앵커 검토`로 범위를 낮춰 보고합니다.

장문에서 누구에게 어떻게 읽히는지 또는 장·절의 전개를 함께 검토하려면 독자군·읽는 상황·우선순위 2~4개를 함께 알려 주세요. 선택적으로 [독자 적합성·장문 전개 검토](references/reader-fit-and-trajectory.md)의 대장을 써서, 열린 결말을 억지 결론으로 바꾸지 않았는지와 앞선 약속·전환이 사라지지 않았는지를 사람이 대조합니다.

Markdown 인용 블록은 기본적으로 스캔에서 제외합니다. 조문·표·인용 전문처럼 덩어리째 손대지 않을 구간은 다음 표지 사이에 둡니다.

```html
<!-- k-humanizer:protect-start -->
보호할 전문
<!-- k-humanizer:protect-end -->
```

같은 연결어가 논리 기능상 필요하지만 단조롭게 반복될 때에는 전면 치환하지 않습니다. 보존할 한 사례와 최대 2~6개의 `ask` 선택지만 제시해 저자가 결정하게 합니다.

두 윤문 후보를 비교할 때에는 다음처럼 실행합니다. 이 결과는 검사 기준 통과 여부만 기록하며, 자연스러움의 우열은 순서를 가린 사람 검토로 판단합니다.

    python3 scripts/compare_candidates.py --before draft.txt \
      --candidate candidate-a=edited-a.txt \
      --candidate candidate-b=edited-b.txt \
      --target-rule KH-S02

## 설치

설치 안내는 [LICENSE](LICENSE)에 따라 사전 동의를 받은 이용자를 위한 것입니다. 저장소를 내려받을 수 있다는 사실만으로 이용 허락이 생기지 않습니다.

### 먼저, 내 환경 고르기

| 사용하는 제품 | 권장 경로 | 알아둘 점 |
| --- | --- | --- |
| Claude Code · Codex · Hermes | 아래의 로컬 설치 | 스크립트와 결정적 검사를 모두 사용할 수 있습니다. |
| Gemini CLI | 아래의 로컬 설치(공통 경로 사용) | `install.sh`가 만드는 `~/.agents/skills/k-humanizer`를 읽습니다. |
| Claude.ai | custom skill ZIP 업로드 | Code execution and file creation(새 설정 화면에서는 Create and edit files)을 켜야 합니다. |
| ChatGPT의 Skills | skill ZIP 업로드 | 지원 플랜·워크스페이스 권한이 필요합니다. |
| Claude.ai Project · ChatGPT Project | 지침·참고자료를 직접 넣기 | 대안 경로이며, 번들 스크립트의 자동 실행은 보장하지 않습니다. |

### Claude Code · Codex · Hermes · Gemini CLI (로컬 설치)

이 저장소를 한 번 내려받은 뒤 설치 스크립트를 실행합니다. 스크립트는 현재 저장소를 공통 경로 `~/.agents/skills/k-humanizer`에 연결하고, 선택한 런타임의 스킬 경로에 다시 연결합니다. 기존 `k-humanizer` 설치를 덮어쓰지 않습니다.

```bash
git clone https://github.com/dillettante/k-humanizer.git
cd k-humanizer
./install.sh
```

특정 런타임만 설치하려면 다음 중 하나를 씁니다.

```bash
./install.sh --claude
./install.sh --codex
./install.sh --hermes
```

설치 위치는 다음과 같습니다.

| 런타임 | 스킬 경로 |
| --- | --- |
| Claude Code | `~/.claude/skills/k-humanizer` |
| Codex | `~/.codex/skills/k-humanizer` |
| Hermes | `~/.hermes/skills/k-humanizer` |

Gemini CLI처럼 `~/.agents/skills`를 직접 읽는 도구는 위 공통 경로 연결만으로 스킬을 인식하므로 별도 옵션이 없습니다.

새 세션에서 `K-humanizer` 또는 `$k-humanizer`를 언급하거나, 한국어 산문·번역문의 진단·최소 윤문·표준 인간화·목소리 복원을 자연어로 요청하세요.

### Claude.ai (웹·데스크톱 대화형 Claude)

Claude.ai에서는 이 저장소를 custom skill로 올릴 수 있습니다. 개인 계정(Free·Pro·Max·Ultra)은 **Settings → Capabilities**에서 Code execution and file creation(새 설정 화면에서는 Create and edit files)을 켠 뒤, **Customize → Skills**에서 **+ → + Create skill → Upload a skill**을 고릅니다. Team은 조직 단위에서 Skills가 기본으로 켜져 있고, Enterprise는 조직 소유자가 **Organization settings → Plugins & skills**에서 Skills와 Code execution을 먼저 켜야 합니다. 업로드한 skill은 공유하기 전까지 동료에게 보이지 않으며, Team·Enterprise에서는 공유와 조직 게시 기능을 쓸 수 있습니다. [Claude 공식 안내](https://support.claude.com/en/articles/12512180-use-skills-in-claude)를 따르세요.

업로드 파일은 `k-humanizer/` 폴더가 최상위에 있고 그 안에 `SKILL.md`가 있는 ZIP이어야 합니다. 터미널을 쓸 수 있다면 아래처럼 만듭니다.

```bash
git clone https://github.com/dillettante/k-humanizer.git
zip -r k-humanizer.zip k-humanizer -x '*/.git/*' '*/__pycache__/*'
```

터미널을 쓰지 않는다면 GitHub의 **Code → Download ZIP**으로 받은 파일을 푼 뒤, 최상위 폴더 이름을 `k-humanizer`로 바꾸고 그 폴더를 다시 ZIP으로 압축하세요. 업로드 후 Skills 목록에서 켠 다음, “K-humanizer를 사용해 이 글을 보수적으로 윤문해 줘”처럼 요청합니다.

### ChatGPT Skills (웹·모바일·데스크톱 대화형 ChatGPT)

Skills가 보이는 계정에서는 위에서 만든 같은 ZIP을 올릴 수 있습니다. 사이드바의 **Plugins**에서 **Skills** 탭을 열고 **Add → Upload from your computer**를 고릅니다. 업로드한 skill은 자동 검사를 거친 뒤 쓸 수 있고, 일부는 Needs Review로 표시되어 추가 확인을 요구할 수 있습니다. Skills는 자격이 있는 ChatGPT Business·Enterprise·Healthcare·Edu 계정에서 제공되며, Enterprise·Edu에서는 관리자가 Skills와 업로드 권한을 켜야 합니다. 설치와 동기화 방식은 제품과 화면마다 다를 수 있으므로 쓰는 곳마다 설치 상태를 점검하세요. 자세한 내용은 [ChatGPT 공식 안내](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)에 있습니다.

### Skills 메뉴가 없을 때: 대화형 대안

이 경로로는 스킬이 설치되지 않습니다. 프로젝트 기능에 작업 원칙을 저장해 두고 이어 쓰거나, 일반 채팅에서 요청문으로 같은 기준을 적용합니다.

- **Claude.ai:** Project를 만들고 `SKILL.md`의 작업 원칙을 Project instructions에 넣습니다. 필요한 `references/*.md`만 Project knowledge에 올립니다. [Claude Projects](https://support.claude.com/en/articles/9517075-what-are-projects)는 파일과 프로젝트별 지침을 지원합니다.
- **ChatGPT:** Project를 만들고 **Project settings**의 Instructions에 `SKILL.md`의 핵심 작업 흐름을 넣은 뒤, 필요한 `references/*.md`를 프로젝트 파일로 올립니다. Project는 지침과 파일을 함께 쓰지만, 이 저장소의 Python 검사가 자동 실행된다고 가정하면 안 됩니다. [ChatGPT Projects 안내](https://help.openai.com/en/articles/10169521-projects-in-chatgpt)를 참고하세요. 맞춤 GPT는 OpenAI가 2026년 12월 11일(일부 워크스페이스는 2027년 2월 28일) 종료할 예정이므로 대안으로 권하지 않습니다.
- **일반 채팅:** 원고를 첨부하고 아래 요청문을 매번 함께 보냅니다. 긴 원고는 한 번에 전문 검토를 주장하지 말고, 장·절 단위로 나눠 범위를 기록합니다.

```text
이 원고를 K-humanizer의 표준 인간화로 다듬어 줘. AI 저자 판별이나 탐지 회피는 하지 마.
상투구 치환에 멈추지 말고 번역투·기계적 병렬·결산형 전개·추상 명사화·균일한 리듬을 문단 단위로 해체해 줘.
직접 인용·수치·날짜·조문 인용 표기와 저자의 의도한 반복·호흡은 보존해 줘. 편집 전에 문단별 의미 명세를 잡고,
원문에 없던 명제·강화·인과·과정을 넣지 마. 전문을 읽지 않았다면 그 범위를 명시해 줘. 완성본을 먼저 보여 줘.
```

## 근거와 공개 범위

스킬의 공개 근거 상태와 KCI 조사 방법은 [`references/evidence-status.md`](references/evidence-status.md), [`references/kci-query-manifest.json`](references/kci-query-manifest.json)를 참고하세요. AI 문체 표지의 작동 기준·안전 범위·후보 비교 절차는 [`references/ai-style-taxonomy.md`](references/ai-style-taxonomy.md), [`references/evaluation-contract.md`](references/evaluation-contract.md), [`references/comparison-protocol.md`](references/comparison-protocol.md), [`references/repetition-alternatives.md`](references/repetition-alternatives.md)에 있습니다. 과교정으로 잃기 쉬운 강점과 서사·논증의 순서는 [`references/strength-preservation.md`](references/strength-preservation.md)가 다룹니다. API 응답 원문, 자격 증명, 비공개 원고·문체 규칙·스캔본은 저장소에 포함하지 않습니다.

## 경계

- 저자 판별이나 AI 탐지 회피를 하지 않습니다.
- 숫자, 날짜, 직접 인용, 조문 인용 표기는 기본 보호 구간으로 다룹니다. 법률·학술 용어, 이름, 법령·판결문 본문은 보호 파일 또는 명시 보호 블록으로 지정합니다.
- 출처 귀속, 논증 순서, 장 구성처럼 구조를 바꿀 수 있는 제안은 저자의 확인을 받습니다.
- 표절 판별, 참고문헌 검증, 책 전체의 구조 감사는 전용 도구의 범위입니다.

자세한 작업 흐름과 판단 기준은 [`SKILL.md`](SKILL.md)를 보세요.

## 라이선스

[K-humanizer 사전 동의 이용 라이선스 2.0](LICENSE)을 적용합니다. 저작권자는 GitHub 계정 dillettante입니다. **영리·비영리를 불문하고 저작권자의 사전 명시적 서면 동의**를 받은 경우에만 동의한 범위에서 사용·복제·수정·배포할 수 있습니다. 개인 학습·연구·평가도 자동으로 허용하지 않습니다. 이용을 원하면 이 저장소의 Issues로 요청하세요. 요청이나 댓글만으로는 동의가 성립하지 않으며, 승인은 저작권자가 이메일·전자문서로 따로 보냅니다.

동의받은 이용으로 만든 일반 결과물, 업무수행자·처리업체, 제3자 구성요소의 조건은 LICENSE에 따릅니다. [적용 이력](LICENSE_HISTORY.md)과 [제3자 고지](THIRD_PARTY_NOTICES.md)를 함께 확인하세요.
