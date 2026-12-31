#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>

"""Build a 32 MiB NOR flash image for the H3C MiniGR1B0 (MiniGR60).

Input is the vendor upgrade image (MiniGR1B0V100Rxxx.bin).  The image is a
kernel1 container (H3C header + LZMA kernel + squashfs rootfs) and is placed
verbatim at flash offset 0xE0000, matching the vendor partition layout:

  boot0        0x000000 0x060000
  boot         0x060000 0x040000
  manu-data    0x0A0000 0x010000
  ART          0x0B0000 0x010000
  exp-save     0x0C0000 0x010000
  boot-ker-com 0x0D0000 0x010000
  kernel1      0x0E0000 0x290000  vendor upgrade image
  fs1          0x370000 0xA90000  squashfs rootfs (inside the image)
  jffs2        0xE00000 0x200000

The arbator model boots the LZMA kernel directly from the kernel partition,
so the bootloader region can stay erased.  Pass --bootloader or --base if
the on-flash bootloader should be preserved as well.
"""

import argparse
import os
import sys

FLASH_SIZE = 32 * 1024 * 1024
KERNEL_OFF = 0xE0000
BOOTLOADER_SIZE = 0xE0000
SQUASHFS_MAGIC = b"hsqs"
H3C_MAGIC = b"H3C_"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("firmware", help="vendor upgrade image "
                                     "(MiniGR1B0V100Rxxx.bin)")
    ap.add_argument("-o", "--out", default="h3c-mini-m60-flash.bin",
                    help="output 32 MiB flash image "
                         "(default: h3c-mini-m60-flash.bin)")
    ap.add_argument("--bootloader",
                    help="0xE0000-byte bootloader region to copy at 0x0")
    ap.add_argument("--base",
                    help="existing flash image; copy its first 0xE0000 bytes")
    args = ap.parse_args()

    fw = open(args.firmware, "rb").read()
    if not fw.startswith(H3C_MAGIC):
        sys.exit("%s: not an H3C upgrade image" % args.firmware)
    if KERNEL_OFF + len(fw) > FLASH_SIZE:
        sys.exit("firmware (%#x) does not fit at 0x%x in a %d MiB flash"
                 % (len(fw), KERNEL_OFF, FLASH_SIZE // (1024 * 1024)))
    if fw.find(SQUASHFS_MAGIC) < 0:
        sys.exit("%s: squashfs superblock not found" % args.firmware)

    flash = bytearray(b"\xff" * FLASH_SIZE)

    if args.bootloader:
        bl = open(args.bootloader, "rb").read()
        if len(bl) != BOOTLOADER_SIZE:
            sys.exit("bootloader must be exactly %#x bytes (got %#x)"
                     % (BOOTLOADER_SIZE, len(bl)))
        flash[0:BOOTLOADER_SIZE] = bl
    elif args.base:
        base = open(args.base, "rb").read()
        if len(base) < BOOTLOADER_SIZE:
            sys.exit("base image is too small")
        flash[0:BOOTLOADER_SIZE] = base[0:BOOTLOADER_SIZE]

    flash[KERNEL_OFF:KERNEL_OFF + len(fw)] = fw

    with open(args.out, "wb") as f:
        f.write(flash)

    print("wrote %s (%d bytes)" % (args.out, len(flash)))
    print("  firmware   %#x at 0x%06x" % (len(fw), KERNEL_OFF))
    print("  bootloader %s" % ("preserved" if args.bootloader or args.base
                               else "erased (direct kernel boot)"))


if __name__ == "__main__":
    main()
