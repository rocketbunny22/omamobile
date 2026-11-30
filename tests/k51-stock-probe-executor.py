#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline fake-DA tests. No MTK import, privileges or hardware access."""
from pathlib import Path
import json
import runpy
import struct
import subprocess
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/k51/execute-stock-probe"
M = runpy.run_path(str(SCRIPT))


def repair_header(header):
    struct.pack_into("<I", header, 16, 0)
    struct.pack_into("<I", header, 16, zlib.crc32(header[:92]))
    return bytes(header)


def gpt_fixture():
    """Independent disk builder: plausible geometry; no actual phone data."""
    geometry = dict(M["GPT_GEOMETRY"], OP_a=(1073741824, 8388608))
    table = bytearray(128 * 128)
    for index, (name, (offset, size)) in enumerate(sorted(geometry.items())):
        entry = index * 128
        table[entry:entry + 16] = b"test-type-guid00"
        table[entry + 16:entry + 32] = (index + 1).to_bytes(16, "little")
        struct.pack_into("<QQ", table, entry + 32, offset // 512, (offset + size) // 512 - 1)
        encoded = name.encode("utf-16-le")
        table[entry + 56:entry + 56 + len(encoded)] = encoded
    final_lba = 61071359

    def header(current, alternate, entries):
        result = bytearray(512)
        struct.pack_into("<8sIIIIQQQQ16sQIII", result, 0, b"EFI PART", 0x10000,
                         92, 0, 0, current, alternate, 16384, 61054975,
                         b"test-disk-guid00", entries, 128, 128, zlib.crc32(table))
        return repair_header(result)

    mbr = bytearray(512)
    mbr[-2:] = b"\x55\xaa"
    primary = bytes(mbr) + header(1, final_lba, 2) + bytes(table)
    backup = bytes(table) + header(final_lba, 1, final_lba - 32)
    return primary, backup, geometry


def gpt_evidence(primary, backup, geometry):
    data = {"schema": 1, "storage": "emmc", "parttype": "user", "sector_size": 512,
            "user_bytes": 31268536320, "primary_sha256": M["sha"](primary),
            "backup_sha256": M["sha"](backup), "partitions": geometry}
    raw = json.dumps(data, sort_keys=True).encode()
    return raw, M["sha"](raw)


def replace_tables(primary, backup, table):
    """Repair both CRC layers to exercise semantic checks, not only CRC errors."""
    ph = bytearray(primary[512:1024])
    bh = bytearray(backup[-512:])
    for header in (ph, bh):
        struct.pack_into("<I", header, 88, zlib.crc32(table))
    return primary[:512] + repair_header(ph) + bytes(table), bytes(table) + repair_header(bh)


class FakeDA:
    hwcode = 0x766
    meid = b"mock-identity-01"
    resumed = False
    storage = "emmc"
    page_size = 512
    parttype = "user"
    user_bytes = 31268536320

    def __init__(self, before):
        self.parts = dict(before)
        self.events = []
        self.corrupt = None
        self.failed_write = False
        self.read_count = {}
        self.primary_gpt, self.backup_gpt, _ = gpt_fixture()

    def read_gpt(self):
        self.events.append(("read-gpt",))
        return self.primary_gpt, self.backup_gpt

    def read(self, name):
        self.events.append(("read", name))
        self.read_count[name] = self.read_count.get(name, 0) + 1
        data = self.parts[name]
        if self.corrupt == (name, self.read_count[name]):
            return data[:-1]
        return data

    def write(self, address, data, partition):
        self.events.append(("write", address, len(data), partition))
        if self.failed_write:
            return False
        if address == M["GEOMETRY"]["boot_b"][0]:
            self.parts["boot_b"] = data
        elif address == M["GEOMETRY"]["para"][0] + 0x800:
            value = bytearray(self.parts["para"])
            value[0x800:0xa00] = data
            self.parts["para"] = bytes(value)
        else:
            raise AssertionError("unexpected write")
        return True


class ExecutorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        para = bytearray(524288)
        control = bytearray(32)
        control[:4] = b"_b\0\0"
        control[4:10] = b"BCAB\x01\x02"
        control[12] = 0x9f
        control[14] = 0x0e
        struct.pack_into("<I", control, 28, zlib.crc32(control[:28]))
        para[0x800:0x820] = control
        seccfg = struct.pack("<7I", 0x4d4d4d4d, 4, 0x3c, 3, 0, 0, 0x45454545)
        cls.before = {"boot_b": bytes(33554432), "para": bytes(para),
                      "seccfg": seccfg + bytes(8388608 - len(seccfg))}
        cls.image = b"mock probe" + bytes(33554422)
        planner = runpy.run_path(str(ROOT / "tools/k51/plan-stock-probe"))
        cls.sector = planner["plan_control"](cls.before["para"])[1]
        cls.gpt_evidence, cls.gpt_hash = gpt_evidence(*gpt_fixture())

    def run_case(self, da, before=None, sector=None):
        return M["run_mock_transaction"](da, before or self.before, self.image,
                                          sector or self.sector, FakeDA.meid,
                                          self.gpt_evidence, self.gpt_hash)

    def test_order_full_readbacks_and_two_exact_writes(self):
        da = FakeDA(self.before)
        result = self.run_case(da)
        self.assertEqual(result["writes"], 2)
        self.assertFalse(result["reset_performed"])
        self.assertEqual(da.events, [("read-gpt",), ("read", "seccfg"), ("read", "para"), ("read", "boot_b"),
            ("write", 780140544, 33554432, "user"), ("read", "boot_b"),
            ("read", "para"), ("write", 12584960, 512, "user"), ("read", "para")])

    def test_identity_geometry_storage_and_resume_fail_before_write(self):
        for field, value in (("hwcode", 1), ("hwcode", 1894.0), ("meid", b"other-device-001"),
                             ("resumed", True), ("storage", "ufs"), ("page_size", 4096),
                             ("resumed", None), ("page_size", 512.0),
                             ("parttype", "boot1"), ("user_bytes", 31268536832)):
            da = FakeDA(self.before)
            setattr(da, field, value)
            with self.subTest(field=field), self.assertRaises(M["Refused"]):
                self.run_case(da)
            self.assertFalse(any(e[0] == "write" for e in da.events))
        da = FakeDA(self.before)
        da.primary_gpt = da.primary_gpt[:-512]
        with self.assertRaises(M["Refused"]):
            self.run_case(da)
        self.assertEqual(da.events, [("read-gpt",)])

    def test_read_failures_never_activate_early(self):
        for name, count, expected_writes in (("seccfg", 1, 0), ("para", 1, 0),
                ("boot_b", 1, 0), ("boot_b", 2, 1), ("para", 2, 1), ("para", 3, 2)):
            da = FakeDA(self.before)
            da.corrupt = (name, count)
            with self.subTest(name=name, count=count), self.assertRaises(M["Refused"]):
                self.run_case(da)
            self.assertEqual(sum(e[0] == "write" for e in da.events), expected_writes)

    def test_pending_command_bad_sector_and_failed_write(self):
        before = dict(self.before)
        before["para"] = b"bootonce-bootloader" + self.before["para"][19:]
        with self.assertRaises(M["Refused"]):
            self.run_case(FakeDA(before), before=before)
        with self.assertRaises(M["Refused"]):
            self.run_case(FakeDA(self.before), sector=bytes(512))
        da = FakeDA(self.before)
        da.failed_write = True
        with self.assertRaises(M["Refused"]):
            self.run_case(da)
        self.assertEqual(sum(e[0] == "write" for e in da.events), 1)

    def test_boundary_refuses_unarmed_wrong_target_and_early_activation(self):
        for address, data, part in ((780140545, self.image, "user"),
                                   (780140544.0, self.image, "user"),
                                   (780140544, bytearray(self.image), "user"),
                                   (780140544, self.image[:-1], "user"),
                                   (780140544, self.image, "boot1")):
            guard = M["WriteBoundary"](self.image, self.sector)
            guard.arm()
            with self.assertRaises(M["Refused"]):
                guard.consume(address, data, part)
        guard = M["WriteBoundary"](self.image, self.sector)
        with self.assertRaises(M["Refused"]):
            guard.consume(780140544, self.image)
        guard.arm()
        guard.consume(780140544, self.image)
        with self.assertRaises(M["Refused"]):
            guard.arm()
        with self.assertRaises(M["Refused"]):
            M["WriteBoundary"](bytearray(self.image), self.sector)

    def test_every_cli_invocation_refuses_without_hardware(self):
        for args in ([], ["--execute"], ["--validate-only"], ["--help"]):
            result = subprocess.run([sys.executable, str(SCRIPT), *args],
                                    capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unconditionally disabled", result.stderr)


class GptTests(unittest.TestCase):
    def setUp(self):
        self.primary, self.backup, self.geometry = gpt_fixture()

    def parse(self, primary=None, backup=None, size=31268536320):
        return M["parse_gpt"](self.primary if primary is None else primary,
                              self.backup if backup is None else backup, size)

    def test_complete_pair_and_hash_bound_manifest(self):
        self.assertEqual(self.parse(), self.geometry)
        raw, checksum = gpt_evidence(self.primary, self.backup, self.geometry)
        self.assertEqual(M["validate_gpt_evidence"](self.primary, self.backup, raw, checksum),
                         self.geometry)

    def test_old_capture_shape_and_bad_capacity_fail(self):
        # Old MTK dump shape: primary missing final table sector; supposed
        # backup is literally primary[512:], never a backup header at disk end.
        for primary, backup in ((self.primary[:-512], self.primary[512:-512]),
                                (self.primary, self.primary[512:]),
                                (self.primary + bytes(512), self.backup),
                                (self.primary, self.backup[:-1])):
            with self.subTest(sizes=(len(primary), len(backup))), self.assertRaises(M["Refused"]):
                self.parse(primary, backup)
        for size in (0, 31268535808, 31268536832, True, "31268536320"):
            with self.subTest(size=size), self.assertRaises(M["Refused"]):
                self.parse(size=size)

    def test_header_crc_and_each_entry_array_crc(self):
        for blob, offset, message in (("primary", 512 + 24, "header CRC"),
                                      ("backup", len(self.backup) - 512 + 24, "header CRC"),
                                      ("primary", 1024 + 48, "entry CRC"),
                                      ("backup", 48, "entry CRC")):
            primary, backup = bytearray(self.primary), bytearray(self.backup)
            target = primary if blob == "primary" else backup
            target[offset] ^= 1
            with self.subTest(blob=blob, offset=offset), self.assertRaisesRegex(M["Refused"], message):
                self.parse(bytes(primary), bytes(backup))

    def test_valid_crc_header_mutations_still_rejected(self):
        fields = ((8, "<I", 0x20000), (12, "<I", 96), (20, "<I", 1),
                  (24, "<Q", 2), (32, "<Q", 61071358), (40, "<Q", 1),
                  (48, "<Q", 61071328), (72, "<Q", 3), (80, "<I", 127),
                  (84, "<I", 256))
        for offset, fmt, value in fields:
            header = bytearray(self.primary[512:1024])
            struct.pack_into(fmt, header, offset, value)
            primary = self.primary[:512] + repair_header(header) + self.primary[1024:]
            with self.subTest(offset=offset), self.assertRaises(M["Refused"]):
                self.parse(primary=primary)
        header = bytearray(self.backup[-512:])
        header[56] ^= 1  # Different disk GUID, still well-formed and CRC-correct.
        with self.assertRaisesRegex(M["Refused"], "headers disagree"):
            self.parse(backup=self.backup[:-512] + repair_header(header))

    def test_valid_crc_partition_mutations_still_rejected(self):
        cases = []
        table = bytearray(self.primary[1024:])
        # Duplicate name while retaining distinct GUIDs and geometry.
        table[128 + 56:128 + 128] = table[56:128]
        cases.append(("duplicate name", table))
        table = bytearray(self.primary[1024:])
        table[128 + 16:128 + 32] = table[16:32]
        cases.append(("duplicate GUID", table))
        table = bytearray(self.primary[1024:])
        table[16:32] = bytes(16)
        cases.append(("zero GUID", table))
        table = bytearray(self.primary[1024:])
        first, last = struct.unpack_from("<QQ", table, 32)
        struct.pack_into("<QQ", table, 128 + 32, first, last)
        cases.append(("overlap", table))
        table = bytearray(self.primary[1024:])
        struct.pack_into("<Q", table, 32, 1)
        cases.append(("metadata overlap", table))
        table = bytearray(self.primary[1024:])
        struct.pack_into("<Q", table, 40, 61054976)
        cases.append(("past usable", table))
        table = bytearray(self.primary[1024:])
        table[56:60] = b"\x00\xd8\x00\x00"
        cases.append(("invalid Unicode", table))
        table = bytearray(self.primary[1024:])
        table[56:60] = b".\x00.\x00"
        cases.append(("unsafe name", table))
        table = bytearray(self.primary[1024:])
        table[6 * 128 + 16] = 1
        cases.append(("dirty unused entry", table))
        # Move boot_b by one sector with both CRCs repaired; cannot expand scope.
        table = bytearray(self.primary[1024:])
        for offset in range(0, len(table), 128):
            if table[offset + 56:offset + 128].decode("utf-16-le").rstrip("\0") == "boot_b":
                first, last = struct.unpack_from("<QQ", table, offset + 32)
                struct.pack_into("<QQ", table, offset + 32, first + 1, last + 1)
                break
        cases.append(("boot_b moved", table))
        for name, table in cases:
            primary, backup = replace_tables(self.primary, self.backup, table)
            with self.subTest(case=name), self.assertRaises(M["Refused"]):
                self.parse(primary, backup)

    def test_manifest_hash_capture_hash_geometry_and_scope_are_bound(self):
        raw, checksum = gpt_evidence(self.primary, self.backup, self.geometry)
        with self.assertRaisesRegex(M["Refused"], "manifest hash"):
            M["validate_gpt_evidence"](self.primary, self.backup, raw, "0" * 64)
        altered = bytearray(self.primary)
        altered[10] ^= 1  # MBR is opaque to GPT CRCs, but included in evidence SHA.
        with self.assertRaisesRegex(M["Refused"], "pinned evidence"):
            M["validate_gpt_evidence"](bytes(altered), self.backup, raw, checksum)
        mutations = (("parttype", "boot1"), ("storage", "ufs"),
                     ("sector_size", 4096), ("partitions", {}),
                     ("primary_sha256", "0" * 64), ("schema", True))
        for field, value in mutations:
            evidence = json.loads(raw)
            evidence[field] = value
            new = json.dumps(evidence).encode()
            with self.subTest(field=field), self.assertRaises(M["Refused"]):
                M["validate_gpt_evidence"](self.primary, self.backup, new, M["sha"](new))
        duplicate = raw[:-1] + b', "schema": 1}'
        with self.assertRaisesRegex(M["Refused"], "duplicate"):
            M["validate_gpt_evidence"](self.primary, self.backup, duplicate, M["sha"](duplicate))

    def observed_layout(self):
        # Synthetic headers follow the measured K51 layout; these are not
        # captured vendor bytes and do not assert an actual matching mirror.
        ph, bh = bytearray(self.primary[512:1024]), bytearray(self.backup[-512:])
        ph[56:72] = bytes(16)
        bh[56:72] = bytes(16)
        struct.pack_into("<Q", bh, 72, 61054976)
        return repair_header(ph), self.primary[1024:], repair_header(bh), self.backup[:-512]

    def test_nonadjacent_observed_layout_explicit_parts_and_zero_guid(self):
        ph, pt, bh, bt = self.observed_layout()
        layout = M["gpt_read_layout"](ph, bh, 31268536320)
        self.assertEqual(layout, {"primary": {"offset": 1024, "bytes": 16384},
                                 "backup": {"offset": 31260147712, "bytes": 16384},
                                 "headers_agree": True, "entry_crc_equal": True})
        self.assertEqual(M["parse_primary_gpt"](ph, pt, 31268536320), self.geometry)
        self.assertEqual(M["parse_gpt_parts"](ph, pt, bh, bt, 31268536320), self.geometry)
        with self.assertRaisesRegex(M["Refused"], "outside contiguous capture"):
            self.parse(self.primary[:512] + ph + pt, bt + bh)

    def test_readonly_capture_can_proceed_but_strict_pair_refuses_disagreement(self):
        ph, pt, bh, bt = self.observed_layout()
        modified = bytearray(bt)
        modified[48] ^= 1  # GPT attribute changed; partition geometry stays valid.
        header = bytearray(bh)
        struct.pack_into("<I", header, 88, zlib.crc32(modified))
        bh, bt = repair_header(header), bytes(modified)
        layout = M["gpt_read_layout"](ph, bh, 31268536320)
        self.assertFalse(layout["entry_crc_equal"])
        self.assertEqual(layout["backup"]["offset"], 31260147712)
        self.assertEqual(M["parse_primary_gpt"](ph, pt, 31268536320), self.geometry)
        with self.assertRaisesRegex(M["Refused"], "table mismatch; execution refused"):
            M["parse_gpt_parts"](ph, pt, bh, bt, 31268536320)

    def test_readonly_header_acquisition_rejects_crc_bounds_and_unobserved_zero_guid(self):
        ph, pt, bh, bt = self.observed_layout()
        for location in (61054975, 61071328, 0, (1 << 64) - 1):
            header = bytearray(bh)
            struct.pack_into("<Q", header, 72, location)
            with self.subTest(location=location), self.assertRaises(M["Refused"]):
                M["gpt_read_layout"](ph, repair_header(header), 31268536320)
        header = bytearray(bh)
        struct.pack_into("<Q", header, 72, 61071327)  # In bounds, but not zero-GUID profile.
        with self.assertRaisesRegex(M["Refused"], "zero disk GUID"):
            M["gpt_read_layout"](ph, repair_header(header), 31268536320)
        header = bytearray(ph)
        struct.pack_into("<Q", header, 40, 16385)
        with self.assertRaisesRegex(M["Refused"], "zero disk GUID"):
            M["parse_primary_gpt"](repair_header(header), pt, 31268536320)
        header = bytearray(bh)
        header[88] ^= 1
        with self.assertRaisesRegex(M["Refused"], "header CRC"):
            M["gpt_read_layout"](ph, bytes(header), 31268536320)

    def test_explicit_parts_require_full_valid_arrays(self):
        ph, pt, bh, bt = self.observed_layout()
        for bad in (pt[:-1], pt + bytes(512), bytes(len(pt))):
            with self.subTest(size=len(bad)), self.assertRaises(M["Refused"]):
                M["parse_primary_gpt"](ph, bad, 31268536320)
            with self.assertRaises(M["Refused"]):
                M["parse_gpt_parts"](ph, pt, bh, bad, 31268536320)


if __name__ == "__main__":
    unittest.main()
