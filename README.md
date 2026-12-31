# Arbator

Get the code from https://github.com/lark/qemu. This repository contains
Arbator meta information that is not suitable for QEMU upstream: model notes,
per-model flash image build scripts, launch scripts, and optional firmware
performance notes. The code is constantly rebased to QEMU release branches,
and Arbator snapshot branches/releases will be created when the code is ready.

## Directory Layout

```
arbator/
├── README.md
├── tl-ac100-v3/
│   ├── build_flash.py              # vendor firmware -> 16 MiB flash
│   └── run.sh                      # launch QEMU
├── tl-ac100-v6/
│   ├── build_flash.py              # vendor firmware -> 16 MiB flash
│   └── run.sh                      # launch QEMU
├── tl-r5408pb-ac/
│   ├── build_flash.py              # vendor firmware -> 32 MiB flash
│   └── run.sh                      # launch QEMU
└── h3c-mini-m60/
    ├── build_flash.py              # vendor firmware -> 32 MiB flash
    └── run.sh                      # launch QEMU
```

## Building

Requirements: the usual QEMU build dependencies (gcc, pkg-config, ninja,
glib-2.0, etc.) plus `liblzma-dev` (the Octeon model needs `CONFIG_LZMA` to
decompress the kernel directly from flash). Add `libslirp` if you want
user-mode networking.

```sh
cd /path/to/qemu
./configure --target-list=mips64-softmmu,mips-softmmu,arm-softmmu --enable-slirp
ninja -C build
```

Outputs:

| Target | Binary | Models |
| --- | --- | --- |
| `mips-softmmu` | `build/qemu-system-mips` | `tl-ac100-v3`, `tl-ac100-v6` |
| `mips64-softmmu` | `build/qemu-system-mips64` | `h3c-mini-m60` |
| `arm-softmmu` | `build/qemu-system-arm` | `tl-r5408pb-ac` |

Verify that the Arbator models are registered:

```sh
build/qemu-system-mips64 -M arbator,model=list
build/qemu-system-mips   -M arbator,model=list
build/qemu-system-arm    -M arbator,model=list
```

The system may already have a distribution `qemu-system-*` package installed.
`ARBATOR_PATH` is an optional directory prefix (include the trailing slash) for
the Arbator-enabled binaries; when it is empty, the normal `PATH` is searched:

```sh
./tl-ac100-v3/run.sh                                  # use qemu-system-mips from PATH
ARBATOR_PATH=/path/to/qemu/build/ ./tl-ac100-v3/run.sh
```

## Supported Models

| Model | Vendor / Product | SoC / CPU | RAM | Flash | Ports | QEMU target | Build script |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `tl-ac100-v3` | TP-Link TL-AC100 v3.0 | QCA9561 / MIPS 74Kf | 128 MiB | 16 MiB | 5 | `qemu-system-mips` | `tl-ac100-v3/build_flash.py` |
| `tl-ac100-v6` | TP-Link TL-AC100 v6.0 | RTL8198D / MIPS 34Kf | 256 MiB | 16 MiB | 5 | `qemu-system-mips` | `tl-ac100-v6/build_flash.py` |
| `h3c-mini-m60` | H3C MiniGR1B0 (MiniGR60) | Octeon CN30xx / Octeon71XX (MIPS64) | 256 MiB | 32 MiB (W25Q256) | 5 (AGL host NIC) | `qemu-system-mips64` | `h3c-mini-m60/build_flash.py` |
| `tl-r5408pb-ac` | TP-Link TL-R5408PB-AC | EcoNet EN7562CT (EN7523 family) / Cortex-A15 | 512 MiB | 32 MiB | 8 | `qemu-system-arm` | `tl-r5408pb-ac/build_flash.py` |

> `tl-r470tp-v6` (TP-Link TL-R470T+ v6, 5 ports) also has a platform
> descriptor registered in QEMU, but no verified firmware or flash build
> recipe exists yet, so it is not listed as supported.

## Usage

### Common Options

