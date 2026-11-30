#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline stock-boot repacking tests; no phone, privilege, or downloaded code."""
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import stat
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/k51/build-stock-probe"
PACK = runpy.run_path(str(SCRIPT))
INIT = runpy.run_path(str(ROOT / "tools/k51/build-initramfs"))
SIZE = 32 * 1024 * 1024
PAGE = 2048


def sha(data):
    return hashlib.sha256(data).hexdigest()


def padded(data):
    return data + bytes(-len(data) % PAGE)


def legacy(parts):
    # Independent reference for the v2 checksum, including zero-size sections.
    value = hashlib.sha1()
    for data in parts:
        value.update(data)
        value.update(struct.pack("<I", len(data)))
    return value.digest() + bytes(12)


def stock_fixture(avb=True, extras=False):
    kernel = bytearray(3001)
    kernel[:16] = b"test stock image"
    struct.pack_into("<I", kernel, 36, 0x016F2818)
    ramdisk = gzip.compress(b"stock ramdisk" * 1000, mtime=0)
    # Valid FDT v17: terminated reservation map and an empty root node.
    fdt = struct.pack(">10I", 0xD00DFEED, 72, 56, 72, 40, 17, 16, 0, 0, 16)
    fdt += bytes(16) + struct.pack(">4I", 1, 0, 2, 9)
    dtb = struct.pack(">8I", 0xD7B7AB1E, 64 + len(fdt), 32, 32, 1, 32, PAGE, 0)
    dtb += struct.pack(">8I", len(fdt), 64, 0, 0, 0, 0, 0, 0) + fdt
    parts = [bytes(kernel), ramdisk, b"second" if extras else b"",
             b"recovery dtbo" if extras else b"", dtb]
    header = bytearray(PAGE)
    header[:8] = b"ANDROID!"
    struct.pack_into("<10I", header, 8, len(parts[0]), 0x40008000,
                     len(parts[1]), 0x51B00000, len(parts[2]), 0,
                     0x47880000, PAGE, 2, 0x1600015A)
    cmdline = b"bootopt=64S3,32N2,32N2 androidboot.hardware=mdh30xlm buildvariant=user"
    header[64:64 + len(cmdline)] = cmdline
    struct.pack_into("<IQIIQ", header, 1632, len(parts[3]),
                     PAGE + sum(len(padded(data)) for data in parts[:3]) if extras else 0,
                     1660, len(dtb), 0x47880000)
    header[576:608] = legacy(parts)
    image = bytearray(header + b"".join(padded(data) for data in parts))
    payload_size = len(image)
    image.extend(bytes(SIZE - len(image)))
    if avb:
        metadata = bytearray(320)
        struct.pack_into(">4sIIQQI", metadata, 0, b"AVB0", 1, 0, 0, 64, 0)
        metadata[-8:] = b"AVBTEST!"
        location = payload_size + PAGE
        image[location:location + len(metadata)] = metadata
        image[-64:] = struct.pack(">4sIIQQQ28s", b"AVBf", 1, 0, payload_size,
                                 location, len(metadata), bytes(28))
    return bytes(image), parts


def probe_fixture():
    elf = bytearray(84)
    elf[:7] = b"\x7fELF\x01\x01\x01"
    struct.pack_into("<HHIIIIIHHHHHH", elf, 16, 2, 40, 1, 0x10000, 52, 0,
                     0x05000000, 52, 32, 1, 0, 0, 0)
    struct.pack_into("<8I", elf, 52, 1, 0, 0x10000, 0x10000, 84, 84, 5, 4096)
    entries = [(name, stat.S_IFDIR | 0o755, b"", 0, 0)
               for name in ("bin", "dev", "proc", "sys", "run", "config", "lib", "lib/k51")]
    entries += [("bin/busybox", stat.S_IFREG | 0o755, bytes(elf), 0, 0),
                ("bin/sh", stat.S_IFLNK | 0o777, b"busybox", 0, 0),
                ("dev/console", stat.S_IFCHR | 0o600, b"", 5, 1),
                ("dev/null", stat.S_IFCHR | 0o666, b"", 1, 3),
                ("dev/kmsg", stat.S_IFCHR | 0o600, b"", 1, 11)]
    sources = {}
    for name, file, mode in (("init", "init", 0o755),
                             ("lib/k51/storage-guard.sh", "storage-guard.sh", 0o644)):
        data = (ROOT / "device/k51/initramfs" / file).read_bytes()
        entries.append((name, stat.S_IFREG | mode, data, 0, 0))
        sources[name] = sha(data)
    compressed = gzip.compress(INIT["archive"](entries), mtime=0)
    manifest = {"format": 1, "device": "k51", "architecture": "armv7",
                "persistent_storage_mounts": False, "boot_image_created": False,
                "sources": sources, "busybox_sha256": sha(elf),
                "initramfs_sha256": sha(compressed), "kernel_config_sha256": "1" * 64}
    return compressed, manifest, entries


class StockProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image, cls.parts = stock_fixture()
        cls.ramdisk, cls.manifest, cls.entries = probe_fixture()

    def test_preserves_components_and_header_removes_avb(self):
        original = PACK["parse_boot"](self.image, SIZE)
        self.assertIsNotNone(original["avb"])
        output, parsed = PACK["repack"](original, self.ramdisk)
        self.assertEqual(len(output), SIZE)
        self.assertIsNone(parsed["avb"])
        self.assertFalse(any(output[parsed["payload_size"]:]))
        # Independently walk the output, without trusting the packer's parser.
        position = PAGE
        expected = list(self.parts)
        expected[1] = self.ramdisk
        for data, field in zip(expected, (8, 16, 24, 1632, 1648)):
            self.assertEqual(struct.unpack_from("<I", output, field)[0], len(data))
            self.assertEqual(output[position:position + len(data)], data)
            position += len(padded(data))
        self.assertEqual(output[576:608], legacy(expected))
        header = bytearray(output[:PAGE])
        header[16:20] = self.image[16:20]
        header[576:608] = self.image[576:608]
        self.assertEqual(header, self.image[:PAGE])

    def test_preserves_second_and_relocates_recovery_dtbo(self):
        source, parts = stock_fixture(extras=True)
        parsed = PACK["parse_boot"](source, SIZE)
        # Force different aligned ramdisk size, independent of compression.
        ramdisk = self.ramdisk + bytes(PAGE * 2)
        output, result = PACK["repack"](parsed, ramdisk)
        self.assertEqual(result["components"]["second"], parts[2])
        self.assertEqual(result["components"]["recovery_dtbo"], parts[3])
        expected = PAGE + len(padded(parts[0])) + len(padded(ramdisk)) + len(padded(parts[2]))
        self.assertEqual(struct.unpack_from("<Q", output, 1636)[0], expected)

    def test_rejects_headers_bounds_unknown_trailers_and_avb(self):
        mutations = [(40, struct.pack("<I", 3)), (36, struct.pack("<I", 4096)),
                     (1644, struct.pack("<I", 1648)), (8, struct.pack("<I", SIZE)),
                     (1636, struct.pack("<Q", 100)), (576, b"X"),
                     (SIZE - 1000, b"opaque signature"),
                     (SIZE - 60, struct.pack(">I", 2)),
                     (SIZE - 44, struct.pack(">Q", SIZE - 10))]
        for offset, data in mutations:
            with self.subTest(offset=offset, data=data):
                damaged = bytearray(self.image)
                damaged[offset:offset + len(data)] = data
                with self.assertRaises(ValueError):
                    PACK["parse_boot"](bytes(damaged), SIZE)
        for length, size in ((SIZE - 1, SIZE), (SIZE, SIZE // 2)):
            with self.assertRaises(ValueError):
                PACK["parse_boot"](self.image[:length], size)
        parsed = PACK["parse_boot"](self.image, SIZE)
        with self.assertRaises(ValueError):
            PACK["repack"](parsed, b"x" * SIZE)

    def test_rejects_wrong_hardware_init_override_and_kernel(self):
        for old, new in ((b"mdh30xlm", b"not-a-k5"),
                         (b"buildvariant=user", b"skip_initramfs   "),
                         (b"buildvariant=user", b"rdinit=/evil     ")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                PACK["parse_boot"](self.image.replace(old, new, 1), SIZE)
        damaged = bytearray(self.image)
        damaged[PAGE + 36:PAGE + 40] = bytes(4)
        with self.assertRaisesRegex(ValueError, "zImage"):
            PACK["parse_boot"](bytes(damaged), SIZE)

    def test_rejects_fdt_bad_bounds_with_other_checksums_valid(self):
        parsed = PACK["parse_boot"](self.image, SIZE)
        dt_start = parsed["offsets"]["dtb"]
        for field, value in ((4, 0), (8, 12), (12, 5000), (16, 41),
                             (20, 16), (32, 5000), (36, 5000)):
            damaged = bytearray(self.image)
            struct.pack_into(">I", damaged, dt_start + 64 + field, value)
            parts = list(self.parts)
            parts[-1] = bytes(damaged[dt_start:dt_start + len(parts[-1])])
            damaged[576:608] = legacy(parts)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "FDT header"):
                PACK["parse_boot"](bytes(damaged), SIZE)

    def test_validates_manifest_scripts_and_static_arm_elf(self):
        PACK["validate_probe"](self.ramdisk, self.manifest)
        for field, value in (("architecture", "aarch64"), ("initramfs_sha256", "0" * 64),
                             ("busybox_sha256", "0" * 64), ("kernel_config_sha256", "missing")):
            manifest = dict(self.manifest, **{field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                PACK["validate_probe"](self.ramdisk, manifest)
        manifest = copy.deepcopy(self.manifest)
        manifest["sources"]["init"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "stale"):
            PACK["validate_probe"](self.ramdisk, manifest)
        entries = list(self.entries)
        name, mode, elf, major, minor = entries[8]
        elf = bytearray(elf)
        struct.pack_into("<H", elf, 18, 183)
        entries[8] = (name, mode, bytes(elf), major, minor)
        bad = gzip.compress(INIT["archive"](entries), mtime=0)
        manifest = dict(self.manifest, busybox_sha256=sha(elf), initramfs_sha256=sha(bad))
        with self.assertRaises(ValueError):
            PACK["validate_probe"](bad, manifest)

    def test_rejects_extra_nodes_files_duplicates_and_changed_scripts(self):
        mutations = [self.entries + [("dev/mmcblk0", stat.S_IFBLK | 0o600, b"", 179, 0)],
                     self.entries + [("autorun", stat.S_IFREG | 0o755, b"bad", 0, 0)],
                     self.entries + [self.entries[0]],
                     self.entries + [("../escape", stat.S_IFREG | 0o600, b"bad", 0, 0)]]
        altered = list(self.entries)
        altered[-2] = ("init", stat.S_IFREG | 0o755, b"#!/bin/sh\n", 0, 0)
        mutations.append(altered)
        for entries in mutations:
            compressed = gzip.compress(INIT["archive"](entries), mtime=0)
            manifest = dict(self.manifest, initramfs_sha256=sha(compressed))
            with self.subTest(last=entries[-1][0]), self.assertRaises(ValueError):
                PACK["validate_probe"](compressed, manifest)

    def test_rejects_corrupt_truncated_and_oversized_archives(self):
        raw = INIT["archive"](self.entries)
        for bad in (raw[:80], raw.replace(b"00000001", b"-0000001", 1),
                    raw + b"extra", b"x" * (PACK["MAX_ARCHIVE"] + 1)):
            compressed = gzip.compress(bad, mtime=0)
            with self.assertRaises(ValueError):
                PACK["validate_probe"](compressed, dict(self.manifest, initramfs_sha256=sha(compressed)))
        with self.assertRaises((EOFError, ValueError)):
            bad = self.ramdisk[:-5]
            PACK["validate_probe"](bad, dict(self.manifest, initramfs_sha256=sha(bad)))

    def test_cli_hashes_fresh_output_permissions_offline_and_determinism(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            stock = root / "stock.img"
            stock.write_bytes(self.image)
            probe = root / "probe"
            probe.mkdir()
            metadata = json.dumps(self.manifest).encode()
            (probe / "manifest.json").write_bytes(metadata)
            (probe / "initramfs.cpio.gz").write_bytes(self.ramdisk)
            # Empty PATH proves the packer does not invoke adb, fastboot,
            # magiskboot, BusyBox, qemu, a shell or other external program.
            environment = dict(os.environ, PATH=str(root / "no-programs"))
            command = [sys.executable, str(SCRIPT), "--stock-boot", str(stock),
                       "--stock-sha256", sha(self.image), "--probe-dir", str(probe),
                       "--probe-manifest-sha256", sha(metadata), "--initramfs-sha256", sha(self.ramdisk),
                       "--partition-size", str(SIZE)]
            for flag in ("--stock-sha256", "--probe-manifest-sha256", "--initramfs-sha256"):
                bad = list(command)
                bad[bad.index(flag) + 1] = "0" * 64
                result = subprocess.run(bad + ["--out", str(root / "bad")], env=environment,
                                        capture_output=True, text=True, timeout=15)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("SHA256 mismatch", result.stderr)
                self.assertFalse((root / "bad").exists())
            for name in ("first", "second"):
                result = subprocess.run(command + ["--out", str(root / name)], env=environment,
                                        capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(stat.S_IMODE((root / name).stat().st_mode), 0o700)
                for file in (root / name).iterdir():
                    self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
            for file in (root / "first").iterdir():
                self.assertEqual(file.read_bytes(), (root / "second" / file.name).read_bytes())
            result = subprocess.run(command + ["--out", str(root / "first")], env=environment,
                                    capture_output=True, text=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("new directory", result.stderr)
            result_manifest = json.loads((root / "first/manifest.json").read_text())
            self.assertFalse(result_manifest["output_avb_footer"])
            self.assertFalse(result_manifest["external_vbmeta_updated"])
            self.assertIn("NOT boot-tested", result_manifest["status"])


if __name__ == "__main__":
    unittest.main()
