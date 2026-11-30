<!-- SPDX-License-Identifier: MIT -->
# K51 display bring-up

Status, 2026-11-30: the full Omamobile shell runs on the API5 vendor kernel
(`4.19.127-k51-arm64-api5`) with the corrected Quickshell runtime. Shell13
passed the mobile bar, home and launcher checks with a late layer capture
confirming the startup cover was absent. Shell14 repeated the session for
60 seconds, and the owner confirmed the home screen and app drawer worked by
touch. Both runs completed child cleanup, saved-pixel restoration, ordinary
bridge removal and fresh-link recovery cancellation. See
[ARM64-PLAN.md](ARM64-PLAN.md) for the chronological evidence and
[userspace-patches/README.md](userspace-patches/README.md) for the Quickshell
fix. Persistent boot, calling, networking and integration with the full Arch
service stack remain unverified.

Earlier checkpoint, 2026-11-29: native-resolution software rendering and same-card GBM /
PRIME sharing now pass on `4.19.127-k51-arm64-candidate`. The owner previously
confirmed visible firstlight text and color bars. The synchronous XRGB
bridge now supports llvmpipe's padded backing allocation; the native test
verifies all 1,123,200 shader pixels and all pixels mapped through a second
DRM descriptor. The corrected ARM64 guard now completes two synchronous KMS
frames with copy/error counters 2/0, reaps the child, verifies saved-pixel
restoration and submits the restoring PAN. Fresh health checks cancel the
recovery timer. The owner confirmed the repeated color pattern on 2026-11-29. A subsequent corrected Hyprland launch passed monitor/version IPC, 147
frames, graceful exit, worker drain and saved-pixel restoration. Mainline
support and the full Omamobile OS remain unverified.
On 2026-11-29, a separate queued bridge passed one blocking and two
nonblocking frames, exact copy/error checks, full worker drain through
successful ordinary module removal, and saved-pixel restoration.
The first guarded KMS presentation attempt stopped before drawing because
of an ARM64 DRM ABI mismatch in the guard build. Its recovery timer returned
the phone to stock Android on slot A. After reactivation, fresh initial-load
and GBM tests passed before the corrected guard's successful presentation.

The candidate kernel/source and earlier artifacts remain frozen. Separate
private experiments hold the test modules and helpers; none is an installed
device package or a release image. The current checkout alone cannot reproduce
the demonstrated API5 GUI: its packaging, runtime assembly, KMS bridge and
supervisor recipes still depend on those experiments and owner-supplied
inputs. The device descriptor still refuses generic installation. See [ARM64-PLAN.md](ARM64-PLAN.md) and
[BRINGUP-M1.md](BRINGUP-M1.md) for the boot and recovery evidence.

## Established results and remaining gates

