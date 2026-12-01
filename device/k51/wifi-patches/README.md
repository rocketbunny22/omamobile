<!-- SPDX-License-Identifier: MIT -->
# K51 WMT hardware-initialization diagnostic

`k51-wmt-hw-init-only.patch` is the source change used for the native K51
HW_INIT-only test on the API5 vendor kernel. The test completed hardware
initialization and a subsequent status query. Independent recovery checks after
the mandatory reboot confirmed the candidate was absent and the GUI, keyboard
and persistent state recovered. It establishes
this limited initialization path, **not working Wi-Fi**: scanning, association,
firmware-command servicing and network traffic remain unimplemented here.

The patch applies to
[Motorola's MediaTek connectivity-common source](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-connectivity-common/tree/7d4b50bdd13a6f0e9642864c1b9c0a22e02141a2)
at exact commit `7d4b50bdd13a6f0e9642864c1b9c0a22e02141a2`. Its three affected
files retain their MediaTek copyright notices and GPL version 2 license; this
patch is GPL-2.0-only. No firmware, calibration data or compiled artifacts are
included.

## Diagnostic boundary

Only `CONNSYS_SOC_HW_INIT` and `GET_SOC_CHIP_ID`, with scalar argument zero, are
accepted. The hardware-init call precedes the chip query; that query returns the
driver's compiled platform value rather than independently identifying silicon.
Common-stack initialization, radio/power requests and cleanup ioctls are refused.
Do not combine this candidate with the Wi-Fi adaptor or gen4m modules.

The probe checks its platform resources and the existing 4 MiB reserved CONSYS
region, then performs the OEM EMI clear, MPU setup and address remapping. Those
are RAM/MMIO changes. This path does not request regulator/clock enable,
CONSYS reset/power-on or firmware upload. The patch removes thermal, logging,
PM and work callbacks that could enter an uninitialized WMT library.

A mutex permits one HW_INIT attempt. Before that attempt the module takes a
permanent reference; success and failure both retain it. The platform probe is
synchronous, deferred retry is disabled and sysfs bind/unbind is suppressed.
**Reboot is required after every attempt, including failure.** Do not force
unload, unbind or retry. The read-only `k51_hw_init_state` is 0 before an attempt,
1 while attempted, 2 after successful binding, or a negative terminal errno.
This containment does not make arbitrary MMIO access or a stalled driver safe.

## Source and build prerequisites

Use the API5 kernel source/configuration and matching completed build output
from [ARM64-PLAN.md](../ARM64-PLAN.md) and
[kernel-patches](../kernel-patches/README.md): vendor kernel
`Jaguarfrr/android_kernel_lge_mdh40lm` commit
`b193d91e064bc5f883947ac12781cad67fe7e699`, plus the documented K51 patches.
Keep its generated headers, `.config` and `Module.symvers` together. The module
uses symbol versioning; `modules_prepare` alone does not supply matching symbol
CRCs. Preserve the board's API5 device tree and reserved-memory layout.

Use a separate workspace, with the pinned common checkout under
`vendor/mediatek/kernel_modules/connectivity/common`, the API5 source at
`kernel-source`, and an isolated copy of its completed output at `kernel-out`.
Set `WMT_WORK` to that workspace and `PATCH_DIR` to this directory. Apply from
the common source root:

```sh
COMMON_SOURCE="$WMT_WORK/vendor/mediatek/kernel_modules/connectivity/common"
git -C "$COMMON_SOURCE" apply --check "$PATCH_DIR/k51-wmt-hw-init-only.patch"
git -C "$COMMON_SOURCE" apply "$PATCH_DIR/k51-wmt-hw-init-only.patch"
```

Put the documented Clang `r383902`, Android AArch64 GCC 4.9 and ARM compatibility
GCC 4.9 toolchains on `PATH`, together with the existing host build tools. The
ordinary tested vendor-module build uses:

```sh
make -C "$WMT_WORK/kernel-source" O="$WMT_WORK/kernel-out" \
  M="$COMMON_SOURCE" ARCH=arm64 CC=clang LD=ld.lld \
  CLANG_TRIPLE=aarch64-linux-gnu- CROSS_COMPILE=aarch64-linux-android- \
  CROSS_COMPILE_COMPAT=arm-linux-androideabi- HOSTCC=gcc HOSTCXX=g++ \
  LOCALVERSION=-k51-arm64-api5 TOP="$WMT_WORK" ANDROID_BUILD_TOP="$WMT_WORK" \
  KERNEL_DIR_PATH=kernel-source MTK_PLATFORM=mt6765 \
  TARGET_BOARD_PLATFORM_WMT=mt6765 MTK_PROJECT=muse6762_dh30x_r \
  TARGET_BUILD_VARIANT=user CONFIG_MTK_COMBO_WIFI_HIF=axi \
  MTK_COMBO_CHIP=CONNAC WLAN_CHIP_ID=6765 MTK_ANDROID_WMT=y \
  MTK_ANDROID_EMI=y WIFI_IP_SET=1 MTK_WLAN_SERVICE=yes -j8 modules
```

The output is `wmt_drv.ko`. Verify its AArch64 ELF type, API5 vermagic and every
imported symbol CRC against the running kernel before considering a hardware
probe. Strict `W=1` fails unchanged OEM missing-prototype warnings under Werror;
no warning suppression was added. This is not a clean W=1 claim or a standalone
kernel/rootfs build recipe.

## Evidence and remaining work

The public patch applies cleanly to the pinned original source and reproduces
the three actually tested candidate files byte-for-byte. The existing candidate
passed ordinary compilation, imported-symbol checks, checkpatch and focused
init/probe/ioctl failure-state tests. Publication preparation rechecked patch
application and source equality without rebuilding or replaying those suites.

Hardware use still needs the project's attended recovery workflow: exact
kernel/module/resource checks, independent diagnostics, captured kernel logs and
a reboot fallback prepared before insertion. A successful status is not an
unload authorization; verify recovery independently after reboot. This directory
does not include the private staging/control workflow or enable autoload.