```sh
export ARBATOR_PATH=/usr/local/bin/   # optional; empty uses PATH
"${ARBATOR_PATH}qemu-system-<arch>" \
    -M arbator,model=<model>,flash=<flash.img>[,portN=...] \
    -nographic -serial mon:stdio
```

- `model=<name>`: model name from the table above; `model=list` prints all
  registered models.
- `flash=<file>`: NOR flash image. QEMU opens it read-write and the guest can
  modify it; copy the pristine image before each run if you want repeatable
  results.
- `portN=<backend>`: binds panel port N (hardware panel order) to a host
  backend: a tap name (`tap0` or `tap:tap0`), `user` (SLIRP), or
  `id:<netdev>` (an existing `-netdev`). Unset ports stay unconnected.
- MIPS models also accept `cmdline=<string>`, `urm=on` (URM debug tracing),
  and `use-bootloader=on` (Octeon bootloader boot).
- The `h3c-mini-m60` model has no switch model and therefore no `portN`
  endpoints; attach its AGL host NIC with `-nic ...,model=octeon-agl`.

Each model directory has a `run.sh` that sets the defaults below. Override
`ARBATOR_PATH` to select the QEMU build; all other settings are environment
variables.

### TL-AC100 v3.0 (`tl-ac100-v3`)

```sh
python3 tl-ac100-v3/build_flash.py AC100v3.bin -o tl-ac100-v3/ac100v3-flash.bin
ARBATOR_PATH=/path/to/qemu/build/ ./tl-ac100-v3/run.sh
```

Equivalent manual command:

```sh
ARBATOR_PATH=/usr/local/bin/   # optional; empty uses PATH
"${ARBATOR_PATH}qemu-system-mips" \
    -M arbator,model=tl-ac100-v3,flash=ac100v3-flash.bin,port1=user \
    -m 128M -nographic -serial mon:stdio
```

The build script extracts bootloader, tpHeader, kernel and rootfs from the
vendor upgrade image, generates the U-Boot environment and an empty JFFS2
backup partition, and assembles a 16 MiB image matching the vendor partition
table. `--kernel` / `--rootfs` can replace the vendor components.

### TL-AC100 v6.0 (`tl-ac100-v6`)

```sh
python3 tl-ac100-v6/build_flash.py AC100v6.bin \
    -o tl-ac100-v6/ac100v6-flash.bin --extract tl-ac100-v6/
ARBATOR_PATH=/path/to/qemu/build/ ./tl-ac100-v6/run.sh
```

The script extracts bootloader, kernel and rootfs and generates the redundant
U-Boot environment. By default it rewrites the kernel command line
`root=/dev/mtdblock7` to `root=/dev/mtdblock5` (the single-image layout where
r0 is mtdblock5). Decompressing the vendor kernel needs `7z`/`7za` for `lc=5`
LZMA streams; if unavailable the original kernel is kept.

- `--extract DIR` writes `boot.stage1` (required as `uboot=` by the model) and
  `kernel.bin`.
- `--fix-ndelay` applies the optional `__ndelay` divisor fix.
- `--no-patch-rootfs` skips the command-line rewrite.

Manual command:

```sh
ARBATOR_PATH=/usr/local/bin/   # optional; empty uses PATH
"${ARBATOR_PATH}qemu-system-mips" \
    -M arbator,model=tl-ac100-v6,flash=ac100v6-flash.bin,uboot=boot.stage1,port1=user \
    -m 256M -nographic -serial mon:stdio
```

### H3C MiniGR1B0 (`h3c-mini-m60`)

```sh
python3 h3c-mini-m60/build_flash.py MiniGR1B0V100R010.bin \
    -o h3c-mini-m60/h3c-mini-m60-flash.bin
ARBATOR_PATH=/path/to/qemu/build/ ./h3c-mini-m60/run.sh
```

- The output is a 32 MiB image (W25Q256) with the vendor upgrade image placed
  verbatim at `0xE0000` (kernel1 partition). The model's informational
  `Flash: 16 MB` log line comes from the platform descriptor; the fitted
  flash part is still a 32 MiB W25Q256, so the image must be 32 MiB.
