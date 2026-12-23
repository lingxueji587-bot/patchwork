"""Byte-patch definitions: apply, verify, revert and diff fixed-size buffers.

A *patch set* is a JSON file with an optional target SHA-256 and a list of
``{offset, original, patched, note}`` byte patches. Offsets are file offsets
(hex strings such as ``"0x31254"`` are accepted).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

__version__ = "0.1.0"
SCHEMA_VERSION = "1.0"

_HEX_RE = re.compile(r"[0-9a-fA-F]*")


class PatchError(Exception):
    """Raised when a patch set cannot be applied or parsed."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hex_to_bytes(value: str) -> bytes:
    s = re.sub(r"[\s:_-]", "", value or "")
    if s[:2].lower() == "0x":
        s = s[2:]
    if len(s) % 2:
        raise PatchError(f"odd-length hex string: {value!r}")
    if not _HEX_RE.fullmatch(s):
        raise PatchError(f"not a hex string: {value!r}")
    return bytes.fromhex(s)


def parse_offset(value: Any) -> int:
    if isinstance(value, bool):
        raise PatchError("offset must be an integer, not bool")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip(), 0)
        except ValueError as exc:
            raise PatchError(f"bad offset: {value!r}") from exc
    raise PatchError(f"bad offset type: {type(value).__name__}")


@dataclass
class Patch:
    offset: int
    original: bytes
    patched: bytes
    note: str = ""

    @property
    def size(self) -> int:
        return max(len(self.original), len(self.patched))

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "offset": f"0x{self.offset:x}",
            "original": self.original.hex(),
            "patched": self.patched.hex(),
        }
        if self.note:
            d["note"] = self.note
        return d


@dataclass
class PatchSet:
    name: str
    patches: List[Patch] = field(default_factory=list)
    sha256: Optional[str] = None
    description: str = ""
    schema_version: str = SCHEMA_VERSION
    path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "name": self.name,
            "description": self.description,
            "sha256": self.sha256,
            "patches": [p.to_dict() for p in self.patches],
        }


def load_patchset(path: str) -> PatchSet:
    if not os.path.isfile(path):
        raise PatchError(f"patch set not found: {path}")
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    return patchset_from_dict(raw, path=path)


def patchset_from_dict(raw: Dict[str, Any], path: Optional[str] = None) -> PatchSet:
    if not isinstance(raw, dict):
        raise PatchError("patch set must be a JSON object")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise PatchError("patch set needs a non-empty 'name'")
    sha = raw.get("sha256")
    if sha is not None:
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", sha.strip()):
            raise PatchError("'sha256' must be 64 hex characters or null")
        sha = sha.strip().lower()
    raw_patches = raw.get("patches")
    if not isinstance(raw_patches, list):
        raise PatchError("'patches' must be a list")
    patches: List[Patch] = []
    for i, item in enumerate(raw_patches):
        if not isinstance(item, dict):
            raise PatchError(f"patch #{i} is not an object")
        if "offset" not in item or "original" not in item or "patched" not in item:
            raise PatchError(f"patch #{i} needs offset, original and patched")
        try:
            patches.append(Patch(
                offset=parse_offset(item["offset"]),
                original=hex_to_bytes(str(item["original"])),
                patched=hex_to_bytes(str(item["patched"])),
                note=str(item.get("note", "")),
            ))
        except PatchError as exc:
            raise PatchError(f"patch #{i}: {exc}") from exc
    return PatchSet(
        name=name.strip(),
        patches=patches,
        sha256=sha,
        description=str(raw.get("description", "")),
        schema_version=str(raw.get("schema_version", SCHEMA_VERSION)),
        path=path,
    )


def validate(pset: PatchSet, data: Optional[bytes] = None) -> List[str]:
    """Return a list of problems; empty when the patch set is usable.

    When ``data`` is given, offsets are also checked against the buffer size.
    """
    errors: List[str] = []
    if not pset.name.strip():
        errors.append("patch set name is empty")
    if pset.sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", pset.sha256):
        errors.append("sha256 is not 64 lowercase hex characters")
    if not pset.patches:
        errors.append("patch set has no patches")
    ranges: List[Tuple[int, int, int]] = []
    for i, p in enumerate(pset.patches):
        if p.offset < 0:
            errors.append(f"patch #{i}: negative offset {p.offset}")
        if not p.original:
            errors.append(f"patch #{i}: empty 'original'")
        if not p.patched:
            errors.append(f"patch #{i}: empty 'patched'")
        if p.original == p.patched and p.original:
            errors.append(f"patch #{i}: original and patched bytes are identical")
        if len(p.original) != len(p.patched):
            errors.append(
                f"patch #{i}: length mismatch ({len(p.original)} vs {len(p.patched)})")
        if p.original and p.patched:
            end = p.offset + max(len(p.original), len(p.patched))
            for (j, start2, end2) in ranges:
                if p.offset < end2 and start2 < end:
                    errors.append(f"patch #{i}: overlaps patch #{j}")
            ranges.append((i, p.offset, end))
            if data is not None and end > len(data):
                errors.append(
                    f"patch #{i}: range 0x{p.offset:x}-0x{end:x} is beyond the buffer ({len(data)} bytes)")
    return errors


