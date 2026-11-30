#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Portable successor checks: real plan/artifact validators, inert capture files.

Only the one-phone GPT review pins are substituted for synthetic regions;
GPT CRC/divergence behavior has its own tests/k51-probe-gpt.py suite.
"""
import contextlib
import copy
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
import zlib

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/k51/validate-probe-successor"
M = runpy.run_path(str(SCRIPT))
G = M["validate_successor"].__globals__
P = runpy.run_path(str(ROOT / "tools/k51/plan-stock-probe"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def put(path, data):
    if path.exists() or path.is_symlink():
        path.unlink()
    path.write_bytes(data)
    path.chmod(0o600)


def dump(path, value):
    data = (json.dumps(value, indent=2) + "\n").encode()
    put(path, data)
    return sha(data)


class SuccessorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = runpy.run_path(str(ROOT / "tests/k51-stock-plan-validation.py"))["ValidationTests"]
        cls.fixture.setUpClass()
        cls.base = cls.fixture.root
        cls.original = cls.fixture.inputs["backup_dir"]
        cls.manifest = json.loads((cls.original / "planning-manifest.json").read_bytes())
        cls.modules, cls.sources = M["load_helpers"]()
        cls.gpt = dict(cls.modules["validate-probe-gpt"])
        names = cls.gpt["REQUIRED_NAMES"]
        for index, name in enumerate(sorted(names - cls.manifest["partitions"].keys())):
            data = name.encode().ljust(512, b"\0")
            cls.manifest["partitions"][name] = {"offset": 4 * 1024 ** 3 + index * 4096,
                                                 "bytes": 512, "sha256": sha(data)}
            for side in ("first", "second"):
                put(cls.original / side / (name + ".bin"), data)
        # The real r4 record has the modern migration byte clear.
        para = bytearray((cls.original / "first/para.bin").read_bytes())
        para[2068] = 0
        struct.pack_into("<I", para, 2076, zlib.crc32(para[2048:2076]))
        for side in ("first", "second"):
            put(cls.original / side / "para.bin", para)
        cls.manifest["partitions"]["para"]["sha256"] = sha(para)
        cls.manifest.update(source_hashes={"fixture-capture": "a" * 64},
                            gpt_mirror_verified=False, gpt_review_sha256="b" * 64)
        cls.original_manifest_sha = dump(cls.original / "planning-manifest.json", cls.manifest)
        regions = {}
        for index, name in enumerate(("gpt-primary", "gpt-backup-header", "gpt-backup-entries")):
            data = bytes([index + 1]) * 512
            regions[name] = {"offset": index * 512, "bytes": len(data), "sha256": sha(data)}
            for side in ("first", "second"):
                put(cls.original / side / (name + ".bin"), data)
        cls.raw_sha = dump(cls.original / "raw-gpt-manifest.json", regions)
        boot = bytes(range(256)) * (4194304 // 256)
        cls.boots = {name: {"parttype": part, "offset": 0, "bytes": len(boot), "sha256": sha(boot)}
                     for name, part in (("emmc-boot1", "boot1"), ("emmc-boot2", "boot2"))}
        for name in cls.boots:
            for side in ("first", "second"):
                put(cls.original / side / (name + ".bin"), boot)
        cls.boot_sha = dump(cls.original / "boot-area-manifest.json", cls.boots)
        cls.evidence = cls.base / "selection"; cls.evidence.mkdir(mode=0o700)
        package = {"sha256": "c" * 64, "ranges": {
            "selector": {"start": "0x10", "end_exclusive": "0x40", "sha256": sha(boot[16:64])}}}
        resident = {"package_sha256": "c" * 64, "both_boot_area_pairs_verified": True,
                    "regions": {name + ".bin": {"sha256": sha(boot), "size": len(boot),
                        "second_size": len(boot), "paired_equal": True,
                        "relevant_code_ranges_equal_package": {"selector": True}} for name in cls.boots}}
        cls.selection_pins = {
            "preloader-ab-evidence.json": dump(cls.evidence / "preloader-ab-evidence.json", package),
            "resident-preloader-evidence.json": dump(cls.evidence / "resident-preloader-evidence.json", resident)}
        for name in ("PRELOADER-AB.md", "RESIDENT-PRELOADER-AB.md"):
            data = b"Synthetic selection fixture; no runtime evidence.\n"
            put(cls.evidence / name, data); cls.selection_pins[name] = sha(data)
        cls.old_plan = cls.base / "original-successor-plan"
        cls.old_plan_sha = cls.generate_plan(cls.original, cls.old_plan)

    @classmethod
    def generate_plan(cls, capture, out, hwparam=None):
        manifest = json.loads((capture / "planning-manifest.json").read_bytes())
        args = ["plan", "--plan-only", "--backup-dir", str(capture),
                "--backup-manifest", str(capture / "planning-manifest.json"),
                "--backup-manifest-sha256", sha((capture / "planning-manifest.json").read_bytes()),
                "--identity-snapshot", str(cls.fixture.inputs["identity_snapshot"]),
                "--identity-snapshot-sha256", manifest["identity_snapshot_sha256"],
                "--hwparam", str(hwparam or cls.fixture.inputs["hwparam"]),
                "--hwparam-sha256", manifest["hardware_snapshot_sha256"],
                "--artifact-dir", str(cls.fixture.inputs["artifact_dir"]),
                "--artifact-manifest-sha256", cls.fixture.plan["artifact_manifest_sha256"],
                "--artifact-sha256", cls.fixture.plan["artifact_sha256"],
                "--probe-dir", str(cls.fixture.inputs["probe_dir"]), "--out", str(out)]
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()):
            P["main"]()
        return sha((out / "plan.json").read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.fixture.tearDownClass()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.fresh = self.directory / "capture"
        shutil.copytree(self.original, self.fresh, copy_function=os.link)
        self.plan_dir = self.directory / "plan"
        self.hwparam = self.directory / "hardware.json"
        # Different JSON bytes, same physical identity.
        hardware = json.loads(self.fixture.inputs["hwparam"].read_bytes())
        hardware["capture_note"] = "new offline fixture"
        hardware_sha = dump(self.hwparam, hardware)
        manifest = copy.deepcopy(self.manifest)
        manifest["hardware_snapshot_sha256"] = hardware_sha
        manifest["source_hashes"] = {"new-fixture-capture": "d" * 64}
        for name in M["MUTABLE"]:
            data = ("new " + name).encode().ljust(512, b"\0")
            for side in ("first", "second"):
                put(self.fresh / side / (name + ".bin"), data)
            manifest["partitions"][name]["sha256"] = sha(data)
        dump(self.fresh / "planning-manifest.json", manifest)
        self.plan_sha = self.generate_plan(self.fresh, self.plan_dir, self.hwparam)
        gpt = dict(self.gpt)
        gpt.update(REVIEWED_RAW_MANIFEST_SHA256=self.raw_sha,
                   REVIEWED_PLANNING_MANIFEST_SHA256=self.original_manifest_sha,
                   validate_probe_gpt=lambda *a, **k: {"allowed_write_ranges": M["WRITE_RANGES"]})
        modules = dict(self.modules, **{"validate-probe-gpt": gpt})
        self.patch = patch.dict(G, {"ORIGINAL_PLAN_SHA256": self.old_plan_sha,
            "BOOT_AREAS_SHA256": self.boot_sha, "SELECTION_EVIDENCE": self.selection_pins,
            "load_helpers": lambda: (modules, self.sources)})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def validate(self, **extra):
        args = dict(original_plan_dir=self.old_plan, original_plan_sha256=self.old_plan_sha,
                    original_capture_dir=self.original, fresh_plan_dir=self.plan_dir,
                    fresh_plan_sha256=self.plan_sha, fresh_capture_dir=self.fresh,
                    identity_snapshot=self.fixture.inputs["identity_snapshot"],
                    artifact_dir=self.fixture.inputs["artifact_dir"], probe_dir=self.fixture.inputs["probe_dir"],
                    original_hwparam=self.fixture.inputs["hwparam"], fresh_hwparam=self.hwparam,
                    selection_evidence_dir=self.evidence)
        args.update(extra)
        return M["validate_successor"](**args)

    def amend_manifest(self, change):
        path = self.fresh / "planning-manifest.json"
        manifest = json.loads(path.read_bytes()); change(manifest); digest = dump(path, manifest)
        plan = json.loads((self.plan_dir / "plan.json").read_bytes())
        plan["backup_manifest_sha256"] = digest
        self.amend_plan(plan)

    def amend_plan(self, plan):
        self.plan_sha = dump(self.plan_dir / "plan.json", plan)
        names = [*self.modules["validate-stock-probe-plan"]["FILE_SIZES"], "plan.json"]
        put(self.plan_dir / "SHA256SUMS", "".join(
            f"{sha((self.plan_dir / name).read_bytes())}  {name}\n" for name in names).encode())

    def test_six_changes_regenerated_canonical_plan_and_static_target_only(self):
        result = self.validate()
        self.assertEqual(set(result["changed_mutable_partitions"]), M["MUTABLE"])
        self.assertTrue(result["all_43_pairs_match"])
        self.assertTrue(result["all_five_plan_binaries_unchanged"])
        self.assertEqual(result["allowed_write_ranges"], M["WRITE_RANGES"])
        self.assertEqual(result["slot_evidence"]["intended_stock_boot_target"], "a")
        for field in ("live_execution_authorized", "physical_device_verified", "capture_session_continuity_verified"):
            self.assertFalse(result[field])
        for field in ("fresh_android_slot_observed", "current_running_os_verified", "resident_preloader_execution_verified"):
            self.assertFalse(result["slot_evidence"][field])
        self.assertNotIn("01010101010101010101010101010101", json.dumps(result))

    def test_every_protected_partition_hash_change_refused(self):
        for name in self.manifest["partitions"].keys() - M["MUTABLE"]:
            modified = copy.deepcopy(self.manifest)
            modified["partitions"][name]["sha256"] = "0" * 64
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "protected partition changed"):
                M["compare_manifests"](self.manifest, modified, self.gpt["REQUIRED_NAMES"])

    def test_geometry_and_inventory_changes_refused(self):
        for field, value in (("bytes", True), ("offset", 0), ("bytes", 1024)):
            modified = copy.deepcopy(self.manifest)
            modified["partitions"]["nvdata"][field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, "geometry"):
                M["compare_manifests"](self.manifest, modified, self.gpt["REQUIRED_NAMES"])
        self.amend_manifest(lambda m: m["partitions"].pop("nvdata"))
        with self.assertRaisesRegex(ValueError, "exact 38"):
            self.validate()

    def test_one_pass_mutation_even_for_mutable_partition_refused(self):
        put(self.fresh / "second/nvdata.bin", b"x" * 512)
        with self.assertRaisesRegex(ValueError, "passes or protected bytes"):
            self.validate()

    def test_pair_rehash_does_not_allow_protected_bytes(self):
        for side in ("first", "second"):
            put(self.fresh / side / "nvram.bin", b"x" * 512)
        self.amend_manifest(lambda m: m["partitions"]["nvram"].update(sha256=sha(b"x" * 512)))
        with self.assertRaisesRegex(ValueError, "protected partition changed"):
            self.validate()

    def test_gpt_boot_area_and_selection_evidence_bindings(self):
        for name in ("gpt-primary", "emmc-boot1"):
            path = self.fresh / "second" / (name + ".bin")
            original = path.read_bytes()
            put(path, bytes([original[0] ^ 1]) + original[1:])
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "passes or protected bytes"):
                self.validate()
            put(path, original)
        report = self.directory / "bad-selection"
        shutil.copytree(self.evidence, report, copy_function=os.link)
        put(report / "PRELOADER-AB.md", b"trust me")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            self.validate(selection_evidence_dir=report)

    def test_extra_missing_symlink_and_public_capture_files_refused(self):
        path = self.fresh / "first/extra.bin"; put(path, b"x")
        with self.assertRaisesRegex(ValueError, "unexpected or missing"):
            self.validate()
        path.unlink()
        path = self.fresh / "first/nvdata.bin"; original = path.read_bytes(); path.unlink()
        with self.assertRaisesRegex(ValueError, "unexpected or missing"):
            self.validate()
        path.symlink_to(self.fresh / "second/nvdata.bin")
        with self.assertRaises(OSError): self.validate()
        path.unlink(); put(path, original); path.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "private regular"):
            self.validate()

    def test_rehashed_other_hardware_still_refused(self):
        hardware = json.loads(self.hwparam.read_bytes()); hardware["cid"] = "04" * 16
        digest = dump(self.hwparam, hardware)
        self.amend_manifest(lambda m: m.update(hardware_snapshot_sha256=digest))
        with self.assertRaisesRegex(ValueError, "physical hardware cid"):
            self.validate()

    def test_rehashed_source_closure_and_proposed_bytes_refused(self):
        plan = json.loads((self.plan_dir / "plan.json").read_bytes())
        plan["source_sha256"]["tools/k51/plan-stock-probe"] = "0" * 64
        self.amend_plan(plan)
        with self.assertRaisesRegex(ValueError, "source closure"):
            self.validate()
        plan["source_sha256"] = self.fixture.plan["source_sha256"]
        filename = "para-sector.proposed.bin"
        data = bytearray((self.plan_dir / filename).read_bytes()); data[100] ^= 1
        put(self.plan_dir / filename, data); plan["files"][filename]["sha256"] = sha(data)
        self.amend_plan(plan)
        with self.assertRaisesRegex(ValueError, "exact canonical proposal"):
            self.validate()

    def test_historical_identity_cannot_be_relabelled_fresh(self):
        self.amend_manifest(lambda m: m.update(identity_snapshot_sha256="0" * 64))
        with self.assertRaisesRegex(ValueError, "identity_snapshot_sha256"):
            self.validate()

    def test_unpinned_original_and_same_capture_refused(self):
        with self.assertRaisesRegex(ValueError, "reviewed original plan"):
            self.validate(original_plan_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "distinct directory"):
            self.validate(fresh_capture_dir=self.original)

    def test_cli_cannot_access_device_or_execute(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--execute"], capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("offline_successor_evidence_validated", result.stdout)


if __name__ == "__main__":
    unittest.main()
