#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline K51 probe tests: inert storage fixtures and synthetic ELF only."""
import gzip
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/k51/build-initramfs"
GUARD = ROOT / "device/k51/initramfs/storage-guard.sh"
loader = importlib.machinery.SourceFileLoader("k51_build", str(BUILDER))
spec = importlib.util.spec_from_loader(loader.name, loader)
builder = importlib.util.module_from_spec(spec)
loader.exec_module(builder)


def synthetic_elf():
    data = bytearray(84)
    data[:7] = b"\x7fELF\x01\x01\x01"
    struct.pack_into("<HHIIIIIHHHHHH", data, 16, 2, 40, 1, 0x10000, 52, 0,
                     0x05000000, 52, 32, 1, 0, 0, 0)
    struct.pack_into("<IIIIIIII", data, 52, 1, 0, 0x10000, 0x10000, 84, 84, 5, 4096)
    return bytes(data)


def unpack_newc(data):
    entries = {}
    pos = 0
    while True:
        if data[pos:pos + 6] != b"070701":
            raise ValueError("bad newc magic")
        fields = [int(data[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        size, namesize = fields[6], fields[11]
        start = pos + 110
        name_bytes = data[start:start + namesize]
        if not name_bytes.endswith(b"\0"):
            raise ValueError("unterminated archive name")
        name = name_bytes[:-1].decode()
        start = (start + namesize + 3) & ~3
        content = data[start:start + size]
        if len(content) != size:
            raise ValueError("truncated archive member")
        pos = (start + size + 3) & ~3
        if name == "TRAILER!!!":
            if any(data[pos:]):
                raise ValueError("nonzero archive padding")
            return entries
        if name in entries:
            raise ValueError("duplicate archive member")
        entries[name] = (fields, content)


class StorageGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.sys = self.root / "sys"
        self.sys.mkdir()
        self.work = self.root / "work"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        # mknod creates a regular fixture containing the selected device number.
        # blockdev maps that number back to mock sysfs. No device or ioctl exists.
        (self.bin / "mknod").write_text('''#!/bin/sh
set -eu
[ "$2" = b ] || exit 91
[ "${MODE:-}" != mknod-fail ] || exit 1
printf '%s:%s\\n' "$3" "$4" > "$1"
''')
        (self.bin / "blockdev").write_text('''#!/usr/bin/env python3
import os, sys
from pathlib import Path
assert sys.argv[1] == '--setro' and len(sys.argv) == 3
number = Path(sys.argv[2]).read_text()
with Path(os.environ['CALLS']).open('a') as stream:
    stream.write(number)
mode = os.environ.get('MODE', '')
if mode == 'ioctl-fail': sys.exit(1)
if mode == 'lie': sys.exit(0)
for entry in Path(os.environ['SYS']).iterdir():
    if (entry / 'dev').read_text() == number:
        (entry / 'ro').write_text('1\\n')
        sys.exit(0)
sys.exit(92)
''')
        for path in self.bin.iterdir():
            path.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
                        SYS=str(self.sys), CALLS=str(self.calls))

    def tearDown(self):
        self.temp.cleanup()

    def device(self, name, number, ro="0"):
        directory = self.sys / name
        directory.mkdir()
        (directory / "dev").write_text(number + "\n")
        (directory / "ro").write_text(ro + "\n")
        return directory

    def guard(self, mode=""):
        # Source the production function without executing any init code.
        return subprocess.run(["sh", "-c", '. "$1"; k51_storage_guard "$2" "$3"',
                               "guard-test", str(GUARD), str(self.sys), str(self.work)],
                              env=dict(self.env, MODE=mode), capture_output=True, text=True, timeout=5)

    def test_protects_mmc_whole_disk_partitions_boot_dm_and_unknown(self):
        devices = {"mmcblk0": "179:0", "mmcblk0p1": "179:1", "mmcblk0p33": "179:33",
                   "mmcblk0boot0": "179:8", "mmcblk0boot1": "179:16", "dm-0": "253:0",
                   "sda": "8:0", "future-storage": "240:0"}
        for name, number in devices.items():
            self.device(name, number)
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(set(self.calls.read_text().splitlines()), set(devices.values()))
        self.assertTrue(all((directory / "ro").read_text() == "1\n" for directory in self.sys.iterdir()))
        self.assertFalse((self.work / "node").exists())
        self.assertEqual(stat.S_IMODE(self.work.stat().st_mode), 0o700)

    def test_readonly_skipped_and_late_arrival_guarded(self):
        self.device("mmcblk0", "179:0", "1")
        self.assertEqual(self.guard("ioctl-fail").returncode, 0)
        self.assertFalse(self.calls.exists())
        added = self.device("mmcblk0p9", "179:9")
        self.assertEqual(self.guard().returncode, 0)
        self.assertEqual((added / "ro").read_text(), "1\n")

    def test_ram_loop_devices_skipped(self):
        for index, name in enumerate(("ram0", "zram0", "loop0")):
            self.device(name, f"1:{index}")
        self.assertEqual(self.guard().returncode, 0)
        self.assertFalse(self.calls.exists())
        self.assertTrue(all((directory / "ro").read_text() == "0\n" for directory in self.sys.iterdir()))

    def test_ioctl_failure_or_false_success_stops_and_cleans_node(self):
        self.device("mmcblk0p1", "179:1")
        for mode in ("ioctl-fail", "lie", "mknod-fail"):
            with self.subTest(mode=mode):
                result = self.guard(mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.work / "node").exists())

    def test_invalid_device_numbers_and_missing_metadata_refused(self):
        entry = self.device("mmcblk0", "179:0")
        for invalid in ("", "179", "179:", ":0", "179:0:1", "179:0;false", "179:x"):
            with self.subTest(number=invalid):
                (entry / "dev").write_text(invalid + "\n")
                self.assertNotEqual(self.guard().returncode, 0)
        (entry / "ro").unlink()
        self.assertNotEqual(self.guard().returncode, 0)
        self.assertFalse(self.calls.exists())


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.busybox = self.root / "synthetic-arm-elf"
        self.busybox.write_bytes(synthetic_elf())
        self.config = self.root / "kernel.config"
        self.config.write_text("".join("CONFIG_" + option + "=y\n" for option in builder.REQUIRED_CONFIG)
                               + 'CONFIG_ARCH_MTK_PROJECT="muse6762_dh30x_r"\n')
        self.runner = self.root / "runner"
        self.runner.write_text('''#!/usr/bin/env python3
import subprocess, sys
args = sys.argv[2:]
if args == ['--list']:
    print('sh\\nmount\\nmknod\\nsleep\\nmkdir\\nchmod\\nrm\\nblockdev\\ntouch\\ntr\\nln\\nuname\\ncat\\nkill')
elif args[:2] == ['sh', '-n'] and len(args) == 3:
    sys.exit(subprocess.run(args).returncode)
else:
    raise AssertionError('Only applet listing and syntax checks are allowed')
''')
        self.runner.chmod(0o755)

    def tearDown(self):
        self.temp.cleanup()

    def build(self, name="output", sha=None):
        return subprocess.run([sys.executable, str(BUILDER), "--busybox", str(self.busybox),
                               "--busybox-sha256", sha or hashlib.sha256(self.busybox.read_bytes()).hexdigest(),
                               "--kernel-config", str(self.config), "--runner", str(self.runner),
                               "--out", str(self.root / name)], capture_output=True, text=True, timeout=10)

    def test_elf_rejects_wrong_arch_dynamic_and_corruption(self):
        cases = []
        arm64 = bytearray(synthetic_elf()); arm64[4] = 2; cases.append(arm64)
        machine = bytearray(synthetic_elf()); struct.pack_into("<H", machine, 18, 183); cases.append(machine)
        dynamic = bytearray(synthetic_elf()); struct.pack_into("<I", dynamic, 52, 2); cases.append(dynamic)
        interp = bytearray(synthetic_elf()); struct.pack_into("<I", interp, 52, 3); cases.append(interp)
        eabi = bytearray(synthetic_elf()); struct.pack_into("<I", eabi, 36, 0x04000000); cases.append(eabi)
        outside = bytearray(synthetic_elf()); struct.pack_into("<I", outside, 56, len(outside) + 1); cases.append(outside)
        too_small = bytearray(synthetic_elf()); struct.pack_into("<I", too_small, 68, 4); struct.pack_into("<I", too_small, 72, 2); cases.append(too_small)
        cases.extend((b"not ELF", synthetic_elf()[:60]))
        for payload in cases:
            with self.subTest(payload=payload[:20]):
                self.busybox.write_bytes(payload)
                result = self.build()
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.root / "output").exists())

    def test_wrong_or_incomplete_kernel_config_rejected(self):
        original = self.config.read_text()
        for data in (original.replace("muse6762_dh30x_r", "muse6762_dh40_r"),
                     original.replace("CONFIG_USB_CONFIGFS_ACM=y", "CONFIG_USB_CONFIGFS_ACM=m"),
                     original + "CONFIG_ARM64=y\n"):
            self.config.write_text(data)
            self.assertNotEqual(self.build().returncode, 0)
            self.assertFalse((self.root / "output").exists())

    def test_hash_mismatch_refused(self):
        self.assertNotEqual(self.build(sha="0" * 64).returncode, 0)
        self.assertFalse((self.root / "output").exists())

    def test_deterministic_archive_and_no_block_devices(self):
        for name in ("first", "second"):
            result = self.build(name)
            self.assertEqual(result.returncode, 0, result.stderr)
        first = (self.root / "first/initramfs.cpio.gz").read_bytes()
        self.assertEqual(first[9], 255)  # no host-specific gzip OS byte
        self.assertEqual(first, (self.root / "second/initramfs.cpio.gz").read_bytes())
        entries = unpack_newc(gzip.decompress(first))
        self.assertEqual(entries["init"][1], (ROOT / "device/k51/initramfs/init").read_bytes())
        self.assertEqual(entries["lib/k51/storage-guard.sh"][1], GUARD.read_bytes())
        self.assertEqual(entries["bin/sh"][1], b"busybox")
        for name, (fields, _) in entries.items():
            self.assertFalse(name.startswith("/") or ".." in Path(name).parts)
            self.assertFalse(stat.S_ISBLK(fields[1]), name)
            self.assertEqual((fields[2], fields[3], fields[5]), (0, 0, 0))
        char_nodes = {name: (fields[9], fields[10]) for name, (fields, _) in entries.items()
                      if stat.S_ISCHR(fields[1])}
        self.assertEqual(char_nodes, {"dev/null": (1, 3), "dev/console": (5, 1), "dev/kmsg": (1, 11)})
        manifest = json.loads((self.root / "first/manifest.json").read_text())
        self.assertEqual(manifest["initramfs_sha256"], hashlib.sha256(first).hexdigest())
        self.assertFalse(manifest["persistent_storage_mounts"])
        self.assertFalse(manifest["boot_image_created"])
        self.assertFalse((self.root / "first/boot.img").exists())
        # The builder may not replace a previous experiment.
        self.assertNotEqual(self.build("first").returncode, 0)
        self.assertEqual(first, (self.root / "first/initramfs.cpio.gz").read_bytes())

    def test_gzip_kernel_config_supported(self):
        self.config.write_bytes(gzip.compress(self.config.read_bytes(), mtime=0))
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)


