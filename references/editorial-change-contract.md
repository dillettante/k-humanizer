# 편집 변경 계약

`contract_version: 1.0`

K-humanizer가 단독으로 또는 다른 검토자와 함께 주장·문체·구조·출간 사건을 기록할 때 사용하는 공통 계약이다. 일반 진단·표현 편집은 자체 교정 대장과 대조로 완료하며 별도 ACK를 요구하지 않는다. 다만 실제 의미·구조 변경·다자산 반영·현행판 승격에는 이 계약을 적용하고, 공식 완료에는 현재 해시에 결합한 실제 수신자의 accepted ACK가 필요하다. 수신자는 실제 프로젝트 승인자·검토 수신자다. 스킬이나 자동화가 자기 확인을 수신 ACK로 꾸미지 않는다. 특정 책의 고정 파일 목록이 아니라 프로젝트 manifest가 실제 자산 역할과 범위를 정한다.

## 1. 키, 사건, 결정 권한

| 사건 | 도메인 키 | 경계 |
| --- | --- | --- |
| 사실·정의·수치·권고의 의미 또는 근거 수위 변경 | `claim_key` | 표현이 아니라 재사용 가능한 주장 단위 |
| 문체·표기·라벨 결정 | `style_decision_key` | K-Humanizer가 후보와 적용 조건을 기록하고 사용자 승인 또는 프로젝트 규칙이 권한을 부여 |
| 절·사례·표·박스·부록의 이동·삭제·이름 변경·분할·병합 | `structural_change_key` | 위치와 참조 관계가 바뀌는 구조 단위 |
| 현행 배포본을 바꾸는 출간 승격 | `release_event_key` | 파일 생성이 아니라 현재 포인터를 바꾸는 원자적 사건 |

`change_id`는 한 변경의 안정 식별자이고 사건 종류에 맞는 도메인 키는 그 별칭이므로 두 값이 같아야 한다. `event_id`는 그 변경에 새 증거·판정이 생길 때마다 발급하는 불변 `change_event` 식별자다. 기존 사건을 덮어쓰지 않고 `event_chain.previous_event_id`와 `previous_event_hash`로 직전 사건을 잇는다. 최초 사건의 두 값은 `null`이다.

이 문서의 최상위 `change_record`는 불변 사건 그 자체가 아니라, 현재 `change_event`와 별도 `ack_event`들을 모은 **materialized view**다. ACK 추가로 이 view와 `record_hash`는 바뀌어도 원장의 기존 `change_event`, `event_hash`, `ack_event`, `ack_event_hash`는 바뀌지 않는다.

프로젝트의 단일 결정 대장이 키를 한 번만 발급한다. `issuer`는 사건을 기록한 사람·스킬·자동화를 뜻하고, `authority_ref`는 결정을 승인한 권한과 근거를 뜻한다. 둘을 합치지 않는다. 작업 스킬이나 자동화는 스스로 승인 권한이 되지 않는다. 특히 K-Humanizer는 문체 후보를 제안·기록하고, `user_approved` 또는 `project_rule`이 승인하며, 실제 수신자는 인계받은 결정의 계약·영향 대장을 확인한다.

제목·라벨의 글자 모양만 고치는 것은 일반 표현 교정일 수 있다. 이름·번호·참조 대상·논증 역할을 실제로 바꾸면 구조 사건으로 기록한다. 맡긴 파일의 수정 완료와 사건의 공식 완료는 구분한다.

## 2. 공통 봉투

모든 사건에는 다음 필드가 필요하다.

| 필드 | 필수 내용 |
| --- | --- |
| `contract_version` | 문자열 `1.0` |
| `event_type` | `claim`, `style_decision`, `structural_change`, `release_event` 중 하나 |
| `project_id` / `change_id` / `event_id` | 프로젝트·변경·불변 사건 식별자 |
| 도메인 키 | 사건 종류에 맞는 키 하나. 값은 `change_id`와 같음 |
| `event_chain` | 직전 `event_id`와 사건 해시. 최초면 둘 다 `null` |
| `event_hash` / `record_hash` | 각각 불변 `change_event` payload와 현재 materialized view의 정규 해시 |
| `issuer` | 기록 주체의 `kind`, `id` |
| `authority_ref` | `kind`(`user_approved` 또는 `project_rule`), 근거 `ref`, 승인·규칙 스냅샷의 `sha256` |
| `decided_at` | 시간대가 포함된 결정 시각 |
| `supersedes` / `linked_keys` | 대체하는 앞 결정과 영향을 주고받는 다른 키 목록 |
| `basis_artifact` / `target_artifact` | 각각 기준본과 이번 대상의 정확한 `path`, `sha256` |
| `manifest_ref` | 범위 manifest의 `path`, `sha256`, `required_asset_roles` |
| `ledger_ref` | 이 사건의 영향 대장 스냅샷 `path`, `sha256` |
| `scope` | 정확한 `included`와 이유·책임자·활성 상태가 있는 `excluded` |
| `impact_ledger` | 포함 표면의 실제 경로·앵커별 판정 목록 |
| `verification` | `status`, `checked_by`, `checked_at`, 실제 검사 목록 |
| `acknowledgements` | append-only 원장의 별도 `ack_event`와 현재 결합 상태를 모은 view |

