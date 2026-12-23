# patchwork

Byte-patch definitions (apply, verify, revert, diff) for fixed-size buffers — for lab use such as a documented conditional-branch bypass, or for reapplying a set of offsets to a binary you already analysed.

Languages: [English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

## Contents

| Path | Purpose |
| --- | --- |
| `patchwork/core.py` | `Patch`, `PatchSet`, `load_patchset`, `validate`, `apply`, `revert`, `verify`, `diff_bytes`, `diff_to_patchset` |
| `patchwork/cli.py` | CLI (`patchwork`) with show / validate / apply / revert / verify / diff |
| `patches/silverfox-skip-ed25519.json` | Example patch set: `0x31254` `85 c0` → `31 c0` (SilverFox loader, lab protocol work) |
| `tests/test_core.py` | 28 tests: parsing, validation, apply/revert, verify states, diff, CLI round trip |

## Quick start

```bash
python -m patchwork show patches/silverfox-skip-ed25519.json
python -m patchwork validate patches/silverfox-skip-ed25519.json --sample sample.bin
python -m patchwork apply sample.bin patches/silverfox-skip-ed25519.json --out sample.patched.bin
python -m patchwork verify sample.patched.bin patches/silverfox-skip-ed25519.json --json
python -m patchwork revert sample.patched.bin patches/silverfox-skip-ed25519.json --out sample.orig.bin
python -m patchwork diff a.bin b.bin --name my-patch --sha256-from-original --out my-patch.json
```

## Patch set format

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

- `offset`: integer or hex/binary/0x string; `original` / `patched`: hex bytes (spaces, `0x` prefix allowed).
- `sha256`: optional SHA-256 of the unpatched buffer; when set, `apply` refuses a sample whose hash differs unless `--allow-hash-mismatch` is given.
- Validation: every patch must change something, `original` and `patched` must be the same length, ranges must not overlap, and offsets must stay inside the buffer.
- `verify` reports `original` / `patched` / `other` per patch and exits non-zero unless every patch is in the `patched` state.

## Scope

- The example patch set targets the SilverFox / ValleyRAT loader offset from the campaign report; that offset is a file-offset assumption — confirm it against your own copy before use.
- Patch sets contain no binaries. Everything here is local, offline file processing.

## Install

```bash
pip install -e .
patchwork --help
```

## License

Apache-2.0 — see [LICENSE](LICENSE).
