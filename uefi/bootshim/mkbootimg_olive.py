#!/usr/bin/env python3
import gzip
import hashlib
import os
import struct
import sys

def pad_to(data: bytes, align: int) -> bytes:
    rem = len(data) % align
    if rem:
        return data + b"\x00" * (align - rem)
    return data

def main():
    if len(sys.argv) != 4:
        print(f"Usage: {sys.argv[0]} <OLIVE_EFI.fd> <fdt.dtb> <out_uefi.img>")
        sys.exit(1)

    fd_path, dtb_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(fd_path, "rb") as f:
        fd_data = f.read()
    with open(dtb_path, "rb") as f:
        dtb_data = f.read()

    # OLIVE_EFI.fd already has the 32KB ARM64 Linux Image header at offset 0.
    # Gzip it and append stock DTB to form Image.gz-dtb for Qualcomm LK.
    gz_image = gzip.compress(fd_data, compresslevel=9)
    kernel_blob = gz_image + dtb_data

    # Match stock boot.img header (olive, header_version=1, page_size=2048)
    page_size = 2048
    kernel_size = len(kernel_blob)
    kernel_addr = 0x80008000
    ramdisk_size = 0
    ramdisk_addr = 0x81000000
    second_size = 0
    second_addr = 0x00000000
    tags_addr = 0x80000100
    header_version = 1
    os_version = 0x200001A6
    name = b""
    cmdline = (
        b"androidboot.hardware=qcom console=ttyMSM0,115200,n8 "
        b"earlycon=msm_hsl_uart,0x78b0000"
    )
    extra_cmdline = b""

    h = hashlib.sha1()
    h.update(kernel_blob)
    h.update(struct.pack("<I", kernel_size))
    h.update(struct.pack("<I", ramdisk_size))
    h.update(struct.pack("<I", second_size))
    img_id = h.digest() + b"\x00" * 12

    hdr = bytearray(page_size)
    struct.pack_into(
        "<8sIIIIIIIIII16s512s32s1024sIQI",
        hdr,
        0,
        b"ANDROID!",
        kernel_size,
        kernel_addr,
        ramdisk_size,
        ramdisk_addr,
        second_size,
        second_addr,
        tags_addr,
        page_size,
        header_version,
        os_version,
        name.ljust(16, b"\x00"),
        cmdline.ljust(512, b"\x00"),
        img_id,
        extra_cmdline.ljust(1024, b"\x00"),
        0,      # recovery_dtbo_size
        0,      # recovery_dtbo_offset
        1648,   # header_size (v1)
    )

    with open(out_path, "wb") as f:
        f.write(hdr)
        f.write(pad_to(kernel_blob, page_size))

    print(f"Built {out_path}: {os.path.getsize(out_path)} bytes (kernel_blob={kernel_size} bytes)")

if __name__ == "__main__":
    main()
