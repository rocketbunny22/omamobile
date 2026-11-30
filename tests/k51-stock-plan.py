#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline transaction-policy tests: inert bytes and executable spies only."""
import gzip
import hashlib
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
from unittest.mock import Mock, patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
P = runpy.run_path(str(ROOT / "tools/k51/plan-stock-probe"))


def crc_reference(data):
    crc = 0xffffffff
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xedb88320 if crc & 1 else 0)
    return crc ^ 0xffffffff


def para_fixture():
    data = bytearray(b"untouched" * (P["PARA_SIZE"] // 9 + 1))[:P["PARA_SIZE"]]
    data[:32] = bytes(32)
    block = bytearray.fromhex("5f62000042434142010200009f000e00000000000000000000000000a4f05793")
    # Reserved bytes must survive, even when nonzero.
    block[20:28] = b"reserved"
    struct.pack_into("<I", block, 28, crc_reference(block[:28]))
    data[2048:2080] = block
    return bytes(data)


class PlanTests(unittest.TestCase):
    def test_one_try_preserves_a_success_suffix_reserved_and_other_bytes(self):
        data = para_fixture()
        before, after, old, new = P["plan_control"](data)
        self.assertEqual(len(after), 512)
        self.assertEqual(before[:4], b"_b\0\0")
        self.assertEqual(after[:4], before[:4])
        self.assertEqual(new["slots"][0], dict(old["slots"][0], priority=14))
        self.assertEqual(new["slots"][1], {"priority": 15, "tries_remaining": 1,
                                         "successful_boot": False, "verity_corrupted": False})
        self.assertEqual(struct.unpack_from("<I", after, 28)[0], crc_reference(after[:28]))
        allowed = {12, 14, 28, 29, 30, 31}
        self.assertTrue(all(a == b or i in allowed for i, (a, b) in enumerate(zip(before, after))))
        proposed = data[:2048] + after + data[2560:]
        self.assertEqual(proposed[:2048], data[:2048])
        self.assertEqual(proposed[2080:], data[2080:])
        # A remains eligible after the one B attempt is consumed.
        spent = dict(new["slots"][1], tries_remaining=0)
        eligible = [i for i, s in enumerate((new["slots"][0], spent))
                    if s["priority"] and s["tries_remaining"] and not s["verity_corrupted"]]
        self.assertEqual(eligible, [0])

    def test_every_control_byte_crc_mutation_is_refused(self):
        original = para_fixture()[2048:2080]
        for index in range(32):
            bad = bytearray(original)
            bad[index] ^= 1
            with self.subTest(index=index), self.assertRaises(ValueError):
                P["parse_control"](bad)

    def test_valid_crc_does_not_bypass_state_or_layout_guards(self):
        for index, value in ((4, 0), (8, 2), (9, 3), (12, 0x1f),
                             (12, 0x8f), (12, 0x9e), (13, 1),
                             (14, 0x8e), (14, 0x1e), (15, 1)):
            bad = bytearray(para_fixture())
            bad[2048 + index] = value
            struct.pack_into("<I", bad, 2076, crc_reference(bad[2048:2076]))
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                P["plan_control"](bad)

    def test_pending_command_and_truncated_para_refused(self):
        for command in (b"bootonce-bootloader", b"boot-recovery", b"unexpected"):
            bad = bytearray(para_fixture())
            bad[:len(command)] = command
            with self.assertRaisesRegex(ValueError, "pending bootloader_message"):
                P["plan_control"](bad)
        with self.assertRaises(ValueError):
            P["plan_control"](para_fixture()[:-1])

    def test_regular_file_hash_size_symlink_and_json_guards(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / "data"
            file.write_bytes(b"abc")
            digest = hashlib.sha256(b"abc").hexdigest()
            self.assertEqual(P["read_file"](file, digest, 3), b"abc")
            for expected, limit in (("0" * 64, 3), (digest, 2)):
                with self.assertRaises(ValueError):
                    P["read_file"](file, expected, limit)
            link = root / "link"
            link.symlink_to(file)
            with self.assertRaises(OSError):
                P["read_file"](link, digest, 3)
            fifo = root / "fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                P["read_file"](fifo, digest, 3)
            with self.assertRaises(ValueError):
                P["unique_object"]([("same", 1), ("same", 2)])

    def test_identity_hashes_and_core_failures_overall_incomplete_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            values = {"ro.product.model": "LM-K500", "ro.product.device": "mdh30xlm",
                      "ro.hardware": "mdh30xlm", "ro.board.platform": "mt6765",
                      "ro.boot.slot_suffix": "_a", "ro.boot.flash.locked": "0",
                      "ro.boot.vbmeta.device_state": "unlocked", "ro.boot.verifiedbootstate": "orange",
                      "ro.product.cpu.abi": "armeabi-v7a"}
            report = {"schema": 1, "identity_verified": True, "complete": False, "queries": []}
            for key, value in (*values.items(), ("config", None)):
                filename = "config.gz" if key == "config" else key + ".txt"
                data = gzip.compress(b"CONFIG_ARM=y\n", mtime=0) if key == "config" else (value + "\n").encode()
                (root / filename).write_bytes(data)
                report["queries"].append({"name": key, "output": filename, "exit_code": 0,
                                           "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
            path = root / "report.json"
            def run():
                raw = json.dumps(report).encode(); path.write_bytes(raw)
                return P["validate_identity"](path, hashlib.sha256(raw).hexdigest())
            self.assertEqual(run()["ro.boot.slot_suffix"], "_a")
            report["queries"][0]["exit_code"] = 1
            with self.assertRaises(ValueError): run()
            report["queries"][0]["exit_code"] = 0
            (root / "ro.boot.slot_suffix.txt").write_text("_b\n")
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"): run()
            query = next(q for q in report["queries"] if q["name"] == "ro.boot.slot_suffix")
            query["sha256"] = hashlib.sha256(b"_b\n").hexdigest()
            with self.assertRaisesRegex(ValueError, "identity/state mismatch"): run()

    def test_incomplete_backup_manifest_refused(self):
        with self.assertRaisesRegex(ValueError, "paired firmware"):
            P["validate_backups"](Path("/does-not-exist"), {"schema": 1, "device": "k51", "partitions": {}})

    def test_hardware_capture_must_be_bound_and_complete_without_identifier_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hwparam.json"
            hardware = {"hwcode": "0x766", "meid": "01" * 16,
                        "socid": "02" * 32, "cid": "03" * 16}
            def run(binding=True):
                data = json.dumps(hardware).encode(); path.write_bytes(data)
                expected = hashlib.sha256(data).hexdigest()
                manifest = {"hardware_snapshot_sha256": expected} if binding else {}
                return P["validate_hardware_binding"](manifest, path, expected)
            result = run()
            self.assertEqual(result["meid_sha256"], hashlib.sha256(bytes.fromhex(hardware["meid"])).hexdigest())
            self.assertNotIn(hardware["meid"], json.dumps(result))
            with self.assertRaisesRegex(ValueError, "does not bind"): run(False)
            for key, value in (("hwcode", "0x777"), ("meid", "00" * 16),
                               ("meid", "f" * 32), ("meid", "12" * 15),
                               ("socid", None), ("cid", "not hexadecimal")):
                original = hardware[key]; hardware[key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError): run()
                hardware[key] = original
            # Two valid captures of the same model must not interchange under a
            # manifest pinned to the first physical device's hardware evidence.
            first = json.dumps(hardware).encode(); first_sha = hashlib.sha256(first).hexdigest()
            hardware["meid"] = "04" * 16
            second = json.dumps(hardware).encode(); path.write_bytes(second)
            with self.assertRaisesRegex(ValueError, "does not bind"):
                P["validate_hardware_binding"]({"hardware_snapshot_sha256": first_sha}, path,
                                                hashlib.sha256(second).hexdigest())

    def test_artifact_requires_current_sources_exact_bytes_and_truthful_provenance(self):
        fixture = runpy.run_path(str(ROOT / "tests/k51-stock-probe.py"))
        stock, _ = fixture["stock_fixture"]()
        ramdisk, probe_manifest, _ = fixture["probe_fixture"]()
        packer = fixture["PACK"]
        original = packer["parse_boot"](stock, len(stock))
        image, verified = packer["repack"](original, ramdisk)
        digest = lambda data: hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); probe = root / "probe"; probe.mkdir()
            probe_data = json.dumps(probe_manifest).encode()
            (probe / "manifest.json").write_bytes(probe_data)
            (probe / "initramfs.cpio.gz").write_bytes(ramdisk)
            image_path = root / "boot-probe-unsigned.img"; image_path.write_bytes(image)
            manifest = {"format": 1, "device": "k51", "image_sha256": digest(image),
                        "stock_sha256": digest(stock), "partition_size": len(stock),
                        "output_avb_footer": False, "external_vbmeta_updated": False,
                        "zero_padded_to_partition_size": True,
                        "builder_sha256": digest((ROOT / "tools/k51/build-stock-probe").read_bytes()),
                        "probe_validator_sha256": digest((ROOT / "tools/k51/build-initramfs").read_bytes()),
                        "kernel_config_sha256": probe_manifest["kernel_config_sha256"],
                        "probe_manifest_sha256": digest(probe_data), "initramfs_sha256": digest(ramdisk),
                        "status": "unsigned diagnostic image; NOT boot-tested",
                        "payload_size": verified["payload_size"], "original_avb": original["avb"],
                        "preserved_components": {n: digest(v) for n, v in original["components"].items() if n != "ramdisk"},
                        "header_changes": ["ramdisk_size", "legacy_sha1_id", "recovery_dtbo_offset_if_present"],
                        "stock_cmdline_preserved": True, "bootloader_added_cmdline_verified": False}
            identity = {"kernel_config_sha256": probe_manifest["kernel_config_sha256"]}
            def run():
                data = json.dumps(manifest).encode(); (root / "manifest.json").write_bytes(data)
                return P["validate_artifact"](root, digest(data), manifest["image_sha256"], probe, stock, identity)
            self.assertEqual(run(), image)
            for key, bad in (("builder_sha256", "0" * 64), ("kernel_config_sha256", "0" * 64),
                             ("payload_size", 0), ("preserved_components", {}),
                             ("stock_cmdline_preserved", False), ("original_avb", None)):
                original_value = manifest[key]; manifest[key] = bad
                with self.subTest(key=key), self.assertRaises(ValueError): run()
                manifest[key] = original_value
            # A newly supplied digest cannot legitimize bytes not produced by
            # the canonical repack, even if its manifest repeats that digest.
            bad_image = bytearray(image); bad_image[2048 + 100] ^= 1
            image_path.write_bytes(bad_image); manifest["image_sha256"] = digest(bad_image)
            with self.assertRaisesRegex(ValueError, "exact stock-kernel"): run()
            image_path.write_bytes(image); manifest["image_sha256"] = digest(image)
            globals_ = P["validate_artifact"].__globals__
            actual = P["source_hashes"]()
            with patch.dict(globals_, source_hashes=lambda: actual):
                self.assertEqual(run(), image)
            with patch.dict(globals_, source_hashes=Mock(side_effect=[actual, {}])):
                with self.assertRaisesRegex(ValueError, "changed during"): run()

    def test_plan_output_binds_hardware_sources_and_every_saved_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); out = root / "new"
            before = {"para": para_fixture(), "boot_b": b"B" * P["BOOT_SIZE"], "boot_a": b"stock"}
            image = b"P" * P["BOOT_SIZE"]
            expected = "1" * 64
            manifest = {"identity_snapshot_sha256": expected, "partitions": {
                name + suffix: {"sha256": expected} for name in P["PAIR_NAMES"] for suffix in ("_a", "_b")}}
            binding = {"hwcode": 0x766, "meid_sha256": "2" * 64,
                       "socid_sha256": "3" * 64, "cid_sha256": "4" * 64}
            arguments = ["planner", "--plan-only", "--backup-dir", str(root), "--backup-manifest", "backup.json",
                         "--backup-manifest-sha256", expected, "--identity-snapshot", "identity.json",
                         "--identity-snapshot-sha256", expected, "--hwparam", "hardware.json",
                         "--hwparam-sha256", expected, "--artifact-dir", str(root),
                         "--artifact-manifest-sha256", expected, "--artifact-sha256", hashlib.sha256(image).hexdigest(),
                         "--probe-dir", str(root), "--out", str(out)]
            # Validate the output assembly separately from the actual source
            # validators tested above; no supplied code or device is executed.
            globals_ = P["main"].__globals__
            with patch.object(sys, "argv", arguments), patch.dict(globals_,
                    read_json=Mock(return_value=manifest), validate_identity=Mock(return_value={}),
                    validate_hardware_binding=Mock(return_value=binding), validate_backups=Mock(return_value=before),
                    validate_artifact=Mock(return_value=image)), patch("builtins.print"):
                P["main"]()
                with self.assertRaisesRegex(ValueError, "new private directory"): P["main"]()
                arguments[-1] = str(ROOT / "must-not-create-plan-test")
                with self.assertRaisesRegex(ValueError, "outside the checkout"): P["main"]()
                link = root / "checkout-link"; link.symlink_to(ROOT, target_is_directory=True)
                arguments[-1] = str(link / "must-not-create-plan-test")
                with self.assertRaisesRegex(ValueError, "outside the checkout"): P["main"]()
            plan = json.loads((out / "plan.json").read_text())
            self.assertEqual(plan["schema"], 2)
            self.assertEqual(plan["hardware_snapshot_sha256"], expected)
            self.assertEqual(plan["device_binding"], binding)
            self.assertEqual(plan["source_sha256"], P["source_hashes"]())
            self.assertFalse(plan["live_hardware_identity_verified"])
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            sums = {}
            for line in (out / "SHA256SUMS").read_text().splitlines():
                checksum, name = line.split("  "); sums[name] = checksum
                self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), checksum)
            self.assertEqual(set(sums), set(plan["files"]) | {"plan.json"})
            for name, record in plan["files"].items():
                self.assertEqual(record["sha256"], sums[name])
                self.assertEqual(record["bytes"], (out / name).stat().st_size)
            for file in out.iterdir(): self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            self.assertIn("Unknown or boot-modified state", plan["rollback"])

    def test_dispatch_is_explicit_k51_only_and_never_calls_device_tools(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); repo = root / "repo"
            for directory in ("bin", "tools/k51", "device/k51", "device/other"):
                (repo / directory).mkdir(parents=True)
            shutil.copy2(ROOT / "bin/omamobile", repo / "bin/omamobile")
            (repo / "omamobile.conf").write_text('DEVICE=${DEVICE:-k51}\nSRC_DIR=/none\n')
            for device in ("k51", "other"):
                (repo / f"device/{device}/device.conf").write_text(
                    f'CODENAME={device}\nBOOT_METHOD=ram-only\nBOOT_IMAGES=""\nUFS_RW=""\n')
            # A fixed tool stub proves correct dispatch and unchanged arguments.
            (repo / "tools/k51/plan-stock-probe").write_text(
                'import sys\nassert sys.argv[1:] == ["--plan-only", "--sentinel"]\nprint("OFFLINE_DISPATCH")\n')
            spies = root / "spies"; spies.mkdir()
            for name in ("adb", "fastboot", "ssh", "docker"):
                spy = spies / name
                spy.write_text('#!/bin/sh\necho called >> "$CALLS"\nexit 97\n'); spy.chmod(0o755)
            env = dict(os.environ, DEVICE="k51", PATH=str(spies) + os.pathsep + os.environ["PATH"], CALLS=str(root / "calls"))
            prefix = [str(repo / "bin/omamobile"), "flash"]
            for arguments in ([], ["--experimental-k51-stock-probe"],
                              ["--experimental-k51-stock-probe", "--execute"]):
                result = subprocess.run(prefix + arguments, env=env, capture_output=True, text=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
            args = ["--experimental-k51-stock-probe", "--plan-only", "--sentinel"]
            result = subprocess.run(prefix + args, env=env, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("OFFLINE_DISPATCH", result.stdout)
            result = subprocess.run(prefix + args, env=dict(env, DEVICE="other"), capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "calls").exists())


if __name__ == "__main__":
    unittest.main()
