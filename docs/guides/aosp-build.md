> 이 문서의 명령은 저장소 루트에서 실행합니다. 기존 환경·실행 기록을 옮긴 운영 가이드이며, 새 서비스 인터페이스의 구현 완료를 뜻하지 않습니다.

현재 빌드에는 [OpenRouter 설정 시스템 앱](agent-settings.md)도 포함합니다.
`system_app/` 변경분을 AOSP에 반영한 뒤 기존 출력과 캐시를 재사용합니다.

## AOSP 소스 수정 및 빌드 준비

소스 체크아웃 위치는 `aosp/android-15.0.0_r1`이며,
공식 `android-15.0.0_r1` 태그를 사용합니다. 현재 AVD와 같은
Android 15 / API 35의 x86_64 에뮬레이터용 소스입니다.
Google APIs 이미지의 빌드 번호까지 일치하는 소스라는 의미는 아닙니다.
이 버전의 에뮬레이터 제품은 `sdk_phone64_x86_64`이며
Pixel 8 Pro 하드웨어 프로필과 조합해 사용합니다.

소스 동기화 상태는 `artifacts/aosp-sync-status.json`, 로그는
`artifacts/aosp-sync.log`에서 확인합니다. `state: complete`일 때만
전체 소스 동기화가 성공한 상태입니다.

```bash
cat artifacts/aosp-sync-status.json
tail -f artifacts/aosp-sync.log
```

동기화 스크립트는 얕은 체크아웃과 8개 동시 작업을 사용하며,
디스크 여유가 120GiB 미만이면 동기화를 중단합니다.
업데이트된 devcontainer 이미지에는 AOSP 빌드 패키지를 추가했습니다.
기존 컨테이너는 **Dev Containers: Rebuild Container**로 다시 생성해야 합니다.
에뮬레이터용 전체 빌드는 아래의 증분 빌드 절차로 실행합니다.
기존 AVD의 이미지 교체 및 실물 플래시는 자동 실행하지 않습니다.

서버 점검 결과는 `artifacts/aosp-server-check.json`에 저장했습니다.
CPU/RAM은 충분하며, 전체 빌드 전 디스크 여유 공간 추가 확보를 권장합니다.
공식 기준은 소스와 빌드에 최소 400GB 및 RAM 64GB입니다.
소스와 빌드 산출물은 바인드 마운트 경로에 두고,
잔여 공간이 적은 Docker 저장소(`/data3/docker`)의 writable layer에
생성하지 않도록 해야 합니다.

