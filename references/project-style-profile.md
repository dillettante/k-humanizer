# 프로젝트 문체 프로필

한국어 요청의 표본 분석·후보·등록 설명은 한국어로 작성한다. 제출 전에 이 설명 언어와 원어 인용 보존을 확인한다.

책·연재물·조직 문서의 확정된 표기와 목소리 결정을 K-humanizer의 보편 규칙과 분리해 기록한다. 프로필은 사용자가 승인했거나 충분한 프로젝트 내부 대조로 확인한 값만 담는다.

```json
{
  "scope": "book-or-series-id",
  "number_style": [
    {"context": "measurement", "rule": "project decision", "exceptions": ["quotation", "official name"]}
  ],
  "self_reference": {"preferred": "project decision", "exceptions": ["quotation"]},
  "emphasis": {"markdown_bold": "preserve|review|remove-on-request"},
  "transition": [{"form": "project form", "disposition": "preserve|ask", "reason": "user-approved function"}],
  "register_decisions": [
    {
      "style_decision_key": "approved-decision-id",
      "surface_classes": ["author_prose", "caption", "diagram_label"],
      "target_register": "project-approved register",
      "allowed_endings": ["approved ending family"],
      "exceptions": ["direct_quote", "official_translation", "statute", "model_text"],
      "asset_roles": ["source_text", "generator_template", "editable_asset", "rendered_asset", "embedded_output"]
    }
  ],
  "contrastive_voice": {
    "positive_samples": ["author-approved sample id"],
    "negative_samples": ["author-rejected AI edit id"],
    "differences": [
      {
        "style_decision_key": "approved-decision-id",
        "genres": ["client_reply"],
        "condition": "function and context in which this choice applies",
        "feature": "closure|evaluation_strength|omission|rhythm|concreteness",
        "positive": "observed function", "negative": "rejected pattern",
        "source": "explicit_user_registration|repeated_feedback",
        "authority_ref": "user instruction or project decision id"
      }
    ]
  },
  "approved_by_user": true
}
```

`contrastive_voice`는 좋은 문장의 특징만 모으지 않고 같은 프로젝트에서 저자가 기각한 AI 윤문본과의 차이를 함께 기록한다. 문구나 작가의 고유 비유를 복사하지 말고, 다음과 같은 **선택의 경계**만 남긴다.

- 판단을 한 번만 말하는지 비슷한 평가를 다시 포장하는지
- 문단 끝을 열어 두는지 의미·교훈으로 봉합하는지
- 필요한 생략을 허용하는지 모든 관계를 연결어로 설명하는지
- 구체어와 추상어를 어떤 서술어로 잇는지
- 짧고 긴 문장의 차이가 기능을 갖는지 균일한 리듬으로 평탄화되는지

`register_decisions`는 대량 종결·말높임 이관을 보편 문법 규칙으로 만들지 않기 위한 선택 항목이다. 저자 산문, 직접 인용, 공인 번역, 법령, 모형·수식 텍스트, 캡션·도판을 한 번에 같은 표면으로 취급하지 않는다. `style_decision_key`, `surface_classes`, `target_register`, `allowed_endings`, `exceptions`, `asset_roles`를 한 스키마로 쓴다. 각 자산에는 하나의 class를 붙이지 말고 `register_surfaces[]`에 `path·anchor·surface_class·state·endings·exception`을 한 표면씩 기록한다. 예외 표면은 예외 class와 이유를, 대상 밖 역할은 비적용 이유를 명시한다. 직접 노출되지 않아도 보이는 파생물을 만드는 템플릿·편집 원본은 같은 결정의 전파 대상이다. 본문만 바뀌고 생성 템플릿·렌더·삽입본이 옛 레지스터이면 완료가 아니다.

## 경계

- 숫자 한글·아라비아 표기, 1인칭, 청유형, 볼드 사용량 같은 결정은 다른 저자에게 옮기지 않는다.
- 프로필은 문법이나 사실보다 우선하지 않는다. 공식 명칭·직접 인용·법령·서지 표기는 원자료를 따른다.
- 단일 표본에서 모델이 취향을 추정해 확정하지 않는다. 근거가 부족하면 후보로만 남기고 이번 편집은 표준 인간화로 진행한다. 사용자가 등록을 명시한 선택과 모델의 추정을 구분한다.
- 부정 표본은 `하지 말아야 할 문구 목록`이 아니다. 모델이 취향을 추정할 때에는 기각 이유의 반복 확인이 필요하다. 사용자가 적용 범위와 등록할 선택을 명시했다면 한 사례도 그 범위의 결정으로 기록하며 반복 채택이나 같은 승인을 다시 요구하지 않는다. 어느 경우도 보편 규칙으로 자동 승격하지 않는다.
- 프로필이 `remove-on-request`라고 해도 사용자가 실제 서식 제거를 요청하지 않으면 Markdown 구조를 바꾸지 않는다.
- 확정 용어는 term map, 장르상 규칙 예외는 allow profile, 프로젝트 문체 결정은 이 프로필에 둔다.