class InstallerBoundaryTests(unittest.TestCase):
    def test_k51_refused_before_phone_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            for directory in ("bin", "tools", "device/k51"):
                (repo / directory).mkdir(parents=True)
            shutil.copy2(ROOT / "bin/omamobile", repo / "bin/omamobile")
            shutil.copy2(ROOT / "tools/install-phone", repo / "tools/install-phone")
            shutil.copy2(ROOT / "device/k51/device.conf", repo / "device/k51/device.conf")
            (repo / "omamobile.conf").write_text("DEVICE=k51\nSRC_DIR=/no-source-needed\n")
            spies = root / "spies"
            spies.mkdir()
            calls = root / "phone-calls"
            for name in ("adb", "fastboot", "ssh", "docker"):
                path = spies / name
                path.write_text('#!/bin/sh\nprintf called >> "$CALLS"\nexit 97\n')
                path.chmod(0o755)
            env = dict(os.environ, PATH=str(spies) + os.pathsep + os.environ["PATH"],
                       CALLS=str(calls), DEVICE="k51")
            for variable in ("KERNEL_OUT", "KERNEL_DIR", "KERNEL_BASE", "WORK"):
                env.pop(variable, None)
            commands = [[str(repo / "bin/omamobile"), command] for command in ("images", "flash", "push", "initramfs")]
            commands += [[str(repo / "tools/install-phone"), "--device", "k51", *flags]
                         for flags in ([], ["--dry-run"])]
            for command in commands:
                with self.subTest(command=command[1:]):
                    result = subprocess.run(command, cwd=repo, env=env, capture_output=True, text=True, timeout=5)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("BOOT_METHOD=ram-only", result.stdout + result.stderr)
                    self.assertFalse(calls.exists(), "refusal came after a phone or container command")


if __name__ == "__main__":
    unittest.main()
