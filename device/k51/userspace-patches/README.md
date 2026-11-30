<!-- SPDX-License-Identifier: MIT -->
# K51 userspace compatibility patches

## Quickshell detached process initialization

`quickshell-detached-fork.patch` targets Quickshell revision
`2b4501a282689792b62e94f3fb30d8f512324fe6`, built against Qt 6.12.1.
It adds a no-op child process modifier to both detached launch entry points.
Qt selects ordinary fork when that modifier is present and `UseVFork` is not
requested; the modifier changes no child setup.

On the K51 API5 kernel, `waitid(P_PIDFD)` is unavailable, so Qt uses its forkfd
fallback. If a detached launch occurs first, an intermediate vfork child can
initialize forkfd's shared one-time state while installing SIGCHLD only in
that child. Later ordinary processes complete but remain unreaped by Qt, and
their QML completion handlers never run. The mobile plugin scanner therefore
never publishes its finished result and the shell retains its fallback bar.

Native ordering probes reproduced this distinction: ordinary launch first
works, whereas detached launch first leaves two completed processes without
completion callbacks or a parent SIGCHLD handler. Private evidence is in
`diagnostics/k51-sigchld-native-live-20261130-r1` and `-r2`.

The patched binary passed the same detached-first native regression for both
entry points: both delayed ordinary processes completed, their QML callbacks
ran, and all children were reaped. Evidence is private
`diagnostics/k51-sigchld-native-live-20261130-r3`. The full shell subsequently
loaded all 53 plugins and passed its native graphical test, including the late
absence of the startup cover and complete cleanup; see private
`diagnostics/k51-hyprland-live-20261130-r13/receipt.json`. A subsequent 60-second
repeat passed and the owner confirmed the home screen and app drawer worked
by touch; its separate observation is in private
`diagnostics/k51-hyprland-live-20261130-r14/user-observation.json`.
This patch is recorded for reproducible bring-up; it is not automatically
applied by the repository's package build or installer.

Source references:

- [Quickshell source revision](https://github.com/quickshell-mirror/quickshell/tree/2b4501a282689792b62e94f3fb30d8f512324fe6)
- [Qt 6.12.1 Unix process implementation](https://code.qt.io/cgit/qt/qtbase.git/tree/src/corelib/io/qprocess_unix.cpp?h=v6.12.1)

Apply with `patch --batch --fuzz=0 -p1` in the exact Quickshell source checkout.