- The model boots the LZMA kernel directly from the kernel partition, so the
  bootloader region can stay erased. Use `--bootloader <0xE0000 bytes>` or
  `--base <existing flash image>` to preserve it.
- Manual command (single AGL host NIC):

```sh
ARBATOR_PATH=/usr/local/bin/   # optional; empty uses PATH
"${ARBATOR_PATH}qemu-system-mips64" \
    -M arbator,model=h3c-mini-m60,flash=h3c-mini-m60-flash.bin \
    -m 256M -nographic -serial mon:stdio \
    -nic user,model=octeon-agl,net=192.168.1.0/24
```

### TL-R5408PB-AC (`tl-r5408pb-ac`)

```sh
python3 tl-r5408pb-ac/build_flash.py \
    "TL-R5408PB-AC V1.0_1.0.3_Build_240117_Rel.80391n.bin" \
    -o tl-r5408pb-ac/r5408-flash.bin --extract tl-r5408pb-ac/
ARBATOR_PATH=/path/to/qemu/build/ ./tl-r5408pb-ac/run.sh
```

- The script locates the HDR2 kernel container, tp_header, rootfs squashfs and
  rootfs_data in the vendor upgrade image and builds a 32 MiB flash image.
- The UC config container is extracted from `etc/usr_conf_data` inside the
  rootfs squashfs (requires `unsquashfs`) and placed in the config partition;
  `tdmp_config` stays erased to avoid the dms stack overflow. Use
  `--uc-config <file>` to override it.
- `--extract DIR` writes the decompressed `kernel.bin` (needed by `-kernel`)
  and the vendor `board.dtb`. QEMU normally uses its own generated
  `tl-r5408pb-ac.dtb`; pass `DTB=<file>` only to override it.
- Manual command:

```sh
ARBATOR_PATH=/usr/local/bin/   # optional; empty uses PATH
"${ARBATOR_PATH}qemu-system-arm" \
    -M arbator,model=tl-r5408pb-ac,flash=r5408-flash.bin,port1=user \
    -kernel kernel.bin \
    -append "root=/dev/mtdblock8 ro console=ttyS0,115200n8 earlycon init=/etc/preinit" \
    -smp 1 -nographic -serial mon:stdio
```

## Optional Firmware Performance Optimizations

These are optional, listed roughly from highest to lowest impact:

1. **Reduce guest userspace startup work**
   - `tl-r5408pb-ac`: use `init=/bin/sh` or a stripped preinit/fastboot script
     to skip the vendor userspace; load only the modules needed for testing.
   - `h3c-mini-m60`: direct flash kernel boot (the default) already skips the
     bootloader; trim unnecessary rootfs init scripts/services as well.
   - `tl-ac100-v3`: replace the vendor kernel/rootfs via `--kernel` /
     `--rootfs` with a rebuilt minimal kernel and rootfs.

2. **Fix slow firmware delay loops**
   - `tl-ac100-v6`: `--fix-ndelay` patches the kernel `__ndelay` constant so
     PHY initialization does not spin in a long delay loop under TCG. Only two
     instructions in the decompressed vmlinux are changed, then the uImage is
     recompressed with a valid header CRC.

3. **QEMU runtime options**
   - For timing-sensitive firmware, try `-icount shift=2` to bind virtual time
     to instruction count and avoid TCG initialization races.
   - Use `-display none -monitor none -serial mon:stdio` (or redirect serial to
     a file) to reduce host I/O and display overhead.
   - Do not add extra `-smp` CPUs for these single-core boards;
     `tl-r5408pb-ac` only models the boot CPU.
   - Keep a separate copy of the flash image for each test so writes from a
     previous boot do not affect later runs.

## License

Copyright (C) 2026 Wang Jian <larkwang@gmail.com>

This repository is licensed under the GNU General Public License, version 2
or (at your option) any later version. See [LICENSE](LICENSE) for the full
license text.
