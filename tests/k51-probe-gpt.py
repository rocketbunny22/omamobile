#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline narrow-divergence tests with synthetic GPTs, never phone access."""
import copy
import json
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "tools/k51/validate-probe-gpt"))
GLOBALS = M["validate_probe_gpt"].__globals__


def header(table, role):
    result = bytearray(512)
    current, alternate, location = ((1, 61071359, 2) if role == "primary"
                                     else (61071359, 1, 61054976))
    struct.pack_into("<8sIIIIQQQQ16sQIII", result, 0, b"EFI PART", 65536, 92, 0, 0,
                     current, alternate, 16384, 61054975, bytes(16), location,
                     128, 128, zlib.crc32(table))
    struct.pack_into("<I", result, 16, zlib.crc32(result[:92]))
    return bytes(result)


def regions(primary, backup):
    return {"gpt-primary": bytes(512) + header(primary, "primary") + bytes(primary),
            "gpt-backup-header": header(backup, "backup"),
            "gpt-backup-entries": bytes(backup)}


def fixture():
    primary, backup = bytearray(16384), bytearray(16384)
    entries = []
    fixed = {"boot_a": (545259520, 33554432), "boot_b": (780140544, 33554432),
             "para": (12582912, 524288), "seccfg": (243269632, 8388608)}
    planning = {"schema": 1, "device": "k51", "gpt_mirror_verified": False,
                "hardware_snapshot_sha256": "a" * 64, "identity_snapshot_sha256": "b" * 64,
                "partitions": {}}
    for i, name in enumerate(sorted(M["REQUIRED_NAMES"])):
        offset, size = fixed.get(name, (33554432 + i * 1048576, 1048576))
        planning["partitions"][name] = {"offset": offset, "bytes": size, "sha256": "c" * 64}
        entries.append((name, offset // 512, (offset + size) // 512 - 1))
    for i in range(23):
        first = (134217728 + i * 1048576) // 512
        entries.append((f"fixture_{i}", first, first + 2047))
    for name, (_, extent, _) in M["REVIEWED_DIFFERENCES"].items():
        entries.append((name, *extent))
    entries.append(("flashinfo", 61050880, 61054975))
    assert len(entries) == 65
    for i, (name, first, last) in enumerate(entries):
        entry = bytearray(128)
        entry[:16] = b"mock-type-guid00"
        entry[16:32] = (i + 1).to_bytes(16, "little")
        struct.pack_into("<QQ", entry, 32, first, last)
        encoded = name.encode("utf-16-le")
        entry[56:56 + len(encoded)] = encoded
        primary[i * 128:(i + 1) * 128] = entry
        backup[i * 128:(i + 1) * 128] = entry
    for _, (i, _, extent) in M["REVIEWED_DIFFERENCES"].items():
        struct.pack_into("<QQ", backup, i * 128 + 32, *extent)
    return primary, backup, planning


class ProbeGptTests(unittest.TestCase):
    def setUp(self):
        self.primary, self.backup, self.planning = fixture()

    def validate_semantics(self, primary=None, backup=None, planning=None):
        data = regions(self.primary if primary is None else primary,
                       self.backup if backup is None else backup)
        return M["_validate_tables"](data["gpt-primary"], data["gpt-backup-header"],
                                      data["gpt-backup-entries"],
                                      self.planning if planning is None else planning)

    def write_fixture(self, directory):
        data = regions(self.primary, self.backup)
        manifest = copy.deepcopy(M["REVIEWED_REGIONS"])
        for name, payload in data.items():
            manifest[name]["sha256"] = M["sha"](payload)
        raw = (json.dumps(manifest, indent=2) + "\n").encode()
        planning = (json.dumps(self.planning, indent=2) + "\n").encode()
        (directory / "raw-gpt-manifest.json").write_bytes(raw)
        (directory / "planning-manifest.json").write_bytes(planning)
        for pass_name in ("first", "second"):
            (directory / pass_name).mkdir()
            for name, payload in data.items():
                (directory / pass_name / (name + ".bin")).write_bytes(payload)
        pins = {"REVIEWED_RAW_MANIFEST_SHA256": M["sha"](raw),
                "REVIEWED_PLANNING_MANIFEST_SHA256": M["sha"](planning),
                "REVIEWED_REGIONS": manifest}
        return pins

    def call_fixture(self, directory, pins):
        return M["validate_probe_gpt"](directory,
            raw_manifest_sha256=pins["REVIEWED_RAW_MANIFEST_SHA256"],
            planning_manifest_sha256=pins["REVIEWED_PLANNING_MANIFEST_SHA256"])

    def test_exact_semantics_accepts_only_two_target_partitions(self):
        self.assertEqual(self.validate_semantics(),
                         {"boot_b": (780140544, 33554432), "para": (12582912, 524288)})

    def test_every_other_entry_byte_must_remain_identical(self):
        # Recompute both CRC layers so rejection exercises semantic limits.
        for offset in (0, 16, 48, 56, 127, 61 * 128 + 48, 62 * 128 + 16, 63 * 128 + 56):
            modified = bytearray(self.backup)
            modified[offset] ^= 1
            with self.subTest(offset=offset), self.assertRaises((ValueError, RuntimeError)):
                self.validate_semantics(backup=modified)

    def test_exact_extent_values_and_positions_required(self):
        modified = bytearray(self.backup)
        struct.pack_into("<Q", modified, 61 * 128 + 40, 23379966)
        with self.assertRaises((ValueError, RuntimeError)):
            self.validate_semantics(backup=modified)
        for table in (self.primary, self.backup):
            # Move both divergent records to different indexes, retaining CRCs.
            first, second = table[61 * 128:62 * 128], table[62 * 128:63 * 128]
            table[61 * 128:62 * 128], table[62 * 128:63 * 128] = second, first
        with self.assertRaises((ValueError, RuntimeError)):
            self.validate_semantics()

    def test_all_38_planning_partitions_are_required_and_bound(self):
        for action in ("missing", "extra", "moved", "wrong_type"):
            planning = copy.deepcopy(self.planning)
            if action == "missing":
                del planning["partitions"]["nvram"]
            elif action == "extra":
                planning["partitions"]["userdata"] = {"offset": 0, "bytes": 1}
            elif action == "moved":
                planning["partitions"]["nvram"]["offset"] += 512
            else:
                planning["partitions"]["nvram"]["bytes"] = True
            with self.subTest(action=action), self.assertRaises((ValueError, RuntimeError)):
                self.validate_semantics(planning=planning)

    def test_same_target_move_in_both_tables_is_refused(self):
        index = sorted(M["REQUIRED_NAMES"]).index("boot_b")
        for table in (self.primary, self.backup):
            first, last = struct.unpack_from("<QQ", table, index * 128 + 32)
            struct.pack_into("<QQ", table, index * 128 + 32, first + 1, last + 1)
        with self.assertRaises((ValueError, RuntimeError)):
            self.validate_semantics()

    def test_independent_crc_checks_still_mandatory(self):
        data = regions(self.primary, self.backup)
        for key, offset in (("gpt-primary", 528), ("gpt-primary", 1100),
                            ("gpt-backup-header", 16), ("gpt-backup-entries", 48)):
            corrupted = dict(data)
            value = bytearray(corrupted[key])
            value[offset] ^= 1
            corrupted[key] = bytes(value)
            with self.subTest(key=key, offset=offset), self.assertRaises((ValueError, RuntimeError)):
                M["_validate_tables"](corrupted["gpt-primary"], corrupted["gpt-backup-header"],
                                       corrupted["gpt-backup-entries"], self.planning)

    def test_callers_cannot_select_an_unreviewed_capture(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            pins = self.write_fixture(directory)
            # No production API permits overriding the compiled reviewed pins.
            with self.assertRaisesRegex(M["Refused"], "reviewed r4"):
                self.call_fixture(directory, pins)

    def test_hash_binding_both_passes_and_explicit_non_authorization(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            pins = self.write_fixture(directory)
            # Test-only replacement permits testing full I/O without committing
            # proprietary captures. Production has no profile override option.
            with patch.dict(GLOBALS, pins):
                result = self.call_fixture(directory, pins)
                self.assertEqual(result["status"], "reviewed_stock_divergence")
                self.assertEqual(result["allowed_write_ranges"], [
                    {"partition": "boot_b", "offset": 780140544, "bytes": 33554432},
                    {"partition": "para", "offset": 12584960, "bytes": 512}])
                for key in ("live_execution_authorized", "physical_device_verified",
                            "gpt_mirror_verified", "gpt_repair_allowed", "userdata_writes_allowed"):
                    self.assertIs(result[key], False)
                for path in (directory / "raw-gpt-manifest.json", directory / "planning-manifest.json",
                             directory / "first/gpt-primary.bin", directory / "second/gpt-backup-entries.bin"):
                    original = path.read_bytes()
                    changed = bytearray(original)
                    changed[-1] ^= 1
                    path.write_bytes(changed)
                    with self.subTest(path=path.name), self.assertRaises(M["Refused"]):
                        self.call_fixture(directory, pins)
                    path.write_bytes(original)

    def test_rejects_region_relocation_and_changed_helper(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            pins = self.write_fixture(directory)
            raw_path = directory / "raw-gpt-manifest.json"
            raw = json.loads(raw_path.read_text())
            raw["gpt-backup-entries"]["offset"] += 512
            value = json.dumps(raw).encode()
            raw_path.write_bytes(value)
            pins["REVIEWED_RAW_MANIFEST_SHA256"] = M["sha"](value)
            with patch.dict(GLOBALS, pins), self.assertRaisesRegex(M["Refused"], "region offsets"):
                self.call_fixture(directory, pins)
        with patch.dict(GLOBALS, {"GPT_HELPER_SHA256": "0" * 64}):
            with self.assertRaisesRegex(M["Refused"], "helper changed"):
                self.validate_semantics()

    def test_regular_files_only_and_duplicate_manifest_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            target.write_bytes(b"x")
            link = root / "link"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                M["read_regular"](link, 8)
            with self.assertRaises(M["Refused"]):
                M["read_regular"](target, 0)
        with self.assertRaisesRegex(M["Refused"], "duplicate"):
            M["unique_json"](b'{"schema":1,"schema":1}')


if __name__ == "__main__":
    unittest.main()
