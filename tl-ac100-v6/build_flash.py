#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>

"""Build a 16 MiB NOR flash image for the TP-Link TL-AC100 v6.0.

Input is the vendor upgrade image (AC100v6.bin).  The vendor kernel is
repacked to mount the rootfs from the single-image layout used by the
arbator model (r0 = mtdblock5 at 0x600000) instead of the A/B layout
(mtdblock7).

The decompressed U-Boot stage1 (needed by QEMU via "-M ...,uboot=<file>")
can be written with --extract.

Flash layout (kernel physmap static table):
  boot   0x000000 0x0A0000  vendor bootloader
  env    0x040000 0x002000  generated U-Boot env
  env2   0x042000 0x002000  redundant U-Boot env
  config 0x0C0000 0x080000  empty (formatted by the guest on first mount)
  k0     0x140000 0x4C0000  kernel uImage
  r0     0x600000 0xA00000  squashfs rootfs
"""

import argparse
import lzma
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

FLASH_SIZE = 16 * 1024 * 1024

FW_BOOT_SIZE = 0x30800
FW_BOOT_LZMA_OFF = 0x200
FW_KERNEL_OFF = 0x30800
FW_ROOTFS_OFF = 0x270200
FW_ROOTFS_SIZE = 0x99A3EE

BOOT_OFF = 0x000000
BOOT_SIZE = 0x0A0000
ENV_OFF = 0x040000
ENV2_OFF = 0x042000
ENV_SIZE = 0x2000
ENV_FLAG = 0x00
ENV_DATA_SIZE = ENV_SIZE - 5
KERNEL_OFF = 0x140000
KERNEL_SIZE = 0x4C0000
ROOTFS_OFF = 0x600000
ROOTFS_SIZE = 0xA00000

UIMAGE_MAGIC = b"\x27\x05\x19\x56"
SQUASHFS_MAGIC = b"hsqs"

# Offsets in the decompressed vmlinux (load address 0x80010000).
NDELAY_LUI_OFF = 0x801CD310 - 0x80010000
NDELAY_ORI_OFF = 0x801CD314 - 0x80010000
NDELAY_PATCHES = [
    (NDELAY_LUI_OFF, bytes.fromhex("3c 18 00 06"), bytes.fromhex("3c 18 00 00")),
    (NDELAY_ORI_OFF, bytes.fromhex("37 18 8d bc"), bytes.fromhex("37 18 01 ae")),
]

LZMA_FILTERS = [{
    "id": lzma.FILTER_LZMA1,
    "dict_size": 0x04000000,
    "lc": 3,
    "lp": 0,
    "pb": 2,
}]

ENV_VARS = [
    "bootdelay=2",
    "baudrate=115200",
    "bootcmd=setenv bootargs console=ttyS0,115200 root=/dev/mtdblock5 "
    "rootfstype=squashfs,jffs2; bootm 0x94140000",
    "ethaddr=00:E0:4C:86:70:01",
    "ipaddr=192.168.1.3",
    "serverip=192.168.1.10",
    "stdin=serial",
    "stdout=serial",
    "stderr=serial",
]


def build_uboot_env():
    data = b"".join(v.encode("ascii") + b"\x00" for v in ENV_VARS) + b"\x00"
    data += b"\xff" * (ENV_DATA_SIZE - len(data))
    crc = zlib.crc32(data) & 0xFFFFFFFF
    return struct.pack(">I", crc) + bytes([ENV_FLAG]) + data


def decompress_lzma_alone(payload):
    """Decode an LZMA-alone stream, falling back to 7z for lc=5 streams."""
    try:
        return lzma.decompress(payload, format=lzma.FORMAT_ALONE)
    except Exception:
        pass

    for tool in ("7z", "7za"):
        if not shutil.which(tool):
            continue
        with tempfile.NamedTemporaryFile(suffix=".lzma") as f:
            f.write(payload)
            f.flush()
            r = subprocess.run([tool, "x", "-so", f.name],
                               stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
        if r.stdout:
            return r.stdout
    return None


def patch_kernel(kernel, patch_rootfs, fix_ndelay):
    if kernel[:4] != UIMAGE_MAGIC:
        sys.exit("kernel is not a uImage (bad magic %s)" % kernel[:4].hex())
    size = struct.unpack(">I", kernel[0x0C:0x10])[0]
    if 64 + size > len(kernel):
        sys.exit("kernel uImage payload is truncated")
    payload = kernel[64:64 + size]
    raw = decompress_lzma_alone(payload)
    if raw is None:
        print("warning: cannot decompress kernel payload (need 7z for lc=5 "
              "streams); keeping the original kernel", file=sys.stderr)
        return kernel

    changed = False
    old_root = b"root=/dev/mtdblock7"
    new_root = b"root=/dev/mtdblock5"
    count = raw.count(old_root) if patch_rootfs else 0
    if count:
        raw = raw.replace(old_root, new_root)
        changed = True
        print("  patched kernel cmdline: %d occurrence(s) %s -> %s"
              % (count, old_root.decode(), new_root.decode()))

    if fix_ndelay:
        for off, old, new in NDELAY_PATCHES:
            if raw[off:off + len(old)] == old:
                raw = raw[:off] + new + raw[off + len(new):]
                changed = True
            else:
                print("warning: __ndelay patch offset 0x%x does not match, "
                      "skipped" % off, file=sys.stderr)

    if not changed:
        return kernel

    payload = lzma.compress(raw, format=lzma.FORMAT_ALONE, filters=LZMA_FILTERS)
    hdr = bytearray(kernel[:64])
    hdr[0x0C:0x10] = struct.pack(">I", len(payload))
    hdr[0x18:0x1C] = struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)
    hdr[0x04:0x08] = b"\x00\x00\x00\x00"
    hdr[0x04:0x08] = struct.pack(">I", zlib.crc32(bytes(hdr)) & 0xFFFFFFFF)
    return bytes(hdr) + payload