| Gate | Evidence / remaining work |
| --- | --- |
| ARM64 userspace and transport | Eight CPUs boot; authenticated serial SSH and immediate reconnects work. All 68 physical storage entries remain read-only. |
| Framebuffer metadata | Native GET ioctls accept 720×1560 visible, 736×4704 virtual, 2944-byte stride, 32 bpp and 13,848,576 bytes. This establishes layout, not visible update behavior. |
| Software rendering | Mesa llvmpipe shader/readback passed on the phone at 64×64 and 720×1560, checking every pixel. No DRM or udmabuf nodes were present. No panel writes were requested. |
| Vendor PAN | The owner observed clear text and color bars on 2026-11-28. Both PAN calls returned and saved-pixel restoration was reported. This does not establish full overlay restoration or a hard PAN deadline. |
| Native KMS allocation/PRIME | Phase-1 module loaded on 2026-11-28. Native buffer allocation, two-fd same-card PRIME export/import, both mapping paths and invalid-allocation refusal passed. Copy/error counters remained zero. |
| Mesa GBM on KMS | EGL 1.5 / OpenGL ES 3.2 llvmpipe renders and verifies all 1,123,200 native pixels. Same-card PRIME export/import and mapped full-pixel verification pass. Source/imported BOs are 720×1560 XRGB8888, stride 3072, one plane, offset zero, implicit modifier INVALID; mapped rows are top-first. No KMS frame is submitted. |
| Synchronous presentation/restoration | The corrected ARM64 guard passes two native KMS frames, child reap, KMS inactivity, saved-pixel verification and restoring PAN. Guard and transport exit zero; fresh health checks cancel the timer. Owner confirmed the repeated color pattern on 2026-11-29; full vendor overlay restoration is not established. The later queued tests below validate a separate worker-drain protocol. |
| Queued atomic commits | On 2026-11-29 the current XRGB/padded-allocation bridge passed one blocking enable and two event-driven NONBLOCK flips, exactly three copies and zero errors. Successful ordinary module removal drained the private workqueue before saved-pixel restoration; fresh health and timer cancellation passed. Synthetic events do not establish physical-vblank timing. |
| Aquamarine | Version 0.16.0 discovers the native output and allocates two 720×1560 XRGB8888 LINEAR buffers, stride 3072. CPU write/readback verifies every pixel in both. Seat cleanup, module drain, saved-pixel restoration and fresh health pass. A narrow opt-in for the exact bridge driver skips the auxiliary EGLDevice renderer. |
| Touch | The fixed device reports direct multitouch, X 0–719, Y 0–1559 and ten slots. Earlier metadata/client tests did not record contact events. In the 60-second Shell14 run on API5, the owner confirmed the home screen and app drawer worked by touch. This is scoped to that UI interaction. |
| Compositor buffer rendering | Two AQ scanout buffers passed EGLImage import, renderbuffer/FBO attachment, full native shader readback and CPU mapping of all pixels. Both use XRGB8888 LINEAR, stride 3072; the first mapped row corresponds to low GL Y. No frame was presented by this test. |
| Hyprland / full shell | Earlier compositor and fullscreen-client tests passed IPC, rendering and restoration. API5 Shell13 and the 60-second Shell14 repeat passed the actual Omamobile shell, including late mobile-layer checks, child cleanup, restoration and module removal. Persistent OS boot and integrated phone services remain unverified; earlier failures remain recorded in ARM64-PLAN.md. |

## Measured Mesa format mismatch

The first GBM attempt failed because the relocated runtime did not set
`GBM_BACKENDS_PATH`. A separate launcher supplies that path and
`GBM_ALWAYS_SOFTWARE=1`; the corrected attempt reaches EGL 1.5, then fails
before rendering at native-format selection. Both failed test sessions
completed with zero copy/error counters and fresh-session health checks.

The bounded configuration query checked every EGL configuration and every
attribute successfully. None of the 80 configurations exposes XBGR8888;
10 XRGB8888 configurations satisfy the original window/ES2/RGB8 filter.
Only 40 configurations satisfy that filter in total, ruling out truncation
by the original helper's 128-element array. The query creates no context,
surface or render buffer, and the bridge counters remain zero afterward.

The measured physical framebuffer uses red at bit 0 and blue at bit 16.
A separate synchronous successor accepts XRGB8888 source buffers and swaps
red/blue while copying visible rows into the physical layout. Its first
Mesa test created the rendering context but failed strict shader readback
before buffer swap or sharing. The diagnostic successor retained GL error
0x502 alongside a rejected dumb-buffer allocation, with a correct 720×1560
surface and no multisampling. This is separate from the queued-commit
experiment below; conversion tests alone did not establish visible colors.

## Native GBM rendering and mapped sharing passed

