<!-- SPDX-License-Identifier: MIT -->
# K51 M1: stock evidence, recovery and first native boot

Current status, 2026-11-29: ARM64 Linux boots on all eight CPUs with
read-only physical storage and authenticated serial SSH. The owner confirmed
visible test patterns; native Mesa rendering, shared buffers, queued KMS
presentation and restoration, and Aquamarine output/buffer tests pass.
The corrected Hyprland runtime now passes a bounded native compositor
session, including monitor/version IPC, clean exit and framebuffer restoration.
Mainline support and a complete Omamobile installation remain unestablished.

Initial baseline, 2026-11-25 (historical): the port started with an ARMv7
diagnostic initramfs and an ARM64 vendor kernel compiled offline. See [ARM64-PLAN.md](ARM64-PLAN.md).
No native boot, mainline board support, ARM64 boot or Omarchy session has
been verified. Base repository: `edbee195241b32ddf29bf06b62777b10ec8d63a0`.
Current downstream source: the owner's existing LG kernel tree, original
import `b193d91e064bc5f883947ac12781cad67fe7e699`, with the previously
documented baseline build fixes. Kernel release on the phone: `4.19.127`.

## Evidence and boundaries

The owner confirmed that this is the same K51 as the earlier local backups,
restored to stock. On 2026-11-25 the owner authorized using it as a test
device, including reboots, unlocking and erasing user data as needed for the
port. This does not make radio identity/calibration expendable; retain fresh
verified backups and never transplant those partitions from another phone.

| Item | Verified evidence |
| --- | --- |
| Android identity | `ro.product.model=LM-K500`, product device and hardware `mdh30xlm`, board platform `mt6765` |
| Execution architecture | `uname -m`: `armv7l`; Android ABI list: `armeabi-v7a,armeabi` |
| Hardware architecture lead | Saved stock DT has Cortex-A53 CPU nodes and PSCI; AArch64 entry remains unverified |
| Kernel configuration | Live `/proc/config.gz` decompressed byte-identical to the saved `baseline.config`; SHA256 `86c69bdf54fe29613580cbae62f464307dfb6a01989b7240745d8a04f20a22c9` |
| Board selection | `CONFIG_ARCH_MTK_PROJECT="muse6762_dh30x_r"`, `CONFIG_MTK_PLATFORM="mt6765"` |
| Boot header reference | Saved stock image: Android v2, 2048-byte pages; kernel address `0x40008000`, ramdisk address `0x51b00000`; `bootopt=64S3,32N2,32N2` |
| Initial boot state | Before unlocking, stock reported slot `_a`, verified boot `green`, flash locked `1`, vbmeta device state `locked`; see the later unlock record below |
| Root | No `su` at common paths and no installed `com.topjohnwu.magisk` package found |
| Storage | eMMC; by-name links resolve `boot_a` to `mmcblk0p33` and `boot_b` to `mmcblk0p47` on stock |
| USB | UDC `musb-hdrc`; stock config builds configfs, ACM/NCM/ECM/RNDIS |
| Early userspace | gzip initrd, proc/sysfs/tmpfs supported; devtmpfs and VT disabled |
| Graphics | `/dev/graphics/fb0`, `/dev/dri/card0`, `/dev/dri/renderD128` present; driver sysfs permission-denied to adb shell |
| Graphics configuration | vendor MediaTek FB and PowerVR RGX `m1.11ED5425693`; `CONFIG_DRM_MEDIATEK` disabled; usable KMS/Mesa not established |
| Recovery attempt | Approved `adb reboot bootloader` did not produce a visible fastboot device; owner saw the Metro boot logo, then Android returned |

