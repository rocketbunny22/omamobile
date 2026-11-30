# SPDX-License-Identifier: MIT
# No writable exceptions. Nodes exist only during BLKROSET, never for mounts.
# Arguments let the offline tests exercise the same code on inert fixtures.
k51_storage_guard() {
    k51_sys=$1 k51_work=$2
    mkdir -p "$k51_work" || return 1
    chmod 700 "$k51_work" || return 1
    for k51_entry in "$k51_sys"/*; do
        [ -e "$k51_entry" ] || continue
        k51_name=${k51_entry##*/}
        case "$k51_name" in loop*|ram*|zram*) continue ;; esac
        # All physical disks, partitions and any device-mapper targets.
        # Unknown block device names are guarded too, not silently skipped.
        read -r k51_ro < "$k51_entry/ro" || return 1
        [ "$k51_ro" = 1 ] && continue
        read -r k51_numbers < "$k51_entry/dev" || return 1
        case "$k51_numbers" in *[!0-9:]*|:*|*:|*:*:*) return 1 ;; esac
        case "$k51_numbers" in *:*) ;; *) return 1 ;; esac
        rm -f "$k51_work/node" || return 1
        mknod "$k51_work/node" b "${k51_numbers%:*}" "${k51_numbers#*:}" || return 1
        if ! blockdev --setro "$k51_work/node"; then
            rm -f "$k51_work/node"
            return 1
        fi
        rm -f "$k51_work/node" || return 1
        read -r k51_ro < "$k51_entry/ro" || return 1
        [ "$k51_ro" = 1 ] || return 1
    done
}
