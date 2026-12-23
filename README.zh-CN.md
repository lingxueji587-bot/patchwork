# patchwork

面向定长缓冲区的字节补丁定义（apply / verify / revert / diff）——用于实验环境里的已记录条件分支绕过，或把手头分析过的二进制按偏移表批量重打。

语言：[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

## 内容

| 路径 | 用途 |
| --- | --- |
| `patchwork/core.py` | `Patch`、`PatchSet`、`load_patchset`、`validate`、`apply`、`revert`、`verify`、`diff_bytes`、`diff_to_patchset` |
| `patchwork/cli.py` | 命令行（`patchwork`）：show / validate / apply / revert / verify / diff |
| `patches/silverfox-skip-ed25519.json` | 示例补丁集：`0x31254` `85 c0` → `31 c0`（银狐加载器，实验协议用） |
| `tests/test_core.py` | 28 项测试：解析、校验、apply/revert、verify 状态、diff、CLI 往返 |

## 快速开始

```bash
python -m patchwork show patches/silverfox-skip-ed25519.json
python -m patchwork validate patches/silverfox-skip-ed25519.json --sample sample.bin
python -m patchwork apply sample.bin patches/silverfox-skip-ed25519.json --out sample.patched.bin
python -m patchwork verify sample.patched.bin patches/silverfox-skip-ed25519.json --json
python -m patchwork revert sample.patched.bin patches/silverfox-skip-ed25519.json --out sample.orig.bin
python -m patchwork diff a.bin b.bin --name my-patch --sha256-from-original --out my-patch.json
```

## 补丁集格式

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

- `offset`：整数或十六进制/二进制/0x 字符串；`original` / `patched`：十六进制字节（允许空格与 `0x` 前缀）。
- `sha256`：可选，未打补丁缓冲区的 SHA-256；设置后，`apply` 会对哈希不符的样本报错，除非给出 `--allow-hash-mismatch`。
- 校验：每条补丁必须真的改变字节，`original` 与 `patched` 长度一致，区间不重叠，偏移不越界。
- `verify` 逐条报告 `original` / `patched` / `other`；除非全部补丁都处于 `patched` 状态，否则返回非零退出码。

## 范围

- 示例补丁集针对银狐 / ValleyRAT 加载器报告中的偏移；该偏移按文件偏移假设给出，使用前请在自己手上的副本上确认。
- 补丁集不含二进制文件；本工具全部是本地离线的文件处理。

## 安装

```bash
pip install -e .
patchwork --help
```

## 许可

Apache-2.0 — 见 [LICENSE](LICENSE)。
