#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>
#
# Launch QEMU for the TP-Link TL-R5408PB-AC (arbator model tl-r5408pb-ac).
#
# Environment overrides:
#   ARBATOR_PATH  prefix for qemu-system-arm, e.g. /usr/local/bin/
#                 (default empty: search the normal PATH)
#   FLASH         flash image (default ./r5408-flash.bin)
#   KERNEL        decompressed ARM kernel Image (default ./kernel.bin)
#   DTB           optional DTB override (default: QEMU built-in tl-r5408pb-ac.dtb)
#   INIT          guest init program (default /etc/preinit)
#   PORT1..PORT8  host backends for the eight panel ports (PORT1 defaults to user)
#   MEM           guest RAM size (default 512M)

set -euo pipefail

BASE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ARBATOR_PATH=${ARBATOR_PATH:-}
QEMU="${ARBATOR_PATH}qemu-system-arm"
FLASH=${FLASH:-$BASE/r5408-flash.bin}
KERNEL=${KERNEL:-$BASE/kernel.bin}
DTB=${DTB:-}
INIT=${INIT:-/etc/preinit}
MEM=${MEM:-512M}
PORT1=${PORT1-user}

if ! command -v "$QEMU" >/dev/null 2>&1; then
    echo "error: qemu not found: $QEMU (add it to PATH or set ARBATOR_PATH)" >&2
    exit 1
fi
if [[ ! -r $FLASH ]]; then
    echo "error: flash image not found: $FLASH" >&2
    echo "build it with: python3 $BASE/build_flash.py <firmware.bin> -o $FLASH --extract $BASE" >&2
    exit 1
fi
if [[ ! -r $KERNEL ]]; then
    echo "error: kernel not found: $KERNEL" >&2
    echo "build it with: python3 $BASE/build_flash.py <firmware.bin> -o $FLASH --extract $BASE" >&2
    exit 1
fi

model="arbator,model=tl-r5408pb-ac,flash=$FLASH"
for i in 1 2 3 4 5 6 7 8; do
    var="PORT$i"
    val="${!var:-}"
    if [[ -n $val ]]; then
        model+=",port$i=$val"
    fi
done

args=(
    -M "$model"
    -kernel "$KERNEL"
    -append "root=/dev/mtdblock8 ro console=ttyS0,115200n8 earlycon init=$INIT"
    -smp 1
    -m "$MEM"
    -display none
    -serial mon:stdio
)
if [[ -n $DTB ]]; then
    [[ -r $DTB ]] || { echo "error: dtb not found: $DTB" >&2; exit 1; }
    args+=(-dtb "$DTB")
fi

exec "$QEMU" "${args[@]}"
