#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>

"""Build a 16 MiB NOR flash image for the TP-Link TL-AC100 v3.0.

Input is the vendor upgrade image (AC100v3.bin).  The U-Boot environment is
generated so that the on-flash bootloader boots the kernel from the kernel
partition.

Flash layout (from the guest mtdparts):
  factoryBoot 0x000000 0x030000  vendor bootloader
  factoryInfo 0x030000 0x008000  empty
  bootloader  0x040000 0x030000  generated U-Boot environment (64 KiB)
  tpHead      0x070000 0x000600  vendor partition header
  kernel      0x070600 0x14FA00  kernel uImage
  rootfs      0x1C0000 0xAA0000  squashfs rootfs
  backup      0xC60000 0x310000  empty JFFS2 cleanmarkers
  log         0xF70000 0x020000  empty
"""

import argparse
import os
import struct
import sys
import zlib

FLASH_SIZE = 16 * 1024 * 1024

FW_BOOT_OFF = 0x400
FW_BOOT_SIZE = 0x24FDC
FW_TP_OFF = 0x253E0
FW_TP_SIZE = 0x600
FW_KERNEL_OFF = 0x259E0
FW_KERNEL_SIZE = 0xF715B
FW_ROOTFS_OFF = 0x11CB3B
FW_ROOTFS_SIZE = 0x7467EC

FACTORY_BOOT_OFF = 0x000000
FACTORY_BOOT_SIZE = 0x030000
BOOTLOADER_OFF = 0x040000
TP_HEAD_OFF = 0x070000
KERNEL_OFF = 0x070600
KERNEL_SIZE = 0x14FA00
ROOTFS_OFF = 0x1C0000
ROOTFS_SIZE = 0xAA0000
BACKUP_OFF = 0xC60000
BACKUP_SIZE = 0x310000

UIMAGE_MAGIC = b"\x27\x05\x19\x56"
SQUASHFS_MAGIC = b"hsqs"
JFFS2_CLEANMARKER = bytes.fromhex("198520030000000cf060dc98")
JFFS2_ERASE_SIZE = 0x10000

ENV_VARS = [
    "bootdelay=3",
    "bootcmd=bootm 0x9f070600",
    "baudrate=115200",
    "ethaddr=00:03:7f:09:0b:ad",
    "ipaddr=192.168.1.1",
    "serverip=192.168.1.10",
    "stdin=serial",
    "stdout=serial",
    "stderr=serial",
]


def build_uboot_env():
    """Return a 64 KiB U-Boot env: CRC32(BE) + data padded with 0xFF."""
    data = b"".join(v.encode("ascii") + b"\x00" for v in ENV_VARS) + b"\x00"
    data += b"\xff" * (0x10000 - 4 - len(data))
    return struct.pack(">I", zlib.crc32(data) & 0xFFFFFFFF) + data


def empty_jffs2(size):
    """Create an empty JFFS2 image with one cleanmarker per erase block."""
    img = bytearray(b"\xff" * size)
    for off in range(0, size, JFFS2_ERASE_SIZE):
        img[off:off + len(JFFS2_CLEANMARKER)] = JFFS2_CLEANMARKER
    return img


def extract(fw, off, size, name):
    if off + size > len(fw):
        sys.exit("%s: firmware too small for %s (0x%x+0x%x > 0x%x)"
                 % ("firmware", name, off, size, len(fw)))
    return fw[off:off + size]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("firmware", help="vendor upgrade image (AC100v3.bin)")
    ap.add_argument("-o", "--out", default="ac100v3-flash.bin",
                    help="output flash image (default: ac100v3-flash.bin)")
    ap.add_argument("--kernel", help="override kernel uImage")
    ap.add_argument("--rootfs", help="override squashfs rootfs")
    args = ap.parse_args()

    fw = open(args.firmware, "rb").read()
    if len(fw) < FW_ROOTFS_OFF + FW_ROOTFS_SIZE:
        sys.exit("%s: file is too small for the TL-AC100 v3 layout"
                 % args.firmware)

    bootloader = extract(fw, FW_BOOT_OFF, FW_BOOT_SIZE, "bootloader")
    tp_head = extract(fw, FW_TP_OFF, FW_TP_SIZE, "tpHeader")
    kernel = (open(args.kernel, "rb").read() if args.kernel else
              extract(fw, FW_KERNEL_OFF, FW_KERNEL_SIZE, "kernel"))
    rootfs = (open(args.rootfs, "rb").read() if args.rootfs else
              extract(fw, FW_ROOTFS_OFF, FW_ROOTFS_SIZE, "rootfs"))

    if kernel[:4] != UIMAGE_MAGIC:
        sys.exit("kernel is not a uImage (bad magic %s)" % kernel[:4].hex())
    if rootfs[:4] != SQUASHFS_MAGIC:
        sys.exit("rootfs is not a squashfs image (bad magic %s)"
                 % rootfs[:4].hex())
    if len(bootloader) > FACTORY_BOOT_SIZE:
        sys.exit("bootloader does not fit factoryBoot")
    if len(kernel) > KERNEL_SIZE:
        sys.exit("kernel does not fit the kernel partition")
    if len(rootfs) > ROOTFS_SIZE:
        sys.exit("rootfs does not fit the rootfs partition")

    env = build_uboot_env()
    flash = bytearray(b"\xff" * FLASH_SIZE)
    flash[FACTORY_BOOT_OFF:FACTORY_BOOT_OFF + len(bootloader)] = bootloader
    flash[BOOTLOADER_OFF:BOOTLOADER_OFF + len(env)] = env
    flash[TP_HEAD_OFF:TP_HEAD_OFF + len(tp_head)] = tp_head
    flash[KERNEL_OFF:KERNEL_OFF + len(kernel)] = kernel
    flash[ROOTFS_OFF:ROOTFS_OFF + len(rootfs)] = rootfs
    flash[BACKUP_OFF:BACKUP_OFF + BACKUP_SIZE] = empty_jffs2(BACKUP_SIZE)

    with open(args.out, "wb") as f:
        f.write(flash)

    print("wrote %s (%d bytes)" % (args.out, len(flash)))
    print("  factoryBoot %#x at 0x%06x" % (len(bootloader), FACTORY_BOOT_OFF))
    print("  bootloader  %#x (U-Boot env) at 0x%06x"
          % (len(env), BOOTLOADER_OFF))
    print("  tpHead      %#x at 0x%06x" % (len(tp_head), TP_HEAD_OFF))
    print("  kernel      %#x at 0x%06x" % (len(kernel), KERNEL_OFF))
    print("  rootfs      %#x at 0x%06x" % (len(rootfs), ROOTFS_OFF))
    print("  backup      %#x (empty JFFS2) at 0x%06x"
          % (BACKUP_SIZE, BACKUP_OFF))


if __name__ == "__main__":
    main()
