#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>
#
# Launch QEMU for the TP-Link TL-AC100 v6.0 (arbator model tl-ac100-v6).
#
# Environment overrides:
#   ARBATOR_PATH  prefix for qemu-system-mips, e.g. /usr/local/bin/
#                 (default empty: search the normal PATH)
#   FLASH         flash image (default ./ac100v6-flash.bin)
#   UBOOT         decompressed U-Boot stage1 (default ./boot.stage1)
#   PORT1..PORT5  host backends for the five panel ports (PORT1 defaults to user)
#   MEM           guest RAM size (default 256M)

set -euo pipefail

BASE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ARBATOR_PATH=${ARBATOR_PATH:-}
QEMU="${ARBATOR_PATH}qemu-system-mips"
FLASH=${FLASH:-$BASE/ac100v6-flash.bin}
UBOOT=${UBOOT:-$BASE/boot.stage1}
MEM=${MEM:-256M}
PORT1=${PORT1-user}

if ! command -v "$QEMU" >/dev/null 2>&1; then
    echo "error: qemu not found: $QEMU (add it to PATH or set ARBATOR_PATH)" >&2
    exit 1
fi
if [[ ! -r $FLASH ]]; then
    echo "error: flash image not found: $FLASH" >&2
    echo "build it with: python3 $BASE/build_flash.py <AC100v6.bin> -o $FLASH --extract $BASE" >&2
    exit 1
fi
if [[ ! -r $UBOOT ]]; then
    echo "error: U-Boot stage1 not found: $UBOOT" >&2
    echo "build it with: python3 $BASE/build_flash.py <AC100v6.bin> -o $FLASH --extract $BASE" >&2
    exit 1
fi

model="arbator,model=tl-ac100-v6,flash=$FLASH,uboot=$UBOOT"
for i in 1 2 3 4 5; do
    var="PORT$i"
    val="${!var:-}"
    if [[ -n $val ]]; then
        model+=",port$i=$val"
    fi
done

exec "$QEMU" \
    -M "$model" \
    -m "$MEM" \
    -display none \
    -serial mon:stdio
