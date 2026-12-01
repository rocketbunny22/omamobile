<!-- SPDX-License-Identifier: MIT -->
# LG K51 port

**Experimental bring-up: automatic GUI startup, touch navigation and the native
Settings app work. User files and preferences persist across reboot. Integrated
phone services are not ready.**

As of November 30, 2026, the API5 vendor kernel
(`4.19.127-k51-arm64-api5`) and the corrected Quickshell runtime pass a bounded
full-shell graphical test. Shell13 verified the mobile bar, home and launcher,
with a late capture confirming the startup cover had disappeared. Shell14
repeated the test for 60 seconds; the owner confirmed that the home screen and
app drawer worked by touch. Both tests completed child cleanup, saved-pixel
restoration, bridge unloading and recovery cancellation. The
[ARM64 bring-up record](ARM64-PLAN.md) preserves the earlier failures and later
results; the [Quickshell compatibility patch](userspace-patches/README.md)
records the detached-process fix. Those earlier tests did not establish
calling, networking or integration with the full Arch service stack.

The development runtime first booted from a verified 2 GiB read-only ext4
image inside the common userdata extent, with a RAM OverlayFS write layer.
A bounded graphical session from that storage-backed runtime passed, including
systemd and real D-Bus services; the owner confirmed the home screen and app
drawer worked. No runtime upload was needed after boot. Initial startup failed
because the overlay upper directory made the root mode 0700; correcting its
mode to 0755 in RAM resolved the D-Bus permission failure. The corresponding
boot-time fix is now installed and verified. A subsequent boot automatically
mounted the runtime and started the graphical session without a host launch.
The native Settings app opens from the drawer; the owner confirmed its new
explicit Home button returns to the home screen. Graceful manual stop passed.

The installed development session now runs until stopped, with bounded startup
and shutdown recovery. User files and preferences live in a separate 1 GiB ext4
volume inside userdata. A saved file and the shell's clock-format preference
survived an orderly shutdown and a real reboot; the original clock format was
restored after the test. Automatic GUI and keyboard startup also passed.
Only the bounded data volume is mounted writable; the immutable runtime and
other physical partitions remain protected. Graceful GUI shutdown drains the
applications, unmounts the data volume and restores physical read-only state.
The system overlay and caches still live in RAM.

Startup recovery timers are canceled before the interactive session. Slot B is now marked
successful with higher priority than stock A; the boot-control sector was read
back and the Omamobile kernel booted afterward. After an intervening Android
boot, eight 8 MiB chunks of the runtime had changed. Those chunks were restored,
read-only protection was restored, and a fresh reboot verified the full image
and started the GUI and keyboard automatically. Stock Android shares userdata
and may alter the development runtime; its recovery path does not preserve
that runtime.
A RAM session also tested Squeekboard: the owner confirmed touchscreen
typing in Settings search, keyboard dismissal and return Home. Normal stop
reaped the keyboard and shell processes and restored the display. The installed
boot image now reconstructs that same keyboard runtime from
a compressed delta and the unchanged read-only image; automatic GUI and
keyboard-service startup passed after reboot. Some special-key icons are missing.
Hardware settings and daily-use phone services remain unfinished. This is not a daily-driver release.

ARM64 Wi-Fi driver candidates now compile against API5 and pass imported
symbol/version checks. The WMT detection module also registered and unloaded
cleanly on the phone; its recovery timer was canceled after a fresh diagnostic
connection. A subsequent RAM-only WMT hardware-resource initialization passed
for the declared MT6765 SoC, followed by its required reboot. The probe module
was absent afterward, and the GUI, keyboard and persistent state recovered.
Neither test powered the radio or established connectivity. The tested
[WMT diagnostic source patch](wifi-patches/README.md) preserves that limited scope.
On 2026-12-01, the full common/adaptor/gen4m stack completed firmware loading
and created `wlan0`. A retained WMT responder then supported association with
the owner's network, DHCP, DNS and a certificate-validated HTTPS request
explicitly bound to `wlan0`. The initial bounded session kept the GUI stopped
and required a reboot. A later RAM session integrated the radio with the GUI's
private network namespace. DNS and certificate-validated HTTPS passed from
both the GUI and the running Foot terminal's own root, mount and network
namespaces, with capabilities dropped. A later check from the same terminal
process passed again. The healthy radio session no longer required a fixed
test timeout; failure recovery retained orderly application and data shutdown.

