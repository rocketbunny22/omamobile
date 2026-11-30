#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Portable offline loader tests using synthetic partition and ARM ELF bytes."""
import contextlib
import copy
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/k51/validate-stock-probe-plan"
V = runpy.run_path(str(SCRIPT))
P = runpy.run_path(str(ROOT / "tools/k51/plan-stock-probe"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    path.write_bytes(data)
    path.chmod(0o600)


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temporary.name)
        fixture = runpy.run_path(str(ROOT / "tests/k51-stock-probe.py"))
        stock, _ = fixture["stock_fixture"]()
        ramdisk, probe_manifest, _ = fixture["probe_fixture"]()
        cfg = b"CONFIG_ARM=y\n"
        probe_manifest["kernel_config_sha256"] = sha(cfg)
        probe = cls.root / "probe"; probe.mkdir(mode=0o700)
        write(probe / "manifest.json", json.dumps(probe_manifest).encode())
        write(probe / "initramfs.cpio.gz", ramdisk)
        capture = cls.root / "capture"; capture.mkdir(mode=0o700)
        values = {"ro.product.model": "LM-K500", "ro.product.device": "mdh30xlm", "ro.hardware": "mdh30xlm",
                  "ro.board.platform": "mt6765", "ro.boot.slot_suffix": "_a", "ro.boot.flash.locked": "0",
                  "ro.boot.vbmeta.device_state": "unlocked", "ro.boot.verifiedbootstate": "orange",
                  "ro.product.cpu.abi": "armeabi-v7a"}
        report = {"schema": 1, "identity_verified": True, "queries": []}
        for key, value in (*values.items(), ("config", None)):
            filename = "config.gz" if key == "config" else key + ".txt"
            data = gzip.compress(cfg, mtime=0) if key == "config" else (value + "\n").encode()
            write(capture / filename, data)
            report["queries"].append({"name": key, "output": filename, "exit_code": 0, "bytes": len(data), "sha256": sha(data)})
        report_data = json.dumps(report).encode(); write(capture / "report.json", report_data)
        hardware_data = json.dumps({"hwcode": "0x766", "meid": "01" * 16,
                                    "socid": "02" * 32, "cid": "03" * 16}).encode()
        write(cls.root / "hardware.json", hardware_data)
        backup = cls.root / "backup"; backup.mkdir(mode=0o700)
        for read in ("first", "second"): (backup / read).mkdir(mode=0o700)
        para_fixture = runpy.run_path(str(ROOT / "tests/k51-stock-plan.py"))["para_fixture"]
        seccfg = struct.pack("<7I", 0x4d4d4d4d, 4, 0x3c, 3, 0, 0, 0x45454545) + bytes(8388608 - 28)
        special = {"boot_a": stock, "boot_b": bytes(P["BOOT_SIZE"]), "para": para_fixture(), "seccfg": seccfg}
        partitions = {}
        for index, name in enumerate(sorted(P["REQUIRED_PARTITIONS"])):
            data = special.get(name, name.encode().ljust(512, b"\0"))
            offset, size = P["GEOMETRY"].get(name, (3 * 1024 ** 3 + index * 4096, len(data)))
            partitions[name] = {"offset": offset, "bytes": size, "sha256": sha(data)}
            for read in ("first", "second"): write(backup / read / (name + ".bin"), data)
        manifest_data = json.dumps({"schema": 1, "device": "k51", "identity_snapshot_sha256": sha(report_data),
                                    "hardware_snapshot_sha256": sha(hardware_data), "partitions": partitions}).encode()
        write(backup / "planning-manifest.json", manifest_data)
        artifact = cls.root / "artifact"
        pack_args = ["pack", "--stock-boot", str(backup / "first/boot_a.bin"), "--stock-sha256", sha(stock),
                     "--probe-dir", str(probe), "--probe-manifest-sha256", sha((probe / "manifest.json").read_bytes()),
                     "--initramfs-sha256", sha(ramdisk), "--partition-size", str(P["BOOT_SIZE"]), "--out", str(artifact)]
        with patch.object(sys, "argv", pack_args), contextlib.redirect_stdout(io.StringIO()): fixture["PACK"]["main"]()
        cls.plan_dir = cls.root / "plan"
        cls.inputs = dict(backup_dir=backup, backup_manifest=backup / "planning-manifest.json",
                          identity_snapshot=capture / "report.json", hwparam=cls.root / "hardware.json",
                          artifact_dir=artifact, probe_dir=probe)
        plan_args = ["plan", "--plan-only", "--backup-dir", str(backup), "--backup-manifest", str(cls.inputs["backup_manifest"]),
                     "--backup-manifest-sha256", sha(manifest_data), "--identity-snapshot", str(cls.inputs["identity_snapshot"]),
                     "--identity-snapshot-sha256", sha(report_data), "--hwparam", str(cls.inputs["hwparam"]),
                     "--hwparam-sha256", sha(hardware_data), "--artifact-dir", str(artifact),
                     "--artifact-manifest-sha256", sha((artifact / "manifest.json").read_bytes()),
                     "--artifact-sha256", sha((artifact / "boot-probe-unsigned.img").read_bytes()),
                     "--probe-dir", str(probe), "--out", str(cls.plan_dir)]
        with patch.object(sys, "argv", plan_args), contextlib.redirect_stdout(io.StringIO()): P["main"]()
        cls.plan = json.loads((cls.plan_dir / "plan.json").read_bytes())
        cls.plan_hash = sha((cls.plan_dir / "plan.json").read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.copy = tempfile.TemporaryDirectory()
        self.directory = Path(self.copy.name)
        for source in self.plan_dir.iterdir():
            # Large immutable baseline bytes may be shared; mutations below
            # unlink before replacement so other tests retain their originals.
            os.link(source, self.directory / source.name)

    def tearDown(self):
        self.copy.cleanup()

    def replace(self, name, data):
        path = self.directory / name
        if path.exists() or path.is_symlink(): path.unlink()
        write(path, data)

    def amend(self, plan):
        data = (json.dumps(plan, indent=2) + "\n").encode()
        self.replace("plan.json", data)
        sums = {name: sha((self.directory / name).read_bytes()) for name in V["FILE_SIZES"]}
        sums["plan.json"] = sha(data)
        self.replace("SHA256SUMS", "".join(f"{digest}  {name}\n" for name, digest in sums.items()).encode())
        return sha(data)

    def load(self, checksum=None, **inputs):
        return V["load_plan"](self.directory, checksum or self.plan_hash, **dict(self.inputs, **inputs))

    def test_full_real_validators_and_no_gpt_or_live_approval(self):
        result = self.load()
        self.assertFalse(result["gpt_approved"])
        self.assertFalse(result["live_hardware_identity_verified"])
        self.assertEqual(result["expected_meid"], b"\x01" * 16)
        self.assertEqual(result["image"], (self.plan_dir / "boot_b.proposed.bin").read_bytes())
        self.assertEqual(result["sector"], (self.plan_dir / "para-sector.proposed.bin").read_bytes())
        self.assertEqual(set(result["before"]), {"boot_a", "boot_b", "para", "seccfg"})

    def test_plan_hash_extra_file_missing_file_and_symlink_refusals(self):
        with self.assertRaises(ValueError): self.load("0" * 64)
        self.replace("extra", b"unexpected")
        with self.assertRaisesRegex(ValueError, "file in plan"): self.load()
        (self.directory / "extra").unlink()
        (self.directory / "para-sector.before.bin").unlink()
        with self.assertRaisesRegex(ValueError, "file in plan"): self.load()
        (self.directory / "para-sector.before.bin").symlink_to(self.plan_dir / "para-sector.before.bin")
        with self.assertRaises(OSError): self.load()

    def test_private_modes_and_unknown_schema_refused(self):
        self.directory.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "group or others"): self.load()
        self.directory.chmod(0o700)
        self.replace("para-sector.before.bin", (self.plan_dir / "para-sector.before.bin").read_bytes())
        (self.directory / "para-sector.before.bin").chmod(0o644)
        with self.assertRaisesRegex(ValueError, "private regular"): self.load()
        (self.directory / "para-sector.before.bin").chmod(0o600)
        plan = copy.deepcopy(self.plan); plan["schema"] = 1
        with self.assertRaisesRegex(ValueError, "schema-2"): self.load(self.amend(plan))

    def test_unknown_records_lengths_and_checksum_list_refused(self):
        plan = copy.deepcopy(self.plan); plan["files"]["extra"] = {"bytes": 1, "sha256": "0" * 64}
        with self.assertRaisesRegex(ValueError, "record set"): self.load(self.amend(plan))
        plan = copy.deepcopy(self.plan); plan["files"]["para-sector.before.bin"]["bytes"] = 511
        with self.assertRaisesRegex(ValueError, "record or length"): self.load(self.amend(plan))
        checksum = self.amend(self.plan)
        self.replace("SHA256SUMS", b"0" * 64 + b"  plan.json\n")
        with self.assertRaisesRegex(ValueError, "checksum list"): self.load(checksum)

    def test_rehashed_proposed_sector_cannot_bypass_canonical_control(self):
        data = bytearray((self.directory / "para-sector.proposed.bin").read_bytes()); data[100] ^= 1
        self.replace("para-sector.proposed.bin", data)
        plan = copy.deepcopy(self.plan); plan["files"]["para-sector.proposed.bin"]["sha256"] = sha(data)
        with self.assertRaisesRegex(ValueError, "exact canonical proposal"): self.load(self.amend(plan))

    def test_rehashed_plan_actions_claims_and_hardware_binding_refused(self):
        mutations = [("proposed_order", [{"partition": "boot_a"}]),
                     ("live_hardware_identity_verified", True), ("device_binding", {}),
                     ("proposed_para_sha256", "0" * 64)]
        for key, value in mutations:
            plan = copy.deepcopy(self.plan); plan[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "complete plan"):
                self.load(self.amend(plan))
        plan = copy.deepcopy(self.plan); plan["source_sha256"]["tools/k51/plan-stock-probe"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "source closure"): self.load(self.amend(plan))

    def test_swapped_hardware_and_backup_manifest_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "replacement.json"
            write(path, b'{"hwcode":"0x766","meid":"other"}')
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"): self.load(hwparam=path)
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"): self.load(backup_manifest=path)

    def test_cli_has_no_execution_mode(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--execute"], capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Offline plan and source evidence validated", result.stdout)


if __name__ == "__main__":
    unittest.main()