def extract_boot_stage1(boot):
    lzma_stream = boot[FW_BOOT_LZMA_OFF:]
    try:
        return lzma.decompress(lzma_stream, format=lzma.FORMAT_ALONE)
    except Exception as exc:
        print("warning: cannot extract U-Boot stage1: %s" % exc,
              file=sys.stderr)
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("firmware", help="vendor upgrade image (AC100v6.bin)")
    ap.add_argument("-o", "--out", default="ac100v6-flash.bin",
                    help="output flash image (default: ac100v6-flash.bin)")
    ap.add_argument("--kernel", help="override kernel uImage")
    ap.add_argument("--rootfs", help="override squashfs rootfs")
    ap.add_argument("--extract", metavar="DIR",
                    help="also write boot.stage1 and kernel.bin to DIR")
    ap.add_argument("--no-patch-rootfs", action="store_true",
                    help="do not rewrite root=/dev/mtdblock7 to mtdblock5")
    ap.add_argument("--fix-ndelay", action="store_true",
                    help="apply the __ndelay divisor fix (optional speedup)")
    args = ap.parse_args()

    fw = open(args.firmware, "rb").read()
    if len(fw) < FW_ROOTFS_OFF + FW_ROOTFS_SIZE:
        sys.exit("%s: file is too small for the TL-AC100 v6 layout"
                 % args.firmware)

    boot = fw[:FW_BOOT_SIZE]
    if args.kernel:
        kernel = open(args.kernel, "rb").read()
    else:
        if fw[FW_KERNEL_OFF:FW_KERNEL_OFF + 4] != UIMAGE_MAGIC:
            sys.exit("kernel uImage magic not found at 0x%x" % FW_KERNEL_OFF)
        size = struct.unpack(">I", fw[FW_KERNEL_OFF + 0x0C:
                                     FW_KERNEL_OFF + 0x10])[0]
        kernel = fw[FW_KERNEL_OFF:FW_KERNEL_OFF + 64 + size]
    rootfs = (open(args.rootfs, "rb").read() if args.rootfs else
              fw[FW_ROOTFS_OFF:FW_ROOTFS_OFF + FW_ROOTFS_SIZE])

    if rootfs[:4] != SQUASHFS_MAGIC:
        sys.exit("rootfs is not a squashfs image (bad magic %s)"
                 % rootfs[:4].hex())
    if len(kernel) > KERNEL_SIZE:
        sys.exit("kernel does not fit the k0 partition")
    if len(rootfs) > ROOTFS_SIZE:
        sys.exit("rootfs does not fit the r0 partition")

    kernel = patch_kernel(kernel, not args.no_patch_rootfs, args.fix_ndelay)

    env = build_uboot_env()
    flash = bytearray(b"\xff" * FLASH_SIZE)
    flash[BOOT_OFF:BOOT_OFF + len(boot)] = boot
    flash[ENV_OFF:ENV_OFF + len(env)] = env
    flash[ENV2_OFF:ENV2_OFF + len(env)] = env
    flash[KERNEL_OFF:KERNEL_OFF + len(kernel)] = kernel
    flash[ROOTFS_OFF:ROOTFS_OFF + len(rootfs)] = rootfs

    with open(args.out, "wb") as f:
        f.write(flash)

    if args.extract:
        os.makedirs(args.extract, exist_ok=True)
        stage1 = extract_boot_stage1(boot)
        if stage1:
            path = os.path.join(args.extract, "boot.stage1")
            open(path, "wb").write(stage1)
            print("  wrote %s (%d bytes)" % (path, len(stage1)))
        path = os.path.join(args.extract, "kernel.bin")
        open(path, "wb").write(kernel)
        print("  wrote %s (%d bytes)" % (path, len(kernel)))

    print("wrote %s (%d bytes)" % (args.out, len(flash)))
    print("  boot     %#x at 0x%06x" % (len(boot), BOOT_OFF))
    print("  env      %#x at 0x%06x / 0x%06x" % (len(env), ENV_OFF, ENV2_OFF))
    print("  kernel   %#x at 0x%06x" % (len(kernel), KERNEL_OFF))
    print("  rootfs   %#x at 0x%06x" % (len(rootfs), ROOTFS_OFF))


if __name__ == "__main__":
    main()