해시는 `sha256:<64자리 16진수>`로 기록한다. 정규 직렬화는 이 저장소가 정의한 JSON 프로필을 따른다. 모든 깊이에서 부동소수점을 금지하고, UTF-8·비ASCII 문자열 비이스케이프·Unicode 코드포인트 기준 키 오름차순·공백 없는 `,`와 `:`·표준 `true/false/null`을 쓴다. 이는 RFC 8785 전체 구현을 주장하지 않는다. `event_hash`는 최상위 `event_hash`, `record_hash`, `acknowledgements`를 뺀 현재 사건 payload를 해시한다. `ack_event_hash`는 파생 필드 `binding_status`와 자기 해시를 뺀 ACK payload를 해시한다. `record_hash`는 자기 해시만 뺀 materialized view 전체를 해시한다.

`basis_artifact`는 baseline 또는 직전 채택본이고 `target_artifact`는 이번 current다. 둘이 같다는 주장도 해시로 증명한다. `supersedes`와 `linked_keys`는 관계를 표현할 뿐 이전 기록을 지우지 않는다.

## 3. 역할 기반 범위와 영향 대장

`candidate_surfaces` 같은 고정 문자열 목록만으로 범위를 닫지 않는다. `manifest_ref.required_asset_roles`에 그 프로젝트의 실제 역할을 적고, `scope.included` 또는 `scope.excluded`에서 각 역할의 실제 표면을 선언한다. 역할 예시는 본문, 목차, 캡션, 도판 원본, 렌더링 자산, 부록, 메타데이터, 현재판 포인터이며 프로젝트에 맞게 더하거나 뺀다.

`scope.included`의 각 행에는 `surface_id`, `path`, `anchor`, `asset_role`, `applicability`(`applicable` 또는 `not_applicable`), `historical`을 적는다. `scope.excluded`에는 같은 위치 정보와 `reason`, `owner`, `active`를 적는다. 막연한 “범위 밖”은 이유가 아니다.

`impact_ledger`의 각 행은 다음을 포함한다.

```json
{
  "surface_id": "surface-001",
  "path": "manuscript/ch01.md",
  "anchor": "heading:example",
  "asset_role": "source_text",
  "source_or_derivative": "source",
  "historical": false,
  "verdict": "updated",
  "reason": "승인 결정을 원본에 반영",
  "checked_by": "editor-id",
  "checked_at": "2026-09-08T10:00:00+09:00"
}
```

`source_or_derivative`는 `source`, `derivative`, `external` 중 하나다. 종결 판정은 `updated`, `checked_unchanged`, `intentionally_different`, `history_preserved`, `checked_absent`다. `checked_unchanged`는 해당 결정을 문맥으로 대조했으나 이미 맞아서 그대로 둔 경우이며, 의도된 차이를 유지하는 `intentionally_different`와 다르다. `unreviewed`, `blocked`, `conflict`는 미종결 판정이다. 모든 판정에는 해당 변경과 위치를 연결하는 이유를 남기고, `history_preserved`는 `historical: true`인 표면에만 쓴다. 검색 결과가 없으면 정확한 역할·경로·앵커에서 `checked_absent`를 남긴다.

단일 문장의 표현만 고치고 다른 자산·결정으로 인계하지 않는 작업은 기존 교정 대장의 위치·전후 문안·이유·보존 사항·검증으로 충분하다. 이 공통 계약을 위한 별도 사건·해시·ACK를 만들려고 작업을 확대하지 않는다. 실제 다자산 인계·의미/구조 변경·현행판 승격에서는 이 계약을 사용하되 각 변경과 무관한 전체 파일 목록을 영향 대장에 복제하지 않는다. 검사 통과는 필드·연결의 확인일 뿐 위치별 판단의 타당성을 인증하지 않는다.

## 4. 완료와 별도 ACK 사건

`verification.status`는 다음 다섯 값만 쓴다.

| 상태 | 의미 |
| --- | --- |
| `complete_all` | 모든 포함·적용 표면이 종결됐고 미종결 판정과 활성 제외가 없음 |
| `complete_in_scope` | 모든 포함·적용 표면이 종결됐고 미종결 판정은 없지만 이유·책임자가 있는 활성 제외는 남을 수 있음 |
| `partial` | 일부를 검토했지만 누락 또는 미종결 판정이 남음 |
| `blocked` | 권한·원본·외부 값·수신 확인 등 명시한 사유로 해당 공식 절차를 진행하거나 완료할 수 없음 |
| `not_run` | 아직 검증하지 않음 |

