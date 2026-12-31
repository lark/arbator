#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Wang Jian <larkwang@gmail.com>

"""Build a 32 MiB NOR flash image for the TP-Link TL-R5408PB-AC.

Input is the vendor web-upgrade image.  The upgrade image carries the flash
partition table ("tp_header") verbatim in the 64 KiB block right before the
HDR2 kernel container; the vendor kernel reads that block from the fixed
offset 0xa70000 and uses its +0xc0 description string as part of the UC
config key.  The default UC config container is extracted from the rootfs
squashfs (etc/usr_conf_data); the tdmp_config partition is left erased on
purpose to avoid the dms stack overflow on large containers.

--extract DIR also writes the decompressed kernel Image and board DTB for
QEMU (-kernel / -dtb).
"""

import argparse
import lzma
import os
import shutil
import struct
import subprocess
import sys
import tempfile

FLASH_SIZE = 32 * 1024 * 1024

TP_HEADER_OFF = 0xA70000
TP_HEADER_SIZE = 0x10000

FW_DESC_OFF = 0xC0
FW_DESC_LEN = 12

TP_FACTORY_BOOT = 0x28
TP_KERNEL = 0x50
TP_ROOTFS = 0x60
TP_ROOTFS_DATA = 0x68

CONFIG_OFF = 0xA0000
CONFIG_SIZE = 0x6D0000

DEADC0DE = b"\xde\xad\xc0\xde"

# Offsets inside the HDR2 container.
HDR2_DTB_OFF = 0x1FC
HDR2_KERNEL_LZMA_OFF = 0x21D4


def align_up(value, align):
    return (value + align - 1) & ~(align - 1)


def be32(buf, off):
    return struct.unpack(">I", buf[off:off + 4])[0]


def extract_uc_config(rootfs_img):
    """Return etc/usr_conf_data from the rootfs squashfs, or None."""
    if not shutil.which("unsquashfs"):
        return None
    with tempfile.NamedTemporaryFile(suffix=".sqfs") as f:
        f.write(rootfs_img)
        f.flush()
        r = subprocess.run(["unsquashfs", "-cat", f.name,
                            "etc/usr_conf_data"],
                           stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL)
    return r.stdout or None