Do not infer that existing DRM nodes provide KMS, that aarch64 packages can
run on an ARM32 kernel, or that changing `bootopt` alone enables ARM64.
The current [Mesa PowerVR documentation](https://docs.mesa3d.org/drivers/powervr.html)
requires exact GPU BVNC support; the existing Android PowerVR driver does
not establish support for Omamobile's graphics stack.

Private captures and backups stay outside this checkout. The first capture
was rejected after a real-device ADB argument-quoting failure. Later capture
checks require a script completion marker and explicitly report inaccessible
mandatory metadata. Never reuse the first report's incorrect success field.

## Gates

### M0: re-establish evidence and recovery

1. **Read stock facts (low risk):** run `tools/k51/capture --adb /path/to/adb
   --out /private/new-directory`. Expect the identity above and a valid
   gzip kernel configuration. Permission-denied metadata is an incomplete
   capture, not evidence that a device is absent. Stop on an identity or
   kernel mismatch. Rollback: none; only local report files are created.
2. **Establish a persistent recovery route (attended):** the first fastboot
   reboot returned to Android. Inspect the MediaTek download route using
   the upstream [MTKClient](https://github.com/bkerler/mtkclient) read commands
   and this phone's saved preloader only as a DRAM configuration input.
   Reading GPT uses a RAM download agent; it is not a flash operation.
   Expect the exact eMMC partition map before selecting any write target.
   Stop on a different SoC, wrong memory geometry, authentication failure,
   unstable connection or any unexplained storage error. Recovery must be
   demonstrated back to stock before an experiment depends on this route.
3. **Fresh backups (read-only flash operations):** read boot images, GPT,
   seccfg and calibration/identity partitions by their verified names;
   compare two reads and store private SHA256 manifests off-repo. Old stock
   and LK backups passed their existing SHA256 manifest checks, but they
   are not substitutes for fresh radio-state backups after stock boot.
   Never erase `nvram`, `nvdata`, `nvcfg`, `proinfo`, `protect*`, `persist*`,
   bootloader or RPMB. Any unlock write must be separately logged and
   bounded to its reviewed seccfg operation; do not blanket-flash backups.

### M1: ARMv7 diagnostic boot (not yet tested)

The owner permits testing, but the following technical gates still apply:

1. Prove recovery using the exact handset/firmware and validate watchdog
   behavior. The current probe has no validated watchdog feeder and does
   not automatically reboot. Do not assume Pixel button combinations.
2. Validate a non-persistent boot route if available. Otherwise prepare a
   reviewed exact-slot boot image and verified restore procedure. The K51
   descriptor currently permits **no persistent installation**.
3. Verify header, kernel payload, DT layout and maximum partition size;
   preserve stock board data rather than copying a Pixel's image format.
4. First run: diagnostic PID 1 plus USB ACM only, using the stock ARMv7
   kernel. Expect a repeating report over ACM and read-only flags on every
   physical block device, with no Android block mounts. Stop on kernel
   faults, guard failure, unexpected heating or loss of the proven recovery
   route. Rollback: the demonstrated stock recovery procedure from M0.
5. Only then add bounded private runtime-DT capture, a serial shell/network,
   input and framebuffer inspection one at a time, with captured logs and a
   validated watchdog. The first report does not export a complete runtime DT.

The packed initramfs has only console/null/kmsg character devices, no block
nodes. At runtime the guard temporarily creates ioctl-only block nodes and
removes them. All devices are read-only, with no userdata/boot exception.
USB configuration is itself a hardware change and has not been tested.

### M2 onward: actual Omamobile port

| Milestone | Required work and pass condition |
| --- | --- |
| ARM64 boot | Reconcile K51 board settings with the vendor ARM64 architecture, prove LK/ATF entry and DT memory reservations, then boot 64-bit userspace with recovery intact |
| Mainline board support | Evaluate MT6765 upstream drivers against this MT6762-family board; add correct clocks, pinctrl, PMIC, interrupt, storage and USB support; never infer board support from the SoC name |
| Arch userspace | Boot aarch64 Arch from an explicitly chosen root, bring up systemd and USB access, with storage policy verified before enabling writes |
| Display/input | Establish KMS scanout and input; software rendering is a possible bring-up step, not a claim of PowerVR acceleration |
| Omarchy shell | Build and run its dependencies, compositor and touch shell on the verified architecture/display path |
| Power | Board-specific battery gauge, charging limits, thermal protection and suspend/resume testing |
| Remaining hardware | Wi-Fi, Bluetooth, audio, modem/IMS, cameras, sensors and other peripherals, each with independent evidence and calibration preservation |
| Installation/updates | Only after stable native boots: define boot image updates, rollback, package set and installer support; keep current guards until then |

## Offline validation so far

- Static ARMv7 BusyBox runs under `qemu-arm-static`; required applets and
  both initramfs scripts parse under that same shell.
- The builder produced a deterministic gzip/newc archive with root-owned
  entries and only the intended diagnostic files; host cpio can list it.
- Offline tests exercise eMMC/partition/unknown-device guards and failure
  paths, malformed build inputs, archive contents and refusal of the generic
  installer before phone access. No test result is hardware boot evidence.
- ARM64 compilation is a separate experiment with its own provenance and
  output directory. No compiled candidate is automatically packaged/flashed.

## 2026-11-25: MediaTek connection and recovery backups

Powering off, then reconnecting USB while holding both volume buttons reached
the MediaTek interface. Upstream MTKClient revision
`f591dcffa90684ea6e6973c373dd06a8a0a5c640` identified hardware code `0x766`,
loaded a RAM download agent and read GPT. Secure-boot and DA-authentication
flags were set; the first DA upload failed authentication, then the tool's
supported BootROM path succeeded. No flash write was part of those probes.

A follow-up command using a different output/state directory failed to resume
the agent. Further commands stopped; Power + Volume Down returned the phone
to Android, and the same two-volume-button reconnect worked again. Recovery
is therefore button-assisted. Keep related operations in one session rather
than relying on unvalidated state-file resumption. The force-restart method
is also documented in [AT&T's K51 instructions](https://www.att.com/device-support/article/1098/lg/k51/).

A single read-only session saved GPT and read these 27 partitions twice:
`boot_a`, `boot_b`, `dtbo_a`, `dtbo_b`, `vbmeta_a`, `vbmeta_b`,
`vbmeta_system_a`, `vbmeta_system_b`, `vbmeta_vendor_a`, `vbmeta_vendor_b`,
`lk_a`, `lk_b`, `laf_a`, `laf_b`, `seccfg`, `nvram`, `nvdata`, `nvcfg`,
`proinfo`, `protect1`, `protect2`, `persist`, `persist_lg`, `p_persist_lg`,
`ftm`, `metadata`, `para`. Each pass read 503.5 MiB; all 27 file sizes matched
the GPT and each pair had identical SHA256. Manifests and binaries remain
private outside this repository. The session then reset the download agent.
The two GPT outputs have been saved, but were not independently reread.

Both current boot partitions match the earlier stock backups. `lk_a` also
matches, while `lk_b` differs by 20,909 bytes from the earlier backup and
does not equal current `lk_a`. This is a partition-content difference, not
yet an identified firmware-version difference. Do not overwrite either
bootloader or assume the two slots' boot chains are equivalent.

The stock watchdog configuration selects `MEDIATEK_WATCHDOG` and
`WATCHDOG_HANDLE_BOOT_ENABLED`. Matching source and saved stock symbols show
that the watchdog core feeds an inherited running watchdog before userspace
opens it; there is no open-timeout in this tree. Consequently a PID 1 hold
loop can remain indefinitely and is **not** automatic recovery. The proven
buttons/BootROM route is essential before a diagnostic boot.

## 2026-11-25: unlock and stock recovery

Using the owner's test-device authorization, a guarded MTKClient session
unlocked this handset. Before writing, it verified hardware code `0x766`,
the GPT location and size of `seccfg`, and its complete contents against the
two matching backups. The wrapper allowed exactly one 512-byte write at
the verified partition start. The V4 lock-state field changed from 1 to 3;
the verity and runtime fields stayed unchanged. Full-partition readback
matched the expected sector plus every unchanged byte of the original.
The private session retains the before/after images and verification record.
No boot image, DTBO, vbmeta, bootloader or calibration partition was written.

After reset, the owner saw an unlocked-bootloader warning, followed by a
startup loop and Android Recovery's "Can't load Android system" message
requesting a factory data reset. The owner performed that reset and confirmed
that the phone reached Android's welcome/setup screen. This demonstrates
stock startup after the unlock and data reset; the exact cause of the
pre-reset startup failure was not established from recovery logs. It was
not a failed custom-kernel boot: none had been attempted.

After setup and USB-debugging authorization, ADB confirmed `sys.boot_completed=1`,
slot `_a`, `ro.boot.flash.locked=0`, vbmeta device state `unlocked`, and
verified-boot state `orange`. The kernel remains ARMv7 `4.19.127`; its live
configuration still matches the original baseline SHA256. Stock SELinux
continues to deny some block/input metadata, so the post-reset capture is
correctly marked incomplete despite the successful identity/config checks.

The battery then reported 3% with USB charging and a 500 mA maximum charging
current. Further reboots were deferred for charging. Recheck fastboot
availability after unlocking rather than assuming the earlier locked-state
result still applies. The bootloader remains unlocked; do not relock it
during porting.

## 2026-11-25: offline stock-kernel diagnostic image

The offline packer produced a complete 32 MiB unsigned boot image from the
verified stock backup and the deterministic ARMv7 probe. Its SHA256 is
`48437843aa361c0a9b11e8491558d265d2b27e87e5ddc4c39ed5c26a8ad3fdc0`.
The local final artifact is `out/k51/stock-probe-002/boot-probe-unsigned.img`;
the provenance manifest binds the inputs and packer source. Do not commit
this firmware-derived artifact.

An independent raw-layout walk verified the full 11,325,328-byte stock
zImage and stock DT table, unchanged load addresses and command line, and
the updated legacy checksum. Magiskboot unpacking independently confirmed
the extracted kernel/DT and replacement ramdisk. The new payload ends at
12,066,816 bytes; the rest of the full partition-sized image is zero, with
no stale embedded AVB footer or metadata. External vbmeta descriptors are
untouched. This is not a signed image, and unlocked-bootloader acceptance
is still unverified.

No image has been flashed or booted. The owner disconnected the phone for
charging after the successful post-reset Android checks. Resume attended
bootloader queries after reconnecting with at least 30% battery; no device
operation should run merely because an offline build completed. First try
to establish a temporary boot route, retaining stock slot A and the proven
button-assisted recovery route.

## 2026-11-25: temporary-boot path found in saved LK

Bounded offline disassembly of both verified LK backups found a real
`fastboot boot` registration and handler, beyond the earlier string evidence.
Offsets here are raw partition-file offsets, including the 512-byte MediaTek
header; Thumb pointers map as `(pointer & ~1) - 0x48000000 + 0x200`.
The registration call at `0x377f0` binds `boot` to handler pointer
`0x48038689` (file offset `0x38888`). Its dispatch flags select an unlock
check whose failure reports `not allowed in locked state`.

The handler copies a 1660-byte Android v2 header and calls a parser with an
explicit v2 branch. The inspected code computes the DT section using aligned
kernel, ramdisk, second-stage and recovery-DTBO sizes, recognizes the Android
DT table, and copies the ramdisk using the supplied size/address fields.
The initial normal-download limit is 128 MiB; the 32 MiB probe fits it.
For this artifact, the DT section starts at byte 11,954,176 and its inner
FDT at 11,954,240, matching that parser's table geometry. All inspected
registration, dispatch, handler, download and parser regions are byte-identical
between the A/B LK backups.

Private evidence and the repeatable checks are in
`diagnostics/k51-lk-analysis/REPORT.md`, `report.json` and `reproduce.py`
outside this repository. The analysis did not resolve the native-fastboot
entry gate, exercise USB, validate every signature/fixup path, or run the
image. A later live query must verify the download limit and unlock state.
Static support justifies trying read-only fastboot discovery after charging;
it does not establish a successful temporary boot or justify changing slots.

The same analysis found a header `bootopt` parser and an ARM64 path rejecting
kernel addresses with any of their low 19 bits set. Stock `0x40008000` fails
that check. This corroborates the ARM64 Image-placement concern but does not
establish secure-firmware entry or authorize changing boot arguments by guess.

## 2026-11-25: live fastboot discovery and refreshed backups

The owner explicitly requested proceeding at 22% battery with USB power
connected. Identity, slot A and unlocked state matched the earlier capture.
The unlocked `adb reboot bootloader` request returned to Android in about
30 seconds without an observed fastboot connection. Android still reported
slot A, completed boot and unlocked state; its boot-reason properties were
`lk_crash` and `kernel_panic,sysrq_trigwarmd_crash`. These properties alone do
not establish a crash chronology. Pstore and bootstat access were denied,
and the kernel logcat buffer was empty. The exact stock config does not
enable `CONFIG_LGE_BOOTLOADER_LOG`.

`adb reboot fastboot` reached stock **userspace fastbootd** in about 16 seconds.
Read-only queries confirmed product `mdh30xlm`, `is-userspace=yes`, unlocked
state, current slot A, 32 MiB `boot_a` and `boot_b`, and a 256 MiB download
limit. Slot A was successful and bootable; B was unsuccessful and unbootable.
No image was sent. Requesting native bootloader mode from fastbootd returned
to Android after about 32 seconds, again without observed native fastboot.

Further static LK analysis found a plausible explanation: the reboot-mode
value 3 selects internal boot mode 99, but the app calls its storage boot
routine before fastboot initialization. That mode skips normal image loading
and can reach an assertion requiring a loaded boot header. This is a static
control-flow finding consistent with the observed return and boot reason;
the live assertion was not captured. Do not repeat the same reboot expecting
a different result or claim temporary boot support from registration alone.

The owner then re-entered the demonstrated two-volume-button MediaTek route.
A read-only session took two complete reads of the earlier 27 partitions,
plus `boot_para`, `tee_a/b`, `spmfw_a/b`, `scp_a/b`, `sspm_a/b` and `md1img_a/b`.
All 38 pairs matched the GPT sizes and each other by SHA256 (712 MiB per
pass). The session sent reset; no image or slot-control write occurred.
Private backups are in `backups/omamobile-preprobe-20261125` outside this repo.

The A/B boot images, all three vbmeta pairs, SPM, SCP and SSPM images are
byte-identical. The entire declared LK executable payload differs only in
eight version timestamp characters; the embedded DT is identical. The main
ATF/TEE container chain including its primary certificates is identical
through byte `0xda27d`; the main modem container chain is identical through
`0x3a070f1`. TEE and modem differences occur after those extents. LK/DT
certificate data and extra tails also differ. This reduces the executable
firmware uncertainty but **does not verify trailing-data use, signatures,
rollback acceptance or successful slot-B startup**. Never overwrite those
firmware partitions to make hashes match.

The next experiment needs a separately validated slot-B transaction and
restore path, since no temporary boot route has worked. Keep generic K51
installation disabled. A transaction must verify the exact device, current
partition map and before-images, write only the diagnostic `boot_b`, and
verify its complete readback before considering a single B boot attempt.
Stock A, calibration and firmware stay intact. Preparing such a transaction
is not evidence that it has executed.

## Resume checkpoint: stop requested before any image write

The owner requested a safe stopping point before leaving. No diagnostic
image has been flashed, no slot activation has occurred, and stock A remains
the last verified successful Android slot. The read-only MediaTek session
finished and sent reset; no ADB device was subsequently visible. Leave the
handset powered off until the next attended session. The owner explicitly
allowed testing at 22% during this session; that permission does not require
using a low battery in the next one.

The fresh `para` backup has a valid bootloader-control CRC at `0x800`:
A priority 15, one remaining try, successful; B priority 14, zero tries,
unsuccessful. Both verity-corrupted flags are clear. Its suffix field says
`_b`, despite live Android and fastbootd confirming active A; selection must
use valid slot metadata, not that suffix alone.

**Blocking state:** the separate bootloader-message command at the start
of `para` contains `bootonce-bootloader`. It lies outside the planned
512-byte slot-control sector. Preserving it could redirect the next boot
into the broken native-fastboot path. The experimental planner/executor
must refuse this state. Do not silently clear it or broaden an approved
write range to make the test proceed.

Next session:

1. Confirm physical connection, charge and current mode. If stock Android
   has booted since the backup, refresh the relevant before-images and
   calibration backups rather than assuming their hashes still apply.
2. Investigate and resolve the pending bootloader command through a
   specifically reviewed recovery procedure. Prefer a supported stock
   interface. Preserve and verify all unrelated bootloader-message data;
   capture the resulting state again before planning activation.
3. Finish review/tests of the explicit experimental slot-B planner/executor.
   Recheck the exact probe hash, all input bindings, device identity, GPT,
   full image readback-before-activation, one-try fallback and rollback.
   A generated plan is not permission to ignore an execution precondition.
4. Only then perform an attended first diagnostic boot with USB report
   capture ready. No ARM64 image or full Omamobile installation is ready.

Private evidence: `diagnostics/k51-fastboot-unlocked-20261125`,
`diagnostics/k51-fastbootd-20261125`,
`diagnostics/k51-fastbootd-to-bootloader-20261125`,
`diagnostics/mtk-preprobe-backup-20261125`, and
`diagnostics/k51-lk-analysis`. Fresh backups and `planning-manifest.json`
are in `backups/omamobile-preprobe-20261125`. The reviewed diagnostic remains
`out/k51/stock-probe-002/boot-probe-unsigned.img` with the hash recorded above.

At this checkpoint, the explicit `flash --experimental-k51-stock-probe
--plan-only` dispatch prepares offline proposals only. Eight planner tests
pass, and validating the real backup inputs reaches the expected pending-command
refusal without producing an actionable plan. `tools/k51/execute-stock-probe`
contains an incomplete transaction model covered by six mock tests; **every
CLI invocation refuses live execution**. It has no MTK/USB adapter. Production
input binding, GPT validation and transport/session guards still need completion
and independent review. Existing boot-method refusal tests also pass. Do not
remove the live-execution refusal merely to continue a session.

## 2026-11-27: resumed verification and GPT capture correction

The owner resumed the session. Stock Android booted successfully on slot A;
ADB confirmed `LM-K500`, `mdh30xlm`, unlocked state and completed boot. Battery
was 28% and charging. A new read-only capture verified identity and configuration;
block/input metadata queries remained incomplete because stock denies access.
No custom image has been flashed or booted.

Closer inspection changes the interpretation of the old pending command:
`bootonce-bootloader` was already present in both the pre-unlock and pre-probe
backups, with identical first 2048 bytes. The exact saved LK selector recognizes
`boot-recovery` and `boot-fastboot`; no `bootonce-bootloader` literal was found.
The residue is therefore **not established as the cause of native-fastboot
failure**. Keep the pending-command refusal until fresh bytes are verified.

The exact stock recovery binary calls `clear_bootloader_message`; its companion
library writes a zeroed 2048-byte bootloader message, and recovery's fstab maps
`/misc` to `para`. This offers a supported recovery-menu route instead of a
custom raw clearing write. An authorized `adb reboot recovery` was sent;
return to Android and resulting stored bytes still require verification.

The old MTK `gpt` export is insufficient for dual-GPT validation. Its `gpt.bin`
is 33 sectors, one sector short of the declared primary header/table extent.
Its `gpt_backup.bin` equals the primary export with the first sector removed;
it is **not a read of the on-device backup GPT**. This does not invalidate the
38 independently matched partition contents, but neither export proves the
complete GPT CRCs. The initial diagnostic read captured primary LBA 0 through
33 and the final 33 sectors of the 31,268,536,320-byte eMMC user area. That
second extent contains the backup header but, as the follow-up below found,
does not contain this phone's backup entry array. Never repair or write either
table as part of this check.

The offline executor now validates complete primary/backup headers and entry
tables, CRCs, reciprocal locations, partition ranges and protected extents.
Its CLI still refuses every live operation. The planner now binds a private
hardware snapshot and all relevant source hashes; older manifests lacking
that binding must not be treated as execution-ready evidence.

Stock recovery reached its normal `No command` screen. The owner opened the
menu with Power plus a brief Volume Up press and returned to Android. ADB
again verified slot A; battery was 32% and charging. Clearing the message
is still awaiting direct partition verification.

The read-only refresh initially stopped before its first GPT read: MTK's
USB API returns the MEID as `bytearray`, while the wrapper required `bytes`.
Saved session evidence matched the expected handset and storage capacity.
The wrapper now accepts either buffer type and compares an immutable copy
against the pinned identifier. Mismatched identities still refuse. No image
or slot write occurred; a new session is required rather than resuming the
failed download-agent state.

Exact LK analysis also limits the proposed retry policy. The traced functions
access the same `para+0x800` BCAB record, with matching magic, version, slot
offsets and CRC. The selector compares priorities without checking remaining
tries; the identified special-path helper increments retries. A decrement
and priority demotion before handoff were not established in LK or an earlier
boot stage. **Writing B's retry field to one does not establish automatic
fallback to A.** A first diagnostic boot requires an attended, independently
reviewed manual restore procedure; do not describe the proposal as a verified
one-boot safety net.

Offline validation on this date: 68 K51 unit tests passed across capture,
initramfs, stock-image packing, ARM64 builder, planner and mock executor/GPT
validation. Existing boot-method tests, syntax checks and diff checks passed.
These are host checks, not successful device boot evidence.

### Actual GPT layout and the next read-only pass

The subsequent raw reads captured two headers with valid CRCs. The primary
entry array also has a valid CRC and 65 nonoverlapping partitions, including
all 38 expected backup extents. Both disk GUID fields are zero; the partition
GUIDs are nonzero and unique. Treat the disk GUID as firmware metadata, never
as the physical-handset identity.

The backup header declares its entry array at LBA 61,054,976 (byte
31,260,147,712), length 16,384 bytes, rather than adjacent to the final header
at LBA 61,071,359. The headers declare different entry-array CRCs, so actual
mirror consistency remains unresolved until the declared array is read.
The read-only acquisition helper now follows the validated header locations;
the execution validator continues to reject mirror disagreement.

A reviewed capture can finish paired reads using the valid primary geometry
while separately recording a backup-table disagreement. `gpt-review.json`
records acquisition results and an explicit `mirror_verified` flag; it is not
execution authorization. The next pass also reads both 4 MiB eMMC boot areas
twice, without writing them. Their resident preloaders must be compared before
applying the conditional retry/fallback findings from the packaged preloader.

The revised GPT/executor suite passes 16 tests, and four private capture
integration tests cover mutable MTK buffers, nonadjacent backup-table reads,
mirror refusal, short reads and disagreement between capture passes. The
read-only session is prepared; its completion must be recorded separately.

### Verified fresh backup and guarded probe preparation

The r4 read-only session completed and acknowledged shutdown. Independent
on-disk rehashing verified both passes of 43 regions: the 38 partitions, three
GPT regions and both 4 MiB eMMC boot areas. The first 2048 bytes of `para` are
now zero, and every byte after them is unchanged from the November 25 backup.

Both GPT arrays pass their respective CRCs. Only six bytes differ, in the
extents of `OP_a`, `OP_b` and `userdata`; all 38 backed-up partition entries
are identical between tables. The primary also matches earlier captures.
The age/cause of the backup layout is unknown. `tools/k51/validate-probe-gpt`
accepts only the exact hash-pinned captured divergence and establishes the
two diagnostic write ranges under both tables. It permits no GPT repair,
userdata write or generic installation. Strict generic GPT validation still
rejects the mirror mismatch.

Both resident boot-area reads match their independent second reads. Boot1's
preloader package prefix is exact; boot2's declared code/data payload differs
only in build-path and timestamp strings. The analyzed retry, priority and
partition-selection code is identical in both. This binds retry decrement
and exhausted-slot demotion to resident code, but actual persistence,
signature acceptance and successful fallback remain untested.

The offline proposal now validates against current backups, hardware evidence,
sources and canonical image. Its SHA256 is
`21dee1a230fab28f775d12435bc6820449d255af16d773e5fd42670852e0760a`.
A separately reviewed private transaction uses a closed XFlash channel,
durable write-intent journal, full boot-image readback before activation and
full-para before/after checks. Known-state restoration requires the original
plan/journal and fresh recognized contents; boot-modified or torn metadata
still requires a separate recovery review. The generic repo executor remains
disabled. This private path is specific to the owner's authorized test phone.

Its first live attempt stopped during the first read, before any write intent:
the endpoint adapter treated a zero-length USB packet as failure. The pinned
MTK reader permits those USB boundaries. The revised adapter skips them within
one fixed read deadline, preserves buffered bytes, and still propagates
endpoint errors and every protocol/status failure. No custom image or slot
change had been written at that point. The next session must be fresh.

### Continuous capture and probe preparation

Two further attempts stopped before any write intent: one lost the USB
handshake, and one encountered a four-byte frame during the first read.
The closed reader now follows the pinned MTK reader's handling of zero-valued
mid-read flags, with a bounded count and metadata-only tracing. Nonzero flags
still fail the session. These changes have passed host tests; successful live
use remains to be demonstrated.

An Android restart can change NV contents, so the next attempt takes two fresh
matching copies of all 43 regions and holds the same connection for review.
`tools/k51/validate-probe-successor` permits changed hashes only for `nvdata`,
`nvcfg`, `protect1`, `persist`, `persist_lg` and `p_persist_lg`; it authorizes no
writes to those partitions and does not classify their changes as benign.
All protected bytes, GPT regions, resident boot areas and five proposal
binaries must match the reviewed baseline. The successor plan binds the new
backup and hardware evidence. Twelve successor-validation tests pass under
the Python 3.11 hardware runtime.

The slot-selection evidence combines a historical Android-A observation with
unchanged boot metadata and analyzed resident selector code. It supports the
intended stock-A target before activation, not a fresh running-Android
observation or a hardware-tested fallback. The private capture-and-hold
wrapper requires review of its fresh receipt before constructing either
write capability. No custom image or slot-control write has yet completed.

The capture-and-hold wrapper's first invocation stopped during MTK import,
before contacting USB: MTK detached stdout and stderr while both referred to
the same private log stream. A non-detaching log proxy fixes that integration;
the real MTK import smoke check and 13 orchestration tests pass under Python
3.11. The retry is waiting for a fresh physical handshake, with no partition
reads or write intents yet. A private successor-bound recovery adapter now
has 16 passing tests and independent source review. It restores only exact
recognized pre-boot states; changed retries, NV data, torn writes or unknown
metadata still require a separate recovery review.

The next connection reached normal preloader mode and exposed an overly early
BROM-only guard. Earlier successful captures used MTK's existing
preloader-to-BROM transition before loading the DA. The wrapper now permits
that identified initial mode and checks the actual upload-bound device for
BROM plus freshly queried matching hardware identifiers immediately before
DA upload. Cached identifiers alone do not pass this boundary. Nineteen
capture/guard tests pass; restoration reuses the same guard and its 16 tests
pass. The stopped attempt performed no partition reads or writes. A corrected
reader is waiting for a fresh physical restart.

### First diagnostic image written and verified

The corrected connection completed the preloader-to-BROM transition and both
fresh pre-upload identity queries. The closed reader verified its initial
512-byte read and captured all 43 regions twice. Both passes matched. Only
the six previously allowed NV partition hashes differed from the older
baseline; protected bytes and all five proposal binaries were unchanged.
An independent host validation accepted the saved successor receipt and plan.

The owner-authorized transaction then wrote the 32 MiB diagnostic `boot_b`
image and verified the complete readback before writing the 512-byte boot
control sector at `para+0x800`. That sector's readback and full-para checks
passed. The journal records both writes verified, final transaction verified,
and shutdown acknowledged; the process exited successfully. Stock slot A,
GPT, firmware and NV partitions were not written by this transaction.

Successor plan SHA256:
`a690c6f6401b895c2b81896bdee7eaec5534cc104d583e783acc38a79f4deaa1`.
The exact completed receipt/journal also passed the private recovery loader.
The USB diagnostic observer is waiting for the attended first boot. Image
acceptance, successful kernel/initramfs execution and USB reporting remain
unverified until that boot; this is not a completed Omamobile installation.

### First diagnostic boot succeeded

After the owner powered on and reconnected USB, the host matched VID/PID
`1d6b:0104`, product `Omamobile K51 diagnostic`, and the probe's fixed serial
marker. A 25-second ACM capture received the expected diagnostic banner and
11,280 bytes of repeated reports. The kernel reports `armv7l`, Linux
`4.19.127`. All 68 reported physical eMMC disk/boot-area/partition entries
have `ro=1`; the 16 empty loop devices report `ro=0` and are outside the
physical-storage guard.

The vendor framebuffer enumerates as `mtkfb`, with virtual size `736,4704`.
Input devices include `mtk-kpd`, `mtk-pmic-keys`, the headset detector and
`touch_dev`. Enumeration is not a touch-event or graphics-rendering test.
This establishes bootloader acceptance of this unsigned stock-kernel repack,
execution of the custom initramfs and working diagnostic USB communication.
It does not establish ARM64 entry, a mainline kernel, Hyprland or the complete
Omamobile environment. No automatic fallback has been exercised yet.

The next isolated probe adds runtime-DT and framebuffer capture plus a fixed
USB command interface, so subsequent kernel work can use actual boot-time
hardware data. The first boot's source and recovery evidence remain frozen.

During the next diagnostic's read-only acquisition, USB disconnected after
the GPT regions and `boot_a` had been saved, while `boot_b` was being read.
No write journal or write intent existed. Host USB events show the device
disconnecting, enumerating as preloader, then returning as Android. ADB
confirmed slot A, unlocked state and `sys.boot_completed=1`; battery was 81%.
This establishes stock-A recovery in that sequence, though the cause of the
extra reset was not isolated. The next attempt uses an ADB-controlled restart
instead of a held button combination.

The fresh Android capture verifies handset identity and kernel configuration;
its block/input metadata queries remain incomplete because stock permissions
deny them. Since Android ran again, subsequent diagnostic updates must retain
fresh paired NV backups rather than requiring the older six mutable NV hashes
to remain unchanged. They still write neither NV nor stock slot A.

### Runtime-command probe written and verified

A normal `adb reboot` returned directly to Android without a usable download
connection. With the reader already waiting, `adb shell svc power shutdown`
and USB left connected produced a fresh preloader/BROM connection. This
controlled shutdown completed both 43-region capture passes without a button
hold or disconnect. The full `para` matched the exact analyzed fallback state:
A priority 15/successful, B priority 0/zero tries, unchanged unrelated bytes and
a valid CRC. This is hardware evidence for the completed fallback transition
in the tested sequence, not a guarantee for every future kernel failure.

An isolated runtime-command initramfs was canonically repacked around the same
stock kernel and DT. It provides fixed USB ACM commands for memory/boot data,
runtime FDT or device-tree archive, framebuffer information/raw pixels, and an
explicit reboot. It preserves the physical-storage guard and does not draw to
the display. Its host protocol/reconnect tests and deterministic archive
rebuild passed; the separate updater's 17 tests include real evidence and
proposal-bound inverse recovery.

The second diagnostic transaction refreshed only the six allowed NV hashes,
matched both capture passes and every protected region, then wrote/read back
`boot_b` followed by the 512-byte activation sector. Whole-para checks and
shutdown acknowledgement passed. Image SHA256:
`6e3763ea73196c8b8ff306b3c15559f75bb781c55f86b45473e9273f6970dd8d`.
Proposal SHA256:
`6a93d2dfba5f81cafd4cc5f7315dc4be2823aef76723d675ab385d913fcc033e`.
The first boot and runtime-command validation of this image are pending.


### Runtime-command probe booted; live evidence captured

The second diagnostic booted and its USB service returned complete INFO and
FDT responses with verified lengths and SHA256 digests. A host-only serial
bug initially obscured those responses: terminal ECHO reflected startup lines
into the command input, while nonblocking reads did not retry EAGAIN/EINTR.
The corrected client synchronizes within bounded limits, leaves the dedicated
protocol terminal raw, and retries temporary I/O under an absolute deadline.
Five regressions using the actual ARM BusyBox service over bridged PTYs pass,
including reproduction of the original failure and successful reconnects.
No phone reflash was required for this fix.

Separate live connections captured the runtime FDT (for memory and board
reconciliation) and a complete framebuffer preview. FBIOGET geometry was
unchanged before and after the pixel capture: visible 720 x 1560, virtual
736 x 4704, 32 bits per pixel, stride 2944 bytes, framebuffer allocation
13,848,576 bytes. The RGB channel offsets are 0/8/16 with 8-bit components;
alpha occupies bits 24..31. This verifies framebuffer reads, not display
updates, accelerated graphics or a working compositor. Captures remain private.

The next isolated experiment prepares an ARM64 diagnostic initramfs and
an Android-v2 boot image using the resident LK's analyzed gzip load path.
Live DT reconciliation and artifact review precede that hardware experiment;
no ARM64 kernel or Omamobile desktop has booted yet.


The corrected host also exercised the fixed REBOOT command. The diagnostic
acknowledged it, USB re-enumerated as the stock handset, and ADB confirmed
`mdh30xlm`, slot `_a`, and `sys.boot_completed=1`. Battery was 85% at 26.7 C.
This is a second observed return to stock A, now through the diagnostic's
software reboot rather than a held button sequence. The next write still
requires fresh paired captures because Android has run again.


### First ARM64 diagnostic flashed; first boot pending

The isolated ARM64 image combines the compiled vendor Image, deterministic
gzip compression, the static AArch64 diagnostic initramfs, and the unmerged
stock-base DT with the single PMUv3 compatible change. It uses Android v2,
kernel address `0x40080000`, tags `0x47880000`, ramdisk `0x51b00000`, and the
resident loader's 64-bit third bootopt field. The complete payload is
12,374,016 bytes, zero-padded to the 32 MiB partition. The captured runtime
memory map supports these ranges; future ARM64 allocation and secure entry
remain experimental.

The new userspace retains the storage guard and fixed INFO/FDT/DTREE/REBOOT
commands. INFO adds architecture, physical read-only state and bounded kernel
logs. Framebuffer commands are omitted for this first ARM64 probe. Twelve
userspace tests, nine packer tests, and seventeen updater tests pass. The
packer tests caught and corrected rejection of valid zero padding after DT
strings. Independent artifact inspection verified the actual compressed
kernel, addresses, DT selectors, ramdisk, legacy checksum and zero padding.

After the diagnostic's software reboot returned Android to slot A, the proven
ADB shutdown path entered download mode. Both fresh 43-region capture passes
matched; only the six permitted mutable NV regions differed from the prior
snapshot. Full para again matched the exact reviewed fallback-A state. A
separate process reconstructed and verified the held proposal and image.
The authorized transaction wrote boot B, verified its entire readback, then
wrote and verified the 512-byte activation sector and full-para invariants.
The completed journal records transaction verification and shutdown
acknowledgement. Stock boot A, GPT, DTBO, external vbmeta and NV were not
written by the transaction.

Image SHA256:
`f64e956655c63ef6f27f5ee1fce2cec640b2980cff0b68eae502cbfea95ccc43`.
Proposal SHA256:
`60907b2fbb88b3ab42e745ad13a161202a1746fa73af6529042a5a8aecec4676`.
The owner has been asked to power on and reconnect. A bounded USB observer
will require an actual `ARCH aarch64` response and physical read-only proof.
Flashing and readback do not yet establish an ARM64 boot or an Omamobile
installation.


### ARM64 hardware boot succeeded

The first ARM64 diagnostic returned a complete INFO response over USB with
`ARCH aarch64`, kernel `4.19.127-k51-arm64-candidate`, and all 68 physical
storage entries read-only. A separate connection captured its runtime FDT.
Kernel logs report PSCI 1.0, SMCCC 1.0, all seven secondary CPUs starting,
eight processors active, and all CPUs entering at EL2. GICv3 and the 13 MHz
architected timer initialized.

Runtime mblock data confirms the requested 120 MiB kernel reservation at
`0x40080000..0x47880000`, tags at `0x47880000..0x47900000`, and ramdisk
allocation at `0x51b00000..0x55b00000`. The actual 663,108-byte initrd ends at
`0x51ba1e44`; kernel data ends at `0x424c0000`, matching the Image runtime
extent. All eleven usable RAM spans and the reserved-memory properties match
the ARMv7 capture. This establishes the analyzed loader and secure handoff
for this exact artifact, including secondary CPU startup.

The captured kernel log is limited to its first 256 KiB and ends during early
driver initialization; its expected SIGPIPE exit indicates truncation, not a
clean full boot log. The framebuffer probes and display interrupts are
present. The vendor PowerVR DRM device is not evidence of a usable panel KMS
pipeline. Graphical output, touch interaction and complete power behavior
still require direct testing. The next isolated development image adds a
USB network/SSH link while retaining ACM and the storage guard; a bounded
framebuffer first-light helper is being prepared offline.


### ARM64 recovery and USB development image

The first ARM64 diagnostic's fixed USB REBOOT command returned the handset
to stock Android slot A with boot completion confirmed. The next RAM-only
initramfs retains the exact tested kernel and DT while adding USB ECM and
key-only Dropbear SSH. It uses dedicated development keys; the client private
key stays on the host. Network setup or SSH failure leaves the existing ACM
diagnostic available. The physical-storage guard is unchanged and no block
nodes or persistent mounts are introduced. INFO includes bounded late kernel
logs, SSH status/fingerprint and selected power readings.

Ten development-image tests, including actual emulated AArch64 SSH key
acceptance and wrong-key/password rejection, nine packer tests and seventeen
updater tests passed. Independent reviews checked the runtime/key closure,
canonical archive, diagnostic recovery behavior and transaction ancestry.
After a fresh matching 43-region paired capture and separate proposal review,
the authorized update wrote and read back boot B and its activation sector,
then acknowledged shutdown. Development image SHA256:
`887d82b56266b8e91d00c2e49b914029519ccc5fff2ac94b30dacaf7b66a7ed1`.
Its first boot, USB network operation and target SSH sessions are pending.

A separate native ARM64 framebuffer helper has passed host and emulated
geometry, bounds and restoration tests. It defaults to read-only inspection;
its explicit display test uses same-geometry pan, saves/restores visible
pixels and does not change backlight or mode. The vendor pan operation can
block in the kernel, so its userspace timer is not a hard completion bound.
The helper has not yet run on the handset.


### USB development boot and interface-name correction

The development image booted the same ARM64 kernel, enumerated both USB ACM
and Ethernet, and reported all 68 physical storage entries read-only. SSH
stopped at `FAILED ecm-name`. The vendor `gether_get_ifname()` configfs
attribute returns the interface name without a trailing newline. BusyBox
`read` assigns that value but returns failure at EOF, triggering the helper's
failure branch. The isolated successor uses checked command substitution and
retains the strict interface-name and synthetic MAC checks.

Eleven initramfs tests pass, including an actual AArch64-shell fixture with
newline-free `usb0`, malformed/read-failure cases, and key-only SSH. A separate
root-namespace fixture confirms the packaged Dropbear creates its PID file
with foreground mode and accepts the dedicated key with the exact locked
root password configuration. Nine boot-packer tests pass; repeated archives
and boot images match. The kernel, DT and boot geometry are unchanged.
Corrected image SHA256:
`7b41deb6aa4746bb8ab75c6db9e07e4ca79d36e3cb47e68fda5d48f258245340`.

The failed SSH startup left ACM available. Its fixed REBOOT command returned
to Android slot A with boot completion confirmed. The corrected image has
not yet been installed or tested on the phone.


The corrected development image was then installed after a fresh 43-region
paired capture, exact slot-A fallback comparison, independent proposal
reconstruction, and updater tests. Both boot B and the activation sector
passed readback; full para matched the expected result and shutdown was
acknowledged. Its on-device SSH result is still pending the next Power-on.


### Corrected development image booted; Ethernet traffic unresolved

The corrected image reports `ARCH aarch64`, the same candidate kernel, all
68 physical storage entries read-only, and `SSH_STATUS RUNNING key-only`.
The missing-newline startup failure is resolved. Host USB Ethernet enumerates
with carrier, the intended address and a direct route. However, IPv4 ARP and
a bounded IPv6 link-local neighbor test receive no replies; no SSH login has
succeeded. A fresh ACM INFO capture still works. Server startup is therefore
not proof of a usable USB network path.

Source inspection confirms ECM data endpoints activated, ordinary Ethernet
broadcast/multicast flags, and no default ARP suppression or namespace change.
No kernel patch is justified by these observations alone. Packet capture and
additional target network counters remain diagnostic work. A separate,
key-authenticated serial transport is being prepared to retain interactive
access independently of ECM. Display and graphics helpers remain untested
on the handset.


### Authenticated serial SSH development image

The next isolated image adds bounded NETINFO and a separate key-only Dropbear
listener on loopback. A fixed ACM handoff connects through a small native
byte relay; the host proxy checks the diagnostic gadget and pins the same
SSH host key. It requires one exclusive ACM reader. ECM behavior is unchanged.

Direct Dropbear inetd mode required a socket, and the packaged network helper
stayed alive after TCP disconnect. The native relay addresses that observed
lifecycle issue. Tests exercise actual AArch64 Dropbear, two 1 MiB authenticated
transfers on the same paired terminals, rejected credentials, disconnect and
reconnect, partial writes, full queues, and EOF. Twenty-three runtime tests,
nine packer tests and seventeen updater tests passed, with independent review
and reproducible archives/images. A separate serial display runner has ten
offline tests and independent lifecycle review; it has not run on the phone.

After fresh paired captures and independent live-proposal verification, the
serial-access image was written to boot B, read back, activated for one try,
and shut down. Image SHA256:
`390883eaee3ba1d76870c2e1d706653ca43faf12b89c836fcef7f2ce13de01b0`.
Its hardware boot and serial SSH login remain pending the owner's Power-on.


### Serial access and ARM64 framebuffer inspection verified

On 2026-11-27, the serial-access image booted
`4.19.127-k51-arm64-candidate` and accepted authenticated SSH over ACM.
Commands and RAM-only file transfers succeeded with verified hashes.
Read-only framebuffer ioctls report 720 x 1560 visible pixels, 736 x 4704
virtual pixels, 2944-byte stride, 32 bits per pixel, and 13,848,576 bytes
of framebuffer memory. The helper accepts this geometry. No display pixels
have been written; the visible three-second test is held while the owner
is away. Inspection does not establish successful scanout or restoration.

Immediate successive SSH sessions exposed a host handshake race: the target
closes its ACM reader for one second between sessions, and a single SYNC can
be lost in that gap. An isolated host-only correction retries only harmless
SYNC within a fixed deadline; it never retries the actual command. Six
transport tests, independent review and ten display-runner lifecycle tests
passed. Two immediate authenticated commands then passed on the handset,
followed by another successful read-only framebuffer inspection. The phone
image and target scripts did not change for this correction.

The USB Ethernet failure is earlier than IP configuration. A bounded,
header-only capture observed three 42-byte incoming frames with corrupted
Ethernet headers during host ARP attempts. Normal QMU completion unmaps DMA
before the gadget callback; source review has not established the root cause.
Descriptor/request pairing, buffer ownership and cache visibility remain
hypotheses. No speculative DMA workaround has been applied. ACM remains the
working authenticated development transport.


### Native software rendering passed without display output

The same ARM64 boot ran a separately packaged Mesa 25.2.7/LLVM 21.1.2
musl test runtime from RAM. The compressed runtime was hash-verified before
extraction. Its surfaceless EGL test reported EGL 1.5 and OpenGL ES 3.2 with
llvmpipe, compiled shaders, and verified all 4096 pixels of a 64 x 64 render.
A second surfaceless helper rendered at the panel's native 720 x 1560 size
and verified all 1,123,200 pixels. Both completed successfully; all 68
physical storage entries still reported read-only. A fresh authenticated
serial session succeeded after both tests. The saved kernel-log snapshots
overlap and show no new kernel fault signatures. No DRM or udmabuf device
nodes were present for these tests, and neither helper wrote panel pixels.

This establishes the packaged software-rendering path on the actual vendor
kernel. It does not establish GPU acceleration, display scanout, GBM/PRIME,
a compositor, Arch Linux userspace, or a complete Omamobile installation.
The visible framebuffer test and KMS bridge remain untested on hardware.


### Offline display preparation and read-only EGL enumeration

Further work while the owner was away produced a queued atomic KMS bridge
successor, a synchronous-test pixel-restoration guard, and a bounded EGL
device enumeration probe. The bridge passed 40 offline cases and three ARM64
refusal checks; the guard passed 26 process-lifecycle cases and six host/ARM64
usage checks. Both received independent review and remain untested on the
phone. The guard explicitly refuses the asynchronous successor; its worker
drain must be established separately before extending restoration to it.

Only the read-only enumeration probe was transferred to RAM and executed.
It reported one software EGL device and zero DRM filename candidates. There
was no loaded KMS bridge or DRM node, so this does not establish how Mesa
will enumerate a later bridge or whether Aquamarine can initialize it.
No EGL display/context, buffer or panel operation was requested. All 68
physical storage entries remained read-only. No new boot image or display
driver was installed. See [DISPLAY-PLAN.md](DISPLAY-PLAN.md) for the tested
scope, compositor requirements and remaining hardware gates.


### 2026-11-28: visible firstlight confirmed

After resuming, a fresh read-only inspection passed. The previous successful,
canceled test records were preserved under new names in RAM. The unchanged
three-second firstlight runner then completed again: the helper reported
both the test submission and saved-pixel restoration/PAN, and fresh serial
health/cancellation/status connections passed. No kernel fault signatures
were found in the captured test logs. The owner confirmed: “Yes, both appeared
clearly,” referring to the OMAMOBILE text and color bars.

This establishes visible framebuffer output for the exact candidate and
measured layout. It does not establish KMS allocation, GBM, a compositor,
physical-vblank timing or restoration of the vendor's entire overlay state.
The next supervised operation is phase-1 KMS loading and its allocation-only
PRIME test; no presentation is requested by that operation.


### Phase-1 KMS allocation and PRIME passed on hardware

The isolated synchronous bridge was loaded only after the confirmed visible
firstlight result. A supervised serial session captured logs before load and
after the worker finished, kept a separate recovery timer, and selected only
the bridge's validated platform-owned DRM card. The raw helper allocated two
native-size shmem buffers, verified same-card sharing between independent
file handles and both mapping paths, and rejected invalid allocations.

The test passed. `copied_frames` and `last_error` remained zero, and fresh
SSH health/cancellation/status checks passed. No kernel fault signature was
found in the captured session. No display commit, panel write, module unload
or storage write was requested. Mesa GBM rendering against this live bridge
is the next separate test; allocation/PRIME alone does not establish it.


### First Mesa GBM attempt: relocated backend search path

The first native GBM test reached the verified bridge and expected XBGR
format, then failed at `gbm-device` before rendering. Mesa's loader tried
`/usr/lib/gbm/dri_gbm.so`, while the verified test runtime lives under `/run`.
The backend file exists on the phone and matches its expected hash. This
failure therefore does not establish that the bridge cannot support GBM.

The supervisor preserved the failed result, confirmed the native child had
exited and the bridge still reported zero copies/errors, then canceled the
recovery timer through a fresh authenticated connection. The module remains
loaded and the test did not change panel pixels. An isolated launcher
correction is being tested; existing artifacts and failure evidence remain
unchanged. Offline QEMU testing with the explicit musl loader reproduced the
path issue, which QEMU's sysroot translation had masked in earlier coverage.


### Corrected GBM launcher and complete EGL format query

The separate launcher with explicit GBM backend discovery and the GBM
software selector reaches EGL 1.5. Its native test then fails at
`egl-native-format` before rendering. Child teardown, zero copy/error
counters, fresh health checks and recovery-timer cancellation all passed.

A bounded read-only query subsequently enumerated all 80 EGL configurations
on the loaded bridge. Every attribute query succeeded; 40 configurations
matched the original window/ES2/RGB8 filter, including 10 XRGB8888 choices
and no XBGR8888 choice. This rules out truncation by the original helper's
128-entry array. No context, surface, render buffer or display submission
was created. Fresh serial health passed and no kernel fault signatures were
found in the captured logs.

The synchronous bridge currently exposes XBGR8888 to match the physical
framebuffer's byte order. The next isolated change accepts Mesa's XRGB8888
and converts visible rows to the measured physical layout. Existing module,
launcher and failed-session evidence remain unchanged. GBM rendering and
KMS presentation have not yet passed.


### Synchronous XRGB bridge loaded; shader readback needs diagnosis

The separately built XRGB conversion bridge replaced the original module
only after read-only CRTC/plane/connector inactivity checks, closed file
references and zero module references. Ordinary module removal succeeded;
the old device node was checked before removal and the new card rediscovered.
The new bridge passed native allocation and same-card PRIME mapping again,
with zero copy/error counters and successful fresh health/cancellation checks.

The unchanged native graphics helper now creates an EGL 1.5 / OpenGL ES 3.2
llvmpipe context through the GBM window path. It then fails its strict shader
pixel readback before swap/export/import. Child teardown, fresh health and
recovery-timer cancellation passed; the bridge still reports zero copies
and errors. No KMS frame has been submitted.

The old helper consumes the first GL error before printing its generic
failure, so its later zero error value cannot exclude a GL error at readback.
A separate diagnostic successor will retain that error and report the first
pixel mismatch, selected configuration and surface dimensions. No pixel
acceptance criterion is being relaxed and no further kernel change is yet
justified by this result.


### 2026-11-28: native GBM rendering and full mapped PRIME verification passed

The diagnostic retained GL error 0x502 after readback and the KMS software
allocator's CREATE_DUMB rejection. The EGL surface remained 720×1560 with
8-bit RGB, no alpha and no multisampling. Official Mesa 25.2.7 source shows
that llvmpipe pads backing allocations to 64-pixel tiles: 768×1600 for this
surface. A separate bounded module correction admits those backing sizes
at 32 bpp while retaining the native source/framebuffer dimensions and
8 MiB object / 64 MiB aggregate limits. The exact source-fragment fixture,
module bounds tests and independent review passed before supervised replacement.

The replacement and allocation/PRIME smoke passed. Shader readback then
verified all native pixels, but the helper rejected the implicit modifier.
Mesa's KMS software path can report DRM_FORMAT_MOD_INVALID even for the
known linear-only bridge. A separate helper admits only LINEAR or this exact
sentinel after card/topology validation, with the same format, dimensions,
plane, offset, stride and full mapped-pixel checks. The source citations and
limits are recorded in [DISPLAY-PLAN.md](DISPLAY-PLAN.md#native-gbm-rendering-and-mapped-sharing-passed).

The next supervised run passed shader verification and same-card PRIME
export/import with all 1,123,200 pixels checked again through the imported
mapping. Both BOs measured 720×1560 XRGB8888, stride 3072, one plane, offset
zero and modifier `0x00ffffffffffffff`. The mapped rows were top-first and
the captured GL error was zero. The child exited with status zero; bridge
copy/error counters remained zero, and fresh authenticated health,
recovery-timer cancellation and status checks passed.

All earlier failed sessions remain preserved. This establishes software
GBM rendering and mapped sharing on the vendor kernel, not GPU acceleration
or a KMS-presented frame. Visible KMS presentation still requires its exact
synchronous restoration guard and a separate supervised, observed test.
Aquamarine/Hyprland, mainline board support and the full Omamobile OS remain
unfinished. No persistent installation path was enabled by this milestone.


### 2026-11-28: first guarded KMS presentation stopped before drawing

The supervised visible test stopped with a failed restoration guard. The
captured guard log was empty and both bridge counters remained zero; no
saved-pixels marker or KMS frame was recorded. The controller retained its
failure and left the recovery timer armed. The owner observed a restart.
Read-only ADB subsequently confirmed completed stock Android boot on slot A,
with kernel 4.19.127.

Independent binary and header audits identified a concrete ARM64 ABI defect
in the guard. Its partial DRM header set fell through to a host x86
bits-per-long header, defining a 32-bit kernel size type while cross-compiling
for ARM64. This produced a 56-byte DRM_VERSION structure/request instead of
64 bytes and put name_len at offset 12 instead of 16. The kernel's reply
therefore leaves the guard's name-length check at 31 rather than 9, causing
its silent idle-check refusal before opening the framebuffer. This source
and binary explanation is consistent with the captured result; no live
syscall trace was captured.

The original host mock tests did not expose this target header mismatch.
The successor must use complete exported ARM64 UAPI headers, assert the
native structure offsets and ioctl encodings, and report each early failure
stage. The original guard and failure evidence remain preserved. The fresh
development boot must reload and requalify its RAM graphics state; old live
receipts cannot establish the state of a new boot. Visible KMS presentation
remains unproven.


### 2026-11-28: corrected ARM64 guard passes synchronous KMS presentation

The guard was rebuilt against complete exported ARM64 UAPI headers with
native structure/ioctl assertions and an actual AArch64 ABI comparison.
The earlier partial-header build fails the new assertion test. Lifecycle,
diagnostic and refusal tests passed, and an independent rebuild matched.

After fresh paired backups and reactivation of the unchanged development
image, the RAM runtime was staged again. A long SSH command exceeded the
server packet-size limit. The later extraction connection reached the
server's ten-second idle timeout, as correlated private server logs confirm.
These failed receipts remain failures. A separate read-only verification checked
all 187 extracted runtime entries, every remaining payload and framebuffer
metadata before any graphics test. The serial service's ten-second idle
policy excludes SSH ServerAlive global requests; its private log contains
idle-timeout exits. Long operations need ordinary channel progress, not
keepalive requests alone.

A fresh initial synchronous bridge load and allocation test passed. Mesa
then verified all 1,123,200 shader pixels and all imported mapped pixels,
with copy/error counters still zero. These fresh receipts authorized the
corrected guard's separate presentation test on
`4.19.127-k51-arm64-candidate`.

The guard saved the original pixels, ran two native XRGB KMS frames, reaped
the child after it disabled KMS, held the final pattern for three seconds,
then restored and verified the saved pixels and submitted PAN. Guard and
transport both exited zero. Copy/error counters were 2/0, and fresh health,
recovery-timer cancellation and status checks passed. All 68 physical
storage entries remained read-only during these RAM tests. Owner observation
of the actual KMS colors and return image is pending; byte restoration alone
does not establish restoration of every vendor overlay.

This establishes the synchronous presentation path. Queued atomic commits
still require a new bridge preserving the proven XRGB/padded allocation
behavior and a full worker-drain boundary before pixel restoration.
Aquamarine/Hyprland, mainline support and a complete installed Omamobile OS
remain unfinished; no generic installation path was enabled.


### 2026-11-29: requested synchronous display repeat passed

The same running kernel and idle bridge passed fresh predecessor and idle
checks. A separate repeat session preserved the prior result and required
exactly two additional copies, progressing from 2 to 4 with no driver error.
The unchanged ARM64 guard again reaped the test child, held the final colors
for three seconds, verified restored saved pixels and submitted PAN. Guard
and transport exited zero; fresh health and recovery-timer cancellation
passed. The owner's visual observation of this repeat is still pending.


The owner missed that observation window and requested an immediate repeat.
A fresh session advanced the counter from 4 to 6 with the unchanged display
binaries. Restoration, health checks and timer cancellation passed again.
The owner then confirmed that the green-and-white pattern worked. This
establishes visible synchronous KMS output; the reply did not separately
confirm restoration of the previous vendor overlay image.


### 2026-11-29: queued presentation and full worker drain passed

A separate async bridge retained the working XRGB conversion and padded Mesa
allocation bounds, adding only the previously reviewed ordered commit queue.
The unchanged synchronous bridge was first verified idle with six completed
copies, then ordinarily unloaded. Only its tracked unchanged DRM node was
removed. The new module loaded successfully; allocation/PRIME and full native
Mesa shader/imported-pixel tests passed with zero copies and zero errors.

The next guarded test completed one blocking enable and two event-driven
NONBLOCK flips. Every synthetic event matched and exactly three copy/PAN
returns were recorded with zero driver errors. After successful child reap,
closed process group, idle DRM and zero module references, ordinary module
removal returned successfully. Its exit path flushes the private workqueue;
confirmed module/platform absence preceded saved-pixel restoration and PAN.
Both guard and transport exited zero. Fresh framebuffer/storage/kernel health
checks passed and the recovery timer was canceled. The original character
node remains, with its exact identity recorded for a subsequent reload.

This proves queued display submission and the guarded cleanup path on
`4.19.127-k51-arm64-candidate`. It does not prove physical-vblank timing or
compositor compatibility. Aquamarine 0.16.0 output discovery/allocation is the
next userspace gate; its backend teardown can submit a disable commit and
therefore needs a guarded run even when the application enables no output.


### 2026-11-29: Aquamarine native output and allocation passed

After a fresh async-bridge reload and full native Mesa/PRIME check, a private
Aquamarine 0.16.0 runtime opened the exact K51 bridge through a private seatd
session. It discovered one 720×1560 output and allocated two XRGB8888 LINEAR
GBM buffers with stride 3072. CPU write/readback checked all 1,123,200 pixels
in each buffer. No frame was presented; copy/error counters remained zero.
Backend teardown submitted its normal disable. The supervisor reaped both
children, the guard drained and removed the module, then restored and verified
saved framebuffer pixels. Fresh health checks and recovery-timer cancellation
passed. The exact stale DRM node is recorded for the next reload.

The runtime uses a narrowly scoped, explicit opt-in to bypass Aquamarine's
auxiliary EGLDevice renderer only for the K51 bridge driver. The main
compositor EGL import/rendering path is still a separate unverified gate.
This musl diagnostic runtime is not an installed Arch/Omamobile rootfs.

A subsequent fixed-device read-only input query confirmed direct multitouch
metadata: X 0–719, Y 0–1559 and ten slots. It read no input events and deployed
no firmware. The input character node and inspection helper exist only in RAM.


### 2026-11-29: compositor EGL buffer-import path passed

A separate guarded Aquamarine successor imported each of its two native
LINEAR XRGB buffers as an EGLImage, attached a GL renderbuffer and complete
FBO, and rendered a quadrant shader through a surfaceless no-config ES
context. Full GL readback and subsequent CPU mapping verified all 1,123,200
pixels in each buffer. Both measured stride 3072; the first mapped row
corresponded to low GL Y. This follows Hyprland 0.57's image-attribute and
renderbuffer route, including image preservation and modifier handling.

The helper presented no frame. Copy/error counters stayed zero; complete
child cleanup, worker drain through ordinary module removal, saved-pixel
restoration, fresh health and timer cancellation passed again. This closes
the buffer-import/rendering gate; an actual Hyprland session is next.


### 2026-11-29: first native Hyprland launch failed during startup

Hyprland 0.57.0 and its exact dependency closure were built for ARM64. A
private runtime used a fixed native-resolution Lua configuration, disabled
startup helpers, no hardware cursor or direct scanout, and a supervisor for
readiness, bounded display time and graceful exit. The first hardware launch
submitted two bridge frames with zero driver errors, but failed before the
required monitor/version IPC proof. A later read-only check found DRM idle.
The guard did not claim restoration or cancel recovery; the phone returned
to stock Android and authorized ADB remained available.

The runtime omitted keyboard-layout data. An isolated reproduction using the
exact bundled ARM64 libxkbcommon established that its context creation returns
null without the default include tree; Hyprland's unchecked subsequent keymap
call then terminates with SIGSEGV. Supplying the packaged layout tree through
XKB_CONFIG_ROOT lets the same call create a keymap and state successfully. The
new runtime includes those files and fuller startup/child-exit diagnostics.
Its isolated ARM64 keyboard, font/text-rendering, configuration and complete
library/resource inventory checks pass; hardware validation is pending.
The failed session remains distinct from all earlier graphics passes; a sustained compositor and complete Omamobile installation are unproven.

Input classification is also unfinished. The Aquamarine diagnostic runtime
uses libudev-zero, whose classifier requires legacy ABS_X/ABS_Y for this path;
the K51 exposes direct multitouch coordinates. A separately tested library
successor addresses that case, but has not been deployed. The Hyprland runtime
already uses eudev instead. Its next input test will supply only the two
capability-derived touchscreen properties in a RAM database and verify that
the unchanged library consumes them. An isolated ARM64 test with synthetic
sysfs accepts the exact properties and rejects missing or conflicting records.
Live libinput routing and physical contact/release events remain unverified.


### 2026-11-29: corrected native Hyprland session passed

After fresh initial-loader and native GBM checks, the corrected runtime
reached Hyprland readiness and supplied validated monitor/version IPC. The
bounded launch presented 147 bridge frames with no reported bridge error,
then exited gracefully. The supervisor reaped its children, the guard
verified idle KMS state and drained the workqueue through ordinary module
removal, and saved framebuffer pixels were restored and verified. Fresh
serial health checks passed and canceled the recovery timer.

The exact input metadata was also rechecked on this boot. A RAM-only eudev
record derived from the device's capabilities is now consumed successfully
by Hyprland's unchanged input library. This verifies classification, not
physical contact events. A separately supervised interactive client is next.

The successful compositor remains a musl diagnostic on vendor Linux 4.19.
It does not establish an Arch/systemd root filesystem, persistent installation,
mainline support or complete phone functionality.


### 2026-11-29: interactive client limit diagnosed

The first interactive client reached a ready Hyprland session, then terminated
with SIGXFSZ before creating its surface buffers. The supervisor's inherited
1 MiB file-size limit also applies to memfd buffers; each fixed 720×1560
XRGB buffer needs 4,492,800 bytes. Both compositor and seat processes exited
cleanly, but the guard correctly retained the failed result and recovery.
Stock Android returned automatically.

An actual ARM64 reproduction triggers the same signal at 1 MiB, successfully
allocates both buffers at the exact required per-file limit, and rejects a
buffer one byte larger. A separate supervisor successor applies that limit
only to the client, retaining the 1 MiB limit for other children and bounded
log collection. Lifecycle tests now allocate the real-sized memfd buffers.
The corrected interactive test remains pending hardware validation.

### 2026-11-29: one-minute native fullscreen client passed

The corrected file-size limit removed the SIGXFSZ failure. The next launch
ended before submitting a client buffer, with a normal client error and
verified child cleanup, module removal and pixel restoration. An earlier
wrapper-checksum mismatch had also refused execution before any display
operation; that separate attempt remains recorded.

The client incorrectly required fullscreen state on its first configure.
Hyprland initially configures the window before mapping it, then applies
fullscreen after its first buffer. A real Wayland protocol fixture reproduced
the original client's rejection. The successor accepts bounded initial
geometry, recreates only free buffers at the configured dimensions and still
requires exactly 720×1560 fullscreen for success. Two fixed-size shared-memory
pools, the redraw limit and the one-minute lifetime remain unchanged. ARM64
fixtures verify initial tiled/zero-size mapping, fullscreen, shared pixels,
touch-triggered redraw and invalid-geometry refusal.

On the phone, the successor logged a 720×1560 non-fullscreen configure followed
by a 720×1560 fullscreen configure. It completed the one-minute session with
two submitted client buffers, 290 compositor copies during the client and
293 total copies. Both guard and transport exited zero. All owned children
were reaped, ordinary module removal drained the workqueue, saved framebuffer
pixels were restored and verified, and fresh health checks canceled recovery.

Wayland advertised touch support but recorded zero contacts and zero releases.
The owner has not confirmed this page visually or its response to physical
taps. Buffer submissions, compositor copies and physical panel/touch evidence
remain separate. This is a successful diagnostic client, not a complete
Omamobile installation.

### 2026-11-29: minimal signed Arch glibc userspace passed

An isolated compatibility probe extracted only the ARM64 dynamic loader,
libc and `getconf` from the official glibc 2.43 package. The detached package
signature matched the build-system fingerprint published on the
[Arch Linux ARM signing page](https://archlinuxarm.org/about/package-signing).
The exact files passed dependency inspection and ARM64 emulation before
being copied to a fresh directory in the phone's RAM.

Native, bounded `getconf` queries reported glibc 2.43, 4096-byte pages,
64-bit words and eight online CPUs. Physical-storage read-only checks passed
before and after. No package installation, filesystem switch or PID1 handover
occurred. This establishes a small glibc compatibility baseline; systemd,
the full root filesystem and application/service dependencies remain untested.
