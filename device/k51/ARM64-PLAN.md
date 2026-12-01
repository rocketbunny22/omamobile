<!-- SPDX-License-Identifier: MIT -->
# K51 ARM64 kernel bring-up

Status: ARM64 diagnostic booted on all eight CPUs, 2026-11-27, with USB
communication and physical-storage protection. This is a vendor Linux 4.19
experiment, not the mainline Omamobile kernel or a complete phone OS.
On 2026-11-30, the actual Omamobile home, bar and launcher passed a bounded
native graphical session on API5, including a late check that the startup
cover had disappeared. The owner then confirmed the home screen and opening
and closing the app drawer by touch during a 60-second repeat.
The compilation record below predates the hardware validation at the end.

### Native Wi-Fi connectivity, 2026-12-01

The common/adaptor/gen4m stack now loads the matching LG firmware and creates
`wlan0`. Two native initialization failures were corrected: the detector's
SDIO registration needs the OEM ownership handoff before common initialization,
and the fixed K51 profile must select LG `WMT_SOC.cfg` instead of constructing
a Motorola model filename. Both changes retain failure propagation and passed
focused tests and source review. Debug-only module data was removed from
transfer copies after comparing loaded sections, relocations and symbol CRCs.

The first successful radio request failed a supervisor assertion: this vendor
driver registers its wiphy before assigning its device parent, leaving the
PHY in the virtual tree. The network device's `wlan0/device` link identifies
the correct platform device. The failed original result is preserved alongside
separate interface/firmware evidence; the succeeding controller checks the
actual network-device link.

A detached WMT responder retained its control descriptor and reused registered
metadata for repeated firmware requests. In a bounded, GUI-stopped session,
the phone associated using the owner's saved profile, obtained a DHCP lease,
resolved DNS and completed HTTPS with certificate validation and an explicit
`wlan0` interface binding. A fresh controller health check passed afterward.
USB networking was not reconfigured. Credentials and network identifiers stay
in private captures. The session ended by stopping the supplicant and requesting
its mandatory reboot. GUI networking, indefinite healthy lifetime, DHCP renewal
and persistent network startup are separate unfinished milestones.

### Terminal and first playback probe, 2026-11-30

A RAM-only Foot 1.25.0 candidate now maps a native portrait Terminal window
through the real app drawer. Its first launch hit SIGXFSZ: Foot preallocates
a 512 MiB shared-memory pool, exceeding the shell's inherited 32 MiB file
limit. Setting `[tweak] max-shm-pool-size-mb=0` disables that oversized
scrolling optimization and uses actual-sized buffers without relaxing the
global limit. The corrected candidate mapped successfully. On 2026-12-01,
the owner confirmed touchscreen typing and return Home both work in Terminal.
History persistence and boot installation remain pending.
An earlier guard rejected a stale helper-size literal before starting the
supervisor; both metadata and digest gates now match the rebuilt helper.

The first zero-sample PCM0/DL1 test caused a kernel alignment fault during
`__arch_copy_from_user`, reached through `soc_rtdcom_copy_user` and
`__snd_pcm_lib_xfer`. The phone rebooted automatically into the installed
API5 image; the retained ramoops console captured the fault. No DMA-success
or cleanup claim is made, and this probe must not be repeated before the
kernel copy/mapping path is corrected. No mixer or amplifier firmware was
changed. This kernel omits `CONFIG_SND_VERBOSE_PROCFS`, so missing per-stream
ALSA proc status is expected; exclusive PCM open and exact-device descriptor
checks replace that optional status interface. Working audio remains pending.

### Installed persistent home and session lifetime, 2026-11-30

A new development boot image installs the unlimited healthy-session lifecycle
and a separate 1 GiB writable ext4 home volume. The immutable 2 GiB runtime,
API5 kernel, device tree, Qt runtime and keyboard inventory are unchanged.
The data image was initialized and fully read back before updating boot B;
boot readback and unchanged boot-control/GPT checks passed. Automatic startup
mounted the data volume and started the GUI and keyboard. A test file and a
real clock-format preference survived clean data unmount and a changed boot
ID. The temporary clock-format change was then restored.

Two native integration mismatches were corrected before image writes. Guard
and USB reporter forks can share a clock tick, so process roles are identified
from the pinned init's descriptor ownership and guardian sleep child, with
PID/starttime retained for signaling. Also, this kernel has `loop.max_part=7`:
`LOOP_CTL_GET_FREE` returns a loop index, while loop1 is device 7:8. Both the
installer and persistent-volume owner now obtain the actual device number from
sysfs. The corrected setup-only test passed before installation. The storage
owner checks the bounded loop, volume UUID, mount flags and home directory;
GUI namespaces receive only the home bind, without block-device handles.

This establishes persistent home state, not a fully installed distribution:
the system overlay remains in RAM and the generic K51 installer remains
unsupported. Stock Android still shares userdata and can corrupt these volumes.
Wi-Fi detection registration and ordinary unload passed separately. A later
WMT HW_INIT-only probe passed resource initialization for the declared MT6765
SoC, retained its module until a mandatory reboot, and recovered to the GUI
with persistent state intact. It did not start common WMT services, transfer
firmware or power the radio. Network connectivity and other phone services
remain unfinished.

### Userspace compatibility candidate, 2026-11-29

An isolated `4.19.127-k51-arm64-userspace1` build enables only
`CONFIG_DEVTMPFS` and `CONFIG_FHANDLE` relative to the booted candidate.
DEVTMPFS automount stays disabled; the development ramdisk still mounts its
explicit tmpfs `/dev` and protects all physical storage. The Image and its
matching display bridge compiled, with all 107 imported bridge symbol CRCs
matching. The boot image reproduced byte-for-byte and passed nine packaging
tests. It was subsequently written to slot B, readback-verified and booted.
Native checks confirmed devtmpfs availability, the file-handle interface,
unchanged framebuffer/input metadata and all 68 physical block devices
read-only. Board settings, ramdisk, DT,
load addresses and non-kernel boot components are unchanged.