def extract_boot_images(src, hdr, hdr_size, payload_size, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    total = hdr_size + payload_size

    dtb_off = hdr + HDR2_DTB_OFF
    if src[dtb_off:dtb_off + 4] == b"\xd0\x0d\xfe\xed":
        dtb_size = struct.unpack(">I", src[dtb_off + 4:dtb_off + 8])[0]
        dtb = src[dtb_off:dtb_off + dtb_size]
        path = os.path.join(out_dir, "board.dtb")
        open(path, "wb").write(dtb)
        print("  wrote %s (%d bytes)" % (path, len(dtb)))
    else:
        print("warning: DTB magic not found in HDR2 container",
              file=sys.stderr)

    lz_off = hdr + HDR2_KERNEL_LZMA_OFF
    lz = src[lz_off:hdr + total]
    try:
        kernel = lzma.decompress(lz)
    except Exception as exc:
        print("warning: cannot decompress kernel: %s" % exc, file=sys.stderr)
        return
    path = os.path.join(out_dir, "kernel.bin")
    open(path, "wb").write(kernel)
    print("  wrote %s (%d bytes)" % (path, len(kernel)))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("firmware", nargs="?", help="vendor upgrade image")
    ap.add_argument("--src", dest="firmware_opt", help=argparse.SUPPRESS)
    ap.add_argument("-o", "--out", default="tl-r5408pb-ac-flash.bin",
                    help="output 32 MiB image "
                         "(default: tl-r5408pb-ac-flash.bin)")
    ap.add_argument("--uc-config",
                    help="UC config container (default: extract "
                         "etc/usr_conf_data from the firmware squashfs)")
    ap.add_argument("--extract", metavar="DIR",
                    help="also write kernel.bin and board.dtb to DIR")
    args = ap.parse_args()

    firmware = args.firmware or args.firmware_opt
    if not firmware:
        ap.error("firmware image is required")
    src = open(firmware, "rb").read()

    hdr = src.find(b"HDR2")
    if hdr < TP_HEADER_SIZE:
        sys.exit("%s: HDR2 kernel container not found" % firmware)
    hdr_size = struct.unpack("<I", src[hdr + 4:hdr + 8])[0]
    payload_size = struct.unpack("<I", src[hdr + 8:hdr + 12])[0]
    kernel_img = src[hdr:hdr + hdr_size + payload_size]

    tp_header = src[hdr - TP_HEADER_SIZE:hdr]
    factory_boot_base = be32(tp_header, TP_FACTORY_BOOT)
    factory_boot_size = be32(tp_header, TP_FACTORY_BOOT + 4)
    kernel_base = be32(tp_header, TP_KERNEL)
    tp_size = be32(tp_header, TP_KERNEL + 4)
    kernel_payload = be32(tp_header, TP_KERNEL + 12)
    rootfs_base = be32(tp_header, TP_ROOTFS)
    rootfs_size = be32(tp_header, TP_ROOTFS + 4)
    rootfs_data_base = be32(tp_header, TP_ROOTFS_DATA)
    rootfs_data_size = be32(tp_header, TP_ROOTFS_DATA + 4)

    if kernel_base != TP_HEADER_OFF or tp_size != TP_HEADER_SIZE:
        sys.exit("%s: unexpected tp_header location %#x/%#x"
                 % (firmware, kernel_base, tp_size))
    if len(kernel_img) > kernel_payload:
        sys.exit("kernel container (%#x) does not fit the kernel partition"
                 % len(kernel_img))

    sqfs = src.find(b"hsqs")
    if sqfs < 0:
        sys.exit("%s: squashfs superblock not found" % firmware)
    sqfs_used = struct.unpack("<Q", src[sqfs + 40:sqfs + 48])[0]
    rootfs_img = src[sqfs:sqfs + align_up(sqfs_used, 64 * 1024)]
    if len(rootfs_img) > rootfs_size:
        sys.exit("squashfs (%#x) does not fit the rootfs partition"
                 % len(rootfs_img))

    jffs = src.find(DEADC0DE, sqfs)
    if jffs < 0:
        sys.exit("%s: rootfs_data image not found" % firmware)
    rootfs_data_img = src[jffs:jffs + rootfs_data_size]
    if len(rootfs_data_img) != rootfs_data_size:
        sys.exit("%s: truncated rootfs_data image" % firmware)

    img = bytearray(b"\xff" * FLASH_SIZE)
    img[factory_boot_base:factory_boot_base + factory_boot_size] = \
        src[0:factory_boot_size]
    img[kernel_base:kernel_base + TP_HEADER_SIZE] = tp_header
    img[kernel_base + tp_size:
        kernel_base + tp_size + len(kernel_img)] = kernel_img
    img[rootfs_base:rootfs_base + len(rootfs_img)] = rootfs_img
    img[rootfs_data_base:rootfs_data_base + len(rootfs_data_img)] = \
        rootfs_data_img

    uc = b""
    if args.uc_config:
        uc = open(args.uc_config, "rb").read()
    else:
        uc = extract_uc_config(rootfs_img) or b""
    if uc:
        if len(uc) > CONFIG_SIZE:
            sys.exit("UC config container too large")
        img[CONFIG_OFF:CONFIG_OFF + len(uc)] = uc
    else:
        print("warning: no UC config container, config partition stays empty",
              file=sys.stderr)

    with open(args.out, "wb") as f:
        f.write(img)

    if args.extract:
        extract_boot_images(src, hdr, hdr_size, payload_size, args.extract)

    desc = tp_header[FW_DESC_OFF:FW_DESC_OFF + FW_DESC_LEN]
    print("wrote %s" % args.out)
    print("  tp_header        %#x at %#x (fw desc %r)"
          % (TP_HEADER_SIZE, kernel_base, desc.decode("ascii", "replace")))
    print("  kernel container %#x at %#x"
          % (len(kernel_img), kernel_base + tp_size))
    print("  squashfs         %#x at %#x" % (len(rootfs_img), rootfs_base))
    print("  rootfs_data      %#x at %#x"
          % (len(rootfs_data_img), rootfs_data_base))
    print("  uc config        %#x at %#x" % (len(uc), CONFIG_OFF))


if __name__ == "__main__":
    main()