프로필의 원고·저자·경로는 프로젝트 내부에만 두고 공개 스킬에는 예시 값이나 실측 횟수를 넣지 않는다.

## 문체 기준 생성·갱신 요청

‘이 승인본들로 내 문체 기준을 만들어줘’라는 요청에는 기존 프로필의 후보를 만든다. 평범한 윤문에 이 절차를 선행 조건으로 붙이지 않는다. 한국어 요청에는 표본 분석·문체 후보·적용 조건·예외와 등록 결과 설명을 한국어로 작성한다. 외국어 원문 인용·고유명칭·코드 필드를 설명 언어와 혼동해 번역하지 않는다.

1. 지정한 표본의 저자·장르·판본·승인 근거와 실제 읽은 구간을 구분한다. 파일명 ‘최종’만으로 승인 상태를 확정하지 않는다. 다른 저자·공동작성본·인용·전문서적은 장르 표현 원리의 자료로 쓸 수 있으나 개인 목소리의 근거로 합치지 않는다.
2. 직접성, 판단·유보의 강도, 종결·호흡, 비유·질문·끝맺음의 기능을 대조한다. 관찰한 선택마다 `표본 ID·구간 → 선택의 기능 → 적용 조건·장르 → 예외·반례`를 연결한다. 표본 수나 문장 길이의 평균을 문체 목표로 만들지 않는다.
3. 일반적인 분석 요청이면 후보를 보여 주고 자동 영구 등록하지 않는다. 명시된 등록 요청이나 적용 가능한 프로젝트 승인 규칙이 있으면 기존 비공개 프로필에 그 범위로 반영한다. 후보의 `approved_by_user`를 실제 승인 없이 true로 두지 말고, 프로젝트 규칙에 따른 결정은 해당 `authority_ref`를 밝힌다. 프로필 경로가 없으면 프로젝트 내부의 후보 문서로 제시하고 공용 스킬에 저장하지 않는다.
4. 기존 결정을 갱신할 때에는 같은 `style_decision_key`와 근거를 연결하고 이전 판본을 보존한다. 단순 재검토로 승인·기각 결정을 해제하지 않는다. 새 명시 지시는 과거 문체보다 우선하며 명확하면 다시 묻지 않는다.

개별 `genres`는 기존 프로젝트 `scope` 안에서만 적용한다. 다른 장르로 확장하려면 새 명시 지시나 그 범위의 근거가 필요하다. 기존 프로필의 필드 누락을 ‘모든 장르에 승인’으로 해석하지 말고 원래 결정의 범위를 따른다. 문체 취향은 사실·수치·인용·의미의 무단 변경 근거가 아니며 명시된 최소 윤문 범위도 넓히지 않는다.

## 선택적 구조 검사

구조화한 프로필은 기존 도구의 `profile` 명령으로 판본·프로젝트·장르·필드·결정 ID 중복을 대조할 수 있다. 새 저장소를 만들지 않으며 이 도구 없이 원문·결정을 직접 대조해도 된다.

```sh
python3 scripts/review_packet.py profile --profile profile.json --expected-sha256 CURRENT_PROFILE_SHA256 --expected-scope PROJECT_ID --genre client_reply --decisions decisions.json
```

`--decisions`는 선택 항목이다. 기존 결정 배열의 `id`를 `style_decision_key`와 연결하고 `status`가 accepted 또는 modified인지, 두 기록의 `authority_ref`가 같은지 검사한다. 생략하면 `authority_link_check: not_run`이다. `genre_match_keys`는 현재 프로젝트 안의 선언된 장르 일치 목록이며 승인·적용 완료가 아니다. 프로젝트 식별자인 `scope`와 장르 목록을 같은 집합으로 비교하지 않는다. 옛 프로필에 새 범위 필드가 없으면 자동으로 모든 장르에 적용하지 말고 원래 결정을 대조한다. 기계 검사는 실제 승인·취향의 타당성·장르 판단·윤문 품질을 인증하지 않는다.
