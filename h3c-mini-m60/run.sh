#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>
#
# Launch QEMU for the H3C MiniGR1B0 (MiniGR60), arbator model h3c-mini-m60.
#
# Environment overrides:
#   ARBATOR_PATH  prefix for qemu-system-mips64, e.g. /usr/local/bin/
#                 (default empty: search the normal PATH)
#   FLASH         flash image (default ./h3c-mini-m60-flash.bin)
#   NIC           -nic spec for the AGL host NIC
#                 (default user,model=octeon-agl,net=192.168.1.0/24; empty disables)
#   MEM           guest RAM size (default 256M)

set -euo pipefail

BASE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ARBATOR_PATH=${ARBATOR_PATH:-}
QEMU="${ARBATOR_PATH}qemu-system-mips64"
FLASH=${FLASH:-$BASE/h3c-mini-m60-flash.bin}
NIC=${NIC-user,model=octeon-agl,net=192.168.1.0/24}
MEM=${MEM:-256M}

if ! command -v "$QEMU" >/dev/null 2>&1; then
    echo "error: qemu not found: $QEMU (add it to PATH or set ARBATOR_PATH)" >&2
    exit 1
fi
if [[ ! -r $FLASH ]]; then
    echo "error: flash image not found: $FLASH" >&2
    echo "build it with: python3 $BASE/build_flash.py <MiniGR1B0V100Rxxx.bin> -o $FLASH" >&2
    exit 1
fi

args=(
    -M "arbator,model=h3c-mini-m60,flash=$FLASH"
    -m "$MEM"
    -display none
    -serial mon:stdio
)
if [[ -n $NIC ]]; then
    args+=(-nic "$NIC")
fi

exec "$QEMU" "${args[@]}"