A subsequent native migration moved the verified 2 GiB runtime into Android's
`super` area and installed a boot image that reconstructs the GUI, Terminal,
keyboard and Wi-Fi services automatically. After reboot, the owner confirmed
Home and the app drawer worked. Automatic Wi-Fi association and application
network configuration completed; DNS and certificate-validated HTTPS passed
again inside both the GUI and the running Terminal's own namespaces.

A subsequent storage migration reclaimed Android's OP/userdata space while
preserving partition numbering, the bootloader, modem and calibration data.
The expanded HOME filesystem is approximately 20 GiB. Allocated data passed
write/readback verification and a read-only filesystem check on the phone.
After the matched boot image started, the owner confirmed Home and the app
drawer worked; the saved Wi-Fi profile was present and automatic association,
DHCP and application network configuration completed. Certificate-validated
HTTPS also passed inside the GUI using an explicitly resolved address; ordinary
DNS lookup was initially intermittent on the current network. Later default IPv4
and dual-stack lookups and normal GUI HTTPS passed without a resolver change.

Stock Android and the former userdata runtime are no longer usable fallbacks.
Private pre-migration backups and a dedicated rescue image are retained. The
generic K51 installer remains disabled; this device-specific migration used
separately reviewed local tools. A synced HOME marker survived a clean reboot.

Firefox ESR is now integrated with a persistent profile and its default engine
sandboxes enabled. Its first launch exposed omitted ICU language data; adding
the signed dependency and setting its runtime path corrected startup. The owner
confirmed touchscreen typing and page loading. A subsequent boot reconstructed
the fix automatically, retained HOME, and produced a mapped Firefox window.
File manager and text editor integration is next. Calling, mobile data and the
full upstream service stack remain outside these verified milestones.

Earlier diagnostic milestones follow.
The target is the Metro LM-K500MM, which reports `LM-K500` and `mdh30xlm`
in Android. The goal is native Omamobile; the initial ARMv7 diagnostic
initramfs is a step toward establishing boot and recovery, not the final OS.
On November 27, 2026, both stock ARMv7 diagnostics and the compiled ARM64
vendor kernel booted from slot B. The ARM64 probe reports
`4.19.127-k51-arm64-candidate`, eight active CPUs, EL2 entry and working USB
ACM. All 68 physical storage entries report read-only. Stock-A recovery was
observed after both ARMv7 probes, including the diagnostic's USB reboot
command. Authenticated serial SSH now works. The ARM64 framebuffer was
inspected at 720 x 1560, and Mesa software rendering passed in memory at
that resolution. On November 28 the owner also confirmed clear text and
color bars from the framebuffer test. Native Mesa GBM rendering and
same-card PRIME sharing now pass through the synchronous KMS bridge,
verifying all 1,123,200 pixels after rendering and again after import/map.
The corrected ARM64 guard now passes a two-frame synchronous KMS test,
including saved-pixel restoration and fresh health checks. The owner confirmed
the repeated color pattern on November 29. A subsequent queued-rendering
test passed one blocking frame and two nonblocking frames, full worker drain
and saved-pixel restoration. A corrected native Hyprland runtime now passes
a bounded session with monitor/version IPC, 147 frames, clean exit and verified
restoration. A subsequent one-minute Wayland client test reached native
fullscreen, submitted two buffers and completed with 293 compositor copies,
clean exit and verified restoration. That early fullscreen-client test recorded
no contact events; the later Shell14 observation above establishes home-screen
and app-drawer touch interaction.
Mainline support and the complete
Omamobile OS remain unverified. USB Ethernet receives corrupted frame headers
and is still under investigation.

The descriptor deliberately uses `BOOT_METHOD=ram-only`, no boot images,
no writable partition allowlist, and no rootfs package. Generic image,
flash, push and installation paths refuse it. This designation does **not**
mean LG's temporary `fastboot boot` has been validated. Do not use the
generic `bin/omamobile fastboot` recovery helper for this board either.

