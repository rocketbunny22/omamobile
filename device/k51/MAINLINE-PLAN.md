<!-- SPDX-License-Identifier: MIT -->
# K51 mainline dependency survey

Status: source survey, 2026-11-25. No mainline K51 kernel or board tree has
been built or booted. The compiled ARM64 vendor kernel in
[ARM64-PLAN.md](ARM64-PLAN.md) is a separate bring-up experiment.

## Checked upstream baseline

The following observations were checked against upstream Linux commit
[`4dce97c6c265544342e716e62fd24bbb232590c5`](https://github.com/torvalds/linux/commit/4dce97c6c265544342e716e62fd24bbb232590c5),
including the directory listings and the named driver match tables. Presence
of a driver is a lead, not proof of correct operation on this handset.

| Area | Source evidence | Work still required |
| --- | --- | --- |
| Board/SoC tree | The [MediaTek ARM64 directory](https://github.com/torvalds/linux/tree/4dce97c6c265544342e716e62fd24bbb232590c5/arch/arm64/boot/dts/mediatek) has no MT6762/MT6765 tree or K51 board | Build a board description from verified hardware; do not reuse an evaluation board's memory map |
| Clocks | [MT6765 clock drivers](https://github.com/torvalds/linux/tree/4dce97c6c265544342e716e62fd24bbb232590c5/drivers/clk/mediatek) exist for the main controller and several peripheral blocks | Reconcile clock IDs, consumers and power dependencies against the K51 |
| Pins | [pinctrl-mt6765.c](https://github.com/torvalds/linux/blob/4dce97c6c265544342e716e62fd24bbb232590c5/drivers/pinctrl/mediatek/pinctrl-mt6765.c) exists | Convert board pin groups and interrupt wiring; preserve live power/USB pins |
| PMIC wrapper | [mtk-pmic-wrap.c](https://github.com/torvalds/linux/blob/4dce97c6c265544342e716e62fd24bbb232590c5/drivers/soc/mediatek/mtk-pmic-wrap.c) matches MT6765 and MT6357 | Check regulators, boot constraints, charger and thermal protection individually |
| USB | [MediaTek MUSB](https://github.com/torvalds/linux/blob/4dce97c6c265544342e716e62fd24bbb232590c5/drivers/usb/musb/mediatek.c) matches `mediatek,mtk-musb`; stock uses `mediatek,mt6765-usb20` and vendor PHY nodes | Establish register, PHY, clock, role and interrupt compatibility; renaming the compatible is insufficient |
| eMMC | [mtk-sd.c](https://github.com/torvalds/linux/blob/4dce97c6c265544342e716e62fd24bbb232590c5/drivers/mmc/host/mtk-sd.c) has no explicit MT6762/MT6765 match; stock uses `mediatek,msdc` | Determine hardware compatibility and tuning; keep storage disabled on initial mainline RAM probes |
| Display | [mtk_drm_drv.c](https://github.com/torvalds/linux/blob/4dce97c6c265544342e716e62fd24bbb232590c5/drivers/gpu/drm/mediatek/mtk_drm_drv.c) has no explicit MT6762/MT6765 display match | Port the display pipeline, DSI and actual panel before claiming a KMS path |

An older [MediaTek-submitted MT6765 device-tree patch](https://lists.infradead.org/pipermail/linux-mediatek/2021-March/022341.html)
describes basic CPU, interrupt, clock and UART support. It is reference
material, not an applied upstream tree or a K51 port. Its evaluation-board
RAM size and enabled peripherals must not be copied into this handset.

The absence of an explicit match above does not prove hardware incompatibility;
it identifies where compatibility has not been established. No register
addresses have been probed and no pin, clock, rail or display setting has
been changed as part of this survey.

## Order of work

1. Finish the stock-kernel RAM diagnostic and recover to Android. Capture
   the runtime device tree and memory reservations through a private,
   bounded channel before attempting a different kernel architecture.
2. Prove AArch64 boot entry, Image placement and the exact recovery route.
   Retain the stock-kernel probe as an independent reference.
3. Build a minimal mainline board with verified CPU, interrupt controller,
   timer and logging. Add USB only after its PHY/power dependencies are
   understood. The first mainline probe must not expose writable storage.
4. Establish charging and thermal protection, then display/input. A working
   vendor framebuffer or a compiled ARM64 kernel does not satisfy Hyprland's
   display requirements.
5. Enable storage under the guard, then Arch userspace and Omarchy. Treat
   audio, wireless, modem and cameras as separate hardware milestones.

Each hardware step needs an exact artifact hash, expected log, stop condition
and stock rollback. Failed boot entry, loss of USB, unexpected heat or an
unexplained memory-map difference stops that experiment. No generic K51
installation path is enabled by this survey.
