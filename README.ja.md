# patchwork

固定長バッファ向けのバイトパッチ定義（apply / verify / revert / diff）です。実験環境での条件分岐バイパスや、解析済みバイナリへの偏移表による再適用に使います。

言語: [English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

## 内容

| パス | 目的 |
| --- | --- |
| `patchwork/core.py` | `Patch`、`PatchSet`、`load_patchset`、`validate`、`apply`、`revert`、`verify`、`diff_bytes`、`diff_to_patchset` |
| `patchwork/cli.py` | CLI（`patchwork`）：show / validate / apply / revert / verify / diff |
| `patches/silverfox-skip-ed25519.json` | サンプルパッチセット：`0x31254` `85 c0` → `31 c0`（SilverFox ローダー、実験用プロトコル検証） |
| `tests/test_core.py` | 28 件のテスト：解析、検証、apply/revert、verify の状態、diff、CLI のラウンドトリップ |

## クイックスタート

```bash
python -m patchwork show patches/silverfox-skip-ed25519.json
python -m patchwork validate patches/silverfox-skip-ed25519.json --sample sample.bin
python -m patchwork apply sample.bin patches/silverfox-skip-ed25519.json --out sample.patched.bin
python -m patchwork verify sample.patched.bin patches/silverfox-skip-ed25519.json --json
python -m patchwork revert sample.patched.bin patches/silverfox-skip-ed25519.json --out sample.orig.bin
python -m patchwork diff a.bin b.bin --name my-patch --sha256-from-original --out my-patch.json
```

## パッチセット形式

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

- `offset`：整数または 16 進/2 進/0x 文字列。`original` / `patched`：16 進バイト（空白・`0x` 接頭辞可）。
- `sha256`：任意。未パッチバッファの SHA-256。設定時、`apply` はハッシュが合わないサンプルを拒否します（`--allow-hash-mismatch` で許可）。
- 検証：各パッチは必ずバイトを変更し、`original` と `patched` の長さが一致し、範囲が重複せず、オフセットがバッファ内にあること。
- `verify` はパッチごとに `original` / `patched` / `other` を報告し、すべて `patched` でない限り非ゼロ終了します。

## 範囲

- サンプルパッチセットは SilverFox / ValleyRAT ローダーのレポートにあるオフセット向けです。このオフセットはファイルオフセットの想定なので、使用前に各自のコピーで確認してください。
- パッチセットにバイナリは含まれません。すべてローカル・オフラインのファイル処理です。

## インストール

```bash
pip install -e .
patchwork --help
```

## ライセンス

Apache-2.0 — [LICENSE](LICENSE) を参照。
