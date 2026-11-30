#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the stock-facts collector against a fake ADB, never a phone."""

import gzip
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "tools/k51/capture"
loader = importlib.machinery.SourceFileLoader("k51_capture", str(CAPTURE))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)

FAKE_ADB = r'''#!/usr/bin/env python3
import gzip, json, os, shlex, sys
from pathlib import Path
args = sys.argv[1:]
with Path(os.environ['CALLS']).open('a') as log:
    log.write(json.dumps(args) + '\n')
settings = json.loads(Path(os.environ['SETTINGS']).read_text())
if args == ['devices', '-l']:
    print('List of devices attached')
    print(settings.get('devices', 'TEST_USB device usb:1-1 product:mdh30xlm model:LM_K500MM device:mdh30xlm transport_id:1'))
    sys.exit(settings.get('devices_exit', 0))
assert args[:2] == ['-s', settings.get('serial', 'TEST_USB')], args
command = args[2:]
if command[:2] == ['shell', 'getprop']:
    assert len(command) == 3
    prop = command[2]
    # No unrestricted getprop or identifier property is permitted.
    allowed = {
        'ro.product.model': 'LM-K500', 'ro.product.device': 'mdh30xlm',
        'ro.hardware': 'mdh30xlm', 'ro.board.platform': 'mt6765',
        'ro.product.board': 'mdh30xlm', 'ro.product.cpu.abi': 'armeabi-v7a',
        'ro.product.cpu.abilist': 'armeabi-v7a,armeabi',
        'ro.product.cpu.abilist32': 'armeabi-v7a,armeabi',
        'ro.product.cpu.abilist64': '', 'ro.build.version.release': '11',
        'ro.build.version.sdk': '30', 'ro.boot.slot_suffix': '_a',
        'ro.boot.slot': 'a', 'ro.boot.verifiedbootstate': 'orange',
        'ro.boot.flash.locked': '0', 'ro.boot.vbmeta.device_state': 'unlocked',
        'ro.boot.avb_version': '1.1',
    }
    assert prop in allowed, prop
    if settings.get('fail') == prop:
        if settings.get('disconnect'):
            print("adb: device 'TEST_USB' not found", file=sys.stderr)
            print("TEST_USB disconnected")
        else:
            print('query refused', file=sys.stderr)
        sys.exit(4)
    print(settings.get('properties', {}).get(prop, allowed[prop]))
elif command == ['shell', 'uname', '-r', '-m']:
    print('4.19.127 armv7l')
elif command[:2] == ['shell', '-T']:
    assert len(command) == 3
    script = command[2]
    assert '/sys/class/' in script
    for forbidden in ('getprop', '/dev/', 'reboot', 'mount', 'dd ', 'uniq', 'serial'):
        assert forbidden not in script, forbidden
    if settings.get('missing_marker'):
        print('sh: script inaccessible or not found')
    else:
        if '/sys/class/block/' in script:
            if not settings.get('empty_blocks'):
                print('[mmcblk0p1]\nMAJOR=179\nMINOR=1\nDEVNAME=mmcblk0p1\nsize=32768\nro=0')
        elif '/sys/class/input/' in script:
            print('[input0]')
            if not settings.get('input_headers_only'):
                print('name=touch fixture\ncapabilities/ev=b')
        else:
            print('availability.graphics=unavailable-or-not-observed')
            print('availability.drm=readable\navailability.udc=readable')
        print('\n__K51_CAPTURE_END__:0')
elif command == ['exec-out', 'cat', '/proc/config.gz']:
    if settings.get('config_fail'):
        print('config denied', file=sys.stderr)
        sys.exit(1)
    sys.stdout.buffer.write(b'bad config' if settings.get('bad_config') else gzip.compress(b'CONFIG_ARM=y\nCONFIG_MTK_FB=y\n'))
elif command == ['exec-out', 'su', '-c', 'cat /proc/config.gz']:
    if settings.get('root_fail'):
        print('root denied', file=sys.stderr)
        sys.exit(1)
    sys.stdout.buffer.write(b'bad config' if settings.get('bad_config') else gzip.compress(b'CONFIG_ARM=y\nCONFIG_MTK_FB=y\n'))
else:
    raise AssertionError('unexpected adb operation: ' + repr(command))
'''


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.adb = self.base / "fake adb"
        self.adb.write_text(FAKE_ADB)
        self.adb.chmod(0o755)
        self.settings = self.base / "settings.json"
        self.calls = self.base / "calls.jsonl"
        self.destination = self.base / "capture"

    def tearDown(self):
        self.temp.cleanup()

    def run_capture(self, settings=None, extra=(), output=None):
        self.settings.write_text(json.dumps(settings or {}))
        return subprocess.run(
            [sys.executable, str(CAPTURE), "--adb", str(self.adb), "--out",
             str(output or self.destination), *extra],
            env=dict(os.environ, SETTINGS=str(self.settings), CALLS=str(self.calls)),
            capture_output=True, text=True, timeout=15)

    def commands(self):
        return [json.loads(line) for line in self.calls.read_text().splitlines()] if self.calls.exists() else []

    def report(self):
        return json.loads((self.destination / "report.json").read_text())

    def test_success_private_and_no_mutating_commands(self):
        result = self.run_capture({"config_fail": True}, extra=("--root",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.report()["complete"])
        self.assertTrue(self.report()["identity_verified"])
        self.assertEqual(stat.S_IMODE(self.destination.stat().st_mode), 0o700)
        for path in self.destination.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertNotIn(b"TEST_USB", path.read_bytes())
        self.assertNotIn("TEST_USB", result.stdout + result.stderr)
        config = gzip.decompress((self.destination / "config-root.gz").read_bytes())
        self.assertIn(b"CONFIG_ARM=y", config)
        commands = self.commands()
        for command in commands[1:]:
            self.assertEqual(command[:2], ["-s", "TEST_USB"])
            self.assertIn(command[2], ("shell", "exec-out"))
        root_index = next(i for i, command in enumerate(commands) if "su" in command)
        for prop in ("ro.product.model", "ro.product.device", "ro.hardware", "ro.board.platform"):
            self.assertLess(commands.index(["-s", "TEST_USB", "shell", "getprop", prop]), root_index)

    def test_no_root_without_option(self):
        result = self.run_capture()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any("su" in command for command in self.commands()))
        self.assertTrue((self.destination / "config.gz").exists())

    def test_documented_carrier_model_alias(self):
        result = self.run_capture({"properties": {"ro.product.model": "LM-K500MM"}})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_refuses_wrong_or_unknown_identity_before_root(self):
        for prop, wrong in (("ro.product.model", "LM-K500AM"), ("ro.product.device", "cheetah"),
                            ("ro.hardware", ""), ("ro.board.platform", "gs201")):
            with self.subTest(prop=prop):
                output = self.base / prop
                result = self.run_capture({"properties": {prop: wrong}}, extra=("--root",), output=output)
                self.assertNotEqual(result.returncode, 0)
                report = json.loads((output / "report.json").read_text())
                self.assertFalse(report["identity_verified"])
                self.assertFalse(report["complete"])
                self.assertFalse(any("su" in command for command in self.commands()))

    def test_selection_refusals_do_not_make_capture(self):
        examples = (
            "", "TEST_USB unauthorized usb:1-1", "TEST_USB offline usb:1-1",
            "TEST_USB device usb:1-1\nSECOND device usb:1-2",
            "192.0.2.1:5555 device product:mdh30xlm",
        )
        for devices in examples:
            with self.subTest(devices=devices):
                result = self.run_capture({"devices": devices}, extra=("--root",))
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.destination.exists())
        self.assertTrue(all(command == ["devices", "-l"] for command in self.commands()))

    def test_explicit_serial_selects_only_requested_usb_phone(self):
        result = self.run_capture({"devices": "OTHER device usb:1-1\nTEST_USB device usb:1-2"},
                                  extra=("--serial", "TEST_USB"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(all(command[:2] == ["-s", "TEST_USB"] for command in self.commands()[1:]))

    def test_explicit_serial_missing_or_offline_refused(self):
        for devices in ("OTHER device usb:1-1", "TEST_USB offline usb:1-1", "TEST_USB device usb:1-1\nTEST_USB device usb:1-2"):
            result = self.run_capture({"devices": devices}, extra=("--serial", "TEST_USB"))
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.destination.exists())

    def test_output_in_checkout_refused_before_adb(self):
        result = self.run_capture(output=ROOT / "out/k51-capture-test")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside", result.stderr)
        self.assertEqual(self.commands(), [])
        # A symlink alias to the checkout must not bypass the same check.
        alias = self.base / "alias"
        alias.symlink_to(ROOT, target_is_directory=True)
        result = self.run_capture(output=alias / "out/k51-capture-test")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.commands(), [])

    def test_existing_output_refused_before_adb(self):
        self.destination.mkdir()
        marker = self.destination / "keep"
        marker.write_text("untouched")
        result = self.run_capture()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.commands(), [])
        self.assertEqual(marker.read_text(), "untouched")

    def test_query_failure_preserved_and_nonzero(self):
        result = self.run_capture({"fail": "ro.boot.slot_suffix"})
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.report()["complete"])
        query = next(query for query in self.report()["queries"] if query["name"] == "ro.boot.slot_suffix")
        self.assertEqual(query["exit_code"], 4)
        self.assertEqual((self.destination / query["stderr"]).read_text(), "query refused\n")
        self.assertTrue((self.destination / "display-usb-metadata.txt").exists())

    def test_disconnect_redacts_serial_in_both_output_streams(self):
        result = self.run_capture({"fail": "ro.boot.slot_suffix", "disconnect": True})
        self.assertNotEqual(result.returncode, 0)
        for path in self.destination.iterdir():
            self.assertNotIn(b"TEST_USB", path.read_bytes(), path.name)
        self.assertIn("<USB_SERIAL>", (self.destination / "ro.boot.slot_suffix.txt").read_text())
        self.assertIn("<USB_SERIAL>", (self.destination / "ro.boot.slot_suffix.stderr.txt").read_text())
        self.assertNotIn("TEST_USB", result.stdout + result.stderr)

    def test_root_denied_or_invalid_config_recorded(self):
        for settings in ({"config_fail": True, "root_fail": True}, {"bad_config": True}):
            output = self.base / next(iter(settings))
            result = self.run_capture(settings, extra=("--root",), output=output)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(json.loads((output / "report.json").read_text())["complete"])

    def test_root_not_used_when_normal_config_read_succeeds(self):
        result = self.run_capture(extra=("--root",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any("su" in command for command in self.commands()))

    def test_zero_exit_without_script_completion_is_failure(self):
        result = self.run_capture({"missing_marker": True})
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.report()["complete"])
        queries = [query for query in self.report()["queries"] if "metadata" in query["name"]]
        self.assertTrue(all("validation_error" in query for query in queries))

    def test_empty_blocks_or_input_headers_are_not_success_despite_exit_zero(self):
        for failure, query_name in (("empty_blocks", "block-metadata"),
                                    ("input_headers_only", "input-metadata")):
            with self.subTest(failure=failure):
                output = self.base / failure
                result = self.run_capture({failure: True}, output=output)
                self.assertNotEqual(result.returncode, 0)
                report = json.loads((output / "report.json").read_text())
                self.assertFalse(report["complete"])
                query = next(query for query in report["queries"] if query["name"] == query_name)
                self.assertEqual(query["exit_code"], 0)
                self.assertIn("validation_error", query)
                self.assertEqual(query["availability"], "unavailable-or-incomplete")

    def test_optional_display_unknown_is_recorded_without_claiming_absence(self):
        result = self.run_capture()
        self.assertEqual(result.returncode, 0, result.stderr)
        query = next(query for query in self.report()["queries"] if query["name"] == "display-usb-metadata")
        self.assertEqual(query["availability"]["graphics"], "unavailable-or-not-observed")
        self.assertEqual(query["availability"]["drm"], "readable")

    def test_device_list_failure_stops_before_queries(self):
        result = self.run_capture({"devices_exit": 1})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.commands(), [["devices", "-l"]])
        self.assertFalse(self.destination.exists())

    def test_metadata_scripts_filter_identifiers_and_read_only_fixtures(self):
        block = self.base / "sys/class/block/mmcblk0p1"
        block.mkdir(parents=True)
        (block / "uevent").write_text("MAJOR=179\nMINOR=1\nDEVNAME=mmcblk0p1\nPARTNAME=boot_a\nPARTUUID=PRIVATE\n")
        (block / "size").write_text("32768\n")
        (block / "ro").write_text("0\n")
        inputs = self.base / "sys/class/input/input0"
        (inputs / "capabilities").mkdir(parents=True)
        (inputs / "name").write_text("touch fixture\n")
        (inputs / "uniq").write_text("PRIVATE\n")
        (inputs / "capabilities/ev").write_text("b\n")
        for script in (module.BLOCKS, module.INPUTS):
            result = subprocess.run(["sh", "-c", script.replace("/sys/class/", str(self.base / "sys/class") + "/")],
                                    capture_output=True, text=True, check=True)
            self.assertNotIn("PRIVATE", result.stdout)
            self.assertTrue(result.stdout)
        self.assertEqual((block / "ro").read_text(), "0\n")
        self.assertEqual((inputs / "uniq").read_text(), "PRIVATE\n")

    def test_metadata_scripts_fail_for_inaccessible_required_fields_and_no_blocks(self):
        inputs = self.base / "sys/class/input/input0"
        inputs.mkdir(parents=True)
        (inputs / "name").write_text("touch fixture\n")
        fake_bin = self.base / "bin"
        fake_bin.mkdir()
        # Fail the actual mandatory name read, as Android SELinux does, without
        # changing permissions or relying on the UID that runs these tests.
        cat = fake_bin / "cat"
        cat.write_text('#!/bin/sh\nprintf "Permission denied\\n" >&2\nexit 1\n')
        cat.chmod(0o755)
        command = module.INPUTS.replace("/sys/class/", str(self.base / "sys/class") + "/")
        result = subprocess.run(["sh", "-c", command], capture_output=True, text=True,
                                env=dict(os.environ, PATH=str(fake_bin) + os.pathsep + os.environ["PATH"]))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Permission denied", result.stderr)
        command = module.BLOCKS.replace("/sys/class/", str(self.base / "sys/class") + "/")
        result = subprocess.run(["sh", "-c", command], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unavailable", result.stderr)
        block = self.base / "sys/class/block/mmcblk0"
        block.mkdir(parents=True)
        # A visible block directory with inaccessible/missing metadata also
        # fails, rather than silently skipping it based on a -e test.
        result = subprocess.run(["sh", "-c", command], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)

    def test_optional_display_script_explicitly_reports_unknown_paths(self):
        command = module.DISPLAY_USB.replace("/sys/class/", str(self.base / "sys/class") + "/")
        result = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
        for kind in ("graphics", "drm", "udc"):
            self.assertIn(f"availability.{kind}=unavailable-or-not-observed", result.stdout)


if __name__ == "__main__":
    unittest.main()