A bounded native probe on the older candidate confirmed working pidfd calls,
but found no close_range, new mount API, file-handle syscall or statx mount
IDs. devtmpfs was absent and cgroup2 present. The two configuration changes
address only devtmpfs and file handles. Current
[systemd v262.2](https://github.com/systemd/systemd/tree/v262.2) requires newer
kernel interfaces: its path handling requires statx mount IDs and its file
descriptor cleanup uses close_range. Its kernel-version check alone logs a
warning, so changing the reported release would not solve these gaps.
The full Arch service stack remains unverified, despite the successful
native signed Arch glibc probe.

Private workspace evidence: `experiments/k51-kernel-userspace-r1`,
`experiments/k51-kms-bridge-r6`, `experiments/k51-userspace-boot-r1`,
`experiments/k51-systemd-compat-audit-r1`, and
`diagnostics/k51-kernel-api-live-20261129-r1`.

The upgrade session is `diagnostics/k51-userspace-upgrade-20261129-r1`.
Its fresh 43-region paired capture matched all non-control partitions from
the previous capture. Full boot control matched the previously reviewed
fallback-A state, rather than the intermediate retry-decrement state initially
expected by the independent reviewer. The reviewed transaction changed only
boot B and the 512-byte activation sector, verified both readbacks, and shut
down. The subsequent boot passed the API probe and metadata inspection.
The first metadata upload attempt still required the old kernel name in a
shared helper; the corrected successor binds every stage to userspace1.
The failure was reproduced offline before the successful live retry.
Physical touch remains unverified.

A separate `4.19.127-k51-arm64-api2` candidate now backports legacy statx
mount IDs and close_range, including CLOEXEC and UNSHARE. It uses an isolated
source copy and preserves the booted configuration. Source references are
the upstream statx change and pinned Linux 5.15 stable close_range helpers;
the vendor's full-table dup_fd replaces the newer table-copy optimization.
The full kernel compiled, both ARM ABI checks passed, and 15 instrumented
helper scenarios passed with address/undefined-behavior sanitizers. Changed
VFS objects passed W=1; the syscall-table W=1 failures also occur on the
unmodified baseline. No warning flags were changed. Packaging reproduced
exactly and passed nine tests. Its matching bridge compiled with 107 matching
imported symbol CRCs. The candidate has now been written to boot B,
readback-verified and booted. On 2026-11-30 its native syscall tests passed,
including mount IDs matching mountinfo, CLOEXEC and shared-table isolation.
Framebuffer/input metadata remained unchanged and all physical storage stayed
read-only. The first selftest incorrectly rejected a valid zero root mount ID;
the vendor allocator starts at zero. The corrected test retains exact
mountinfo equality and passed without a kernel change.

The API2 transaction captured all 43 regions twice and independently checked
the proposed image and activation sector. Protected non-control regions were
unchanged. Both boot B and activation-sector readbacks passed, followed by an
acknowledged shutdown. Private evidence is in
`diagnostics/k51-api2-upgrade-20261129-r1`.

The syscall integration test passed natively on the host. ARM64 emulation
reached the shared-table case but rejected CLONE_FILES without CLONE_VM;
the subsequent native K51 test passed that case. The new mount API and a complete
Arch/systemd boot are still out of scope for this candidate. Private evidence
is in `experiments/k51-kernel-api-backport-r1`, `experiments/k51-api2-boot-r1`
and `experiments/k51-api2-selftest-r1`.

A small signed Arch systemd 262.2 ELF bundle passed dependency-closure checks,
two emulated `--version` queries and both native version queries on API2.
A subsequent non-executing systemd-analyze service verification found another
missing syscall: raw faccessat2 returns ENOSYS, and the same Arch glibc returns
EINVAL for faccessat with AT_EMPTY_PATH. This prevents systemd from validating
an existing executable. A pathname-only check succeeds. The intentionally
missing executable is correctly rejected. No services or generators were run,
and PID1 was not replaced.

An isolated API3 candidate adds faccessat2 using pinned upstream stable
credential and lookup semantics, retaining the vendor inode_permission2 hook
and existing three-argument kernel callers. Native and compatibility syscall
numbers and flags pass compile-time ABI checks; 16 modeled control-flow and
credential-lifetime cases pass ASan/UBSan. The changed VFS object passes W=1.
The full kernel compiled and its boot image reproduced exactly, with nine
packaging tests passing. Its matching bridge passed 107 imported symbol
checks. Upgrade checks passed (one filename-only test fixture needed correction
and a targeted rerun). Native testing on `4.19.127-k51-arm64-api3` now passes
all 19 access checks, including child-only real/effective credential cases.
The API3 upgrade then captured all 43 regions twice, passed a separate proposal
review, verified the boot-B and activation-sector writes by readback, and
acknowledged shutdown. The new kernel booted and passed the inherited syscall
regressions, framebuffer/input metadata checks, signed systemd version queries,
and positive/negative service-definition verification. Protected non-control
partitions matched the previous capture. The session is
`diagnostics/k51-api3-upgrade-20261130-r1`.
Five namespace tests (mount, UTS, network, cgroup and PID) pass, including a
nested PID1 and unchanged parent namespaces. IPC namespaces are unavailable
because System V IPC and POSIX message queues are disabled. Those namespace
checks did not execute systemd or its services. Native receipts are under
`diagnostics/k51-api3-*-20261130-r1`,
`diagnostics/k51-systemd-verify-live-20261130-r2` and
`diagnostics/k51-namespace-live-20261130-r2`.

An isolated systemd PID1 test then exited before starting its proof service.
Private terminal capture identified EUNATCH from mount-point detection:
systemd requires `STATX_ATTR_MOUNT_ROOT`, which API3 does not advertise.
Four direct native statx calls confirm that missing attribute. Both trial
process trees and their exclusive cgroups were removed; the outer diagnostic
PID1 and storage checks stayed healthy. The first cgroup2 mount also exposes
the vendor kernel's previously hidden default hierarchy in `/proc/self/cgroup`;
the revised checker handles only that exact root-line transition.

API4 adds the exact mount-root attribute logic and constant from the same
pinned Linux stable 5.15 source. Its two-file patch passes checkpatch, W=1 for
`fs/stat.o`, and ARM64/AArch32 ABI checks. A 13-case reference test passes in
isolated host namespaces, covering bind files/directories, symlink following,
empty-path descriptors and unmounts. The full kernel compiled with unchanged
configuration; its boot image reproduced identically and passed nine packaging
tests. Its rebuilt display bridge passes 107 symbol CRC checks. All 17 upgrade
tests passed. A fresh 86-file paired capture and separate proposal review
passed; boot B and the one-attempt activation sector were written, verified
by readback, and followed by acknowledged shutdown. Work stopped at the
owner's request before first boot. After resuming, API4 passed the syscall,
19-case access, framebuffer/input metadata and 13-case mount-root gates.
Resume details are in `diagnostics/k51-api4-resume-20261130.json`; the
completed transaction is `diagnostics/k51-api4-upgrade-20261130-r1`.
Private build and failure evidence is in
`experiments/k51-kernel-mount-root-r1`, `experiments/k51-api4-boot-r1`,
`diagnostics/k51-systemd-pid1-live-20261130-r2` and
`diagnostics/k51-mount-root-inspect-20261130-r1`.

On API4, signed Arch systemd 262.2 now runs as isolated PID1 and successfully
starts its proof service. The first retry exposed a harness error: a plain
chroot root is not a mount root, so generator sandbox propagation changes
returned EINVAL. A private root bind mount fixes this; an isolated host test
reproduces both failure and success. Native r5 reached the proof target and
recorded the service exiting successfully. Its child processes and exclusive
cgroup were removed; the diagnostic PID1 and all 68 read-only physical blocks
remained healthy. This proves a minimal service manager, not a full OS boot.
Private evidence: `diagnostics/k51-systemd-pid1-live-20261130-r5`, with the
failure retained in r3/r4 and the corrected harness in
`experiments/k51-systemd-pid1-r5`.

A complete Arch base has now been updated through verified packages, stripped
of its generic kernel/firmware with pacman, and staged in RAM. Its package
database check and per-file verification passed; all thirteen core runtime
files from the minimal proof remain identical. A transfer ended with an SSH
packet error, but a fresh session confirmed the complete archive and exact
checksum before extraction.

The fuller service test exposed two harness dependencies: a writable private
PID-namespace proc mount is needed for service-local OOM scores, and D-Bus needs
journald's socket. Global proc controls remain separate read-only mounts.
After those corrections, packaged journald reached credential setup and failed
with `ENOSYS` from the new mount API (`243/CREDENTIALS`). This is a measured
kernel compatibility gap. D-Bus and journal round trips have not passed.
Every bounded test reaped its child PID1, removed its cgroup, and preserved the
healthy diagnostic parent and read-only physical storage.

An isolated userspace candidate is being prepared to use legacy read-only
ramfs mounts when `fsopen` is unavailable, retaining normal credential loading
and access controls. No credential imports have been disabled. Its legacy mount operations passed host and native API4 tests, including
read-only enforcement, intended-user reads, other-user denial, replacement
and failed-preparation cleanup. This candidate has not yet passed integrated
native systemd testing or become an installed package.
Private evidence: `experiments/k51-arch-rootfs-r1`,
`experiments/k51-arch-services-r1`, `experiments/k51-arch-services-r2`,
`experiments/k51-arch-journal-r1`,
`diagnostics/k51-arch-services-live-20261130-r1` through `r5`, and
`experiments/k51-systemd-legacy-creds-r1`. The current checkpoint is
`diagnostics/k51-stage2-state.json`; the earlier API4 resume file is superseded.

## Evidence and scope

The existing workspace's captured `tools/kernel/baseline.config` selects
`CONFIG_ARM=y`, `CONFIG_MACH_MT6765=y`, and the
`muse6762_dh30x_r` project. Its stock device tree describes Cortex-A53 CPUs
using PSCI. The vendor source includes an ARM64 MT6762 reference configuration
and ARM64 `MACH_MT6765` support. Those are reasons to attempt a compile, not
evidence that the installed LG bootloader can start an ARM64 Image.

The stock boot header's `bootopt=64S3,32N2,32N2` records the current boot
configuration. Changing it is not a verified way to change execution state.
No bootloader, secure firmware, boot command line, or partition is changed
by this experiment. A later offline DT experiment below changes only the
PMU binding in an isolated copy of the backed-up base tree.

## Inputs and isolation

- Kernel source: `Jaguarfrr/android_kernel_lge_mdh40lm`, commit
  `b193d91e064bc5f883947ac12781cad67fe7e699`, copied from the workspace's
  source into `tools/kernel/k51-arm64-source` for isolated ARM64 fixes.
  The existing ARM32 compressed-kernel Makefile correction remains in place;
  it is unrelated to the ARM64 Image target. The builder records the hash of
  the tracked source diff. Exact Metro firmware provenance is unverified.
- Baseline: the captured K51 configuration, not another LG device's config.
- Architecture reference: the same source tree's
  `arch/arm64/configs/muse6762_64_hdk_r_defconfig`.
- Compiler: existing AOSP `clang-r383902` (Clang 11).
- AArch64 binutils: official AOSP
  `platform/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9`,
  `android11-release`, revision `606f80986096476912e04e5c2913685a8f2c3b65`.
- ARM32 binutils: the existing AOSP ARM toolchain, for compatibility code.

The source and baseline are read-only inputs. All build products, logs,
configuration changes, and provenance go to the explicitly supplied output
directory. Existing directories without the builder's marker are refused.
The tools are unpacked inside the workspace; nothing is installed on the host.

From the Omamobile checkout in this workspace:

```sh
tools/k51/build-arm64-candidate \
  --kernel-dir ../tools/kernel/k51-arm64-source \
  --kernel-out ../tools/kernel/out/k51-arm64 \
  --baseline ../tools/kernel/baseline.config \
  --clang-dir ../tools/kernel/toolchains/clang-r383902 \
  --binutils-dir ../tools/kernel/toolchains/k51-aarch64-linux-android-4.9 \
  --arm-binutils-dir ../tools/kernel/toolchains/arm-linux-androideabi-4.9 \
  --host-tools-dir ../tools/kernel/host/install \
  --jobs 8
```

Add `--configure-only` for configuration validation without compiling. Add
`--extra-warnings` for `W=1`; its log is separate from the ordinary vendor
build. Run only one invocation against an output directory at a time.

`candidate.seed.config` records the input; `.config` records Kconfig's resolved
choices; `config-delta.json` records every difference from the captured
baseline; `provenance.json` records hashes, tool versions, and commands.
It also records hashes of the two SAR firmware files previously recovered
from this owner's stock boot image. Those files and the resulting kernel
remain local artifacts.

The isolated source has three ARM64 compatibility changes, retained in
[kernel-patches/](kernel-patches/README.md) so the source fixes can be replayed.
The first is `kernel-patches/k51-arm64-atmf04-vfs.patch`.
The SAR driver's calibration-result file writer used `sys_open`, `sys_write`,
and `sys_close` directly, which are unavailable with the ARM64 syscall wrapper.
The patch uses `filp_open`, `kernel_write`, and `filp_close`, preserving the
five-byte `pass`/`fail` record and file-open flags while checking errors. It
also removes the manual `set_fs` handling, which was not restored on the old
open-failure path. The shared source and captured ARM32 baseline are untouched.

The second is `kernel-patches/k51-arm64-touch-spi-stack.patch`. The
shared LG touch SPI helper's array of 15 transfer descriptors grows its ARM64
stack frame to 1648 bytes, beyond the captured K51's 1500-byte limit. It now
uses checked heap allocation, freed on buffer errors and after synchronous
transfer completion. The limit, message bounds, and transfer contents are
unchanged. The ARM64 reference configuration raises the limit to 2800, but
this experiment retains the captured K51 limit.

The third is `kernel-patches/k51-arm64-hi1336-vfs.patch`. The K51 HI1336
camera calibration-file reader also used direct `sys_open/read/close` calls.
It now uses `filp_open`, `kernel_read`, and `filp_close`. A failed or short
read of the requested 1404-byte record returns false; the old code incorrectly
treated a negative read result as success. The on-phone calibration path is
unchanged and has not been exercised.

Independent review confirmed all three host harnesses match the patched
functions and all 16 cases pass. The camera wrapper copies 1382 bytes although
the file reader requests 1404. Requiring a complete 1404-byte file therefore
tightens compatibility with shorter override files. No active call to
`read_hi1336_eeprom` was found in this board's sources beyond its declaration
and definition. Validate the intended file format before enabling that override;
the host tests do not establish camera calibration compatibility.

## Configuration policy

Keep the K51 peripheral choices and project name. In particular, the project
name selects camera and other board source directories. Do not substitute
the ARM64 `dh40` configuration: it selects different panels and touch hardware.

The builder takes the reference's explicit ARM64 crypto choices, enables
ARM64 with 4 KiB pages and 32-bit userspace compatibility, and lets ARM64
Kconfig resolve architecture dependencies. It refuses changes to the checked
LG, panel, sensor-selection, regulator, charger, GPU-version, and battery
protection settings. The complete delta still needs review before any boot.

ARM64 Kconfig selects `MTK_LM_MODE`, `MTK_AVB20_SUPPORT`,
`MTK_SECURITY_SW_SUPPORT`, and `MTK_DEVAPC`, which were off in the captured
ARM32 configuration. These are recorded architecture/SoC differences, not
claims of equivalent runtime behavior.

There is also a pre-existing GPU version discrepancy in this source:
`drivers/gpu/mediatek/gpu_rgx/Makefile` hardcodes `m1.13ED5776728` for `doma`,
ignoring the `m1.11ED5425693` part of `CONFIG_MTK_GPU_VERSION`. Both the
existing ARM32 build and this candidate select that same Makefile path.
Preserving the configuration therefore does not establish compatibility
with the phone's proprietary graphics libraries.

## Validation record

- ARM64 `olddefconfig` completed; the protected K51 options were retained.
- The normal-profile build completed after the three isolated fixes. `file`
  identifies `arch/arm64/boot/Image` as a little-endian ARM64 Linux Image with
  4 KiB pages, and `vmlinux` as an AArch64 ELF64 executable. The Image is
  28,516,368 bytes; SHA256:
  `687426057b56796417990aba31cdbe6ed971e43dd57af1764f99a6008b91c714`.
  Vendor warnings and 14 section mismatches remain. Compilation does not
  establish runtime correctness, bootloader compatibility, or driver support.
- The initial `W=1` build failed on unchanged source: missing prototypes in
  `init/calibrate.c`, `init/main.c`, and ARM64 exception/interrupt code, plus
  an unused `iommu_dma_ops` constant. The vendor tree globally adds `-Werror`.
  The failure is preserved in `build-w1.log`; no warning suppression was added.
- The normal vendor warning profile is tested separately. Its result is in
  `provenance.json` and `build.log`; a normal compile cannot make the failed
  `W=1` check pass.
- The first normal-profile attempt failed on the SAR driver's direct syscall
  calls. `build-before-sar-fix.log` preserves that result. The isolated VFS
  patch passes `scripts/checkpatch.pl --no-signoff --strict` with zero errors,
  warnings, or checks. Its runtime behavior has not been tested on the phone.
- A host harness compiled with `gcc -Wall -Werror` exercises the exact patched
  writer with VFS stubs: pass/fail records, open failure, short write, and
  write failure all pass. This checks data/error handling, not kernel VFS or
  hardware behavior. The harness is saved in the isolated output directory.
- The next normal-profile attempt reached the touch SPI stack error,
  preserved in `build-before-touch-fix.log`. The isolated heap-allocation
  patch passes strict checkpatch. Six host cases check count rejection,
  allocation failure, oversized buffer cleanup, transfer contents, SPI error
  propagation, and an empty transfer. All pass; these are allocator/SPI stubs,
  not on-phone tests.
- The following attempt reached the HI1336 direct-syscall error, preserved in
  `build-before-camera-fix.log`. That patch passes strict checkpatch; five host
  VFS-stub cases pass (full, short, negative, empty read, and failed open).
- Targeted `W=1` compilation passes for the changed SAR and touch SPI objects.
  A direct camera-object make target loses its ancestor Makefile include
  paths, so its recorded successful compile command was replayed with the
  exact additional W=1 flags in their original order. Four pre-existing
  missing-prototype errors remain. Replaying against the unmodified camera
  source shows the same four errors plus the three fixed syscall errors.
  No new diagnostics were introduced by that patch. The isolated
  `check-w1/` directory and `check-w1*.log` files retain this evidence.
- Five output-isolation regression tests pass:
  `python3 tests/k51-arm64-builder.py`.
- The separate DT experiment below validates property preservation and stock
  overlay application. It does not provide schema or on-phone DT validation.

## Stock DT reconciliation

The fresh pre-port `first/boot_a.bin` backup contains a version-2 Android boot
header. Its DT section starts at byte 19,873,792, is 111,776 bytes long, and
specifies address `0x47880000`. It exactly matches the earlier stock extraction.
The inner FDT begins 64 bytes into that section and is 111,712 bytes, SHA256
`db31e656137581e568012ff716c15be47fcf6cdd746153d040f4cbf351fe2ccf`.
The 64-byte outer prefix must not be mistaken for the FDT header.

The base tree has 599 nodes and 2878 properties. It already describes Cortex-A53
CPUs using PSCI 1.0 through SMC, an ARMv8 timer, and GICv3. Its root and
reserved-memory nodes already use two address and size cells; converting every
address merely because the kernel becomes ARM64 would be incorrect. The one
identified architecture binding mismatch is `/pmu/compatible`, currently
`arm,cortex-a7-pmu`. The ARM64 driver matches `arm,armv8-pmuv3`
(`arch/arm64/kernel/perf_event.c:1257`), also used in the same-SoC ARM64 DTS.
Changing that binding is justified for PMU support; it does not enable ARM64
bootloader entry.

An isolated copy changes only that property. The local artifact is
`tools/kernel/out/k51-arm64/dt-evidence/base-pmuv3-candidate.dtb`, 111,704 bytes,
SHA256 `83b3c192a3da2e30c0c89bdf82f01821a1d72eafcd9c19946def4be854a397fb`.
Parsing both FDTs confirms every other property, node order, boot CPU ID, and
reservation-map entry is preserved. Both reservation maps are empty; the
reserved-memory **nodes** are still present. This is a base-tree experiment,
not a replacement boot DT or an image to flash.

The stock DTBO tables contain six entries: index/revision pairs `0/0`, `1/5`,
`2/6`, `3/2`, `4/3`, and `5/4`. All six payloads, and the complete 417,696-byte
table, match between the fresh A/B backups. Whole-partition hashes differ
outside that table. Each overlay was applied independently to both the stock
base and the candidate using the source tree's libfdt. All twelve applications
succeeded, and each corresponding pair differs only in the PMU compatible
property. This preserves the board's panel, touch, PMIC, camera, pinctrl,
charger, and other overlay properties without selecting an unverified revision.
It does not prove LK uses the same overlay procedure or revision.

Every tested overlay adds these fixed reservations, which a base-only DT
would omit:

| Reservation | Address | Size |
| --- | --- | --- |
| Shared-memory backup | `0x54650000` | `0x12000` |
| ATF backup | `0x54662000` | `0x50000` |
| ATF log backup | `0x546b2000` | `0x40000` |
| Preloader | `0x54800000` | `0x100000` |
| LK | `0x56000000` | `0x400000` |

The base also retains dynamically placed no-map pools: SSPM `0x510000`, SCP
`0x300000`, connectivity `0x400000`, and Wi-Fi `0x300000`, including their exact
alignment and allocation ranges. The base memory node describes only
`0x40000000..0x60000000` (512 MiB). These files are pre-runtime trees; the final
RAM description, framebuffer, secure/modem exclusions, and any other firmware
fixups still need comparison with the stock **runtime** tree. A baked-in base
or even an offline merged overlay cannot substitute for those fixups.

Do not import the ARM64 reference's extra 256 MiB SSMR CMA region or ION
carveout at `0xc0000000`, remove K51's `lcm_gpio`, or change camera supplies to
match the HDK. The candidate has secure-video and ION-carveout support disabled,
and no evidence establishes those reference reservations for this phone.

Reproduction and all firmware-derived artifacts remain outside this repository
in `tools/kernel/out/k51-arm64/dt-evidence/`. `inspect.py` re-extracts the fresh
stock DT, makes the one-property copy, checks every property, and checks all
six overlays. `report.json` records hashes, parsed headers, reservation data,
and results; `run.log` records its output. Run the local `reproduce.sh` with
Bash from the workspace root to rebuild the helper and repeat these checks.
The source-based `apply-overlay.c`
helper was compiled with `gcc -Wall -Wextra -Werror` against libfdt headers,
then linked with the source tree's libfdt using `gcc -Wall`. Unmodified libfdt
has two const-qualifier warnings on this host; its stricter combined compile
also reports existing signedness warnings. No library source was changed.
The new helper compiles cleanly. DTC reports 364 vendor-tree warnings; a stock
roundtrip produces identical diagnostics after normalizing the input filename.
No schema validation tools are installed. None of these checks proves hardware
behavior.

## ARM64 entry evidence and remaining configuration risks

The fresh LK A/B backups have different hashes but contain the same targeted
strings at the same file offsets: `64 bit kernel can't boot at 0x%08x` at
`0xacf7c`, `lk finished --> jump to linux kernel %s` at `0xadc00`, and `bootopt=`
at `0xb7ce8`. Three earlier strings describe AArch64-to-AArch32 transitions.
These are evidence of compiled architecture-related handling, not proof of a
reachable ARM64 launch path, its address checks, or the required command-line
syntax. The targeted string evidence and hashes are in `report.json`.
No matching LK or ATF source implementation was located in the inspected
workspace sources, and no ATF entry trace or firmware-side PSCI64 behavior has
been verified. Existing stock ARM32 execution and a PSCI node establish neither.

Both LK binaries also contain `fastboot_init` at `0xae7f4`, `getvar:` at
`0xaeb08`, `current-slot` at `0xaeb74`, `download:` at `0xaed4c`, `set_active:`
at `0xaee34`, `reboot-bootloader` at `0xaec6c`, and `reboot-fastboot` at
`0xaec90`, plus slot retry/success/unbootable variable names. A message at
`0x86c48` refers to "fastboot boot"; standalone `boot` strings occur elsewhere
but not in the adjacent command-string block and may name partitions.
These strings supported investigating a native fastboot route after recovery
was known. Strings alone do not prove a reachable entry gesture, registration, USB
enumeration, unlock permission, or temporary `fastboot boot` support. Confirm
those with an attended read-only probe before choosing any slot-writing route.
The later static control-flow check in `BRINGUP-M1.md` establishes command
registration and header parsing, while entry and execution remain untested.

The candidate Image header specifies text offset `0x80000`, runtime image size
38,010,880 bytes, little-endian 4 KiB pages, and placement flag bit 3. The raw
file is smaller than that runtime reservation. The source's
`Documentation/arm64/booting.txt` requires entry at the Image start, placed
`text_offset` bytes above a 2 MiB aligned RAM base, with that runtime size free.
Stock header address `0x40008000` fails this placement rule if used literally.
`0x40080000` would satisfy alignment for a `0x40000000` base, but is only an
arithmetic example until actual LK loading and all runtime reservations are
verified. Copying the ARM32 boot header around the ARM64 Image is insufficient.

The same boot protocol requires AArch64 nonsecure EL1 or EL2 entry, MMU off,
masked interrupts, correct cache/timer/GIC state, and the final DT address in
`x0` with `x1..x3` zero. The DT must be 8-byte aligned and at most 2 MiB.
ARM64 has no built-in gzip decompressor. Kernel PSCI code also changes CPU_ON
and other address-bearing calls to SMC64 under `CONFIG_64BIT`
(`drivers/firmware/psci.c:42` and `:566`). Installed secure firmware must support
that path for secondary CPUs; merely changing `bootopt` proves none of it.

Configuration differences also remain runtime gates:

- MT6765 ARM64 Kconfig selects large-memory mode, the legacy DEVAPC driver,
  security software, and AVB2 support. DEVAPC can change access-violation
  handling; security and AVB code depend on the boot chain's conventions.
- Large-memory mode changes USB transfer allocations to DMA-constrained
  memory in paths such as `drivers/usb/gadget/function/u_ether.c:639`.
  Generic IOMMU DMA, SWIOTLB, DMA32, and 64-bit physical/DMA address types also
  differ from the baseline. The actual MediaTek M4U selection is retained;
  this is not validation of every proprietary driver's DMA width or ioctl ABI.
- The wider kernel keeps 32-bit userspace compatibility, but private vendor
  ioctls and Trustonic/RGX userspace interfaces need separate validation.
  Peripheral option preservation is a useful guard, not complete ABI proof.

The immediate hardware milestone remains the stock ARMv7 kernel with the RAM
diagnostic initramfs, following `BRINGUP-M1.md`. It can validate recovery and
the read-only USB report. The current report does not export the full runtime
tree; add a bounded private capture after that first boot succeeds, before
an ARM64 entry experiment is designed. No
ARM64 boot image has been packed or used by this offline work.

## Next gates

1. Completed offline: normal-profile compile and ARM64 Image-header check.
   On subsequent builds, stop on a compiler/linker error or protected board
   option changing. Rollback: discard the isolated output; the stock build
   is unaffected. Risk: host disk/CPU use only.
2. Establish the exact bootloader's temporary-boot and ARM64 entry behavior,
   and a confirmed stock recovery route. This needs the device and an attended
   runbook. No candidate boot is authorized by compilation alone.
3. Complete the DT reconciliation above with the actual selected board revision
   and firmware's final runtime tree, including RAM and reserved-memory fixups.
   The isolated PMUv3 copy and all six overlay checks are complete; the final
   boot DT is not established. Do not flash the ARM64 reference tree.
4. After a separately reviewed boot experiment succeeds, assess Linux
   userspace and graphics. Stock graphics use vendor MediaTek framebuffer and
   PowerVR RGX; an ARM64 kernel alone does not provide a Hyprland KMS/Mesa path.


## Live runtime reconciliation and resident loader (2026-11-27)

The second stock-kernel diagnostic now returns its live FDT and memory report
over a fixed-command USB interface. The captured tree describes 3 GiB of DRAM
starting at `0x40000000`. The running kernel's first usable RAM span includes
`0x40000000..0x47c80000`, covering the candidate kernel's required runtime
extent `0x40080000..0x424c0000` and the loader's tags allocation. The recorded
board overlay index is 1; overlays 1, 2, 4 and 5 are semantically identical
for the extracted stock base. Runtime firmware fixups remain distinct from
those static board overlays.

Static analysis of both resident LK copies traces the third `bootopt` field
to the same architecture selector used for allocation, decompression and
secure handoff. Its 64-bit path invokes gzip inflation, so the candidate must
supply `gzip(Image)`, with kernel address `0x40080000`, tags `0x47880000`,
ramdisk `0x51b00000`, and `bootopt=64S3,32N2,64N2`. Keep Android boot header v2
and an explicit DT section. LK requests the secure-monitor handoff; the actual
AArch64 entry state and PSCI calls remain untested.

This layout also follows the upstream [AArch64 boot requirements](https://www.kernel.org/doc/html/latest/arch/arm64/booting.html):
the Image sits at its header's text offset above a 2 MiB-aligned base, with
its complete runtime extent available. The bootloader performs decompression.
The live ARMv7 memory map does not prove that the future ARM64 allocator and
secure handoff will succeed.

The first ARM64 DT candidate uses the unmerged stock base with only its PMU
compatible changed as described above. Stock `dtbo_b` and normal loader
fixups supply board and runtime data. Replaying the captured live FDT would
carry stale allocation and boot-specific properties; preapplying the board
overlay would duplicate the loader's normal overlay step.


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

### Isolated Arch service integration, 2026-11-30

The complete updated Arch ARM base now passes a bounded native systemd proof
on API4: D-Bus ListNames, journal write/sync/read, and an unprivileged service
receiving a read-only credential. The test deliberately makes its private
runtime mount shared to exercise normal service propagation. A scoped systemd
262.2 source candidate supplies a legacy ramfs credential mount only when
fsopen returns ENOSYS; acquisition, limits, permissions and errors remain
intact. A private staging parent avoids MS_MOVE failure under shared mounts.
Host and native models verify replacement, failed-preparation preservation,
read-only enforcement and peer-namespace cleanup.

The first combined run exposed the harness's 512 KiB file-size limit:
[dbus-broker v37](https://github.com/bus1/dbus-broker/blob/v37/src/util/log.c)
allocates a 2 MiB journal memfd. A D-Bus-only 4 MiB limit resolved SIGXFSZ.
No logging or credential feature was disabled. All child processes and the
exclusive cgroup were removed; diagnostic PID1 remained healthy and all
physical storage stayed read-only. Evidence: private
`experiments/k51-systemd-legacy-creds-r2`, `experiments/k51-arch-dbus-limits-r1`,
and `diagnostics/k51-arch-services-live-20261130-r8/receipt.json`.

This validates core services in an isolated RAM root. It does not establish
a full or persistent OS boot, GUI integration, physical touch, or credential
refresh across namespaces. The candidate is not a release systemd package.

### Native graphical runtime, 2026-11-30

On API4, Qt 6.12.1's software renderer produced a 720×1560 offscreen PNG
identical to the ARM64 reference, including its opaque background and text.
This used the version-matched `qml` executable and a checked standalone
runtime. The signed Quickshell binary was built against Qt 6.12.0 and reports
a private-ABI mismatch with installed Qt 6.12.1, so it was not run on the
phone. A rebuild from the exact package source against Qt 6.12.1 is pending.

Fresh API4 bridge9 loading, allocation and GBM/PRIME pixel validation passed.
The unchanged musl Hyprland baseline then presented its bounded diagnostic
client at 720×1560. It recorded 293 compositor copies and two client buffers;
the owner confirmed the screen was visible. All child processes were reaped,
the bridge drained and unloaded, saved framebuffer pixels verified and PAN
submitted, and recovery canceled over a fresh link. Physical storage stayed
read-only. Evidence: private `diagnostics/k51-qt-offscreen-live-20261130-r1`,
`diagnostics/k51-kms-load-live-20261130-r12`,
`diagnostics/k51-gbm-live-20261130-r15`, and
`diagnostics/k51-hyprland-live-20261130-r6`.

The owner reported no tap response and the client recorded no touch events.
Read-only inspection found the kernel's expected touchscreen capabilities,
but this boot lacked its `/dev/input/event4` node and eudev classification.
The previously qualified RAM-only node/classification setup was restored;
metadata and exact compositor libudev classification checks passed. An attended
read-only event test then captured 34 events containing a complete finger
contact and release (`diagnostics/k51-api4-touch-observe-live-20261130-r1`).
Physical touchscreen events were verified at this stage; end-to-end GUI
delivery was subsequently verified by the corrected Qt test below. The actual
Omamobile shell and a persistent graphical OS remain unproven.

The first Qt-on-Wayland attempt stopped before launching Qt or copying any
frames. Relocating the supervisor changed libseat's socket path, but the
frozen seatd daemon has its original socket path compiled in. The resulting
seat connection failure caused compositor startup to abort. Recovery returned
the phone to stock slot A. A targeted test with the actual ARM64 seatd binary
reproduced the mismatch and verified its correct socket and clean exit.
Lifecycle7/restore8/controller8 pin that socket independently of runtime
location. Their corrected native test passed on the next development boot.
The Qt client rendered 51 frames with 325 compositor copies during its window,
and received nine touch contacts and nine releases. The owner confirmed that
the page was visible and responded to taps. Cleanup verified saved pixels,
unloaded the bridge and canceled recovery. Physical storage stayed read-only.
Evidence: private `diagnostics/k51-hyprland-live-20261130-r8/receipt.json` and
`user-observation.json`. This proves Qt/Wayland rendering and physical touch
on the K51; it does not yet prove the actual Omamobile shell or persistent OS.


The exact Quickshell package source was rebuilt against Qt 6.12.1. Compatibility,
module imports and software rendering passed; its standalone prefix requires no
changes to the existing Qt runtime. The first actual-shell attempt loaded the
real QML configuration and produced compositor frames, but the owner saw only a
blue background and a grey bar, so the Omamobile home screen is not verified.
The ownership observer also relied on `/proc/<pid>/task/<pid>/children`, absent
from this kernel. Separately, a byte-truncated USB debug line triggered a false
kernel-fault match in the log sampler. The guard completed an orderly failed
attempt, restored pixels and unloaded the bridge. A fresh connection verified
cleanup and canceled recovery; the phone did not reboot. Original failed
receipt and subsequent recovery evidence are kept separately under private
`diagnostics/k51-hyprland-live-20261130-r9`. Targeted fixes are in preparation.


A diagnostic successor confirmed that the real user profile selects
`omamobile.bar`, while the full shell's registry remains at zero plugins with
`scanning=true` at 8, 16 and 24 seconds. The fallback bar remains visible.
Separate native probes inside the same isolated root successfully read the
profile, execute Bash, discover all 53 registered plugins including the three
mobile plugins, and reap their processes. The cause is therefore still being
traced in full-shell startup; no speculative Qt or kernel workaround was made.

The second shell attempt also exposed a genuine vendor IPv6 namespace cleanup
leak. Its `net/optr` registration header was not retained or unregistered.
The reviewed fix is now available as
`kernel-patches/k51-arm64-netns-optr-lifetime.patch`; targeted lifetime tests and
the affected-object W=1 build pass. During the API4 attempt, the display guard
restored pixels and unloaded the module, but recovery remained armed after the
kernel warning and returned the phone to stock Android. The isolated API5
kernel/bridge rebuild and deterministic boot packaging passed; the new image
has been flashed and read back successfully. Native API5 verification
subsequently completed four namespace lifecycles,
including two overlapping namespaces, with all children reaped. The complete
before log was an exact prefix of the after log, with no new fault or
`retire_sysctl_set` warning. Existing GIC and command-queue boot traces and
taint512 were retained separately; the strict all-log check remains recorded
as failed while the targeted cleanup regression passed. Evidence is private
`diagnostics/k51-api5-netns-native-live-20261130-r1/regression-analysis.json`.

The API5 shell11 attempt completed without another namespace-cleanup warning.
It restored pixels, unloaded the bridge and canceled recovery. Its scanner
produced the complete plugin list, then remained a zombie along with other
helpers: Quickshell did not receive their completion notifications. The parent
had no SIGCHLD handler at the captured checkpoints. A subsequent native
offscreen probe successfully completed delayed processes both before and after
`execDetached`, with the SIGCHLD handler retained and every child reaped. This
rules out a reset after an ordinary process has already initialized Qt.
A reversed-order native probe then reproduced the fault: detached launch first,
followed by two delayed ordinary processes, yielded complete stdout but neither
completion callback and no SIGCHLD handler in the parent. Qt 6.12.1's detached
launch uses an intermediate `vfork` child. On this kernel's forkfd fallback,
initialization in that child changes the shared one-time initialization state
without installing the signal handler in the parent. A scoped Quickshell fix
to use ordinary fork for both detached entry points passed the same native
ordering regression for each entry point, including both completion callbacks
and complete child cleanup. The patch
and build revision are recorded in `userspace-patches/`. Private evidence is in
`diagnostics/k51-hyprland-live-20261130-r11` and
`diagnostics/k51-sigchld-native-live-20261130-r1`, `-r2` and `-r3`.

The corrected shell12 run discovered all 53 plugins and reported the real
mobile bar, home and launcher Ready at all three checkpoints. Its guard exited
successfully, restored pixels and unloaded the bridge. Host layer validation
rejected the launcher's normal mapped surface and the early startup cover;
the saved snapshots were taken when the mobile surfaces first appeared, so
they do not prove the cover had disappeared later. A fresh connection verified
cleanup and canceled recovery. The original failed receipt and separate
recovery summary remain in `diagnostics/k51-hyprland-live-20261130-r12`.
Shell13 subsequently passed with a separate late-window capture: all four
owned mobile surfaces had the expected portrait geometry and the overlay
startup cover was absent. It recorded 134 compositor copies during the shell
session and completed child cleanup, pixel restoration, module unloading and
fresh-link recovery cancellation. Evidence is private
`diagnostics/k51-hyprland-live-20261130-r13/receipt.json`. The owner missed the
short test. Shell14 repeated it for 60 seconds and also passed; the owner
confirmed: "Yes, home and app drawer work." This verifies actual-shell visual
output and drawer touch interaction. Cleanup restored pixels, unloaded the
bridge and canceled recovery. Evidence and the observation are private
`diagnostics/k51-hyprland-live-20261130-r14`. Persistent OS boot and integrated
phone services remain unverified; the next step combines this GUI with the
already tested Arch services and real D-Bus connections in a bounded RAM root.

The combined systemd session subsequently ran the real GUI with working
system and session D-Bus connections. Captured evidence includes service
ownership, both bus calls from the restricted inner namespace, 131 compositor
copies, late unobscured mobile layers, PID1 reaping, cgroup removal and verified
display restoration. The external session checker incorrectly counted a
cgroup setup message as a duplicate cleanup result. Its original receipt
remains failed; the fallback timer expired before cancellation and returned
the phone to stock Android, losing the RAM root. A separate actual-log
reanalysis records the successful subsystem results and that consequence:
`diagnostics/k51-hyprland-live-20261130-r15/offline-reanalysis-r1/analysis.json`.
The successor narrows the check to the actual removal marker and passes
regressions using this capture, including conflicting/duplicate removal cases.
This proves the bounded combined session, not persistent boot or hardware
phone services.