This checkout contains bring-up tools, patches and records, not a reproducible
build of the latest demonstrated GUI. API5 packaging, the KMS bridge, runtime
assembly and display supervisors still depend on separate local experiments
and owner-supplied inputs. The patches are not automatically applied by a
K51 package or installer; see [ARM64-PLAN.md](ARM64-PLAN.md) and the
[userspace patch notes](userspace-patches/README.md) for the current scope.

Read [BRINGUP-M1.md](BRINGUP-M1.md) for evidence, gates and the next steps.
Display preparation and compositor gaps are tracked in
[DISPLAY-PLAN.md](DISPLAY-PLAN.md).
The upstream driver and board-tree gaps are tracked in
[MAINLINE-PLAN.md](MAINLINE-PLAN.md).

## Tools

- `tools/k51/capture`: bounded, allowlisted stock Android metadata over ADB.
  Captures stay in a new private directory outside the checkout. Root is
  unnecessary for `/proc/config.gz` on the tested stock build; inaccessible
  sysfs metadata is reported as incomplete, never inferred absent.
- `tools/k51/build-initramfs`: deterministic ARMv7 diagnostic archive using
  an explicitly supplied, hashed static BusyBox and the K51 kernel config.
  Runs BusyBox applet and shell syntax checks, using `qemu-arm-static` on
  x86 hosts. It does not create a boot image or contact a phone.
- `tools/k51/build-arm64-candidate`: separate vendor-kernel build experiment;
  consult its help and provenance. The recorded candidate now boots, but
  compilation alone does not establish driver operation or installability.

The initramfs creates a private tmpfs `/dev` because the stock kernel lacks
devtmpfs. Its guard sets physical disks and partitions read-only, including
eMMC devices, without writable exceptions. Temporary ioctl nodes are removed
immediately. It mounts only proc, sysfs, configfs and tmpfs; it never mounts
Android storage. The initial diagnostic USB ACM interface carries a repeating
report, with no shell or network service; later private development images
add key-only SSH over ACM. The initial probe does not load radio firmware
or write the display.
This userspace guard cannot prevent an autonomous kernel/firmware write;
that limitation remains, and watchdog recovery is still unvalidated.

## Offline build

Use a trusted ARMv7 static BusyBox. The initial local build used Alpine's
`busybox-static-1.37.0-r20.apk` from its official v3.22 armv7 repository:

```text
https://dl-cdn.alpinelinux.org/alpine/v3.22/main/armv7/busybox-static-1.37.0-r20.apk
APK SHA256: 55e39186265e926497325a5ae63b53581ce3f687820af2e083e86b3299541766
bin/busybox.static SHA256: cb8bbf2ca87292c394369b1bfc9e5c0288f82347ead1f79ebad2b60d8abf6921
```

These digests identify the HTTPS-downloaded input; they are not a claim of
independent signature verification. BusyBox is GPL-2.0; its package/source
licensing applies. No downloaded binary or device backup belongs in Git.
Extract only the named `bin/busybox.static` member to a local executable
file; the builder checks its hash and architecture before executing it.

From the checkout, with the output parent already present:

```sh
python3 tools/k51/build-initramfs \
  --busybox out/k51/deps/busybox \
  --busybox-sha256 cb8bbf2ca87292c394369b1bfc9e5c0288f82347ead1f79ebad2b60d8abf6921 \
  --kernel-config /private/capture/config.gz \
  --runner /usr/bin/qemu-arm-static \
  --out out/k51/probe-new
python3 tests/k51-capture.py
python3 tests/k51-probe.py
tests/boot-method
```

Output: `initramfs.cpio.gz`, `SHA256SUMS`, and `manifest.json`. Each build
requires a fresh directory. This command does not emit a boot image.

## Offline stock-kernel probe image

`tools/k51/build-stock-probe` can package that archive into a copy of the
exact, independently hashed, full 32 MiB stock boot partition. Supply the
expected SHA256 for each input; use the trusted capture/build record to
select the stock backup and probe manifest. The tool checks the canonical
archive, current diagnostic script hashes and static ARM ELF before packing.
It never executes the supplied payload or contacts a device.

