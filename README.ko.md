# patchwork

고정 크기 버퍼용 바이트 패치 정의(apply / verify / revert / diff)입니다. 실험실에서의 조건 분기 우회나 이미 분석한 바이너리에 오프셋 표를 다시 적용할 때 사용합니다.

언어: [English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

## 내용

| 경로 | 용도 |
| --- | --- |
| `patchwork/core.py` | `Patch`, `PatchSet`, `load_patchset`, `validate`, `apply`, `revert`, `verify`, `diff_bytes`, `diff_to_patchset` |
| `patchwork/cli.py` | CLI(`patchwork`): show / validate / apply / revert / verify / diff |
| `patches/silverfox-skip-ed25519.json` | 예시 패치 세트: `0x31254` `85 c0` → `31 c0`(SilverFox 로더, 실험 프로토콜용) |
| `tests/test_core.py` | 28개 테스트: 파싱, 검증, apply/revert, verify 상태, diff, CLI 왕복 |

## 빠른 시작

```bash
python -m patchwork show patches/silverfox-skip-ed25519.json
python -m patchwork validate patches/silverfox-skip-ed25519.json --sample sample.bin
python -m patchwork apply sample.bin patches/silverfox-skip-ed25519.json --out sample.patched.bin
python -m patchwork verify sample.patched.bin patches/silverfox-skip-ed25519.json --json
python -m patchwork revert sample.patched.bin patches/silverfox-skip-ed25519.json --out sample.orig.bin
python -m patchwork diff a.bin b.bin --name my-patch --sha256-from-original --out my-patch.json
```

## 패치 세트 형식

```json
{
  "schema_version": "1.0",
  "name": "silverfox-skip-ed25519-verify",
  "description": "…",
  "sha256": null,
  "patches": [
    {"offset": "0x31254", "original": "85c0", "patched": "31c0", "note": "test eax,eax -> xor eax,eax"}
  ]
}
```

- `offset`: 정수 또는 16진수/2진수/0x 문자열. `original` / `patched`: 16진 바이트(공백, `0x` 접두사 허용).
- `sha256`: 선택 사항. 패치 전 버퍼의 SHA-256. 설정되면 `apply`는 해시가 맞지 않는 샘플을 거부합니다(`--allow-hash-mismatch`로 허용).
- 검증: 각 패치는 실제로 바이트를 바꿔야 하고, `original`과 `patched` 길이가 같아야 하며, 범위가 겹치지 않고, 오프셋이 버퍼 안에 있어야 합니다.
- `verify`는 패치마다 `original` / `patched` / `other`를 보고하며, 모든 패치가 `patched` 상태가 아니면 0이 아닌 종료 코드를 반환합니다.

## 범위

- 예시 패치 세트는 SilverFox / ValleyRAT 로더 보고서의 오프셋을 대상으로 합니다. 이 오프셋은 파일 오프셋 가정이므로 사용 전에 자신의 사본에서 확인하세요.
- 패치 세트에는 바이너리가 포함되지 않습니다. 모든 것은 로컬 오프라인 파일 처리입니다.

## 설치

```bash
pip install -e .
patchwork --help
```

## 라이선스

Apache-2.0 — [LICENSE](LICENSE) 참조.
