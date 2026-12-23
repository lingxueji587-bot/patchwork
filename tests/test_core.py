"""Tests for patchwork (byte-patch definitions)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from patchwork import core as C  # noqa: E402

EXAMPLE = os.path.join(ROOT, "patches", "silverfox-skip-ed25519.json")


def _pset(patches, name="t", sha256=None, description=""):
    return C.PatchSet(name=name, patches=patches, sha256=sha256, description=description)


class TestHelpers(unittest.TestCase):
    def test_hex_roundtrip(self):
        self.assertEqual(C.hex_to_bytes("85 C0"), b"\x85\xc0")
        self.assertEqual(C.hex_to_bytes("0x31c0"), b"\x31\xc0")

    def test_hex_odd(self):
        with self.assertRaises(C.PatchError):
            C.hex_to_bytes("abc")

    def test_parse_offset(self):
        self.assertEqual(C.parse_offset(16), 16)
        self.assertEqual(C.parse_offset("0x10"), 16)
        self.assertEqual(C.parse_offset("0b100"), 4)
        with self.assertRaises(C.PatchError):
            C.parse_offset("zzz")


class TestPatchSetIO(unittest.TestCase):
    def test_load_example(self):
        ps = C.load_patchset(EXAMPLE)
        self.assertEqual(ps.name, "silverfox-skip-ed25519-verify")
        self.assertEqual(ps.patches[0].offset, 0x31254)
        self.assertEqual(ps.patches[0].original, b"\x85\xc0")
        self.assertEqual(ps.patches[0].patched, b"\x31\xc0")
        self.assertIsNone(ps.sha256)
        self.assertEqual(C.validate(ps), [])

    def test_bad_sha(self):
        raw = {"name": "x", "sha256": "aa", "patches": []}
        with self.assertRaises(C.PatchError):
            C.patchset_from_dict(raw)

    def test_missing_name(self):
        with self.assertRaises(C.PatchError):
            C.patchset_from_dict({"patches": []})

    def test_patch_needs_fields(self):
        with self.assertRaises(C.PatchError):
            C.patchset_from_dict({"name": "x", "patches": [{"offset": 1}]})

    def test_to_dict_roundtrip(self):
        ps = _pset([C.Patch(0x10, b"\x01\x02", b"\x03\x04", "n")], name="r")
        back = C.patchset_from_dict(json.loads(json.dumps(ps.to_dict())))
        self.assertEqual(back.to_dict(), ps.to_dict())


class TestValidate(unittest.TestCase):
    def test_empty(self):
        self.assertTrue(any("no patches" in e for e in C.validate(_pset([]))))

    def test_length_mismatch(self):
        ps = _pset([C.Patch(0, b"\x01\x02", b"\x03")])
        self.assertTrue(any("length mismatch" in e for e in C.validate(ps)))

    def test_identical(self):
        ps = _pset([C.Patch(0, b"\x01", b"\x01")])
        self.assertTrue(any("identical" in e for e in C.validate(ps)))

    def test_overlap(self):
        ps = _pset([C.Patch(0, b"\x01\x02\x03", b"\x04\x05\x06"),
                    C.Patch(2, b"\x03", b"\x07")])
        self.assertTrue(any("overlaps" in e for e in C.validate(ps)))

    def test_out_of_range_and_negative(self):
        ps = _pset([C.Patch(-1, b"\x01", b"\x02"), C.Patch(10, b"\x01", b"\x02")])
        errs = C.validate(ps)
        self.assertTrue(any("negative" in e for e in errs))
        self.assertTrue(any("beyond" in e for e in C.validate(ps, b"short")))


class TestApplyRevert(unittest.TestCase):
    def test_apply_and_revert(self):
        data = bytes(range(64))
        p = [C.Patch(4, data[4:6], b"\xff\xfe"), C.Patch(20, data[20:21], b"\x00")]
        ps = _pset(p)
        out = C.apply(data, ps)
        self.assertEqual(out[4:6], b"\xff\xfe")
        self.assertEqual(out[20:21], b"\x00")
        self.assertEqual(len(out), len(data))
        self.assertEqual(C.revert(out, ps), data)

    def test_apply_hash_mismatch(self):
        data = b"\x00" * 16
        ps = _pset([C.Patch(0, b"\x00", b"\xff")], sha256="00" * 31 + "01")
        with self.assertRaises(C.PatchError) as cm:
            C.apply(data, ps)
        self.assertIn("SHA-256 mismatch", str(cm.exception))
        self.assertEqual(C.apply(data, ps, allow_hash_mismatch=True)[0], 0xFF)

    def test_apply_original_mismatch(self):
        ps = _pset([C.Patch(0, b"\xaa", b"\xbb")])
        with self.assertRaises(C.PatchError) as cm:
            C.apply(b"\x00" * 4, ps)
        self.assertIn("expected aa", str(cm.exception))

    def test_apply_twice_fails(self):
        ps = _pset([C.Patch(0, b"\x01", b"\x02")])
        once = C.apply(b"\x01\x00", ps)
        with self.assertRaises(C.PatchError):
            C.apply(once, ps)


class TestVerify(unittest.TestCase):
    def setUp(self):
        self.data = b"\x00" * 0x20
        self.ps = _pset([C.Patch(0, b"\x00\x00", b"\x31\xc0")])

    def test_original(self):
        r = C.verify(self.data, self.ps)
        self.assertEqual(r["counts"]["original"], 1)
        self.assertFalse(r["fully_patched"])
        self.assertTrue(r["untouched"])

    def test_patched(self):
        out = C.apply(self.data, self.ps)
        r = C.verify(out, self.ps)
        self.assertTrue(r["fully_patched"])
        self.assertEqual(r["counts"]["patched"], 1)

    def test_other(self):
        r = C.verify(b"\x99" + b"\x00" * 0x1F, self.ps)
        self.assertEqual(r["counts"]["other"], 1)

    def test_out_of_range(self):
        r = C.verify(b"\x00", self.ps)
        self.assertEqual(r["counts"]["out_of_range"], 1)

    def test_hash_match(self):
        data = b"\xaa" * 8
        ps = _pset([C.Patch(0, b"\xaa", b"\xbb")], sha256=C.sha256_hex(data))
        self.assertTrue(C.verify(data, ps)["hash_match"])
        self.assertFalse(C.verify(b"\xab" * 8, ps)["hash_match"])


class TestDiff(unittest.TestCase):
    def test_diff_runs_and_apply(self):
        a = bytearray(64)
        b = bytearray(64)
        b[2:4] = b"\x11\x22"
        b[30] = 0x77
        b[40:43] = b"\x01\x02\x03"
        patches = C.diff_bytes(bytes(a), bytes(b))
        self.assertEqual(len(patches), 3)
        self.assertEqual([p.offset for p in patches], [2, 30, 40])
        ps = C.diff_to_patchset(bytes(a), bytes(b), name="d")
        self.assertEqual(ps.sha256, C.sha256_hex(bytes(a)))
        self.assertEqual(C.apply(bytes(a), ps), bytes(b))

    def test_diff_identical(self):
        self.assertEqual(C.diff_bytes(b"\x00" * 8, b"\x00" * 8), [])

    def test_diff_size_mismatch(self):
        with self.assertRaises(C.PatchError):
            C.diff_bytes(b"\x00", b"\x00\x00")


class TestCli(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "patchwork", *args], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8",
        )

    def test_apply_verify_revert_roundtrip(self):
        sample = bytearray(0x32000)
        sample[0x31254:0x31256] = b"\x85\xc0"
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in.bin")
            patched = os.path.join(td, "patched.bin")
            back = os.path.join(td, "back.bin")
            with open(src, "wb") as fh:
                fh.write(sample)
            r = self._run("verify", src, EXAMPLE)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("original", r.stdout)
            r = self._run("apply", src, EXAMPLE, "--out", patched)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(os.path.getsize(patched), len(sample))
            r = self._run("verify", patched, EXAMPLE, "--json")
            self.assertEqual(r.returncode, 0, r.stdout)
            report = json.loads(r.stdout)
            self.assertTrue(report["fully_patched"])
            r = self._run("revert", patched, EXAMPLE, "--out", back)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(back, "rb") as fh:
                self.assertEqual(fh.read(), bytes(sample))

    def test_diff_cli(self):
        with tempfile.TemporaryDirectory() as td:
            a = os.path.join(td, "a.bin")
            b = os.path.join(td, "b.bin")
            out = os.path.join(td, "p.json")
            with open(a, "wb") as fh:
                fh.write(b"\x00" * 16)
            with open(b, "wb") as fh:
                fh.write(b"\x00\x00\xff\x00" + b"\x00" * 12)
            r = self._run("diff", a, b, "--name", "d", "--out", out, "--sha256-from-original")
            self.assertEqual(r.returncode, 0, r.stderr)
            ps = C.load_patchset(out)
            self.assertEqual(ps.patches[0].offset, 2)
            self.assertEqual(ps.patches[0].patched, b"\xff")
            self.assertEqual(ps.sha256, C.sha256_hex(b"\x00" * 16))

    def test_show_and_validate(self):
        r = self._run("show", EXAMPLE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0x31254", r.stdout)
        r = self._run("validate", EXAMPLE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