ACK는 변경 사건을 고쳐 쓰는 필드가 아니라 수신자가 append-only 원장에 추가하는 별도 불변 사건이다. `acknowledgements` view의 각 행에는 `ack_event_id`, `ack_event_hash`, `change_id`, 확인한 `event_id`, 그 사건 payload의 `change_event_hash`, `receiver`, `status`, `checked_by`, `checked_at`, `target_sha256`, `manifest_sha256`, `ledger_sha256`, 파생 `binding_status`가 필요하다. 불변 `status`는 `accepted`, `conflict`, `pending` 중 하나이고, 현재 view가 계산하는 `binding_status`는 `current` 또는 `stale`이다. 대상·manifest·ledger 해시, 확인 대상 `event_id`, `change_event_hash` 중 하나라도 바뀌면 앞 ACK 사건을 수정하지 않고 view에서 `stale`로 계산하며 새 ACK가 필요하다. 완료 상태에는 현재 결합 상태의 `accepted` ACK가 있어야 하고 현재 결합 상태의 `conflict`가 없어야 한다.

`accepted`는 편집 판단 전체에 동의했다는 뜻이 아니라 수신자가 계약과 영향 대장을 확인했다는 뜻이다. `conflict`에는 충돌하는 층·키·근거를 연결하고, `pending`에는 책임자와 다음 확인 조건을 남긴다. `checked_by`나 `checked_at`이 없으면 ACK로 세지 않는다.


### 작업 완료와 필드 상태의 구분

`release_event.to_status: candidate`는 출간 사건의 상태, `verification.status: partial`은 검토 표면의 누락·미종결, ACK의 `status: pending`은 수신 확인 대기다. 서로 대체하지 않는다.

| 실제 상태 | 기록과 허용되는 보고 |
| --- | --- |
| 일반 단독 표현 편집을 대조까지 마침 | 교정 대장·diff에 “기록한 범위의 수정·검토 완료”. 공통 사건을 억지로 만들지 않음 |
| 공식 사건의 일부 표면이 미검토 | `verification.status: partial`, 실제 미검토·미종결 표면 기록 |
| 표면 대조는 끝났으나 현재 accepted ACK만 없음 | 공식 완료를 선언하지 않음. `verification.status: blocked`, `verification.reason: 현재 수신 확인 대기`를 기록하고 검사 목록에는 완료한 표면 대조를 명시. ACK가 실제로 기록됐으면 그 `status: pending`. 미검토 표면을 지어내 partial로 바꾸지 않음 |
| 필요한 표면·검증·현재 accepted ACK가 모두 갖춰짐 | 제외 유무에 맞는 `complete_all` 또는 `complete_in_scope`. 출간 승격은 추가 출간 조건도 충족 |

ACK 대기 중 편집 결과 전달은 가능하나 공식 사건 완료·출간 승인·현행판 승격으로 올려 쓰지 않는다. 실제 수신자가 확인한 뒤 새 증거 사건과 ACK를 기록하고 현 해시를 다시 검증한다. 사용자 편집 지시는 지정 범위의 실행 권한이며 그 자체로 아직 만들지 않은 사건 해시의 수신 ACK는 아니다.

## 5. 사건별 최소 필드

- `claim`: `claim_change.before`, `claim_change.after`, `claim_change.evidence_effect`를 기록한다.
- `style_decision`: `style_decision.condition`, `before_example`, `after_example`, `preserved_meaning`을 기록한다. 미승인 `ask` 후보에는 키를 발급하지 않는다.
- `structural_change`: `structural_change.operation`, `target`, `before_state`, `after_state`, `inbound_reference_check`, `parallel_balance`, `local_sufficiency`를 기록한다. `parallel_balance.status`는 `preserved|updated|not_applicable|conflict`, `local_sufficiency.status`는 `sufficient|updated|not_applicable|insufficient|conflict` 중 하나이며 `conflict`와 `insufficient`는 완료를 막는다. 발견된 각 참조에는 위치와 `updated`, `retargeted`, `removed`, `intentionally_preserved` 중 하나의 처분이 필요하다. 참조가 없으면 검색 단서와 확인자를 포함한 `checked_absent`를 남긴다.
- `release_event`: `release_event.from_status`, `to_status`, `content_version`, `layout_version`, `release_id`, 해시가 있는 `current_pointer`를 기록한다. 상태는 `candidate|internal_qa_pass|external_values_pending|production_approved|superseded` 중 하나다. 출간 승격의 원자성과 렌더링 계보는 프로젝트의 출간 정합성 절차를 따른다.

자동 검증은 봉투와 닫힘 조건을 확인할 뿐, 문체 결정·구조 판단·출간 승인 자체를 대신하지 않는다.

## 자동 검사 입력

K-humanizer의 공식 완료 검사는 `scripts/validate_workflow_contract.py --kind editorial-change --input change.json --manifest-snapshot manifest.json`으로 실행한다. manifest snapshot이 없으면 complete 상태는 거부한다. blocked 상태에는 구체적 reason이 필요하다. 경로·필드 검사만 통과한 것을 실제 독해·의미·권리·출간 승인으로 쓰지 않는다.
