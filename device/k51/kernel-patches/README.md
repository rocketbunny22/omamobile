<!-- SPDX-License-Identifier: MIT -->
# K51 vendor ARM64 patches

The three compilation patches below are the exact changes used by the
experiment in [ARM64-PLAN.md](../ARM64-PLAN.md). They apply to the GPL vendor
kernel source `Jaguarfrr/android_kernel_lge_mdh40lm` at commit
`b193d91e064bc5f883947ac12781cad67fe7e699`. They do not contain firmware or
calibration data. The resulting ARM64 diagnostic kernel has booted on the
phone; that does not establish camera or SAR functionality.

Apply them only to a separate experiment checkout, keeping the working stock
kernel source unchanged. From that checkout, substitute the absolute path to
this directory for `PATCH_DIR`:

```sh
git apply --check \
  PATCH_DIR/k51-arm64-atmf04-vfs.patch \
  PATCH_DIR/k51-arm64-touch-spi-stack.patch \
  PATCH_DIR/k51-arm64-hi1336-vfs.patch
git apply \
  PATCH_DIR/k51-arm64-atmf04-vfs.patch \
  PATCH_DIR/k51-arm64-touch-spi-stack.patch \
  PATCH_DIR/k51-arm64-hi1336-vfs.patch
```

The builder does not apply patches automatically. Its provenance hashes the
source revision and tracked diff, and checks the board configuration before
compiling. The original workspace also had an ARM32 compressed-kernel
Makefile correction; that correction is unrelated to this ARM64 target and
is not included here.

Validate these files with the source tree's `scripts/checkpatch.pl
--no-signoff --strict`. The local Git attributes account for unified-diff
context prefixes and original vendor whitespace on removed lines; they do
not replace checkpatch's checks of the added kernel code. All three patches
replay on the pinned source and reproduce the tested driver files byte-for-byte.

Compilation still requires the two ATMF04 firmware inputs named by the source
and recorded in the build manifest, recovered from the owner's stock image.
They are not included or downloaded by this patch set. Keep the original K51
configuration and follow the toolchain instructions in ARM64-PLAN.md.

The SAR and camera patches replace direct syscall use with kernel VFS APIs;
the touch patch replaces a large stack array with checked allocation. The
camera patch deliberately rejects short calibration-file reads. See the plan
for the 1382/1404-byte compatibility caveat, host tests, checkpatch results,
and remaining vendor warnings. These changes do not establish AArch64 boot
entry, graphics support, or a complete Omamobile port.

## Experimental userspace interfaces

After the compilation fixes, the following patches reproduce the isolated
userspace compatibility experiments. Apply them in this order to a separate
checkout, using the same `git apply --check` workflow:

1. `k51-arm64-statx-close-range.patch` adds legacy statx mount IDs and the
   close_range close/CLOEXEC/UNSHARE paths. It adapts upstream statx commit
   `fa2fcf4f1df1559a0a4ee0f46915b496cc2ebf60` and Linux 5.15 stable revision
   `29c6cdaac04a6989a7ed4ae4275ce4244e617f58`. Native K51 tests passed mountinfo
   equality and shared-descriptor isolation on the API2 kernel.
2. `k51-arm64-faccessat2.patch` adds the access-permission syscall required by
   Arch glibc's AT_EMPTY_PATH checks. It uses the same stable source revision,
   retains the vendor inode_permission2 hook and preserves existing kernel
   callers. Its API3 kernel compiled and passed offline model/ABI/packaging
   checks; all 19 native permission checks now pass, including isolated
   real/effective credential cases.

3. `k51-arm64-statx-mount-root.patch` adds `STATX_ATTR_MOUNT_ROOT` from that
   stable revision, required by systemd's API-filesystem detection. Apply after
   the first two patches. API4 compiles with unchanged configuration and passes
   ABI, affected-object W=1 and packaging checks. Its 13-case semantics test
   passes on both the host and the K51. API4 also passed the syscall and
   access-permission regression tests, framebuffer/input metadata checks, and
   an isolated native systemd 262.2 PID1 proof with a successful service.

All three patches replay to the exact twelve affected files in the compiled
API4 tree. The first preserves an upstream trailing blank line in the new
close_range header, which `git apply` reports as a whitespace warning.
Configuration also enables DEVTMPFS and FHANDLE, while DEVTMPFS_MOUNT remains
disabled. These are the measured diagnostic settings, not a generic installer
configuration. The development ramdisk continues to protect physical storage.

The new mount API and user namespaces remain unavailable. Signed Arch
systemd version queries passed on API2, but a service verification exposed
the faccessat2 gap. On API3, both version queries and positive/negative
service-definition verification pass. A subsequent isolated PID1 test exposed
the mount-root attribute gap addressed by the third patch. API4 passed that
probe after its test container root was made a bind mount, allowing systemd
to change mount propagation. Its child PID1 and cgroup were cleaned up, and
the original diagnostic system stayed healthy. These changes do not yet
establish a complete systemd boot or a usable phone OS. The full Arch-root
service test subsequently exposed the unavailable new mount API in journald
credential setup. See the plan for the separate native gates and limits.


## Network namespace cleanup

`k51-arm64-netns-optr-lifetime.patch` fixes the vendor IPv6 `net/optr`
registration lifetime. The original initializer stores the registration header
in a local variable, so neither namespace exit nor later initialization failure
can unregister it. On API4, ending the isolated shell test exposed a
`retire_sysctl_set` warning from `cleanup_net` because that sysctl tree was
still populated.

The patch retains the header in the namespace and unregisters it on both
cleanup paths. It preserves the existing nonfatal registration-failure
behavior. Apply it after the compatibility patches above. The extracted
initializer/exit test reproduces the original leak and passes all eight
patched normal/failure/concurrent-namespace cases. The affected IPv6 object
passes W=1; the API5 kernel and graphics bridge were rebuilt together
because the per-namespace structure layout changes. Native testing completed four namespaces, including an overlapping pair,
with all children reaped and no new kernel warning. Complete before/after
logs preserved separate pre-test GIC/command-queue boot traces and unchanged
taint; this is a scoped cleanup result, not a claim of warning-free boot. This patch removes the leaked registration; it does not silence
the kernel warning.
