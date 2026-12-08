# Agent Settings 시스템 앱

소스는 `system_app/`, Android 패키지는 `com.causalityflinger.agent`, Soong 모듈은 `CausalityAgent`다.
[설정 인터페이스](../interfaces/settings.md)에 저장·통신·상태 의미를 정의한다.
앱은 설정 기능만 제공하며 GUI automation 서비스와 모델 추론 실행은 후속 단계다.

## 사용

1. 에뮬레이터 앱 목록에서 **Agent Settings / 에이전트 설정**을 연다.
2. OpenRouter API 키를 입력하고 **Save key / 키 저장**을 누른다.
3. **Check saved key / 저장된 키 확인**으로 인증을 확인한다. 추론 요청은 발생하지 않는다.
4. **Choose model / 모델 선택**에서 검색·이미지 입력 필터를 사용해 모델을 선택한다.
5. 목록을 사용할 수 없으면 `provider/model-name` 형태의 ID를 직접 입력해 저장한다.

키와 모델은 앱/기기 재시작 뒤 유지된다. 키 삭제는 이 기기에 저장한 사본만 지운다.
앱 데이터 삭제·공장 초기화는 설정을 지운다. 유효한 키는 사용자만 입력하며 저장소/빌드 이미지에 키를 포함하지 않는다.

## AOSP 포함과 증분 빌드

`scripts/build-aosp.sh`는 빌드 잠금을 획득한 뒤 `scripts/sync-system-app.py`로 canonical 소스를
AOSP의 `packages/apps/CausalityAgent/`에 필요한 변경만 복사한다. 소스 수정은 `system_app/`에서 한다.
제품 makefile은 `product.mk`를 inherit해 앱을 `system_ext/priv-app/CausalityAgent/`에 포함한다.
platform 서명을 사용하지만 자체 UID를 유지하며 현재 요청 권한은 INTERNET뿐이다.
에뮬레이터와 husky 빌드 경로를 지원한다. 실물용 이미지/드라이버 준비는 [기기 가이드](pixel-device.md)를 따른다.

저장소 루트에서 시스템 이미지까지 갱신:

```bash
bash scripts/start-aosp-build.sh emulator
```

앱과 계측 테스트만 빠르게 빌드:

```bash
bash scripts/build-system-app.sh
```

두 경로는 같은 고정 Docker 이미지·OUT_DIR·빌드 사용자·잠금을 재사용한다.
출력/캐시를 삭제하지 않는다. 모듈 빌드의 APK는 `system_app/build/`에 복사된다.
모듈 빌드만으로 이미 실행 중인 에뮬레이터의 시스템 이미지는 바뀌지 않는다.
앱 테스트 APK는 제품 이미지에 포함하지 않는다.

## 검증

앱/테스트 빌드 후 전용 AOSP 에뮬레이터에서:

```bash
docker exec causality-aosp-trace adb -s emulator-5556 install -r /workspaces/CausalityFlinger/system_app/build/CausalityAgentTests.apk
docker exec causality-aosp-trace adb -s emulator-5556 shell am instrument -w com.causalityflinger.agent.tests/android.test.InstrumentationTestRunner
```

계측 테스트는 `.test` 접미사의 별도 암호문·Keystore alias·preferences를 사용한다.
사용자가 저장한 실제 키/모델을 덮어쓰지 않는다. 암호화·변조 감지·삭제·설정 지속성·모델 파싱·인증 헤더·오류 비노출·redirect 차단을 검증한다.
실제 유효 키의 인증 성공은 사용자가 앱에 키를 등록한 뒤 확인할 수 있다.

## 확인한 실행 결과

2026-11-24, Android 15 `sdk_phone64_x86_64-trunk_staging-userdebug`에서 시스템 이미지 빌드와 재부팅을 완료했다.
앱의 실제 경로는 `/system_ext/priv-app/CausalityAgent/CausalityAgent.apk`이며
SYSTEM/PRIVILEGED/SYSTEM_EXT 상태, platform 서명 및 별도 UID를 기기에서 확인했다.

| 확인 | 결과 |
| --- | --- |
| 호스트 도구·빌드 동기화 회귀 테스트 | 36개 통과 |
| 실제 시스템 앱을 대상으로 한 Android 계측 테스트 | 16개 통과 |
| OpenRouter 공개 카탈로그 조회·이미지 입력 필터 | 실기 확인 |
| 모델 선택 후 앱 프로세스 종료·재실행 | 선택 유지 확인, 테스트 후 미선택 상태로 복원 |
| 한국어·다크모드·글자 크기 1.3배 | 에뮬레이터 화면 확인 |
| 실제 사용자 API 키 인증 | 키 미제공으로 미실행; 앱의 저장된 키 확인 버튼 사용 |

[검증 기록](../../artifacts/agent-settings/validation.json),
[시스템 앱 테스트 로그](../../artifacts/agent-settings/native-system-tests.log),
[설정 화면](../../artifacts/agent-settings/system-settings-ko.png),
[모델 선택 화면](../../artifacts/agent-settings/system-models-ko.png)을 참조한다.
빌드한 [앱 APK](../../system_app/build/CausalityAgent.apk)는 소스 관리 대상에서 제외한 산출물이다.