참고: [AOSP 개발 환경 요구 사항](https://source.android.com/docs/setup/start/requirements),
[AOSP 에뮬레이터 빌드](https://source.android.com/docs/setup/test/avd).


## 증분 빌드와 캐시 보존

Docker 호스트에서 아래 명령으로 에뮬레이터용 전체 빌드를 시작합니다.
백그라운드 컨테이너 `causality-aosp-builder`에서 실행됩니다.

```bash
bash scripts/start-aosp-build.sh emulator
cat artifacts/aosp-build-status.json
tail -f artifacts/aosp-build-latest.log
docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' causality-aosp-builder
```

코드 수정 후에도 **같은 명령을 다시 실행**합니다. `clean`, `clobber`,
출력 폴더 삭제, 전체 소스 재동기화는 빌드 스크립트에서 실행하지 않습니다.
Soong/Ninja의 중간 산출물·의존성·실행 로그가 `aosp-out/`에 남아
변경의 영향을 받는 작업을 다시 수행합니다. 별도의 ccache는 활성화하지 않습니다.

빌드 도구 이미지 ID는 `aosp-cache/builder-image.txt`에 고정하고,
컨테이너 내부 경로(`/workspaces/CausalityFlinger`), 사용자 UID,
호스트명·빌드 사용자명 및 제품/변형도 유지합니다.
`aosp-cache/home`에는 빌드 사용자의 홈과 도구 캐시가 남습니다.
빌드 설정이 기존 출력과 달라지면 파일을 지우지 않고 중단합니다.
브랜치/도구를 의도적으로 바꿀 때는 별도 출력 경로를 검토해야 합니다.

컨테이너를 삭제해도 소스·출력·홈 캐시는 호스트 바인드 마운트에 유지됩니다.
이 디렉터리들을 정리하거나 고정된 Docker 이미지를 prune하지 마세요.
재시작할 때마다 컨테이너만 새로 만들고 기존 출력 디렉터리를 그대로 사용합니다.
Docker writable layer에 빌드 산출물을 넣지 않습니다.

빌드 동시 작업은 기본 16개, 컨테이너 제한은 CPU 24개/RAM 160GiB입니다.
전체 첫 빌드는 최소 180GiB, 성공한 출력의 재빌드는 최소 50GiB 여유를 확인합니다.
실행 중 디스크 여유가 50GiB 아래로 내려가면 중단하며 중간 산출물은 보존합니다.
상태 JSON과 실행별 로그는 `artifacts/`에 저장됩니다.
첫 빌드가 성공하면 동일 명령으로 증분 빌드를 다시 확인할 수 있습니다.

### 이 서버에서 확인한 빌드 결과

Android 15 `android-15.0.0_r1`, `sdk_phone64_x86_64-trunk_staging-userdebug`로
전체 빌드와 무변경 증분 빌드를 모두 성공했습니다.

| 검증 | 결과 |
| --- | --- |
| 첫 실행 전체 소요 시간(환경 설정 포함) | 8,194초, 약 2시간 17분 |
| 새 컨테이너에서 무변경 재빌드 전체 소요 시간 | 241초, 약 4분 |
| 재빌드의 Ninja 결과 | `ninja: no work to do.` |
| 재빌드의 Clang/Javac 작업 | 0건 |
| 네이티브 오브젝트 표본 | 500/500개 크기·수정 시각·inode 유지 |
| Java 컴파일 JAR 표본 | 100/100개 크기·수정 시각·inode 유지 |

위 시간은 코드 변경 없는 검증 실행의 기록입니다. 실제 코드 수정 후에는
변경된 모듈과 그 의존 대상만 다시 빌드하므로 소요 시간이 달라집니다.
검증 보고서는 `artifacts/aosp-cache-verification.json`, 첫 빌드 상태는
`artifacts/aosp-first-build-status.json`에 저장했습니다.

생성된 커널·시스템·벤더·램디스크 이미지는
`aosp-out/sdk_phone64_x86_64/target/product/emu64x/`에 있습니다.
기존에 실행하던 Google APIs AVD에 이미지를 교체하지는 않았습니다.


### 2026-11-26 실기기 빌드 전환

**추가 호환성 검사에서 r34 드라이버의 펌웨어 요구사항 불일치를 확인해 해당 소스 준비를 중단했다.**
아래는 준비한 디스크 배치이며, 실기기 빌드·플래시가 성공한 상태가 아니다.
[OS 호환성 검사](pixel-device.md)를 참조한다.

사용자의 명시적인 요청으로 `aosp-out/sdk_phone64_x86_64` 출력을 삭제했다.
[삭제 기록](../../artifacts/pixel-device/x86-build-removal.json)에 따르면 약 89.16GiB를 확보했고,
삭제 직후 프로젝트 디스크 여유는 약 134.41GiB였다. 위 에뮬레이터 증분 빌드 기록은 삭제 전의 검증이다.
AOSP 소스·공용 도구 캐시·별도로 복사된 에뮬레이터 실행 이미지는 유지했다.
앱 SDK 빌드에 필요한 공용 framework 헤더 16MB는 `aosp-cache/platform-headers/`에 보존했고
Agent/Bridge SDK 빌드 도구는 기존 출력이 없으면 이 파일을 사용한다.

실기기용 소스는 별도 `aosp/android-15.0.0_r34`에 준비한다.
출력은 `/home/minjaekim/CausalityFlinger-aosp-out`의 별도 디스크를 사용하며
`aosp-out/aosp_husky`는 해당 제품 출력으로 연결된다.
`start-aosp-build.sh`의 `AOSP_OUTPUT_HOST_DIR`을 사용하면 컨테이너 내부 출력 경로는 유지하면서
호스트 출력 디스크를 선택할 수 있다. 빌드 감시기는 소스와 출력 디스크를 모두 검사한다.

```bash
AOSP_OUTPUT_HOST_DIR=/home/minjaekim/CausalityFlinger-aosp-out \
  bash scripts/start-aosp-build.sh husky aosp/android-15.0.0_r34
```

이 명령은 소스 전체 동기화·계측 이식·일치하는 드라이버 설치를 마친 뒤 사용한다.
[실기기 점검·전송 경로](pixel-device.md)와 [소스 준비 상태](../../artifacts/pixel-device/husky-source-sync-status.json)를 참조한다.
