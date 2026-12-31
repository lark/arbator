#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>
#
# Launch QEMU for the TP-Link TL-AC100 v3.0 (arbator model tl-ac100-v3).
#
# Environment overrides:
#   ARBATOR_PATH  prefix for qemu-system-mips, e.g. /usr/local/bin/
#                 (default empty: search the normal PATH)
#   FLASH         flash image (default ./ac100v3-flash.bin)
#   PORT1..PORT5  host backends for the five panel ports (PORT1 defaults to user)
#   MEM           guest RAM size (default 128M)

set -euo pipefail

BASE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ARBATOR_PATH=${ARBATOR_PATH:-}
QEMU="${ARBATOR_PATH}qemu-system-mips"
FLASH=${FLASH:-$BASE/ac100v3-flash.bin}
MEM=${MEM:-128M}
PORT1=${PORT1-user}

if ! command -v "$QEMU" >/dev/null 2>&1; then
    echo "error: qemu not found: $QEMU (add it to PATH or set ARBATOR_PATH)" >&2
    exit 1
fi
if [[ ! -r $FLASH ]]; then
    echo "error: flash image not found: $FLASH" >&2
    echo "build it with: python3 $BASE/build_flash.py <AC100v3.bin> -o $FLASH" >&2
    exit 1
fi

model="arbator,model=tl-ac100-v3,flash=$FLASH"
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
