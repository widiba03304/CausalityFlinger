# OpenRouter 설정 앱 인터페이스

상태: 설정 앱 구현. AgentService/추론 실행 루프는 아직 구현 전이다.
사용자 요청에 따라 기기에 OpenRouter 키를 등록하는 **직접 연결 설정**을 추가했다.
기존 [Gateway 계약](cloud.md)은 이후 서버 경유 배치의 별도 경로로 유지한다.

## 컴포넌트와 연결

| 호출자 → 대상 | 인터페이스 | 전달 데이터 |
| --- | --- | --- |
| 런처 → SettingsActivity | 명시적 Android Activity | 인텐트에 키/모델 값을 받지 않음 |
| SettingsActivity → SettingsRepository | 내부 호출, 직렬 IO executor | 키 저장·삭제·복호화, 선택 모델 읽기 |
| SettingsActivity → OpenRouterClient | 백그라운드 HTTPS GET /api/v1/key | 저장된 키의 Bearer 인증; 키 유효성만 확인 |
| SettingsActivity → ModelPickerActivity | 같은 APK의 비공개 Activity | 선택 후 저장소 재조회 |
| ModelPickerActivity → OpenRouterClient | 백그라운드 HTTPS GET /api/v1/models | 공개 모델 목록; 키 전송 없음 |
| ModelPickerActivity → SettingsRepository | 내부 호출, 직렬 IO executor | model_id/name, 이미지 지원·확인 여부, context_length |
| 향후 같은 APK의 AgentService → SettingsRepository | 내부 호출 예정 | 실제 사용자 설정을 추론 시작 시 읽음 |

API base는 `https://openrouter.ai/api/v1`로 고정한다. 임의 URL/리다이렉트로 Bearer 키를 전달하지 않는다.
키 확인은 메타데이터 조회이며 chat/completions를 호출하지 않는다. 설정 앱은 자동화 작업을 시작하지 않는다.
타 앱이 키를 읽거나 쓰는 Binder/ContentProvider/broadcast/deep link는 제공하지 않는다.
`SettingsActivity`가 exported인 것은 런처 진입을 위한 것이며 인텐트의 설정 값을 신뢰하지 않는다.

## 저장과 상태

- 키: 사용자별 credential-encrypted no-backup 디렉터리의 AES-GCM 암호문. AES 키는 Android Keystore에서 관리한다.
- 키 원문을 SharedPreferences·Bundle·로그·UI 상태 저장에 넣지 않는다. 입력란이 비어 있지 않을 때 화면 캡처를 차단한다.
- 저장 후/화면 이탈 시 입력 원문을 지운다. 회전·백그라운드 전환 때 미저장 키 초안도 폐기한다.
- 키 삭제는 로컬 암호문/Keystore 항목 삭제다. OpenRouter 서버의 키 자체를 폐기하지 않는다.
- API 키의 존재, 저장 성공, 서버 인증 성공은 서로 다른 상태다. 키를 저장했다고 인증 성공으로 표시하지 않는다.
- 모델: CE private preferences에 저장한다. 직접 입력한 모델은 capability 미확인으로 표시하고, 임의로 이미지 지원을 가정하지 않는다.
- 카탈로그: 8 MiB 한도의 앱 전용 cache. 요청 실패 시 이전 목록임을 표시하며 직접 입력은 계속 가능하다.
- 네트워크: connect 10초/read 20초, TLS 검증 기본 유지, redirect 금지, 오류 본문 비노출. 401/403·429·5xx·네트워크 오류를 구분한다.

선택 모델은 고정 기본값 없이 사용자가 결정한다. 목록에서는 텍스트 출력이 가능한 모델을 보여주며
검색·이미지 입력 필터를 제공한다. 카탈로그의 capability는 안내 정보다. 향후 추론 실행 시 실제 모델 지원을 다시 확인해야 한다.

서버 경유 모드로 바꿀 경우 공급자 키를 Gateway로 옮기고 기기 인증을 따로 구성한다.
지금 추가한 키 설정을 Gateway 토큰으로 해석하지 않는다.

공식 API 근거: [모델 목록](https://openrouter.ai/docs/api/api-reference/models/list-all-models-and-their-properties),
[현재 키 확인](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key).
