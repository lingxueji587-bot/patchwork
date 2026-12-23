"""Command line interface for patchwork."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import core as C


def _read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _write(path: str, data: bytes) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def _cmd_show(args) -> int:
    pset = C.load_patchset(args.patchset)
    print(f"name:        {pset.name}")
    print(f"schema:      {pset.schema_version}")
    print(f"sha256:      {pset.sha256}")
    if pset.description:
        print(f"description: {pset.description}")
    print(f"patches:     {len(pset.patches)}")
    for i, p in enumerate(pset.patches):
        print(f"  #{i} 0x{p.offset:x}  {p.original.hex()} -> {p.patched.hex()}  {p.note}")
    return 0


def _cmd_validate(args) -> int:
    pset = C.load_patchset(args.patchset)
    data = _read(args.sample) if args.sample else None
    errors = C.validate(pset, data)
    for e in errors:
        print("error:", e)
    if errors:
        print(f"{len(errors)} problem(s)")
        return 1
    print(f"ok: {pset.name} ({len(pset.patches)} patch(es))")
    return 0


def _cmd_apply(args) -> int:
    pset = C.load_patchset(args.patchset)
    data = _read(args.sample)
    out = C.apply(data, pset, allow_hash_mismatch=args.allow_hash_mismatch)
    _write(args.out, out)
    print(f"applied {len(pset.patches)} patch(es): {args.sample} -> {args.out}")
    print(f"input  sha256 {C.sha256_hex(data)}")
    print(f"output sha256 {C.sha256_hex(out)}")
    return 0


def _cmd_revert(args) -> int:
    pset = C.load_patchset(args.patchset)
    data = _read(args.sample)
    out = C.revert(data, pset)
    _write(args.out, out)
    print(f"reverted {len(pset.patches)} patch(es): {args.sample} -> {args.out}")
    print(f"output sha256 {C.sha256_hex(out)}")
    return 0


def _cmd_verify(args) -> int:
    pset = C.load_patchset(args.patchset)
    data = _read(args.sample)
    report = C.verify(data, pset)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"patch set:   {report['patch_set']}")
        print(f"sha256:      {report['sample_sha256']}")
        print(f"hash match:  {report['hash_match']}")
        for p in report["patches"]:
            print(f"  #{p['index']} 0x{p['offset'][2:]:>8s}  {p['state']}")
        c = report["counts"]
        print(f"counts: original={c['original']} patched={c['patched']} "
              f"other={c['other']} out_of_range={c['out_of_range']}")
    if args.json:
        return 0 if report["fully_patched"] else 1
    return 0 if report["fully_patched"] else 1


def _cmd_diff(args) -> int:
    a = _read(args.original)
    b = _read(args.patched)
    if args.sha256_from_original:
        sha = C.sha256_hex(a)
    else:
        sha = None
    pset = C.diff_to_patchset(a, b, name=args.name, sample_sha256=sha,
                              description=args.description or "")
    if not pset.patches:
        print("files are identical")
        return 0
    text = json.dumps(pset.to_dict(), indent=2) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print(f"wrote {args.out} ({len(pset.patches)} patch(es))")
    else:
        sys.stdout.write(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="patchwork", description="Byte-patch definitions: apply, verify, revert, diff")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("show", help="show a patch set")
    s.add_argument("patchset")
    s.set_defaults(func=_cmd_show)

    s = sub.add_parser("validate", help="check a patch set (optionally against a sample)")
    s.add_argument("patchset")
    s.add_argument("--sample")
    s.set_defaults(func=_cmd_validate)

    s = sub.add_parser("apply", help="apply a patch set to a sample")
    s.add_argument("sample")
    s.add_argument("patchset")
    s.add_argument("--out", required=True)
    s.add_argument("--allow-hash-mismatch", action="store_true")
    s.set_defaults(func=_cmd_apply)

    s = sub.add_parser("revert", help="undo a patch set on a patched file")
    s.add_argument("sample")
    s.add_argument("patchset")
    s.add_argument("--out", required=True)
    s.set_defaults(func=_cmd_revert)

    s = sub.add_parser("verify", help="report per-patch state in a sample")
    s.add_argument("sample")
    s.add_argument("patchset")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=_cmd_verify)

    s = sub.add_parser("diff", help="build a patch set from two same-size files")
    s.add_argument("original")
    s.add_argument("patched")
    s.add_argument("--name", required=True)
    s.add_argument("--description", default="")
    s.add_argument("--out")
    s.add_argument("--sha256-from-original", action="store_true")
    s.set_defaults(func=_cmd_diff)
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (C.PatchError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