```sh
python3 tools/k51/build-stock-probe \
  --stock-boot /private/backup/boot_a.bin \
  --stock-sha256 EXPECTED_STOCK_SHA256 \
  --probe-dir out/k51/probe-new \
  --probe-manifest-sha256 EXPECTED_PROBE_MANIFEST_SHA256 \
  --initramfs-sha256 EXPECTED_INITRAMFS_SHA256 \
  --partition-size 33554432 \
  --out out/k51/stock-probe-new
python3 tests/k51-stock-probe.py
```

Output is `boot-probe-unsigned.img`, `manifest.json`, and `SHA256SUMS` in a
new private directory. The packer preserves the compressed ARM zImage, DT
table, load addresses, page size and stock header command line byte-for-byte;
only ramdisk size/content, the legacy SHA1 checksum and a recovery-DTBO
offset (if present) change. Known old AVB metadata/footer are removed, and
the output is zero-padded to the full partition size so no old footer is
part of the artifact. Unknown nonzero trailers are rejected.

This output is **unsigned and unbooted**. External vbmeta descriptors remain
unchanged; their hashes no longer describe the replacement boot image.
Packaging does not establish bootloader acceptance or a usable recovery
path and does not authorize a flash operation. Generic Omamobile flash and
install tools continue to reject K51.

The inspected stock header has no `skip_initramfs`, `init=` or `rdinit=`.
The matching vendor source has no `skip_initramfs` parser and its
`init/initramfs.c` unpacks a supplied initrd unless `CONFIG_INITRAMFS_FORCE`
is set (it is unset in this stock config). The packer preserves the header
command line and rejects these unexpected init overrides. The recorded
diagnostic boots now establish execution of the replacement `/init`; each
different image still needs its own boot validation.

## Offline transaction proposal

`DEVICE=k51 bin/omamobile flash --experimental-k51-stock-probe --plan-only
--help` describes the separate, explicitly gated planner. Ordinary K51
`flash`, `push`, image builds and installation still refuse. The planner
requires pinned backup, identity, private hardware and artifact manifests; it verifies both
copies of all listed partitions, required paired firmware, exact partition
geometry, the captured identity/unlock fields and the regenerated diagnostic
image. Supply `--hwparam` and `--hwparam-sha256` for the private MediaTek
capture; the backup manifest must bind its hash as `hardware_snapshot_sha256`.
Schema-2 proposals include hardware and source hashes plus `SHA256SUMS`;
model properties alone cannot bind an operation to one physical handset.
Private proposals must be stored outside this checkout.

The proposed change is only `boot_b`, then a 512-byte sector of `para` at
offset `0x800`, retaining every unrelated byte. Android's
[boot-control layout](https://android.googlesource.com/platform/bootable/recovery/+/refs/tags/android-9.0.0_r47/bootloader_message/include/bootloader_message/bootloader_message.h)
places a 32-byte record there with a CRC32 over its first 28 bytes.
The [AOSP HAL](https://android.googlesource.com/platform/bootable/recovery/+/cbb0b54b1253bcf5d29fb0b29441f8f821a061b6/boot_control/libboot_control.cpp)
uses priority 15 for the selected slot and reduces another slot at that
priority to 14, preserving its successful flag. This diagnostic policy
deliberately proposes only one B attempt, with A's successful flag and tries
preserved. The suffix bytes remain unchanged; they do not establish which
slot will be selected. The two recorded ARMv7 probe sequences returned to
stock A; this does not guarantee recovery from every future kernel failure.

**November 25 checkpoint: blocked before producing a transaction.** Both fresh
copies of all 38 partitions, the hashed identity fields and the exact probe
artifact validated offline. The fresh `para` still contains the command
`bootonce-bootloader`. The planner refuses this pending command and does not
clear it or extend the write scope. No probe image or boot-control change
has been written. Paired firmware backups do not prove B firmware compatibility.

The November 27 follow-up in [BRINGUP-M1.md](BRINGUP-M1.md) records the stock
recovery clearing route and a separate GPT-export defect. Actual primary and
backup GPT reads are required; the earlier file named `gpt_backup.bin` was
only a slice of the primary export. Live execution remains disabled.

Run `python3 tests/k51-stock-plan.py` for the offline CRC, byte-preservation,
identity and dispatch refusal tests. The planner has no device executor;
any separate executor needs independent review and fresh before-image checks.