def _check_layout(pset: PatchSet) -> None:
    errors = validate(pset)
    if errors:
        raise PatchError("invalid patch set: " + "; ".join(errors))


def _check_hash(data: bytes, pset: PatchSet, allow_mismatch: bool) -> None:
    if pset.sha256 and not allow_mismatch:
        actual = sha256_hex(data)
        if actual != pset.sha256:
            raise PatchError(
                f"sample SHA-256 mismatch: expected {pset.sha256}, got {actual}")


def apply(data: bytes, pset: PatchSet, allow_hash_mismatch: bool = False) -> bytes:
    """Apply every patch in the set; raises PatchError on mismatch."""
    _check_layout(pset)
    _check_hash(data, pset, allow_hash_mismatch)
    errors = validate(pset, data)
    if errors:
        raise PatchError("; ".join(errors))
    out = bytearray(data)
    for i, p in enumerate(pset.patches):
        current = bytes(out[p.offset:p.offset + len(p.original)])
        if current != p.original:
            raise PatchError(
                f"patch #{i} at 0x{p.offset:x}: expected {p.original.hex()}, found {current.hex()}")
        out[p.offset:p.offset + len(p.patched)] = p.patched
    return bytes(out)


def revert(data: bytes, pset: PatchSet, allow_hash_mismatch: bool = True) -> bytes:
    """Undo a patch set on an already patched buffer."""
    _check_layout(pset)
    if not allow_hash_mismatch:
        _check_hash(data, pset, False)
    errors = validate(pset, data)
    if errors:
        raise PatchError("; ".join(errors))
    out = bytearray(data)
    for i, p in enumerate(pset.patches):
        current = bytes(out[p.offset:p.offset + len(p.patched)])
        if current != p.patched:
            raise PatchError(
                f"patch #{i} at 0x{p.offset:x}: expected patched {p.patched.hex()}, found {current.hex()}")
        out[p.offset:p.offset + len(p.original)] = p.original
    return bytes(out)


def _state(current: bytes, original: bytes, patched: bytes) -> str:
    if current == patched:
        return "patched"
    if current == original:
        return "original"
    return "other"


def verify(data: bytes, pset: PatchSet) -> Dict[str, Any]:
    """Report per-patch state (original / patched / other) and the hash check."""
    actual_hash = sha256_hex(data)
    report_patches = []
    counts = {"original": 0, "patched": 0, "other": 0, "out_of_range": 0}
    for i, p in enumerate(pset.patches):
        entry: Dict[str, Any] = {
            "index": i,
            "offset": f"0x{p.offset:x}",
            "size": p.size,
            "note": p.note,
        }
        end = p.offset + len(p.original)
        if p.offset < 0 or end > len(data):
            entry["state"] = "out_of_range"
            counts["out_of_range"] += 1
            report_patches.append(entry)
            continue
        current = data[p.offset:end]
        entry["state"] = _state(current, p.original, p.patched)
        entry["current"] = current.hex()
        counts[entry["state"]] += 1
        report_patches.append(entry)
    return {
        "patch_set": pset.name,
        "sample_sha256": actual_hash,
        "expected_sha256": pset.sha256,
        "hash_match": (pset.sha256 is None) or (actual_hash == pset.sha256),
        "patches": report_patches,
        "counts": counts,
        "fully_patched": bool(pset.patches) and counts["patched"] == len(pset.patches),
        "untouched": bool(pset.patches) and counts["original"] == len(pset.patches),
    }


def diff_bytes(original: bytes, patched: bytes) -> List[Patch]:
    """Run-based diff of two same-size buffers into Patch objects."""
    if len(original) != len(patched):
        raise PatchError(
            f"cannot diff buffers of different sizes ({len(original)} vs {len(patched)})")
    patches: List[Patch] = []
    i, n = 0, len(original)
    while i < n:
        if original[i] == patched[i]:
            i += 1
            continue
        j = i
        while j < n and original[j] != patched[j]:
            j += 1
        patches.append(Patch(offset=i, original=original[i:j], patched=patched[i:j]))
        i = j
    return patches


def diff_to_patchset(original: bytes, patched: bytes, name: str,
                     sample_sha256: Optional[str] = None,
                     description: str = "") -> PatchSet:
    return PatchSet(
        name=name,
        patches=diff_bytes(original, patched),
        sha256=sample_sha256 if sample_sha256 is not None else sha256_hex(original),
        description=description,
    )


def unique_slice(patches: Sequence[Patch]) -> List[Patch]:
    """Sort patches by offset and drop later duplicates of the same offset."""
    seen = set()
    out: List[Patch] = []
    for p in sorted(patches, key=lambda x: x.offset):
        if p.offset in seen:
            continue
        seen.add(p.offset)
        out.append(p)
    return out