Mesa 25.2.7's
[llvmpipe displaytarget layout](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa-25.2.7/src/gallium/drivers/llvmpipe/lp_texture.c#L267-290)
rounds both dimensions to the
[64-pixel tile size](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa-25.2.7/src/gallium/drivers/llvmpipe/lp_limits.h#L36-40).
Its [KMS software winsys](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa-25.2.7/src/gallium/winsys/sw/kms-dri/kms_dri_sw_winsys.c#L164-199)
passes those backing dimensions to CREATE_DUMB. For the logical 720×1560
XRGB surface this predicts 768×1600 at 32 bpp. An offline fixture compiled
those exact source fragments and confirmed the request arithmetic; the
failed live ioctl's arguments were not directly captured.

A separately reviewed synchronous module expanded only its dumb-allocation
limits to 768×1600 at 32 bpp. Native framebuffer/source dimensions stay
720×1560, with the existing 8 MiB per-object and 64 MiB aggregate limits.
After inactive-state and reference checks, ordinary replacement succeeded
and the allocation/PRIME smoke test passed. The next Mesa test verified all
shader pixels, then stopped at the helper's explicit-modifier-only check.

The [llvmpipe modifier query](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa-25.2.7/src/gallium/drivers/llvmpipe/lp_texture.c#L1710-1741)
and [GBM getter](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa-25.2.7/src/gbm/backends/dri/gbm_dri.c#L623-645)
can return DRM_FORMAT_MOD_INVALID for this implicit KMS software layout.
A separate helper now accepts only LINEAR or that exact sentinel on the
verified linear-only K51 path. It retains native dimensions/format, one
plane, zero offset, bounded stride and full mapped-pixel verification;
INVALID is not a general assertion that an arbitrary buffer is linear.

The supervised run then passed both shader readback and same-card PRIME
export/import, checking all 1,123,200 pixels in each path. Both measured BOs
reported 720×1560 XRGB8888, stride 3072, one plane, offset zero and modifier
`0x00ffffffffffffff`; the imported mapping was top-first. GL error was zero.
The child exited successfully, copy/error counters stayed zero, and fresh
serial health, timer cancellation and status checks passed. Earlier failed
sessions remain preserved separately.

This proves native software GBM rendering and mapped sharing on the loaded
bridge. It does not prove GPU acceleration, a KMS-presented frame, physical
vblank, visible XRGB conversion or a working compositor/rootfs.

## Queued bridge successor

The phase-1 bridge rejects normal nonblocking atomic commits, which Aquamarine
requests. An isolated phase-2 successor retains the exact kernel's atomic
helper ordering and adds a private ordered workqueue. At most two states are
admitted: one current state and one successor, allowing the compositor to
submit from a completion event while previous cleanup finishes. Further
nonblocking submissions return busy; blocking admission waits interruptibly.
The separate tearing/async-update mode remains unsupported.

The worker retains the atomic state through cleanup completion. Module exit
drains the private queue before synchronous shutdown and DRM object teardown.
The existing file, mapping and exported-buffer ownership rules remain needed.
The copied-frame count and zero-error status must accompany event checks;
synthetic flip events do not prove physical vblank, visible output or worker
drain. Vendor PAN and fence waits have no newly established hard deadline.

The successor passed 40 offline cases: 16 tests executing its commit wrapper
with instrumented kernel-helper stubs, 15 allocation/extent cases and nine
status/error cases. Three ARM64 usage/refusal checks passed under QEMU. All
107 imported symbol CRCs match the candidate kernel, and checkpatch reports
no errors or warnings. Independent review found no concrete introduced
ordering or lifetime blocker. Stub tests cannot prove live kernel concurrency.

## Restoration boundary

The current restoration work deliberately targets only the synchronous
phase-1 module. A parent process owns the original visible-row snapshot while
the fixed child runs the two-frame KMS test. The exact child fd is hashed and
executed; the loaded module build ID is checked separately. The parent may
restore only after conclusively reaping the child, confirming logical KMS
inactivity, and rechecking the saved framebuffer identity, format and timing.
It checks geometry again immediately before PAN and verifies restored bytes.
The corrected guard uses complete exported ARM64 UAPI headers, compile-time
layout/ioctl assertions and an actual AArch64 include-order ABI comparison.
It passed 45 lifecycle/diagnostic cases, six native/ARM64 refusal checks and
independent review; its ARM64 binary is reproducible. The supervised hardware
run on 2026-11-28 completed both frames, held the final pixels for three
seconds, restored and verified the saved bytes, and submitted PAN. The guard
and transport both exited zero. Fresh health and timer cancellation passed.

TERM/KILL escalation is not proof that an uninterruptible ioctl has finished.
Unknown child completion, active KMS state or changed geometry means failure
with potentially incomplete restoration. A successfully reaped asynchronous
client would not establish worker drain, which is why this guard refuses the
phase-2 module. Phase 2 needs an explicit completion barrier before this
snapshot protocol can be extended to it.

Pixel-byte restoration is also distinct from restoration of the original
visible image. Vendor PAN may disable the LK/assertion layer and ignores some
internal error returns; its pipeline is asynchronous in some modes. Neither
GET metadata nor a successful PAN return captures those internal overlay
settings. An attended test must report what was actually visible.

## Next supervised hardware sequence

The bounded full shell and home/drawer touch observation have passed. The next
step combines this GUI with the separately tested Arch services and real D-Bus
connections in a bounded RAM root. For a fresh boot, retain the established
load, render and restoration boundaries:

1. After Android, refresh the paired private backups and verify the exact
   installed development image. Reactivate its single boot attempt with the
   reviewed boot-control sector; retain stock A as the fallback.
2. On the fresh development boot, upload and verify the immutable RAM runtime.
   Run fresh initial-loader and native GBM checks. Earlier boot receipts do
   not establish the new boot's module, node or storage state.
3. Launch the corrected Hyprland and Quickshell runtime under its owned-child
   supervisor. Require monitor/version IPC and a late capture of the owned
   mobile layers, including absence of the startup cover.
4. Require graceful child cleanup, idle KMS state, ordinary module removal
   to drain queued work, saved-pixel restoration and fresh-link health before
   canceling recovery. A signal or unknown cleanup remains a failed test.
5. Validate the combined RAM service/GUI session and its D-Bus connections.
   Keep the established home/drawer observation separate from claims about
   calling, networking or other phone services until those are tested.

Announce each visible test before running it. A hung kernel/PAN path may
still require the owner's physical restart. These display experiments use
RAM-only userspace and do not install a full root filesystem.

## Compositor compatibility work

Locally inspected Aquamarine 0.16.0 accepts linear/invalid modifiers through
ordinary AddFB2 when modifier capability is absent, matching the bridge's
current behavior. Explicit synchronization is optional when timeline/fence
capabilities are absent; no fake fence capability should be advertised. A
hardware cursor is not a prerequisite for a first software-cursor session.

Aquamarine does, however, require an auxiliary renderer for this driver and
tries to find an EGLDevice exposing the matching DRM filename. Software-only
EGL may provide no such filename. A bounded read-only enumeration diagnostic now passes on the phone: one
software EGL device, no DRM filename candidates, with no KMS bridge loaded
and no DRM nodes present. All 68 physical storage entries remain read-only.
This is a baseline observation, not a comparison against a loaded bridge.
GBM rendering and the compositor-style buffer import path now work. A narrow,
explicit opt-in for the exact K51 bridge driver bypasses Aquamarine's auxiliary
EGLDevice renderer; native output discovery and buffer tests have validated
that diagnostic path.

Hyprland 0.57.0 and its dependencies have now been built and inspected. Its
first hardware launch copied two frames before startup failed. The corrected
runtime includes XKB data, a font and private font configuration, with ARM64
keyboard creation, text rendering and configuration checks completed offline.
The corrected hardware launch now passes validated monitor/version IPC,
147 copied frames, clean child exit, full worker drain and restoration.
A subsequent one-minute native fullscreen client passed with two submitted
buffers and 293 compositor copies, followed by verified cleanup/restoration.
Those early client runs did not record taps. The later API5 Shell13/14 tests
established actual-shell output, and the owner confirmed home/drawer touch
interaction during Shell14. The API5 namespace-cleanup fix and Quickshell
process-completion fix are recorded in [ARM64-PLAN.md](ARM64-PLAN.md) and
[userspace-patches/README.md](userspace-patches/README.md).

Modern Arch systemd's kernel requirement remains above the vendor 4.19 kernel.
A successful diagnostic compositor is not a complete Omamobile rootfs port.
