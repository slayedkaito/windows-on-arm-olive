#!/usr/bin/env python3
"""
Builds the complete AmiaXf Windows PE 11 22H2 ARM64 Hardware & Accessibility Kit for Xiaomi Redmi 8 (olive / SDM439):
  1. Generates exact ARM64 import libraries (.lib) directly from WinPE's own ntoskrnl.exe, kernel32.dll, user32.dll, gdi32.dll.
  2. Compiles OliveTouch.sys (ARMv8.0-A Windows 11 ARM64 kernel driver for Novatek NT36525B TLMM SPI touchscreen) & test-signs it.
  3. Compiles AmiaXfWinPE.exe (Native Win32 ARM64 Touch Pointer Daemon + Accessibility Menu + Floating QWERTY On-Screen Keyboard).
  4. Patches BCD on sd_stage to enable testsigning & nointegritychecks.
  5. Patches SYSTEM & SOFTWARE hives inside boot.wim (registers OliveTouch service & trusts test code-signing CA),
     writes custom startnet.cmd, and updates boot.wim via wimupdate!
"""
import hashlib
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = pathlib.Path(os.environ.get("OLIVE_WINPE_WORK", REPO_ROOT / "work" / "winpe_drv"))
SYS_DIR = WORK / "sys"
LIB_DIR = WORK / "libs"
SRC_DIR = WORK / "src"
OUT_DIR = WORK / "out"
CERT_DIR = WORK / "cert"
SD_STAGE = pathlib.Path(os.environ.get("OLIVE_SD_STAGE", REPO_ROOT / "work" / "winpe_22h2" / "sd_stage"))
WIN_MIRROR = pathlib.Path(os.environ.get("OLIVE_KIT_OUT", REPO_ROOT / "work" / "winpe_22h2" / "olive_kit"))

for d in (LIB_DIR, SRC_DIR, OUT_DIR, CERT_DIR, SD_STAGE, WIN_MIRROR):
    d.mkdir(parents=True, exist_ok=True)


def run(cmd, **kw):
    print("+", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def patch_driver_sections_not_paged(pe_path: pathlib.Path):
    """Set IMAGE_SCN_MEM_NOT_PAGED (0x08000000) on non-discardable sections (matching null.sys) & update PE checksum."""
    data = bytearray(pe_path.read_bytes())
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    optsz = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    sec_off = opt + optsz
    for i in range(nsec):
        off = sec_off + i * 40
        nm = data[off:off + 8].rstrip(b"\x00")
        ch = struct.unpack_from("<I", data, off + 36)[0]
        if nm != b".reloc" and (ch & 0x02000000) == 0:
            ch |= 0x08000000  # IMAGE_SCN_MEM_NOT_PAGED
            struct.pack_into("<I", data, off + 36, ch)
    # Recompute PE checksum
    csum_off = opt + 64
    struct.pack_into("<I", data, csum_off, 0)
    s = 0
    for i in range(0, len(data), 2):
        w = data[i] | ((data[i + 1] << 8) if i + 1 < len(data) else 0)
        s += w
        s = (s & 0xFFFF) + (s >> 16)
    s = (s & 0xFFFF) + (s >> 16)
    struct.pack_into("<I", data, csum_off, s + len(data))
    pe_path.write_bytes(data)


def verify_arm64_pe(pe_path: pathlib.Path, expect_driver: bool = False):
    b = pe_path.read_bytes()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    opt = pe + 24
    dllch = struct.unpack_from("<H", b, opt + 70)[0]
    dds = [struct.unpack_from("<II", b, opt + 112 + i * 8) for i in range(16)]
    assert dds[0][1] == 0, f"{pe_path.name}: unexpected ExportTable size={dds[0][1]}"
    assert dds[5][0] != 0 and dds[5][1] > 0, f"{pe_path.name}: missing .reloc!"
    assert dds[10][0] != 0 and dds[10][1] == 0x140, f"{pe_path.name}: missing LoadConfig (0x140)! got {dds[10]}"
    if expect_driver:
        assert (dllch & 0x8000) == 0, f"{pe_path.name}: driver must NOT set TSAWARE (0x8000)!"
    print(f"  PE VERIFIED {pe_path.name}: dllch={hex(dllch)} Reloc={hex(dds[5][0])}({hex(dds[5][1])}) LoadCfg={hex(dds[10][0])}(0x140) IAT={hex(dds[12][0])}", flush=True)


# Standard Windows 11 22H2 ARM64 IMAGE_LOAD_CONFIG_DIRECTORY64 (0x140 bytes)
# Provides both DD[10] LoadConfig AND a clean DIR64 .reloc entry (via SecurityCookie) with ZERO ExportTable!
LOAD_CONFIG_C = r"""
uint64_t __security_cookie = 0x2B992DDFA232ULL;
typedef struct _AMIAXF_LOAD_CONFIG64 {
  uint32_t Size; uint32_t TimeDateStamp; uint16_t MajorVersion; uint16_t MinorVersion;
  uint32_t GlobalFlagsClear; uint32_t GlobalFlagsSet; uint32_t CriticalSectionDefaultTimeout;
  uint64_t DeCommitFreeBlockThreshold; uint64_t DeCommitTotalFreeThreshold; uint64_t LockPrefixTable;
  uint64_t MaximumAllocationSize; uint64_t VirtualMemoryThreshold; uint64_t ProcessAffinityMask;
  uint32_t ProcessHeapFlags; uint16_t CSDVersion; uint16_t DependentLoadFlags; uint64_t EditList;
  uint64_t SecurityCookie; uint64_t SEHandlerTable; uint64_t SEHandlerCount;
  uint64_t GuardCFCheckFunctionPointer; uint64_t GuardCFDispatchFunctionPointer;
  uint64_t GuardCFFunctionTable; uint64_t GuardCFFunctionCount; uint32_t GuardFlags;
  uint16_t CodeIntegrityFlags; uint16_t CodeIntegrityCatalog; uint32_t CodeIntegrityCatalogOffset; uint32_t CodeIntegrityReserved;
  uint64_t GuardAddressTakenIatEntryTable; uint64_t GuardAddressTakenIatEntryCount;
  uint64_t GuardLongJumpTargetTable; uint64_t GuardLongJumpTargetCount;
  uint64_t DynamicValueRelocTable; uint64_t CHPEMetadataPointer;
  uint64_t GuardRFFailureRoutine; uint64_t GuardRFFailureRoutineFunctionPointer;
  uint32_t DynamicValueRelocTableOffset; uint16_t DynamicValueRelocTableSection; uint16_t Reserved2;
  uint64_t GuardRFVerifyStackPointerFunctionPointer; uint32_t HotPatchTableOffset; uint32_t Reserved3;
  uint64_t EnclaveConfigurationPointer; uint64_t VolatileMetadataPointer;
  uint64_t GuardEHContinuationTable; uint64_t GuardEHContinuationCount;
  uint64_t GuardXFGCheckFunctionPointer; uint64_t GuardXFGDispatchFunctionPointer;
  uint64_t GuardXFGTableDispatchFunctionPointer; uint64_t CastGuardOsDeterminedFailureMode;
  uint64_t GuardMemcpyFunctionPointer;
} AMIAXF_LOAD_CONFIG64;
_Static_assert(sizeof(AMIAXF_LOAD_CONFIG64) == 0x140, "LoadConfig must be 0x140 bytes");
__attribute__((used)) const AMIAXF_LOAD_CONFIG64 _load_config_used = {
  .Size = sizeof(AMIAXF_LOAD_CONFIG64),
  .SecurityCookie = (uint64_t)&__security_cookie,
};
"""


# ---------------------------------------------------------------------------
# 1. Generate exact ARM64 .lib import libraries from WinPE's own binaries
# ---------------------------------------------------------------------------
def build_import_lib(dll_name: str, lib_name: str):
    src = SYS_DIR / dll_name
    out_def = LIB_DIR / f"{lib_name}.def"
    out_lib = LIB_DIR / f"{lib_name}.lib"
    out = subprocess.check_output(["llvm-readobj", "--coff-exports", str(src)], text=True)
    syms = []
    seen = set()
    for m in re.finditer(r"Name:\s+(\S+)", out):
        s = m.group(1)
        if s not in seen:
            seen.add(s)
            syms.append(s)
    lines = [f"LIBRARY {dll_name}", "EXPORTS"] + [f"  {s}" for s in syms]
    out_def.write_text("\n".join(lines) + "\n", encoding="utf-8")
    run(["llvm-dlltool", "-m", "arm64", "-d", str(out_def), "-l", str(out_lib)])
    print(f"  Built {out_lib.name} ({len(syms)} symbols)", flush=True)


if not (SYS_DIR / "storport.sys").exists():
    run(["wimextract", str(WORK / "boot_22h2_clean.wim"), "1", "/Windows/System32/drivers/storport.sys",
         f"--dest-dir={SYS_DIR}", "--no-acls", "--no-attributes"])

build_import_lib("ntoskrnl.exe", "ntoskrnl")
build_import_lib("storport.sys", "storport")
build_import_lib("kernel32.dll", "kernel32")
build_import_lib("user32.dll", "user32")
build_import_lib("gdi32.dll", "gdi32")


# ---------------------------------------------------------------------------
# 2. Write & Compile OliveTouch.sys (ARMv8.0-A Windows ARM64 Kernel Driver)
#    Uses hardware-verified TLMM GPIO 8/9/10/11 bit-bang SPI Mode 0 for
#    Novatek NT36525B (FW v16 already resident in SRAM from AmiaXf UEFI!).
# ---------------------------------------------------------------------------
OLIVE_TOUCH_C = r"""
#include <stdint.h>

typedef int32_t   NTSTATUS;
typedef uint8_t   BOOLEAN;
typedef uint16_t  WCHAR;
typedef uint32_t  ULONG;
typedef uint64_t  ULONG_PTR;
typedef int64_t   LONGLONG;
typedef void      *PVOID;

#define STATUS_SUCCESS            ((NTSTATUS)0x00000000L)
#define STATUS_INSUFFICIENT_RES   ((NTSTATUS)0xC000009AL)
#define STATUS_BUFFER_TOO_SMALL   ((NTSTATUS)0xC0000023L)
#define FILE_DEVICE_UNKNOWN       0x00000022U
#define DO_BUFFERED_IO            0x00000004U
#define DO_DEVICE_INITIALIZING    0x00000080U

#define IRP_MJ_CREATE             0
#define IRP_MJ_CLOSE              2
#define IRP_MJ_READ               3
#define IRP_MJ_CLEANUP            18

typedef struct _UNICODE_STRING {
  uint16_t Length;
  uint16_t MaximumLength;
  uint32_t Pad;
  WCHAR    *Buffer;
} UNICODE_STRING;

typedef struct _OLIVE_TOUCH_REPORT {
  uint32_t X;
  uint32_t Y;
  uint32_t Down;
  uint32_t Samples;
} OLIVE_TOUCH_REPORT;

// Exact ARM64 Windows 11 22H2 NT kernel imports (verified in ntoskrnl.exe)
__declspec(dllimport) void     RtlInitUnicodeString(UNICODE_STRING *Dest, const WCHAR *Src);
__declspec(dllimport) NTSTATUS IoCreateDevice(PVOID DriverObject, ULONG DeviceExtensionSize, UNICODE_STRING *DeviceName, ULONG DeviceType, ULONG DeviceCharacteristics, BOOLEAN Exclusive, PVOID *DeviceObject);
__declspec(dllimport) void     IoDeleteDevice(PVOID DeviceObject);
__declspec(dllimport) NTSTATUS IoCreateSymbolicLink(UNICODE_STRING *SymLinkName, UNICODE_STRING *DeviceName);
__declspec(dllimport) NTSTATUS IoDeleteSymbolicLink(UNICODE_STRING *SymLinkName);
__declspec(dllimport) void     IofCompleteRequest(PVOID Irp, int8_t PriorityBoost);
__declspec(dllimport) PVOID    MmMapIoSpace(uint64_t PhysicalAddress, uint64_t NumberOfBytes, uint32_t CacheType);
__declspec(dllimport) void     MmUnmapIoSpace(PVOID BaseAddress, uint64_t NumberOfBytes);
__declspec(dllimport) void     KeStallExecutionProcessor(ULONG MicroSeconds);
__declspec(dllimport) void     KeInitializeTimer(PVOID Timer);
__declspec(dllimport) void     KeInitializeDpc(PVOID Dpc, void (*Routine)(PVOID, PVOID, PVOID, PVOID), PVOID DeferredContext);
__declspec(dllimport) BOOLEAN  KeSetTimerEx(PVOID Timer, int64_t DueTime, ULONG Period, PVOID Dpc);
__declspec(dllimport) BOOLEAN  KeCancelTimer(PVOID Timer);
__declspec(dllimport) void     KeFlushQueuedDpcs(void);

// Xiaomi Redmi 8 (olive) TLMM GPIO 8..11 (MOSI=8, MISO=9, CS=10, SCLK=11)
#define TLMM_SPI_PHYS_BASE  0x01008000ULL
#define TLMM_SPI_PHYS_SIZE  0x00004000ULL
#define OFF_MOSI_IO         0x0004U
#define OFF_MISO_IO         0x1004U
#define OFF_CS_IO           0x2004U
#define OFF_SCLK_IO         0x3004U
#define NVT_EVENT_BUF_ADDR  0x21C00U
#define TOUCH_MAX_W         720U
#define TOUCH_MAX_H         1520U

static volatile uint8_t *gTlmmBase  = (volatile uint8_t *)0;
static PVOID            gDeviceObj  = (PVOID)0;
static uint32_t         gSamples    = 0;
static volatile long    gSpiLock    = 0;

static inline void MmioWr32(uint32_t Off, uint32_t Val) {
  *(volatile uint32_t *)(gTlmmBase + Off) = Val;
  __asm__ volatile("dsb sy" ::: "memory");
}

static inline uint32_t MmioRd32(uint32_t Off) {
  uint32_t v = *(volatile uint32_t *)(gTlmmBase + Off);
  __asm__ volatile("dsb sy" ::: "memory");
  return v;
}

static uint8_t SpiXferByte(uint8_t Tx) {
  uint8_t Rx = 0;
  for (int bit = 0; bit < 8; bit++) {
    MmioWr32(OFF_MOSI_IO, (Tx & 0x80U) ? 2U : 0U);
    Tx <<= 1;
    MmioWr32(OFF_SCLK_IO, 2U);
    Rx = (uint8_t)((Rx << 1) | (MmioRd32(OFF_MISO_IO) & 1U));
    MmioWr32(OFF_SCLK_IO, 0U);
  }
  return Rx;
}

static void NvtSpiWrite(uint8_t *Buf, uint32_t Len) {
  Buf[0] = (uint8_t)(Buf[0] | 0x80U);
  MmioWr32(OFF_CS_IO, 0U);
  for (uint32_t i = 0; i < Len; i++) {
    SpiXferByte(Buf[i]);
  }
  MmioWr32(OFF_CS_IO, 2U);
}

static void NvtSpiRead(uint8_t *Buf, uint32_t Len) {
  uint8_t Addr = (uint8_t)(Buf[0] & 0x7FU);
  MmioWr32(OFF_CS_IO, 0U);
  SpiXferByte(Addr);
  SpiXferByte(0x00U); // DUMMY_BYTES = 1
  for (uint32_t i = 1; i < Len; i++) {
    Buf[i] = SpiXferByte(0x00U);
  }
  MmioWr32(OFF_CS_IO, 2U);
}

static void NvtSetPage(uint32_t Addr) {
  uint8_t Buf[3];
  Buf[0] = 0xFFU;
  Buf[1] = (uint8_t)((Addr >> 15) & 0xFFU);
  Buf[2] = (uint8_t)((Addr >> 7) & 0xFFU);
  NvtSpiWrite(Buf, 3);
}

static void OlivePollHardware(OLIVE_TOUCH_REPORT *Rep) {
  uint8_t Pkt[16];
  Rep->X       = 0;
  Rep->Y       = 0;
  Rep->Down    = 0;
  Rep->Samples = ++gSamples;

  if (gTlmmBase == (volatile uint8_t *)0) {
    return;
  }

  while (__atomic_exchange_n(&gSpiLock, 1, __ATOMIC_ACQUIRE) != 0) {
    KeStallExecutionProcessor(1);
  }

  NvtSetPage(NVT_EVENT_BUF_ADDR);
  for (int i = 0; i < 16; i++) Pkt[i] = 0;
  Pkt[0] = 0x00U;
  NvtSpiRead(Pkt, 16);

  __atomic_store_n(&gSpiLock, 0, __ATOMIC_RELEASE);

  uint8_t Id  = (uint8_t)(Pkt[1] >> 3);
  uint8_t Sts = (uint8_t)(Pkt[1] & 0x07U);
  if (Id >= 1 && Id <= 10 && (Sts == 1 || Sts == 2)) {
    uint32_t X = ((uint32_t)Pkt[2] << 4) | ((uint32_t)Pkt[4] >> 4);
    uint32_t Y = ((uint32_t)Pkt[3] << 4) | ((uint32_t)Pkt[4] & 0x0FU);
    if (X <= TOUCH_MAX_W && Y <= TOUCH_MAX_H) {
      Rep->X    = X;
      Rep->Y    = Y;
      Rep->Down = 1;
    }
  }
}

static NTSTATUS OliveCreateClose(PVOID DeviceObject, PVOID Irp) {
  (void)DeviceObject;
  *(NTSTATUS *)((uint8_t *)Irp + 0x30) = STATUS_SUCCESS;
  *(ULONG_PTR *)((uint8_t *)Irp + 0x38) = 0;
  IofCompleteRequest(Irp, 0);
  return STATUS_SUCCESS;
}

static NTSTATUS OliveRead(PVOID DeviceObject, PVOID Irp) {
  (void)DeviceObject;
  uint8_t *IrpBytes = (uint8_t *)Irp;
  uint8_t *Stack    = *(uint8_t **)(IrpBytes + 0xB8);
  uint32_t ReadLen  = *(uint32_t *)(Stack + 0x08);
  PVOID    SysBuf   = *(PVOID *)(IrpBytes + 0x18);

  if (SysBuf == (PVOID)0 || ReadLen < sizeof(OLIVE_TOUCH_REPORT)) {
    *(NTSTATUS *)(IrpBytes + 0x30)  = STATUS_BUFFER_TOO_SMALL;
    *(ULONG_PTR *)(IrpBytes + 0x38) = 0;
    IofCompleteRequest(Irp, 0);
    return STATUS_BUFFER_TOO_SMALL;
  }

  OLIVE_TOUCH_REPORT Rep;
  OlivePollHardware(&Rep);
  *(OLIVE_TOUCH_REPORT *)SysBuf = Rep;

  *(NTSTATUS *)(IrpBytes + 0x30)  = STATUS_SUCCESS;
  *(ULONG_PTR *)(IrpBytes + 0x38) = sizeof(OLIVE_TOUCH_REPORT);
  IofCompleteRequest(Irp, 0);
  return STATUS_SUCCESS;
}

static void OliveUnload(PVOID DriverObject) {
  (void)DriverObject;
  UNICODE_STRING SymName;
  RtlInitUnicodeString(&SymName, L"\\DosDevices\\OliveTouch");
  IoDeleteSymbolicLink(&SymName);
  if (gDeviceObj != (PVOID)0) {
    IoDeleteDevice(gDeviceObj);
    gDeviceObj = (PVOID)0;
  }
  if (gTlmmBase != (volatile uint8_t *)0) {
    MmUnmapIoSpace((PVOID)gTlmmBase, TLMM_SPI_PHYS_SIZE);
    gTlmmBase = (volatile uint8_t *)0;
  }
}

NTSTATUS DriverEntry(PVOID DriverObject, UNICODE_STRING *RegistryPath) {
  (void)RegistryPath;
  UNICODE_STRING DevName, SymName;
  NTSTATUS Status;

  gTlmmBase = (volatile uint8_t *)MmMapIoSpace(TLMM_SPI_PHYS_BASE, TLMM_SPI_PHYS_SIZE, 0);
  if (gTlmmBase == (volatile uint8_t *)0) {
    return STATUS_INSUFFICIENT_RES;
  }

  RtlInitUnicodeString(&DevName, L"\\Device\\OliveTouch");
  RtlInitUnicodeString(&SymName, L"\\DosDevices\\OliveTouch");

  Status = IoCreateDevice(DriverObject, 0, &DevName, FILE_DEVICE_UNKNOWN, 0, 0, &gDeviceObj);
  if (Status < 0) {
    MmUnmapIoSpace((PVOID)gTlmmBase, TLMM_SPI_PHYS_SIZE);
    gTlmmBase = (volatile uint8_t *)0;
    return Status;
  }

  Status = IoCreateSymbolicLink(&SymName, &DevName);
  if (Status < 0) {
    IoDeleteDevice(gDeviceObj);
    gDeviceObj = (PVOID)0;
    MmUnmapIoSpace((PVOID)gTlmmBase, TLMM_SPI_PHYS_SIZE);
    gTlmmBase = (volatile uint8_t *)0;
    return Status;
  }

  // Verified ARM64 DEVICE_OBJECT.Flags offset = +0x30
  uint32_t *DevFlags = (uint32_t *)((uint8_t *)gDeviceObj + 0x30);
  *DevFlags |= DO_BUFFERED_IO;
  *DevFlags &= ~DO_DEVICE_INITIALIZING;

  // Verified ARM64 DRIVER_OBJECT.DriverUnload (+0x68) & MajorFunction[] (+0x70)
  uint8_t *Drv = (uint8_t *)DriverObject;
  *(PVOID *)(Drv + 0x68) = (PVOID)OliveUnload;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_CREATE  * 8) = (PVOID)OliveCreateClose;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_CLOSE   * 8) = (PVOID)OliveCreateClose;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_CLEANUP * 8) = (PVOID)OliveCreateClose;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_READ    * 8) = (PVOID)OliveRead;

  // Ensure CS HIGH & SCLK LOW idle state
  MmioWr32(OFF_CS_IO, 2U);
  MmioWr32(OFF_SCLK_IO, 0U);

  return STATUS_SUCCESS;
}
""" + LOAD_CONFIG_C

(SRC_DIR / "OliveTouch.c").write_text(OLIVE_TOUCH_C.lstrip("\n"), encoding="utf-8")
run([
    "clang", "--target=aarch64-pc-windows-msvc", "-march=armv8-a", "-mno-outline-atomics",
    "-O2", "-ffreestanding", "-fno-stack-protector", "-Wall", "-Wextra",
    "-c", str(SRC_DIR / "OliveTouch.c"), "-o", str(OUT_DIR / "OliveTouch.obj")
])
unsigned_sys = OUT_DIR / "OliveTouch_unsigned.sys"
run([
    "lld-link", "/MACHINE:ARM64", "/SUBSYSTEM:NATIVE,10.0", "/DRIVER", "/TSAWARE:NO",
    "/VERSION:10.0", "/FIXED:NO", "/BASE:0x1C0000000", "/ENTRY:DriverEntry",
    "/NODEFAULTLIB", "/OPT:REF", "/INCLUDE:_load_config_used", "/RELEASE",
    str(OUT_DIR / "OliveTouch.obj"), str(LIB_DIR / "ntoskrnl.lib"),
    f"/OUT:{unsigned_sys}"
])
patch_driver_sections_not_paged(unsigned_sys)
verify_arm64_pe(unsigned_sys, expect_driver=True)

# Create self-signed Test Code Signing cert & sign OliveTouch.sys with osslsigncode
key_p = CERT_DIR / "amiaxf_test.key"
crt_p = CERT_DIR / "amiaxf_test.crt"
der_p = CERT_DIR / "amiaxf_test.cer"
if not key_p.exists():
    run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", str(key_p), "-out", str(crt_p), "-days", "3650",
        "-subj", "/CN=AmiaXf UEFI Test Code Signing CA/O=AmiaXf/C=ID",
        "-addext", "basicConstraints=critical,CA:TRUE",
        "-addext", "keyUsage=critical,digitalSignature,keyCertSign",
        "-addext", "extendedKeyUsage=codeSigning"
    ])
    run(["openssl", "x509", "-in", str(crt_p), "-outform", "DER", "-out", str(der_p)])

signed_sys = OUT_DIR / "OliveTouch.sys"
if signed_sys.exists():
    signed_sys.unlink()
run([
    "osslsigncode", "sign",
    "-certs", str(crt_p), "-key", str(key_p),
    "-n", "AmiaXf Redmi 8 NT36525B Touch Driver",
    "-h", "sha256",
    "-in", str(OUT_DIR / "OliveTouch_unsigned.sys"),
    "-out", str(signed_sys)
])
print(f"SIGNED DRIVER READY: {signed_sys} ({signed_sys.stat().st_size} bytes)", flush=True)


# ---------------------------------------------------------------------------
# 2B. Write & Compile OliveSdStor.sys (Native Windows 11 ARM64 Virtual Storport
#     Miniport for Xiaomi Redmi 8 SDM439 SDCC2 microSD @ 0x07864000!)
#     - Reuses our 100%-hardware-verified OliveSdhciDxe.c PIO Read/Write engine!
#     - Zero DMA / SMMU faults, zero GIC IRQ races, zero sdbus.sys BSODs!
#     - PASSIVE_LEVEL worker thread for all READ/WRITE SRBs (zero DPC watchdog)!
#     - STRICTLY microSD (SDCC2 0x07864000) ONLY — NEVER touches Android eMMC!
# ---------------------------------------------------------------------------
OLIVE_SD_STOR_C = r"""
#include <stdint.h>

typedef int32_t   NTSTATUS;
typedef uint8_t   BOOLEAN;
typedef uint8_t   UCHAR;
typedef uint16_t  USHORT;
typedef uint16_t  WCHAR;
typedef uint32_t  ULONG;
typedef uint64_t  ULONG_PTR;
typedef int64_t   LONGLONG;
typedef void      *PVOID;

// Exact ARM64 Windows 11 22H2 NT kernel imports
__declspec(dllimport) PVOID    MmMapIoSpace(uint64_t PhysicalAddress, uint64_t NumberOfBytes, uint32_t CacheType);
__declspec(dllimport) void     MmUnmapIoSpace(PVOID BaseAddress, uint64_t NumberOfBytes);
__declspec(dllimport) void     KeStallExecutionProcessor(ULONG MicroSeconds);
__declspec(dllimport) void     KeInitializeSpinLock(uint64_t *SpinLock);
__declspec(dllimport) UCHAR    KeAcquireSpinLockRaiseToDpc(uint64_t *SpinLock);
__declspec(dllimport) void     KeReleaseSpinLock(uint64_t *SpinLock, UCHAR OldIrql);
__declspec(dllimport) void     KeInitializeSemaphore(PVOID Semaphore, int32_t Count, int32_t Limit);
__declspec(dllimport) int32_t  KeReleaseSemaphore(PVOID Semaphore, int32_t Increment, int32_t Adjustment, BOOLEAN Wait);
__declspec(dllimport) NTSTATUS KeWaitForSingleObject(PVOID Object, ULONG WaitReason, int8_t WaitMode, BOOLEAN Alertable, int64_t *Timeout);
__declspec(dllimport) NTSTATUS KeDelayExecutionThread(int8_t WaitMode, BOOLEAN Alertable, int64_t *Interval);
__declspec(dllimport) NTSTATUS PsCreateSystemThread(PVOID *ThreadHandle, ULONG DesiredAccess, PVOID ObjectAttributes, PVOID ProcessHandle, PVOID ClientId, void (*StartRoutine)(PVOID), PVOID StartContext);
__declspec(dllimport) NTSTATUS PsTerminateSystemThread(NTSTATUS ExitStatus);
__declspec(dllimport) NTSTATUS ZwClose(PVOID Handle);
__declspec(dllimport) NTSTATUS RtlWriteRegistryValue(ULONG RelativeTo, const WCHAR *Path, const WCHAR *ValueName, ULONG ValueType, PVOID ValueData, ULONG ValueLength);

// Exact ARM64 Windows 11 22H2 storport.sys imports (binary-verified against WinPE storport.sys)
__declspec(dllimport) ULONG    StorPortInitialize(PVOID DriverObject, PVOID RegistryPath, PVOID HwInitData, PVOID HwContext);
__declspec(dllimport) void     StorPortNotification(ULONG NotificationType, PVOID HwDeviceExtension, ...);
__declspec(dllimport) ULONG    StorPortExtendedFunction(ULONG FunctionCode, PVOID HwDeviceExtension, ...);

#define SP_RETURN_NOT_FOUND             0U
#define SP_RETURN_FOUND                 1U

#define RequestComplete                 0U
#define BusChangeDetected               7U  // Verified in WinPE vhdmp.sys @ 0x1c0024478!
#define ExtFunctionGetSystemAddress     5U  // Verified in WinPE storport.sys jump table @ 0x1c00073b8!

#define SRB_FUNCTION_EXECUTE_SCSI       0x00U
#define SRB_FUNCTION_CLAIM_DEVICE       0x02U
#define SRB_FUNCTION_IO_CONTROL         0x03U
#define SRB_FUNCTION_FLUSH              0x07U
#define SRB_FUNCTION_SHUTDOWN           0x08U
#define SRB_FUNCTION_RESET_BUS          0x10U
#define SRB_FUNCTION_RESET_DEVICE       0x11U
#define SRB_FUNCTION_PNP                0x12U
#define SRB_FUNCTION_POWER              0x13U
#define SRB_FUNCTION_WMI                0x17U
#define SRB_FUNCTION_RESET_LOGICAL_UNIT 0x20U

#define SRB_STATUS_PENDING              0x00U
#define SRB_STATUS_SUCCESS              0x01U
#define SRB_STATUS_ABORTED              0x02U
#define SRB_STATUS_ERROR                0x04U
#define SRB_STATUS_BUSY                 0x05U
#define SRB_STATUS_INVALID_REQUEST      0x06U
#define SRB_STATUS_INVALID_LUN          0x20U
#define SRB_STATUS_SELECTION_TIMEOUT    0x0AU
#define SRB_STATUS_AUTOSENSE_VALID      0x80U

#define SCSISTAT_GOOD                   0x00U
#define SCSISTAT_CHECK_CONDITION        0x02U

#define ScsiQuerySupportedControlTypes  0U
#define ScsiStopAdapter                 1U
#define ScsiRestartAdapter              2U
#define ScsiAdapterControlSuccess       0U
#define ScsiAdapterControlUnsuccessful  1U

// Binary-verified 64-bit ARM64 VIRTUAL_HW_INITIALIZATION_DATA (0xD0 bytes, checked against storport.sys & vhdmp.sys)
typedef struct _VIRTUAL_HW_INIT_DATA {
  uint32_t HwInitializationDataSize;  // +0x00 = 0xD0
  uint32_t AdapterInterfaceType;      // +0x04 = 0 (Internal)
  PVOID    HwInitialize;              // +0x08
  PVOID    HwStartIo;                 // +0x10
  PVOID    HwInterrupt;               // +0x18
  PVOID    HwFindAdapter;             // +0x20
  PVOID    HwResetBus;                // +0x28
  PVOID    HwDmaStarted;              // +0x30
  PVOID    HwAdapterState;            // +0x38
  uint32_t DeviceExtensionSize;       // +0x40
  uint32_t SpecificLuExtensionSize;   // +0x44
  uint32_t SrbExtensionSize;          // +0x48
  uint32_t NumberOfAccessRanges;      // +0x4C
  PVOID    Reserved;                  // +0x50
  uint8_t  MapBuffers;                // +0x58
  uint8_t  NeedPhysicalAddresses;     // +0x59
  uint8_t  TaggedQueuing;             // +0x5A
  uint8_t  AutoRequestSense;          // +0x5B
  uint8_t  MultipleRequestPerLu;      // +0x5C
  uint8_t  ReceiveEvent;              // +0x5D
  uint16_t VendorIdLength;            // +0x5E
  PVOID    VendorId;                  // +0x60
  uint16_t DeviceIdLength;            // +0x68
  uint16_t ReservedUshort;            // +0x6A
  uint32_t Pad6C;                     // +0x6C
  PVOID    DeviceId;                  // +0x70
  PVOID    HwAdapterControl;          // +0x78
  PVOID    HwBuildIo;                 // +0x80
  PVOID    HwFreeAdapterResources;    // +0x88
  PVOID    HwProcessServiceRequest;   // +0x90
  PVOID    HwCompleteServiceIrp;      // +0x98
  PVOID    HwInitializeTracing;       // +0xA0
  PVOID    HwCleanupTracing;          // +0xA8
  PVOID    HwTracingEnabled;          // +0xB0
  uint32_t FeatureSupport;            // +0xB8
  uint32_t SrbTypeFlags;              // +0xBC
  uint32_t AddressTypeFlags;          // +0xC0
  uint32_t Reserved2[3];              // +0xC4..+0xCF
} VIRTUAL_HW_INIT_DATA;
_Static_assert(sizeof(VIRTUAL_HW_INIT_DATA) == 0xD0, "VIRTUAL_HW_INIT_DATA must be 0xD0");

// Binary-verified 64-bit ARM64 SCSI_REQUEST_BLOCK (0x58 bytes)
typedef struct _SCSI_REQUEST_BLOCK {
  uint16_t Length;                 // +0x00
  uint8_t  Function;               // +0x02
  uint8_t  SrbStatus;              // +0x03
  uint8_t  ScsiStatus;             // +0x04
  uint8_t  PathId;                 // +0x05
  uint8_t  TargetId;               // +0x06
  uint8_t  Lun;                    // +0x07
  uint8_t  QueueTag;               // +0x08
  uint8_t  QueueAction;            // +0x09
  uint8_t  CdbLength;              // +0x0A
  uint8_t  SenseInfoBufferLength;  // +0x0B
  uint32_t SrbFlags;               // +0x0C
  uint32_t DataTransferLength;     // +0x10
  uint32_t TimeOutValue;           // +0x14
  PVOID    DataBuffer;             // +0x18
  PVOID    SenseInfoBuffer;        // +0x20
  PVOID    NextSrb;                // +0x28
  PVOID    OriginalRequest;        // +0x30
  PVOID    SrbExtension;           // +0x38
  uint32_t InternalStatus;         // +0x40
  uint32_t Reserved;               // +0x44
  uint8_t  Cdb[16];                // +0x48..+0x57
} SCSI_REQUEST_BLOCK;
_Static_assert(sizeof(SCSI_REQUEST_BLOCK) == 0x58, "SCSI_REQUEST_BLOCK must be 0x58");

// Qualcomm SDM439 SDCC2 (microSD ONLY!) + GCC_SDCC2 physical bases
#define SDCC2_CORE_PHYS          0x07864000ULL
#define SDCC2_CORE_SIZE          0x00001000ULL
#define SDCC2_HC_OFF             0x00000900U
#define GCC_SDCC2_PHYS           0x01843000ULL
#define GCC_SDCC2_SIZE           0x00001000ULL

#define CORE_HC_MODE             0x078U
#define CORE_PWRCTL_STATUS       0x0DCU
#define CORE_PWRCTL_MASK         0x0E0U
#define CORE_PWRCTL_CLEAR        0x0E4U
#define CORE_PWRCTL_CTL          0x0E8U

#define GCC_CMD_RCGR             0x004U
#define GCC_CFG_RCGR             0x008U
#define GCC_M_REG                0x00CU
#define GCC_N_REG                0x010U
#define GCC_D_REG                0x014U
#define GCC_APPS_CBCR            0x018U
#define GCC_AHB_CBCR             0x01CU

#define SDHCI_BLK_SIZE           0x04U
#define SDHCI_BLK_COUNT          0x06U
#define SDHCI_ARGUMENT           0x08U
#define SDHCI_XFER_MODE          0x0CU
#define SDHCI_COMMAND            0x0EU
#define SDHCI_RESP0              0x10U
#define SDHCI_RESP1              0x14U
#define SDHCI_RESP2              0x18U
#define SDHCI_RESP3              0x1CU
#define SDHCI_BUF_DATA_PORT      0x20U
#define SDHCI_PRESENT_STATE      0x24U
#define SDHCI_HOST_CTRL1         0x28U
#define SDHCI_PWR_CTRL           0x29U
#define SDHCI_CLK_CTRL           0x2CU
#define SDHCI_TIMEOUT_CTRL       0x2EU
#define SDHCI_SW_RESET           0x2FU
#define SDHCI_NORMAL_INT_STS     0x30U
#define SDHCI_ERR_INT_STS        0x32U
#define SDHCI_NORMAL_INT_EN      0x34U
#define SDHCI_ERR_INT_EN         0x36U
#define SDHCI_NORMAL_SIG_EN      0x38U
#define SDHCI_ERR_SIG_EN         0x3AU
#define SDHCI_HOST_CTRL2         0x3EU
#define CORE_DLL_CONFIG          0x100U
#define CORE_VENDOR_SPEC         0x10CU

#define SDHCI_CMD_INHIBIT        (1U << 0)
#define SDHCI_DAT_INHIBIT        (1U << 1)
#define SDHCI_INT_CMD_COMPLETE   (1U << 0)
#define SDHCI_INT_XFER_COMPLETE  (1U << 1)
#define SDHCI_INT_BUF_WR_READY   (1U << 4)
#define SDHCI_INT_BUF_RD_READY   (1U << 5)
#define SDHCI_INT_ERROR          (1U << 15)
#define SDHCI_RESET_CMD          (1U << 1)
#define SDHCI_RESET_DAT          (1U << 2)
#define SDHCI_XFER_BLK_CNT_EN    (1U << 1)
#define SDHCI_XFER_AUTO_CMD12    (1U << 2)
#define SDHCI_XFER_READ          (1U << 4)
#define SDHCI_XFER_MULTI_BLK     (1U << 5)
#define SDHCI_CMD_TYPE_ABORT     (3U << 6)
#define SDHCI_CMD_DATA           (1U << 5)
#define SDHCI_CMD_INDEX_CHK      (1U << 4)
#define SDHCI_CMD_CRC_CHK        (1U << 3)
#define SDHCI_RESP_NONE          0x00U
#define SDHCI_RESP_136           0x01U
#define SDHCI_RESP_48            0x02U
#define SDHCI_RESP_48_BUSY       0x03U

#define SRB_RING_SIZE            128U

typedef struct _OLIVE_SD_DEVEXT {
  volatile uint8_t *CoreBase;
  volatile uint8_t *HcBase;
  volatile uint8_t *GccBase;
  uint32_t  InitStage;
  uint32_t  CardReady;
  uint32_t  IsSdhc;
  uint32_t  HighSpeed;
  uint32_t  Rca;
  uint32_t  Ocr;
  uint32_t  MbrSig;
  uint32_t  LastErr;
  uint32_t  ReadSectors;
  uint32_t  WriteSectors;
  uint32_t  ErrCount;
  volatile uint32_t StartIoCount;
  volatile uint32_t InqCount;
  volatile uint32_t RepLunCount;
  volatile uint32_t CapCount;
  volatile uint32_t LastSrbInfo;
  uint64_t  TotalSectors;
  uint64_t  QueueLock;
  uint8_t   QueueSem[64] __attribute__((aligned(16)));
  PVOID     Ring[SRB_RING_SIZE];
  uint32_t  RingHead;
  uint32_t  RingTail;
  volatile uint32_t StopWorker;
  PVOID     ThreadHandle;
} OLIVE_SD_DEVEXT;

static void ZeroMem(void *Dst, uint32_t Len) {
  volatile uint8_t *p = (volatile uint8_t *)Dst;
  for (uint32_t i = 0; i < Len; i++) p[i] = 0;
}

static void CopyMem(void *Dst, const void *Src, uint32_t Len) {
  uint8_t *d = (uint8_t *)Dst;
  const uint8_t *s = (const uint8_t *)Src;
  for (uint32_t i = 0; i < Len; i++) d[i] = s[i];
}

static void WriteRegDword(const WCHAR *Name, uint32_t Val) {
  RtlWriteRegistryValue(1U /* RTL_REGISTRY_SERVICES */, L"OliveSdStor\\Status", Name, 4U /* REG_DWORD */, &Val, sizeof(Val));
}

static void PublishStatus(OLIVE_SD_DEVEXT *Dev) {
  WriteRegDword(L"InitStage",    Dev->InitStage);
  WriteRegDword(L"CardReady",    Dev->CardReady);
  WriteRegDword(L"IsSdhc",       Dev->IsSdhc);
  WriteRegDword(L"Rca",          Dev->Rca);
  WriteRegDword(L"Ocr",          Dev->Ocr);
  WriteRegDword(L"TotalSectors", (uint32_t)Dev->TotalSectors);
  WriteRegDword(L"MbrSig",       Dev->MbrSig);
  WriteRegDword(L"LastErr",      Dev->LastErr);
  WriteRegDword(L"ReadSectors",  Dev->ReadSectors);
  WriteRegDword(L"WriteSectors", Dev->WriteSectors);
  WriteRegDword(L"ErrCount",     Dev->ErrCount);
  WriteRegDword(L"StartIoCount", Dev->StartIoCount);
  WriteRegDword(L"InqCount",     Dev->InqCount);
  WriteRegDword(L"RepLunCount",  Dev->RepLunCount);
  WriteRegDword(L"CapCount",     Dev->CapCount);
  WriteRegDword(L"LastSrbInfo",  Dev->LastSrbInfo);
}

static inline uint8_t  HcRd8 (OLIVE_SD_DEVEXT *d, uint32_t o) { return *(volatile uint8_t  *)(d->HcBase + o); }
static inline uint16_t HcRd16(OLIVE_SD_DEVEXT *d, uint32_t o) { return *(volatile uint16_t *)(d->HcBase + o); }
static inline uint32_t HcRd32(OLIVE_SD_DEVEXT *d, uint32_t o) { return *(volatile uint32_t *)(d->HcBase + o); }
static inline void HcWr8 (OLIVE_SD_DEVEXT *d, uint32_t o, uint8_t  v) { *(volatile uint8_t  *)(d->HcBase + o) = v; __asm__ volatile("dsb sy" ::: "memory"); }
static inline void HcWr16(OLIVE_SD_DEVEXT *d, uint32_t o, uint16_t v) { *(volatile uint16_t *)(d->HcBase + o) = v; __asm__ volatile("dsb sy" ::: "memory"); }
static inline void HcWr32(OLIVE_SD_DEVEXT *d, uint32_t o, uint32_t v) { *(volatile uint32_t *)(d->HcBase + o) = v; __asm__ volatile("dsb sy" ::: "memory"); }

static void DelayMs(uint32_t Ms) {
  int64_t iv = -10000LL * (int64_t)Ms;
  KeDelayExecutionThread(0 /* KernelMode */, 0, &iv);
}

static void SdcAckPwrCtl(OLIVE_SD_DEVEXT *d) {
  for (uint32_t t = 0; t < 200; t++) {
    uint32_t sts = *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_STATUS);
    if (sts == 0U) return;
    *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_CLEAR) = sts;
    __asm__ volatile("dsb sy" ::: "memory");
    *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_CTL) = 0x05U;
    __asm__ volatile("dsb sy" ::: "memory");
    KeStallExecutionProcessor(50);
  }
}

static void GccEnableCbcr(volatile uint8_t *Gcc, uint32_t Off) {
  *(volatile uint32_t *)(Gcc + Off) |= 1U;
  __asm__ volatile("dsb sy" ::: "memory");
  for (uint32_t t = 0; t < 500; t++) {
    if ((*(volatile uint32_t *)(Gcc + Off) & (1U << 31)) == 0U) break;
    KeStallExecutionProcessor(10);
  }
}

static void GccSetRate(OLIVE_SD_DEVEXT *d, uint32_t Low400k) {
  uint32_t cbcr = *(volatile uint32_t *)(d->GccBase + GCC_AHB_CBCR) | *(volatile uint32_t *)(d->GccBase + GCC_APPS_CBCR);
  uint32_t hcReady = ((cbcr & (1U << 31)) == 0U);
  uint16_t clkCtrl = 0;
  if (hcReady) {
    clkCtrl = HcRd16(d, SDHCI_CLK_CTRL);
    HcWr16(d, SDHCI_CLK_CTRL, (uint16_t)(clkCtrl & ~0x0004U));
  }
  if (Low400k) {
    *(volatile uint32_t *)(d->GccBase + GCC_M_REG)    = 1U;
    *(volatile uint32_t *)(d->GccBase + GCC_N_REG)    = (~(4U - 1U)) & 0xFFU;
    *(volatile uint32_t *)(d->GccBase + GCC_D_REG)    = (~4U) & 0xFFU;
    *(volatile uint32_t *)(d->GccBase + GCC_CFG_RCGR) = (2U << 12) | 23U;
  } else {
    *(volatile uint32_t *)(d->GccBase + GCC_M_REG)    = 0U;
    *(volatile uint32_t *)(d->GccBase + GCC_N_REG)    = 0U;
    *(volatile uint32_t *)(d->GccBase + GCC_D_REG)    = 0U;
    *(volatile uint32_t *)(d->GccBase + GCC_CFG_RCGR) = 0U;
  }
  __asm__ volatile("dsb sy" ::: "memory");
  *(volatile uint32_t *)(d->GccBase + GCC_CMD_RCGR) |= 1U;
  __asm__ volatile("dsb sy" ::: "memory");
  for (uint32_t t = 0; t < 500; t++) {
    if ((*(volatile uint32_t *)(d->GccBase + GCC_CMD_RCGR) & 1U) == 0U) break;
    KeStallExecutionProcessor(10);
  }
  if (hcReady && (clkCtrl & 0x0004U) != 0U) {
    HcWr16(d, SDHCI_CLK_CTRL, clkCtrl);
    KeStallExecutionProcessor(1000);
  }
}

static void SdhciClearInt(OLIVE_SD_DEVEXT *d, uint16_t Norm, uint16_t Err) {
  uint16_t w1c = Norm & 0x00FFU;
  if (Err) HcWr16(d, SDHCI_ERR_INT_STS, Err);
  if (w1c) HcWr16(d, SDHCI_NORMAL_INT_STS, w1c);
  for (uint32_t w = 0; w < 200; w++) {
    if (((HcRd16(d, SDHCI_NORMAL_INT_STS) & w1c) == 0U) && ((HcRd16(d, SDHCI_ERR_INT_STS) & Err) == 0U)) break;
    if (!d->HighSpeed) KeStallExecutionProcessor(10);
  }
}

static void SdhciResetLines(OLIVE_SD_DEVEXT *d, uint8_t Mask) {
  HcWr8(d, SDHCI_SW_RESET, (uint8_t)(HcRd8(d, SDHCI_SW_RESET) | Mask));
  for (uint32_t t = 0; t < 10000; t++) {
    if ((HcRd8(d, SDHCI_SW_RESET) & Mask) == 0U) break;
    if (!d->HighSpeed || t > 500) KeStallExecutionProcessor(2);
  }
}

static BOOLEAN SdhciSendCmd(OLIVE_SD_DEVEXT *d, uint32_t CmdIdx, uint32_t Arg, uint16_t Flags, uint16_t XferMode, uint16_t BlkCnt, uint32_t *OutR0) {
  uint32_t inhibit = SDHCI_CMD_INHIBIT;
  if ((Flags & SDHCI_CMD_DATA) || CmdIdx == 7U || (Flags & 0x03U) == SDHCI_RESP_48_BUSY) {
    inhibit |= SDHCI_DAT_INHIBIT;
  }
  uint32_t t;
  for (t = 0; t < 50000; t++) {
    if ((HcRd32(d, SDHCI_PRESENT_STATE) & inhibit) == 0U) break;
    if (!d->HighSpeed || t > 2000) KeStallExecutionProcessor(2);
  }
  if (t >= 50000) {
    d->LastErr = 0x10000000U | CmdIdx;
    SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
    return 0;
  }

  SdhciClearInt(d, 0xFFFFU, 0xFFFFU);
  if (Flags & SDHCI_CMD_DATA) {
    HcWr16(d, SDHCI_BLK_SIZE, (uint16_t)(512U | (7U << 12)));
    HcWr16(d, SDHCI_BLK_COUNT, BlkCnt);
  }
  HcWr32(d, SDHCI_ARGUMENT, Arg);
  HcWr16(d, SDHCI_XFER_MODE, XferMode);
  uint16_t cmdReg = (uint16_t)(((CmdIdx & 0x3FU) << 8) | Flags);
  HcWr16(d, SDHCI_COMMAND, cmdReg);

  for (t = 0; t < 50000; t++) {
    uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
    if (norm & SDHCI_INT_ERROR) {
      uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
      d->LastErr = 0x20000000U | ((CmdIdx & 0xFFU) << 16) | err;
      SdhciClearInt(d, norm, err);
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }
    if (norm & SDHCI_INT_CMD_COMPLETE) {
      SdhciClearInt(d, SDHCI_INT_CMD_COMPLETE, 0);
      if ((Flags & 0x03U) == SDHCI_RESP_48_BUSY) {
        for (uint32_t b = 0; b < 100000; b++) {
          uint16_t bn = HcRd16(d, SDHCI_NORMAL_INT_STS);
          if (bn & SDHCI_INT_XFER_COMPLETE) {
            SdhciClearInt(d, SDHCI_INT_XFER_COMPLETE, 0);
            break;
          }
          if (HcRd32(d, SDHCI_PRESENT_STATE) & (1U << 20)) break;
          if (!d->HighSpeed || b > 2000) KeStallExecutionProcessor(2);
        }
      }
      if (CmdIdx == 12U) {
        SdhciResetLines(d, SDHCI_RESET_DAT);
      }
      if (OutR0) *OutR0 = HcRd32(d, SDHCI_RESP0);
      return 1;
    }
    if (!d->HighSpeed || t > 2000) KeStallExecutionProcessor(2);
  }
  d->LastErr = 0x30000000U | CmdIdx;
  SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return 0;
}

static BOOLEAN OliveSdReadSectorsOnce(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, uint8_t *Buf) {
  if (!d->CardReady || Count == 0U) return 0;
  uint32_t arg = d->IsSdhc ? (uint32_t)Lba : (uint32_t)(Lba * 512ULL);
  uint32_t cmd = (Count > 1U) ? 18U : 17U;
  uint16_t xm  = (Count > 1U) ? (SDHCI_XFER_READ | SDHCI_XFER_MULTI_BLK | SDHCI_XFER_BLK_CNT_EN | SDHCI_XFER_AUTO_CMD12) : SDHCI_XFER_READ;
  uint16_t bc  = (uint16_t)Count;
  uint16_t flg = SDHCI_CMD_DATA | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;

  if (!SdhciSendCmd(d, cmd, arg, flg, xm, bc, (uint32_t *)0)) {
    return 0;
  }

  volatile uint32_t *dataPort = (volatile uint32_t *)(d->HcBase + SDHCI_BUF_DATA_PORT);
  for (uint32_t blk = 0; blk < Count; blk++) {
    uint32_t t;
    for (t = 0; t < 200000; t++) {
      uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
      if (norm & SDHCI_INT_ERROR) {
        uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
        d->LastErr = 0x40000000U | ((cmd & 0xFFU) << 16) | err;
        SdhciClearInt(d, norm, err);
        SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        if (Count > 1U) SdhciSendCmd(d, 12U, 0, SDHCI_CMD_TYPE_ABORT | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, (uint32_t *)0);
        return 0;
      }
      if (norm & SDHCI_INT_BUF_RD_READY) {
        HcWr16(d, SDHCI_NORMAL_INT_STS, SDHCI_INT_BUF_RD_READY);
        break;
      }
      if (t > 4000) KeStallExecutionProcessor(2);
    }
    if (t >= 200000) {
      d->LastErr = 0x41000000U | cmd;
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      if (Count > 1U) SdhciSendCmd(d, 12U, 0, SDHCI_CMD_TYPE_ABORT | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, (uint32_t *)0);
      return 0;
    }

    uint8_t *dst = Buf + (blk * 512U);
    if (((uintptr_t)dst & 3U) == 0U) {
      uint32_t *w = (uint32_t *)dst;
      for (uint32_t i = 0; i < 128U; i += 4U) {
        w[i]     = *dataPort;
        w[i + 1] = *dataPort;
        w[i + 2] = *dataPort;
        w[i + 3] = *dataPort;
      }
    } else {
      for (uint32_t i = 0; i < 128U; i++) {
        uint32_t v = *dataPort;
        dst[i * 4U + 0U] = (uint8_t)(v & 0xFFU);
        dst[i * 4U + 1U] = (uint8_t)((v >> 8) & 0xFFU);
        dst[i * 4U + 2U] = (uint8_t)((v >> 16) & 0xFFU);
        dst[i * 4U + 3U] = (uint8_t)((v >> 24) & 0xFFU);
      }
    }
    __asm__ volatile("dsb sy" ::: "memory");
  }

  for (uint32_t t = 0; t < 50000; t++) {
    uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
    if (norm & SDHCI_INT_XFER_COMPLETE) {
      SdhciClearInt(d, SDHCI_INT_XFER_COMPLETE, 0);
      return 1;
    }
    if (norm & SDHCI_INT_ERROR) {
      uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
      d->LastErr = 0x42000000U | ((cmd & 0xFFU) << 16) | err;
      SdhciClearInt(d, norm, err);
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }
    if (t > 2000) KeStallExecutionProcessor(2);
  }
  SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return 0;
}

static BOOLEAN OliveSdWriteSectorsOnce(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, const uint8_t *Buf) {
  if (!d->CardReady || Count == 0U) return 0;
  uint32_t arg = d->IsSdhc ? (uint32_t)Lba : (uint32_t)(Lba * 512ULL);
  uint32_t cmd = (Count > 1U) ? 25U : 24U;
  uint16_t xm  = (Count > 1U) ? (SDHCI_XFER_MULTI_BLK | SDHCI_XFER_BLK_CNT_EN | SDHCI_XFER_AUTO_CMD12) : 0U;
  uint16_t bc  = (uint16_t)Count;
  uint16_t flg = SDHCI_CMD_DATA | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;

  if (!SdhciSendCmd(d, cmd, arg, flg, xm, bc, (uint32_t *)0)) {
    return 0;
  }

  volatile uint32_t *dataPort = (volatile uint32_t *)(d->HcBase + SDHCI_BUF_DATA_PORT);
  for (uint32_t blk = 0; blk < Count; blk++) {
    uint32_t t;
    for (t = 0; t < 100000; t++) {
      uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
      if (norm & SDHCI_INT_ERROR) {
        uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
        d->LastErr = 0x50000000U | ((cmd & 0xFFU) << 16) | err;
        SdhciClearInt(d, norm, err);
        SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        if (Count > 1U) SdhciSendCmd(d, 12U, 0, SDHCI_CMD_TYPE_ABORT | SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, (uint32_t *)0);
        return 0;
      }
      if (norm & SDHCI_INT_BUF_WR_READY) {
        HcWr16(d, SDHCI_NORMAL_INT_STS, SDHCI_INT_BUF_WR_READY);
        break;
      }
      if (t > 4000) KeStallExecutionProcessor(2);
    }
    if (t >= 100000) {
      d->LastErr = 0x51000000U | cmd;
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }

    const uint8_t *src = Buf + (blk * 512U);
    if (((uintptr_t)src & 3U) == 0U) {
      const uint32_t *w = (const uint32_t *)src;
      for (uint32_t i = 0; i < 128U; i++) {
        *dataPort = w[i];
      }
    } else {
      for (uint32_t i = 0; i < 128U; i++) {
        uint32_t v = (uint32_t)src[i * 4U]
                   | ((uint32_t)src[i * 4U + 1U] << 8)
                   | ((uint32_t)src[i * 4U + 2U] << 16)
                   | ((uint32_t)src[i * 4U + 3U] << 24);
        *dataPort = v;
      }
    }
    __asm__ volatile("dsb sy" ::: "memory");
  }

  for (uint32_t t = 0; t < 100000; t++) {
    uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
    if (norm & SDHCI_INT_XFER_COMPLETE) {
      SdhciClearInt(d, SDHCI_INT_XFER_COMPLETE, 0);
      break;
    }
    if (norm & SDHCI_INT_ERROR) {
      uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
      d->LastErr = 0x52000000U | ((cmd & 0xFFU) << 16) | err;
      SdhciClearInt(d, norm, err);
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }
    if (t > 2000) KeStallExecutionProcessor(2);
  }
  // Wait for card busy (DAT0 high) after write
  for (uint32_t t = 0; t < 100000; t++) {
    if (HcRd32(d, SDHCI_PRESENT_STATE) & (1U << 20)) break;
    if (t > 2000) KeStallExecutionProcessor(2);
  }
  return 1;
}

static BOOLEAN OliveSdReadSectors(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, uint8_t *Buf) {
  uint32_t done = 0;
  while (done < Count) {
    uint32_t chunk = Count - done;
    if (chunk > 64U) chunk = 64U;
    BOOLEAN ok = 0;
    for (uint32_t retry = 0; retry < 3U && !ok; retry++) {
      ok = OliveSdReadSectorsOnce(d, Lba + done, chunk, Buf + (done * 512U));
      if (!ok) {
        d->ErrCount++;
        DelayMs(2);
      }
    }
    if (!ok) return 0;
    done += chunk;
  }
  d->ReadSectors += Count;
  return 1;
}

static BOOLEAN OliveSdWriteSectors(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, const uint8_t *Buf) {
  uint32_t done = 0;
  while (done < Count) {
    uint32_t chunk = Count - done;
    if (chunk > 32U) chunk = 32U;
    BOOLEAN ok = 0;
    for (uint32_t retry = 0; retry < 3U && !ok; retry++) {
      ok = OliveSdWriteSectorsOnce(d, Lba + done, chunk, Buf + (done * 512U));
      if (!ok) {
        d->ErrCount++;
        DelayMs(2);
      }
    }
    if (!ok) return 0;
    done += chunk;
  }
  d->WriteSectors += Count;
  return 1;
}

static BOOLEAN OliveSdInitCard(OLIVE_SD_DEVEXT *d) {
  d->InitStage = 1U;
  d->CardReady = 0U;
  d->HighSpeed = 0U;

  // 1. Ensure GCC_SDCC2 clocks ON & set 400 kHz identification clock
  GccSetRate(d, 1U);
  GccEnableCbcr(d->GccBase, GCC_AHB_CBCR);
  GccEnableCbcr(d->GccBase, GCC_APPS_CBCR);
  d->InitStage = 2U;

  // 2. Ensure SDCC2 core in SDHCI mode, mask PWRCTL GIC IRQ, ack any pending PWRCTL
  *(volatile uint32_t *)(d->CoreBase + CORE_HC_MODE) |= 1U;
  *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_MASK) = 0U;
  __asm__ volatile("dsb sy" ::: "memory");
  SdcAckPwrCtl(d);

  // 3. Reset DLL & Vendor Spec to legacy 400 kHz / 19.2 MHz path (identical to OliveSdhciDxe.c)
  HcWr16(d, SDHCI_HOST_CTRL2, (uint16_t)(HcRd16(d, SDHCI_HOST_CTRL2) & ~0x00CFU));
  uint32_t dll = HcRd32(d, CORE_DLL_CONFIG);
  dll &= ~((1U << 16) | (1U << 17) | (1U << 18));
  dll |= ((1U << 30) | (1U << 29));
  HcWr32(d, CORE_DLL_CONFIG, dll);

  uint32_t vnd = HcRd32(d, CORE_VENDOR_SPEC);
  vnd &= ~((1U << 1) | (3U << 8) | (1U << 18) | (7U << 19));
  vnd |= (2U << 8); // CORE_HC_MCLK_SEL_DFLT
  HcWr32(d, CORE_VENDOR_SPEC, vnd);

  SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);

  if ((HcRd8(d, SDHCI_PWR_CTRL) & 1U) == 0U) {
    HcWr8(d, SDHCI_PWR_CTRL, 0x0FU); // 3.3V ON
    SdcAckPwrCtl(d);
  }

  HcWr16(d, SDHCI_CLK_CTRL, 0x0001U);
  for (uint32_t t = 0; t < 1000; t++) {
    if (HcRd16(d, SDHCI_CLK_CTRL) & 0x0002U) break;
    KeStallExecutionProcessor(10);
  }
  HcWr16(d, SDHCI_CLK_CTRL, (uint16_t)(HcRd16(d, SDHCI_CLK_CTRL) | 0x0004U));
  DelayMs(2);

  // 1-bit PIO, pure polling (SIG_EN = 0 -> ZERO GIC interrupts!)
  HcWr8(d, SDHCI_HOST_CTRL1, (uint8_t)(HcRd8(d, SDHCI_HOST_CTRL1) & ~0x3AU));
  HcWr8(d, SDHCI_TIMEOUT_CTRL, 0x0EU);
  HcWr16(d, SDHCI_NORMAL_INT_STS, 0xFFFFU);
  HcWr16(d, SDHCI_ERR_INT_STS, 0xFFFFU);
  HcWr16(d, SDHCI_NORMAL_INT_EN, 0xFFFFU);
  HcWr16(d, SDHCI_ERR_INT_EN, 0xFFFFU);
  HcWr16(d, SDHCI_NORMAL_SIG_EN, 0x0000U);
  HcWr16(d, SDHCI_ERR_SIG_EN, 0x0000U);
  d->InitStage = 3U;

  // 4. CMD0 GO_IDLE_STATE
  SdhciSendCmd(d, 0U, 0U, SDHCI_RESP_NONE, 0, 0, (uint32_t *)0);
  DelayMs(5);

  // 5. CMD8 SEND_IF_COND (2.7-3.6V, check pattern 0xAA)
  uint32_t r0 = 0;
  SdhciSendCmd(d, 8U, 0x000001AAU, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0);
  d->InitStage = 4U;

  // 6. ACMD41 OCR handshake (HCS=1, 3.0-3.4V)
  uint32_t ocr = 0;
  for (uint32_t tries = 0; tries < 150U; tries++) {
    if (!SdhciSendCmd(d, 55U, 0U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0)) {
      DelayMs(5);
      continue;
    }
    if (SdhciSendCmd(d, 41U, 0x40FF8000U, SDHCI_RESP_48, 0, 0, &ocr)) {
      if (ocr & 0x80000000U) break;
    }
    DelayMs(5);
  }
  d->Ocr = ocr;
  if ((ocr & 0x80000000U) == 0U) {
    return 0;
  }
  d->IsSdhc = (ocr & 0x40000000U) ? 1U : 0U;
  d->InitStage = 5U;

  // 7. CMD2 ALL_SEND_CID (R2 136-bit)
  if (!SdhciSendCmd(d, 2U, 0U, SDHCI_RESP_136 | SDHCI_CMD_CRC_CHK, 0, 0, (uint32_t *)0)) return 0;
  d->InitStage = 6U;

  // 8. CMD3 SEND_RELATIVE_ADDR
  uint32_t rcaResp = 0;
  if (!SdhciSendCmd(d, 3U, 0U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &rcaResp)) return 0;
  d->Rca = rcaResp & 0xFFFF0000U;
  d->InitStage = 7U;

  // 9. CMD9 SEND_CSD -> calculate exact TotalSectors
  if (!SdhciSendCmd(d, 9U, d->Rca, SDHCI_RESP_136 | SDHCI_CMD_CRC_CHK, 0, 0, (uint32_t *)0)) return 0;
  uint32_t csd1 = HcRd32(d, SDHCI_RESP1);
  uint32_t csd2 = HcRd32(d, SDHCI_RESP2);
  uint32_t csd3 = HcRd32(d, SDHCI_RESP3);
  uint32_t csdVer = (csd3 >> 22) & 0x3U;
  if (csdVer == 1U) {
    // CSD v2.0 (SDHC/SDXC): C_SIZE = CSD[69:48] = RESP1[29:8]
    uint64_t csize = (uint64_t)((csd1 >> 8) & 0x3FFFFFU);
    d->TotalSectors = (csize + 1ULL) * 1024ULL;
  } else {
    // CSD v1.0 (SDSC)
    uint32_t blLen = (csd2 >> 8) & 0xFU;
    uint32_t csize = ((csd2 & 0x3U) << 10) | ((csd1 >> 22) & 0x3FFU);
    uint32_t cmult = (csd1 >> 7) & 0x7U;
    uint64_t bytes = ((uint64_t)csize + 1ULL) << (cmult + 2U + blLen);
    d->TotalSectors = bytes / 512ULL;
  }
  d->InitStage = 8U;

  // 10. CMD7 SELECT_CARD
  if (!SdhciSendCmd(d, 7U, d->Rca, SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0)) return 0;
  d->InitStage = 9U;

  // 11. ACMD6 SET_BUS_WIDTH = 4-bit
  if (SdhciSendCmd(d, 55U, d->Rca, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0) &&
      SdhciSendCmd(d, 6U, 2U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0)) {
    HcWr8(d, SDHCI_HOST_CTRL1, (uint8_t)(HcRd8(d, SDHCI_HOST_CTRL1) | 0x02U)); // 4-bit width
  }

  // 12. CMD16 SET_BLOCKLEN = 512
  SdhciSendCmd(d, 16U, 512U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0);

  // 13. Switch GCC_SDCC2 to rock-solid 19.2 MHz XO bypass!
  GccSetRate(d, 0U);
  d->HighSpeed = 1U;
  d->CardReady = 1U;
  d->InitStage = 10U;

  // 14. Verify by reading LBA 0 (MBR signature 0xAA55)
  uint8_t mbr[512];
  ZeroMem(mbr, 512U);
  if (OliveSdReadSectors(d, 0ULL, 1U, mbr)) {
    d->MbrSig = (uint32_t)mbr[510] | ((uint32_t)mbr[511] << 8);
    d->InitStage = 11U;
  }
  return 1;
}

static void SetSense(SCSI_REQUEST_BLOCK *Srb, uint8_t Key, uint8_t Asc) {
  Srb->ScsiStatus = SCSISTAT_CHECK_CONDITION;
  Srb->SrbStatus  = SRB_STATUS_ERROR;
  if (Srb->SenseInfoBuffer && Srb->SenseInfoBufferLength >= 14U) {
    uint8_t *s = (uint8_t *)Srb->SenseInfoBuffer;
    ZeroMem(s, Srb->SenseInfoBufferLength);
    s[0]  = 0x70U; // Current errors, fixed format
    s[2]  = Key;
    s[7]  = 10U;   // Additional sense length
    s[12] = Asc;
    Srb->SrbStatus |= SRB_STATUS_AUTOSENSE_VALID;
  }
}

static void OliveSdWorkerThread(PVOID Ctx) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)Ctx;
  // Notify Storport after StartDevice finishes so virtual Target 0 LUN 0 is guaranteed enumerated!
  DelayMs(400);
  if (d->CardReady && !d->StopWorker) {
    StorPortNotification(BusChangeDetected, d, 0U);
  }
  uint32_t pubCount = 0;
  while (!d->StopWorker) {
    int64_t tmo = -20000000LL; // 2s periodic telemetry flush for first few ticks
    NTSTATUS ws = KeWaitForSingleObject(d->QueueSem, 0U, 0, 0, (pubCount < 4U) ? &tmo : (int64_t *)0);
    if (d->StopWorker) break;
    if (ws == 0x00000102L /* STATUS_TIMEOUT */) {
      pubCount++;
      PublishStatus(d);
      continue;
    }

    UCHAR oldIrql = KeAcquireSpinLockRaiseToDpc(&d->QueueLock);
    SCSI_REQUEST_BLOCK *srb = (SCSI_REQUEST_BLOCK *)0;
    if (d->RingTail != d->RingHead) {
      srb = (SCSI_REQUEST_BLOCK *)d->Ring[d->RingTail & (SRB_RING_SIZE - 1U)];
      d->RingTail++;
    }
    KeReleaseSpinLock(&d->QueueLock, oldIrql);
    if (!srb) continue;

    uint8_t op = srb->Cdb[0];
    uint64_t lba = 0;
    uint32_t blocks = 0;
    BOOLEAN isWrite = 0;
    if (op == 0x28U || op == 0x2AU) { // READ(10) / WRITE(10)
      lba    = ((uint64_t)srb->Cdb[2] << 24) | ((uint64_t)srb->Cdb[3] << 16)
             | ((uint64_t)srb->Cdb[4] << 8)  | (uint64_t)srb->Cdb[5];
      blocks = ((uint32_t)srb->Cdb[7] << 8)  | (uint32_t)srb->Cdb[8];
      isWrite = (op == 0x2AU);
    } else if (op == 0x88U || op == 0x8AU) { // READ(16) / WRITE(16)
      lba    = ((uint64_t)srb->Cdb[2] << 56) | ((uint64_t)srb->Cdb[3] << 48)
             | ((uint64_t)srb->Cdb[4] << 40) | ((uint64_t)srb->Cdb[5] << 32)
             | ((uint64_t)srb->Cdb[6] << 24) | ((uint64_t)srb->Cdb[7] << 16)
             | ((uint64_t)srb->Cdb[8] << 8)  | (uint64_t)srb->Cdb[9];
      blocks = ((uint32_t)srb->Cdb[10] << 24) | ((uint32_t)srb->Cdb[11] << 16)
             | ((uint32_t)srb->Cdb[12] << 8)  | (uint32_t)srb->Cdb[13];
      isWrite = (op == 0x8AU);
    }

    if (blocks == 0U) {
      srb->SrbStatus = SRB_STATUS_SUCCESS;
      srb->ScsiStatus = SCSISTAT_GOOD;
      StorPortNotification(RequestComplete, d, srb);
      continue;
    }

    if (!d->CardReady || (lba + blocks) > d->TotalSectors || srb->DataTransferLength < (blocks * 512U)) {
      SetSense(srb, 0x05U, 0x21U); // ILLEGAL REQUEST / LBA OUT OF RANGE
      StorPortNotification(RequestComplete, d, srb);
      continue;
    }

    PVOID sysAddr = (PVOID)0;
    ULONG st = StorPortExtendedFunction(ExtFunctionGetSystemAddress, d, srb, &sysAddr);
    if (st != 0U || sysAddr == (PVOID)0) {
      sysAddr = srb->DataBuffer;
    }
    if (sysAddr == (PVOID)0) {
      SetSense(srb, 0x04U, 0x00U); // HARDWARE ERROR
      StorPortNotification(RequestComplete, d, srb);
      continue;
    }

    BOOLEAN ok = isWrite
      ? OliveSdWriteSectors(d, lba, blocks, (const uint8_t *)sysAddr)
      : OliveSdReadSectors(d, lba, blocks, (uint8_t *)sysAddr);

    if (ok) {
      srb->SrbStatus  = SRB_STATUS_SUCCESS;
      srb->ScsiStatus = SCSISTAT_GOOD;
      srb->DataTransferLength = blocks * 512U;
      if (d->ReadSectors <= 64U) PublishStatus(d);
    } else {
      SetSense(srb, 0x03U, 0x11U); // MEDIUM ERROR
      PublishStatus(d);
    }
    StorPortNotification(RequestComplete, d, srb);
  }
  PsTerminateSystemThread(0);
}

// Binary-verified 7-arg VIRTUAL_HW_FIND_ADAPTER signature (ConfigInfo is x5!)
static ULONG OliveSdHwFindAdapter(
  PVOID DevExt, PVOID HwContext, PVOID BusInfo, PVOID LowerDevice,
  char *ArgStr, PVOID ConfigInfo, BOOLEAN *Again
) {
  (void)HwContext; (void)BusInfo; (void)LowerDevice; (void)ArgStr;
  if (Again) *Again = 0;

  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  ZeroMem(d, sizeof(*d));
  KeInitializeSpinLock(&d->QueueLock);
  KeInitializeSemaphore(d->QueueSem, 0, 0x7FFFFFFF);

  // Fill PORT_CONFIGURATION_INFORMATION (every offset verified against WinPE storport.sys 0x1c009c550 & 0x1c0034d98!)
  uint8_t *ci = (uint8_t *)ConfigInfo;
  *(uint32_t *)(ci + 0x18) = 0x00010000U; // MaximumTransferLength = 64 KB
  *(uint32_t *)(ci + 0x1C) = 0xFFFFFFFFU; // NumberOfPhysicalBreaks = SP_UNINITIALIZED_VALUE
  *(uint32_t *)(ci + 0x30) = 3U;          // AlignmentMask = DWORD (4-byte aligned buffers)
  *(uint8_t  *)(ci + 0x48) = 1U;          // NumberOfBuses = 1 (UCHAR @ +0x48!)
  for (uint32_t b = 0; b < 8U; b++) {
    *(uint8_t *)(ci + 0x49 + b) = 0xFFU;  // InitiatorBusId[0..7] = 0xFF (NEVER skip Target 0 as initiator!)
  }
  *(uint8_t  *)(ci + 0x51) = 1U;          // ScatterGather = TRUE (MANDATORY != 0 @ storport 0x1c0034da8)
  *(uint8_t  *)(ci + 0x52) = 1U;          // Master = TRUE (MANDATORY != 0 @ storport 0x1c0034db0)
  *(uint8_t  *)(ci + 0x53) = 0U;          // CachesData = FALSE
  *(uint8_t  *)(ci + 0x59) = 3U;          // MapBuffers = STOR_MAP_ALL_BUFFERS_INCLUDING_READ_WRITE_BUFFERS
  *(uint8_t  *)(ci + 0x5A) = 1U;          // NeedPhysicalAddresses = TRUE (MANDATORY != 0 @ storport 0x1c0034d98)
  *(uint8_t  *)(ci + 0x5B) = 1U;          // TaggedQueuing = TRUE (MANDATORY != 0 @ storport 0x1c0034da0)
  *(uint8_t  *)(ci + 0x5C) = 1U;          // AutoRequestSense = TRUE
  *(uint8_t  *)(ci + 0x5D) = 1U;          // MultipleRequestPerLu = TRUE
  *(uint8_t  *)(ci + 0x61) = 2U;          // MaximumNumberOfTargets = 2 (scans Target 0!)
  *(uint8_t  *)(ci + 0x90) = 3U;          // Dma64BitAddresses = FULL64BIT
  *(uint8_t  *)(ci + 0x91) = 1U;          // ResetTargetSupported = TRUE
  *(uint8_t  *)(ci + 0x92) = 1U;          // MaximumNumberOfLogicalUnits = 1
  *(uint8_t  *)(ci + 0x93) = 0U;          // WmiDataProvider = FALSE
  *(uint32_t *)(ci + 0x94) = 1U;          // SynchronizationModel = StorSynchronizeFullDuplex
  *(uint8_t  *)(ci + 0xC4) = 1U;          // VirtualDevice = TRUE

  d->CoreBase = (volatile uint8_t *)MmMapIoSpace(SDCC2_CORE_PHYS, SDCC2_CORE_SIZE, 0);
  d->GccBase  = (volatile uint8_t *)MmMapIoSpace(GCC_SDCC2_PHYS,  GCC_SDCC2_SIZE,  0);
  if (d->CoreBase && d->GccBase) {
    d->HcBase = d->CoreBase + SDCC2_HC_OFF;
    for (uint32_t attempt = 0; attempt < 3U; attempt++) {
      if (OliveSdInitCard(d)) break;
      DelayMs(20);
    }
    PsCreateSystemThread(&d->ThreadHandle, 0x001F03FFU, (PVOID)0, (PVOID)0, (PVOID)0, OliveSdWorkerThread, d);
  }
  PublishStatus(d);
  return SP_RETURN_FOUND;
}

static BOOLEAN OliveSdHwInitialize(PVOID DevExt) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  if (d->CardReady) {
    StorPortNotification(BusChangeDetected, d, 0U);
  }
  return 1;
}

static BOOLEAN OliveSdHwResetBus(PVOID DevExt, ULONG PathId) {
  (void)DevExt; (void)PathId;
  return 1;
}

static ULONG OliveSdHwAdapterControl(PVOID DevExt, ULONG ControlType, PVOID Parameters) {
  (void)DevExt;
  if (ControlType == ScsiQuerySupportedControlTypes) {
    uint32_t maxType = *(uint32_t *)Parameters;
    uint8_t *list = (uint8_t *)Parameters + 4U;
    if (maxType >= 1U) list[0] = 1U;
    if (maxType >= 2U) list[1] = 1U;
    if (maxType >= 3U) list[2] = 1U;
    return ScsiAdapterControlSuccess;
  }
  if (ControlType == ScsiStopAdapter || ControlType == ScsiRestartAdapter) {
    return ScsiAdapterControlSuccess;
  }
  return ScsiAdapterControlUnsuccessful;
}

static void OliveSdHwFreeAdapterResources(PVOID DevExt) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  d->StopWorker = 1U;
  KeReleaseSemaphore(d->QueueSem, 0, 1, 0);
  if (d->ThreadHandle) {
    ZwClose(d->ThreadHandle);
    d->ThreadHandle = (PVOID)0;
  }
  if (d->GccBase) {
    MmUnmapIoSpace((PVOID)d->GccBase, GCC_SDCC2_SIZE);
    d->GccBase = (volatile uint8_t *)0;
  }
  if (d->CoreBase) {
    MmUnmapIoSpace((PVOID)d->CoreBase, SDCC2_CORE_SIZE);
    d->CoreBase = (volatile uint8_t *)0;
  }
}

static BOOLEAN OliveSdHwStartIo(PVOID DevExt, SCSI_REQUEST_BLOCK *Srb) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  d->StartIoCount++;
  d->LastSrbInfo = ((uint32_t)Srb->Function << 24) | ((uint32_t)Srb->TargetId << 16)
                 | ((uint32_t)Srb->Lun << 8) | (uint32_t)Srb->Cdb[0];
  Srb->ScsiStatus = SCSISTAT_GOOD;

  if (Srb->Function == SRB_FUNCTION_PNP || Srb->Function == SRB_FUNCTION_POWER ||
      Srb->Function == SRB_FUNCTION_FLUSH || Srb->Function == SRB_FUNCTION_SHUTDOWN ||
      Srb->Function == SRB_FUNCTION_RESET_BUS || Srb->Function == SRB_FUNCTION_RESET_DEVICE ||
      Srb->Function == SRB_FUNCTION_RESET_LOGICAL_UNIT || Srb->Function == SRB_FUNCTION_CLAIM_DEVICE) {
    Srb->SrbStatus = SRB_STATUS_SUCCESS;
    StorPortNotification(RequestComplete, d, Srb);
    return 1;
  }

  if (Srb->Function != SRB_FUNCTION_EXECUTE_SCSI) {
    Srb->SrbStatus = SRB_STATUS_INVALID_REQUEST;
    StorPortNotification(RequestComplete, d, Srb);
    return 1;
  }

  if (Srb->PathId != 0U || Srb->TargetId != 0U || Srb->Lun != 0U || !d->CardReady) {
    Srb->SrbStatus = SRB_STATUS_SELECTION_TIMEOUT;
    StorPortNotification(RequestComplete, d, Srb);
    return 1;
  }

  uint8_t op = Srb->Cdb[0];

  // Queue READ(10)/(16) and WRITE(10)/(16) to PASSIVE_LEVEL worker thread!
  if (op == 0x28U || op == 0x2AU || op == 0x88U || op == 0x8AU) {
    UCHAR oldIrql = KeAcquireSpinLockRaiseToDpc(&d->QueueLock);
    if ((d->RingHead - d->RingTail) >= SRB_RING_SIZE) {
      KeReleaseSpinLock(&d->QueueLock, oldIrql);
      Srb->SrbStatus = SRB_STATUS_BUSY;
      StorPortNotification(RequestComplete, d, Srb);
      return 1;
    }
    d->Ring[d->RingHead & (SRB_RING_SIZE - 1U)] = (PVOID)Srb;
    d->RingHead++;
    KeReleaseSpinLock(&d->QueueLock, oldIrql);
    KeReleaseSemaphore(d->QueueSem, 0, 1, 0);
    return 1;
  }

  uint8_t *buf = (uint8_t *)Srb->DataBuffer;
  uint32_t len = Srb->DataTransferLength;
  if (!buf && len > 0U) {
    PVOID mapped = (PVOID)0;
    if (StorPortExtendedFunction(ExtFunctionGetSystemAddress, d, Srb, &mapped) == 0U && mapped) {
      buf = (uint8_t *)mapped;
    }
  }

  if (op == 0x00U || op == 0x1BU || op == 0x1EU || op == 0x2FU || op == 0x35U || op == 0x91U) {
    // TEST UNIT READY, START STOP UNIT, PREVENT ALLOW REMOVAL, VERIFY, SYNCHRONIZE CACHE
    Srb->SrbStatus = SRB_STATUS_SUCCESS;
  } else if (op == 0x12U) { // INQUIRY
    d->InqCount++;
    if (!buf || len < 4U) {
      Srb->SrbStatus = SRB_STATUS_INVALID_REQUEST;
    } else if (Srb->Cdb[1] & 1U) { // EVPD
      uint8_t page = Srb->Cdb[2];
      ZeroMem(buf, len);
      if (page == 0x00U) {
        static const uint8_t vpd00[7] = { 0x00, 0x00, 0x00, 0x03, 0x00, 0x80, 0x83 };
        uint32_t n = (len < 7U) ? len : 7U;
        CopyMem(buf, vpd00, n);
        Srb->DataTransferLength = n;
        Srb->SrbStatus = SRB_STATUS_SUCCESS;
      } else if (page == 0x80U) {
        static const uint8_t vpd80[20] = {
          0x00, 0x80, 0x00, 0x10,
          'O','L','I','V','E','-','S','D','C','C','2','-','0','0','0','1'
        };
        uint32_t n = (len < 20U) ? len : 20U;
        CopyMem(buf, vpd80, n);
        Srb->DataTransferLength = n;
        Srb->SrbStatus = SRB_STATUS_SUCCESS;
      } else if (page == 0x83U) {
        static const uint8_t vpd83[32] = {
          0x00, 0x83, 0x00, 0x1C,
          0x02, 0x01, 0x00, 0x18,
          'A','m','i','a','X','f',' ',' ',
          'O','L','I','V','E','-','M','I','C','R','O','S','D','-','0','1'
        };
        uint32_t n = (len < 32U) ? len : 32U;
        CopyMem(buf, vpd83, n);
        Srb->DataTransferLength = n;
        Srb->SrbStatus = SRB_STATUS_SUCCESS;
      } else {
        SetSense(Srb, 0x05U, 0x24U); // INVALID FIELD IN CDB
      }
    } else {
      uint8_t inq[36];
      ZeroMem(inq, 36U);
      inq[0] = 0x00U; // Direct-access block device (Disk)
      inq[1] = 0x00U; // Non-removable (Fixed) -> full Windows partitioning & install support!
      inq[2] = 0x05U; // SPC-3
      inq[3] = 0x02U; // Response data format 2
      inq[4] = 31U;   // Additional length
      CopyMem(inq + 8,  "AmiaXf  ", 8U);
      CopyMem(inq + 16, "Redmi8 microSD  ", 16U);
      CopyMem(inq + 32, "1.0 ", 4U);
      uint32_t n = (len < 36U) ? len : 36U;
      ZeroMem(buf, len);
      CopyMem(buf, inq, n);
      Srb->DataTransferLength = n;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    }
  } else if (op == 0xA0U) { // REPORT LUNS
    d->RepLunCount++;
    if (buf && len >= 16U) {
      ZeroMem(buf, len);
      buf[3] = 8U; // LUN list length = 8 bytes (1 LUN = 0)
      Srb->DataTransferLength = 16U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x25U) { // READ CAPACITY (10)
    d->CapCount++;
    if (buf && len >= 8U) {
      uint64_t last = (d->TotalSectors > 0ULL) ? (d->TotalSectors - 1ULL) : 0ULL;
      uint32_t last32 = (last > 0xFFFFFFFFULL) ? 0xFFFFFFFFU : (uint32_t)last;
      buf[0] = (uint8_t)(last32 >> 24);
      buf[1] = (uint8_t)(last32 >> 16);
      buf[2] = (uint8_t)(last32 >> 8);
      buf[3] = (uint8_t)(last32 & 0xFFU);
      buf[4] = 0x00U; buf[5] = 0x00U; buf[6] = 0x02U; buf[7] = 0x00U; // 512 bytes/sector
      Srb->DataTransferLength = 8U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x9EU && (Srb->Cdb[1] & 0x1FU) == 0x10U) { // READ CAPACITY (16)
    if (buf && len >= 12U) {
      uint64_t last = (d->TotalSectors > 0ULL) ? (d->TotalSectors - 1ULL) : 0ULL;
      uint32_t n = (len < 32U) ? len : 32U;
      ZeroMem(buf, n);
      buf[0] = (uint8_t)(last >> 56); buf[1] = (uint8_t)(last >> 48);
      buf[2] = (uint8_t)(last >> 40); buf[3] = (uint8_t)(last >> 32);
      buf[4] = (uint8_t)(last >> 24); buf[5] = (uint8_t)(last >> 16);
      buf[6] = (uint8_t)(last >> 8);  buf[7] = (uint8_t)(last & 0xFFU);
      buf[8] = 0x00U; buf[9] = 0x00U; buf[10] = 0x02U; buf[11] = 0x00U; // 512 bytes/sector
      Srb->DataTransferLength = n;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x1AU) { // MODE SENSE (6)
    if (buf && len >= 4U) {
      ZeroMem(buf, len);
      buf[0] = 3U; // Mode data length
      Srb->DataTransferLength = 4U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x5AU) { // MODE SENSE (10)
    if (buf && len >= 8U) {
      ZeroMem(buf, len);
      buf[1] = 6U; // Mode data length
      Srb->DataTransferLength = 8U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else {
    SetSense(Srb, 0x05U, 0x20U); // ILLEGAL REQUEST / INVALID COMMAND
  }

  StorPortNotification(RequestComplete, d, Srb);
  return 1;
}

NTSTATUS DriverEntry(PVOID DriverObject, PVOID RegistryPath) {
  VIRTUAL_HW_INIT_DATA init;
  ZeroMem(&init, sizeof(init));
  init.HwInitializationDataSize = sizeof(VIRTUAL_HW_INIT_DATA); // 0xD0
  init.AdapterInterfaceType     = 0U; // Internal
  init.HwInitialize             = (PVOID)OliveSdHwInitialize;
  init.HwStartIo                = (PVOID)OliveSdHwStartIo;
  init.HwFindAdapter            = (PVOID)OliveSdHwFindAdapter;
  init.HwResetBus               = (PVOID)OliveSdHwResetBus;
  init.HwAdapterControl         = (PVOID)OliveSdHwAdapterControl;
  init.HwFreeAdapterResources   = (PVOID)OliveSdHwFreeAdapterResources;
  init.DeviceExtensionSize      = sizeof(OLIVE_SD_DEVEXT);
  init.MapBuffers               = 3U; // STOR_MAP_ALL_BUFFERS_INCLUDING_READ_WRITE_BUFFERS
  init.NeedPhysicalAddresses    = 1U;
  init.TaggedQueuing            = 1U;
  init.AutoRequestSense         = 1U;
  init.MultipleRequestPerLu     = 1U;
  init.FeatureSupport           = 1U; // STOR_FEATURE_VIRTUAL_MINIPORT (MANDATORY for 0xD0 -> 7-arg VIRTUAL_HW_FIND_ADAPTER!)
  return (NTSTATUS)StorPortInitialize(DriverObject, RegistryPath, &init, (PVOID)0);
}
""" + LOAD_CONFIG_C

(SRC_DIR / "OliveSdStor.c").write_text(OLIVE_SD_STOR_C.lstrip("\n"), encoding="utf-8")
run([
    "clang", "--target=aarch64-pc-windows-msvc", "-march=armv8-a", "-mno-outline-atomics",
    "-O2", "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-Wall", "-Wextra",
    "-c", str(SRC_DIR / "OliveSdStor.c"), "-o", str(OUT_DIR / "OliveSdStor.obj")
])
sd_unsigned = OUT_DIR / "OliveSdStor_unsigned.sys"
run([
    "lld-link", "/MACHINE:ARM64", "/SUBSYSTEM:NATIVE,10.0", "/DRIVER", "/TSAWARE:NO",
    "/VERSION:10.0", "/FIXED:NO", "/BASE:0x1C0000000", "/ENTRY:DriverEntry",
    "/NODEFAULTLIB", "/OPT:REF", "/INCLUDE:_load_config_used", "/RELEASE",
    str(OUT_DIR / "OliveSdStor.obj"), str(LIB_DIR / "ntoskrnl.lib"), str(LIB_DIR / "storport.lib"),
    f"/OUT:{sd_unsigned}"
])
patch_driver_sections_not_paged(sd_unsigned)
verify_arm64_pe(sd_unsigned, expect_driver=True)

sd_signed = OUT_DIR / "OliveSdStor.sys"
if sd_signed.exists():
    sd_signed.unlink()
run([
    "osslsigncode", "sign",
    "-certs", str(crt_p), "-key", str(key_p),
    "-n", "AmiaXf Redmi 8 SDCC2 MicroSD Storport Driver",
    "-h", "sha256",
    "-in", str(sd_unsigned),
    "-out", str(sd_signed)
])
print(f"SIGNED STORPORT DRIVER READY: {sd_signed} ({sd_signed.stat().st_size} bytes)", flush=True)


# ---------------------------------------------------------------------------
# 3. Write & Compile AmiaXfWinPE.exe (Native Win32 ARM64 Touch Bridge +
#    Accessibility Menu + Floating QWERTY On-Screen Keyboard!)
# ---------------------------------------------------------------------------
AMIAXF_WINPE_C = r"""
#include <stdint.h>

typedef int32_t   BOOL;
typedef uint8_t   BYTE;
typedef uint16_t  WORD;
typedef uint16_t  WCHAR;
typedef uint32_t  DWORD;
typedef uint32_t  UINT;
typedef int32_t   LONG;
typedef int64_t   LRESULT;
typedef uint64_t  WPARAM;
typedef int64_t   LPARAM;
typedef uint64_t  ULONG_PTR;
typedef void     *HANDLE;
typedef void     *HWND;
typedef void     *HDC;
typedef void     *HINSTANCE;
typedef void     *HBRUSH;
typedef void     *HPEN;
typedef void     *HFONT;
typedef void     *HGDIOBJ;
typedef void     *HICON;
typedef void     *HCURSOR;
typedef void     *HMENU;
typedef DWORD     COLORREF;

#define NULL              ((void *)0)
#define TRUE              1
#define FALSE             0
#define INVALID_HANDLE    ((HANDLE)(intptr_t)-1)

#define GENERIC_READ      0x80000000U
#define FILE_SHARE_RW     0x00000003U
#define OPEN_EXISTING     3U

#define WS_POPUP          0x80000000U
#define WS_VISIBLE        0x10000000U
#define WS_EX_TOPMOST     0x00000008U
#define WS_EX_TOOLWINDOW  0x00000080U
#define WS_EX_NOACTIVATE  0x08000000U
#define CS_HREDRAW        0x0002U
#define CS_VREDRAW        0x0001U

#define WM_DESTROY        0x0002U
#define WM_PAINT          0x000FU
#define WM_ERASEBKGND     0x0014U
#define WM_MOUSEACTIVATE  0x0021U
#define WM_TIMER          0x0113U
#define WM_LBUTTONDOWN    0x0201U
#define WM_LBUTTONUP      0x0202U
#define MA_NOACTIVATE     3

#define SW_SHOWNOACTIVATE 4
#define SW_HIDE           0
#define SWP_NOACTIVATE    0x0010U
#define HWND_TOPMOST      ((HWND)(intptr_t)-1)

#define SM_CXSCREEN       0
#define SM_CYSCREEN       1
#define TRANSPARENT       1
#define DT_CENTER         0x0001U
#define DT_VCENTER        0x0004U
#define DT_SINGLELINE     0x0020U
#define DT_LEFT           0x0000U
#define PS_SOLID          0

#define INPUT_MOUSE       0U
#define INPUT_KEYBOARD    1U
#define MOUSEEVENTF_MOVE      0x0001U
#define MOUSEEVENTF_LEFTDOWN  0x0002U
#define MOUSEEVENTF_LEFTUP    0x0004U
#define MOUSEEVENTF_ABSOLUTE  0x8000U
#define KEYEVENTF_KEYUP       0x0002U
#define KEYEVENTF_UNICODE     0x0004U

#define VK_BACK           0x08
#define VK_TAB            0x09
#define VK_RETURN         0x0D
#define VK_CONTROL        0x11
#define VK_ESCAPE         0x1B
#define VK_SPACE          0x20
#define VK_LEFT           0x25
#define VK_UP             0x26
#define VK_RIGHT          0x27
#define VK_DOWN           0x28

#define RGB(r,g,b) ((COLORREF)(((BYTE)(r)) | ((WORD)((BYTE)(g)) << 8) | (((DWORD)(BYTE)(b)) << 16)))

typedef struct { LONG left, top, right, bottom; } RECT;
typedef struct { LONG x, y; } POINT;

typedef struct {
  UINT      cbSize;
  UINT      style;
  LRESULT (*lpfnWndProc)(HWND, UINT, WPARAM, LPARAM);
  int       cbClsExtra;
  int       cbWndExtra;
  HINSTANCE hInstance;
  HICON     hIcon;
  HCURSOR   hCursor;
  HBRUSH    hbrBackground;
  const WCHAR *lpszMenuName;
  const WCHAR *lpszClassName;
  HICON     hIconSm;
} WNDCLASSEXW;

typedef struct {
  HDC  hdc;
  BOOL fErase;
  RECT rcPaint;
  BOOL fRestore;
  BOOL fIncUpdate;
  BYTE rgbReserved[32];
} PAINTSTRUCT;

typedef struct {
  HWND   hwnd;
  UINT   message;
  WPARAM wParam;
  LPARAM lParam;
  DWORD  time;
  POINT  pt;
  DWORD  lPrivate;
} MSG;

typedef struct {
  LONG      dx;
  LONG      dy;
  DWORD     mouseData;
  DWORD     dwFlags;
  DWORD     time;
  ULONG_PTR dwExtraInfo;
} MOUSEINPUT;

typedef struct {
  WORD      wVk;
  WORD      wScan;
  DWORD     dwFlags;
  DWORD     time;
  ULONG_PTR dwExtraInfo;
} KEYBDINPUT;

typedef struct {
  DWORD type;
  union {
    MOUSEINPUT mi;
    KEYBDINPUT ki;
  } u;
} INPUT;

_Static_assert(sizeof(INPUT) == 40, "64-bit Win32 INPUT must be 40 bytes");

typedef struct {
  DWORD cb;
  WCHAR *lpReserved, *lpDesktop, *lpTitle;
  DWORD dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
  WORD  wShowWindow, cbReserved2;
  BYTE  *lpReserved2;
  HANDLE hStdInput, hStdOutput, hStdError;
} STARTUPINFOW;

typedef struct {
  HANDLE hProcess;
  HANDLE hThread;
  DWORD  dwProcessId;
  DWORD  dwThreadId;
} PROCESS_INFORMATION;

typedef struct {
  uint32_t X;
  uint32_t Y;
  uint32_t Down;
  uint32_t Samples;
} OLIVE_TOUCH_REPORT;

// Kernel32 imports
__declspec(dllimport) HANDLE    CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
__declspec(dllimport) BOOL      ReadFile(HANDLE, void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL      WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL      CloseHandle(HANDLE);
__declspec(dllimport) DWORD     GetLastError(void);
__declspec(dllimport) HANDLE    CreateThread(void *, uint64_t, DWORD (*)(void *), void *, DWORD, DWORD *);
__declspec(dllimport) void      Sleep(DWORD);
__declspec(dllimport) HINSTANCE GetModuleHandleW(const WCHAR *);
__declspec(dllimport) void      ExitProcess(UINT);
__declspec(dllimport) BOOL      CreateProcessW(const WCHAR *, WCHAR *, void *, void *, BOOL, DWORD, void *, const WCHAR *, STARTUPINFOW *, PROCESS_INFORMATION *);

// User32 imports
__declspec(dllimport) WORD      RegisterClassExW(const WNDCLASSEXW *);
__declspec(dllimport) HWND      CreateWindowExW(DWORD, const WCHAR *, const WCHAR *, DWORD, int, int, int, int, HWND, HMENU, HINSTANCE, void *);
__declspec(dllimport) BOOL      ShowWindow(HWND, int);
__declspec(dllimport) BOOL      UpdateWindow(HWND);
__declspec(dllimport) BOOL      SetWindowPos(HWND, HWND, int, int, int, int, UINT);
__declspec(dllimport) BOOL      InvalidateRect(HWND, const RECT *, BOOL);
__declspec(dllimport) BOOL      GetMessageW(MSG *, HWND, UINT, UINT);
__declspec(dllimport) BOOL      TranslateMessage(const MSG *);
__declspec(dllimport) LRESULT   DispatchMessageW(const MSG *);
__declspec(dllimport) LRESULT   DefWindowProcW(HWND, UINT, WPARAM, LPARAM);
__declspec(dllimport) void      PostQuitMessage(int);
__declspec(dllimport) HDC       BeginPaint(HWND, PAINTSTRUCT *);
__declspec(dllimport) BOOL      EndPaint(HWND, const PAINTSTRUCT *);
__declspec(dllimport) int       FillRect(HDC, const RECT *, HBRUSH);
__declspec(dllimport) int       DrawTextW(HDC, const WCHAR *, int, RECT *, UINT);
__declspec(dllimport) UINT      SendInput(UINT, INPUT *, int);
__declspec(dllimport) int       GetSystemMetrics(int);
__declspec(dllimport) UINT      SetTimer(HWND, ULONG_PTR, UINT, void *);
__declspec(dllimport) HWND      FindWindowW(const WCHAR *, const WCHAR *);
__declspec(dllimport) BOOL      MoveWindow(HWND, int, int, int, int, BOOL);
__declspec(dllimport) BOOL      SetForegroundWindow(HWND);
__declspec(dllimport) BOOL      GetClientRect(HWND, RECT *);

// Gdi32 imports
__declspec(dllimport) HBRUSH    CreateSolidBrush(COLORREF);
__declspec(dllimport) HPEN      CreatePen(int, int, COLORREF);
__declspec(dllimport) HFONT     CreateFontW(int, int, int, int, int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, const WCHAR *);
__declspec(dllimport) HGDIOBJ   SelectObject(HDC, HGDIOBJ);
__declspec(dllimport) BOOL      DeleteObject(HGDIOBJ);
__declspec(dllimport) BOOL      Rectangle(HDC, int, int, int, int);
__declspec(dllimport) COLORREF  SetTextColor(HDC, COLORREF);
__declspec(dllimport) int       SetBkMode(HDC, int);

// Global UI & Touch State
static int      gScrW        = 720;
static int      gScrH        = 1520;
static HWND     gHwndDock    = NULL;
static HWND     gHwndKb      = NULL;
static HWND     gHwndMenu    = NULL;
static BOOL     gKbVisible   = FALSE;
static BOOL     gMenuVisible = FALSE;
static BOOL     gHighContrast = FALSE;
static BOOL     gLargeKeys   = FALSE;
static BOOL     gShiftOn     = FALSE;
static volatile DWORD gTouchOnline = 0;
static volatile DWORD gTouchEvents = 0;
static volatile DWORD gTouchLastErr = 0;
static DWORD          gDockLastOnline = 0xFFFFFFFFU;

static void WriteSmallLog(const WCHAR *Path, const char *Msg) {
  HANDLE hf = CreateFileW(Path, 0x40000000U, FILE_SHARE_RW, NULL, 2U, 0, NULL); // CREATE_ALWAYS (always tiny, never bloats!)
  if (hf != INVALID_HANDLE) {
    DWORD len = 0, bw = 0;
    while (Msg[len]) len++;
    WriteFile(hf, Msg, len, &bw, NULL);
    CloseHandle(hf);
  }
}

static void WriteTouchStatusLog(const char *Msg) {
  WriteSmallLog(L"X:\\winpe_touch.log", Msg);
}

static void ZeroMemLocal(void *p, uint64_t n) {
  BYTE *b = (BYTE *)p;
  for (uint64_t i = 0; i < n; i++) b[i] = 0;
}

static void LaunchCmdLine(const WCHAR *Cmd) {
  WCHAR Buf[128];
  int i = 0;
  while (Cmd[i] && i < 126) { Buf[i] = Cmd[i]; i++; }
  Buf[i] = 0;
  STARTUPINFOW si;
  PROCESS_INFORMATION pi;
  ZeroMemLocal(&si, sizeof(si));
  ZeroMemLocal(&pi, sizeof(pi));
  si.cb = sizeof(si);
  if (CreateProcessW(NULL, Buf, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
  }
}

static void SendVk(WORD vk, BOOL ctrl) {
  INPUT inp[4];
  int n = 0;
  ZeroMemLocal(inp, sizeof(inp));
  if (ctrl) {
    inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = VK_CONTROL; n++;
  }
  inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = vk; n++;
  inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = vk; inp[n].u.ki.dwFlags = KEYEVENTF_KEYUP; n++;
  if (ctrl) {
    inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = VK_CONTROL; inp[n].u.ki.dwFlags = KEYEVENTF_KEYUP; n++;
  }
  SendInput((UINT)n, inp, sizeof(INPUT));
}

static void SendUnicodeChar(WCHAR ch) {
  INPUT inp[2];
  ZeroMemLocal(inp, sizeof(inp));
  inp[0].type = INPUT_KEYBOARD; inp[0].u.ki.wScan = ch; inp[0].u.ki.dwFlags = KEYEVENTF_UNICODE;
  inp[1].type = INPUT_KEYBOARD; inp[1].u.ki.wScan = ch; inp[1].u.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;
  SendInput(2, inp, sizeof(INPUT));
}

// ---------------------------------------------------------------------------
// 60Hz Touch Input Thread: Reads \\.\OliveTouch -> Windows SendInput Mouse!
// ---------------------------------------------------------------------------
static DWORD TouchThreadProc(void *Param) {
  (void)Param;
  HANDLE hDev = INVALID_HANDLE;
  BOOL   prevDown = FALSE;
  int    lastX = -1, lastY = -1;
  DWORD  idleTicks = 0;

  WriteTouchStatusLog("AmiaXfWinPE TouchThread started\r\n");

  while (TRUE) {
    if (hDev == INVALID_HANDLE) {
      hDev = CreateFileW(L"\\\\.\\OliveTouch", GENERIC_READ, FILE_SHARE_RW, NULL, OPEN_EXISTING, 0, NULL);
      if (hDev == INVALID_HANDLE) {
        gTouchLastErr = GetLastError();
        gTouchOnline = 0;
        WriteTouchStatusLog("OliveTouch open FAILED (waiting for driver)\r\n");
        Sleep(500);
        continue;
      }
      gTouchLastErr = 0;
      gTouchOnline = 1;
      WriteTouchStatusLog("OliveTouch open OK - 60Hz active\r\n");
    }

    OLIVE_TOUCH_REPORT rep;
    DWORD br = 0;
    if (!ReadFile(hDev, &rep, sizeof(rep), &br, NULL) || br < sizeof(rep)) {
      gTouchLastErr = GetLastError();
      CloseHandle(hDev);
      hDev = INVALID_HANDLE;
      gTouchOnline = 0;
      Sleep(300);
      continue;
    }

    if (rep.Down) {
      idleTicks = 0;
      int x = (int)rep.X;
      int y = (int)rep.Y;
      if (x >= gScrW) x = gScrW - 1;
      if (y >= gScrH) y = gScrH - 1;
      int dx = x - lastX; if (dx < 0) dx = -dx;
      int dy = y - lastY; if (dy < 0) dy = -dy;

      if (!prevDown || dx >= 2 || dy >= 2) {
        INPUT inp;
        ZeroMemLocal(&inp, sizeof(inp));
        inp.type = INPUT_MOUSE;
        inp.u.mi.dx = (LONG)((x * 65535) / ((gScrW > 1) ? (gScrW - 1) : 1));
        inp.u.mi.dy = (LONG)((y * 65535) / ((gScrH > 1) ? (gScrH - 1) : 1));
        inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | (!prevDown ? MOUSEEVENTF_LEFTDOWN : 0U);
        SendInput(1, &inp, sizeof(INPUT));
        lastX = x; lastY = y;
        if (!prevDown) gTouchEvents++;
      }
      prevDown = TRUE;
    } else {
      if (prevDown) {
        INPUT inp;
        ZeroMemLocal(&inp, sizeof(inp));
        inp.type = INPUT_MOUSE;
        inp.u.mi.dx = (LONG)((lastX * 65535) / ((gScrW > 1) ? (gScrW - 1) : 1));
        inp.u.mi.dy = (LONG)((lastY * 65535) / ((gScrH > 1) ? (gScrH - 1) : 1));
        inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTUP;
        SendInput(1, &inp, sizeof(INPUT));
        prevDown = FALSE;
      }
      if (idleTicks < 100) idleTicks++;
    }

    // Adaptive polling: 60Hz (16ms) when active, 40Hz (25ms) when idle to save Cortex-A53 CPU
    Sleep((idleTicks > 30) ? 25 : 16);
  }
  return 0;
}

// ---------------------------------------------------------------------------
// Drawing Helpers (Light Pearl Pink/Emerald + High-Contrast Accessibility Mode)
// ---------------------------------------------------------------------------
static COLORREF ColBg(void)      { return gHighContrast ? RGB(10, 10, 14)   : RGB(246, 248, 251); }
static COLORREF ColCard(void)    { return gHighContrast ? RGB(26, 26, 32)   : RGB(255, 255, 255); }
static COLORREF ColBorder(void)  { return gHighContrast ? RGB(255, 230, 0)  : RGB(226, 232, 240); }
static COLORREF ColText(void)    { return gHighContrast ? RGB(255, 255, 255): RGB(30, 41, 59); }
static COLORREF ColPink(void)    { return gHighContrast ? RGB(255, 220, 0)  : RGB(236, 72, 153); }
static COLORREF ColPinkFg(void)  { return gHighContrast ? RGB(0, 0, 0)      : RGB(255, 255, 255); }
static COLORREF ColGreen(void)   { return gHighContrast ? RGB(0, 235, 140)  : RGB(16, 185, 129); }
static COLORREF ColGreenFg(void) { return gHighContrast ? RGB(0, 0, 0)      : RGB(255, 255, 255); }

static void DrawBoxText(HDC hdc, int x, int y, int w, int h, COLORREF bg, COLORREF bdr, COLORREF fg, const WCHAR *txt, int fontPx, BOOL leftAlign) {
  HBRUSH br = CreateSolidBrush(bg);
  HPEN   pn = CreatePen(PS_SOLID, 1, bdr);
  HFONT  fn = CreateFontW(-fontPx, 0, 0, 0, 600, 0, 0, 0, 0, 0, 0, 0, 0, L"Segoe UI");
  HGDIOBJ ob = SelectObject(hdc, br);
  HGDIOBJ op = SelectObject(hdc, pn);
  HGDIOBJ of = SelectObject(hdc, fn);
  Rectangle(hdc, x, y, x + w, y + h);
  SetBkMode(hdc, TRANSPARENT);
  SetTextColor(hdc, fg);
  RECT rc = { x + (leftAlign ? 14 : 2), y, x + w - 4, y + h };
  DrawTextW(hdc, txt, -1, &rc, (leftAlign ? DT_LEFT : DT_CENTER) | DT_VCENTER | DT_SINGLELINE);
  SelectObject(hdc, of); SelectObject(hdc, op); SelectObject(hdc, ob);
  DeleteObject(fn); DeleteObject(pn); DeleteObject(br);
}

// ---------------------------------------------------------------------------
// Keyboard Layout (5 Rows, 12 Columns, Full QWERTY + Symbols + Control Keys)
// ---------------------------------------------------------------------------
typedef struct { const WCHAR *Lbl; const WCHAR *Shf; WORD Vk; WCHAR Ch; WCHAR ShfCh; int Span; int Style; } KB_KEY;
// Style: 0=Normal, 1=Pink(Special), 2=Green(Enter/Space)
static const KB_KEY gRows[5][12] = {
  {
    {L"1",L"!",0,'1','!',1,0}, {L"2",L"@",0,'2','@',1,0}, {L"3",L"#",0,'3','#',1,0}, {L"4",L"$",0,'4','$',1,0},
    {L"5",L"%",0,'5','%',1,0}, {L"6",L"^",0,'6','^',1,0}, {L"7",L"&",0,'7','&',1,0}, {L"8",L"*",0,'8','*',1,0},
    {L"9",L"(",0,'9','(',1,0}, {L"0",L")",0,'0',')',1,0}, {L"-",L"=",0,'-','=',1,0}, {L"BS",L"BS",VK_BACK,0,0,1,1}
  },
  {
    {L"q",L"Q",0,'q','Q',1,0}, {L"w",L"W",0,'w','W',1,0}, {L"e",L"E",0,'e','E',1,0}, {L"r",L"R",0,'r','R',1,0},
    {L"t",L"T",0,'t','T',1,0}, {L"y",L"Y",0,'y','Y',1,0}, {L"u",L"U",0,'u','U',1,0}, {L"i",L"I",0,'i','I',1,0},
    {L"o",L"O",0,'o','O',1,0}, {L"p",L"P",0,'p','P',1,0}, {L"\\",L"|",0,'\\','|',1,0}, {L"/",L"?",0,'/','?',1,0}
  },
  {
    {L"SHF",L"SHF",0xFF01,0,0,1,1}, {L"a",L"A",0,'a','A',1,0}, {L"s",L"S",0,'s','S',1,0}, {L"d",L"D",0,'d','D',1,0},
    {L"f",L"F",0,'f','F',1,0}, {L"g",L"G",0,'g','G',1,0}, {L"h",L"H",0,'h','H',1,0}, {L"j",L"J",0,'j','J',1,0},
    {L"k",L"K",0,'k','K',1,0}, {L"l",L"L",0,'l','L',1,0}, {L":",L";",0,':',';',1,0}, {L"ENT",L"ENT",VK_RETURN,0,0,1,2}
  },
  {
    {L"ESC",L"ESC",VK_ESCAPE,0,0,1,1}, {L"z",L"Z",0,'z','Z',1,0}, {L"x",L"X",0,'x','X',1,0}, {L"c",L"C",0,'c','C',1,0},
    {L"v",L"V",0,'v','V',1,0}, {L"b",L"B",0,'b','B',1,0}, {L"n",L"N",0,'n','N',1,0}, {L"m",L"M",0,'m','M',1,0},
    {L".",L">",0,'.','>',1,0}, {L"_",L"\"",0,'_','\"',1,0}, {L"UP",L"UP",VK_UP,0,0,1,1}, {L"~",L"`",0,'~','`',1,0}
  },
  {
    {L"TAB",L"TAB",VK_TAB,0,0,2,1}, {L"^C",L"^C",0xFF02,0,0,1,1}, {L"SPACE",L"SPACE",VK_SPACE,0,0,6,2},
    {L"LT",L"LT",VK_LEFT,0,0,1,1}, {L"DN",L"DN",VK_DOWN,0,0,1,1}, {L"RT",L"RT",VK_RIGHT,0,0,1,1}
  }
};
static const int gRowCounts[5] = { 12, 12, 12, 12, 6 };

static void RepositionWindows(void) {
  int dockH = 52;
  int kbH   = gLargeKeys ? 360 : 296;
  int menuW = 308;
  int menuH = 396;
  SetWindowPos(gHwndDock, HWND_TOPMOST, 0, gScrH - dockH, gScrW, dockH, SWP_NOACTIVATE);
  SetWindowPos(gHwndKb, HWND_TOPMOST, 0, gScrH - dockH - kbH, gScrW, kbH, SWP_NOACTIVATE);
  ShowWindow(gHwndKb, gKbVisible ? SW_SHOWNOACTIVATE : SW_HIDE);
  SetWindowPos(gHwndMenu, HWND_TOPMOST, 12, gScrH - dockH - menuH - 8, menuW, menuH, SWP_NOACTIVATE);
  ShowWindow(gHwndMenu, gMenuVisible ? SW_SHOWNOACTIVATE : SW_HIDE);
  InvalidateRect(gHwndDock, NULL, TRUE);
  InvalidateRect(gHwndKb, NULL, TRUE);
  InvalidateRect(gHwndMenu, NULL, TRUE);
}

// ---------------------------------------------------------------------------
// Window 1: Minimalist Bottom Accessibility Bar (52px)
// ---------------------------------------------------------------------------
static LRESULT DockWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
  if (msg == WM_TIMER) {
    if (gDockLastOnline != gTouchOnline) {
      gDockLastOnline = gTouchOnline;
      InvalidateRect(hwnd, NULL, FALSE);
    }
    return 0;
  }
  if (msg == WM_PAINT) {
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hwnd, &ps);
    RECT rc; GetClientRect(hwnd, &rc);
    HBRUSH bg = CreateSolidBrush(ColBg());
    FillRect(hdc, &rc, bg);
    DeleteObject(bg);

    // Subtle 2px pink/emerald top hairline
    RECT hl1 = { 0, 0, rc.right / 2, 2 };
    RECT hl2 = { rc.right / 2, 0, rc.right, 2 };
    HBRUSH bp = CreateSolidBrush(ColPink());
    HBRUSH bg2 = CreateSolidBrush(ColGreen());
    FillRect(hdc, &hl1, bp);
    FillRect(hdc, &hl2, bg2);
    DeleteObject(bp);
    DeleteObject(bg2);

    int pad = 12, gap = 10;
    int bw = (rc.right - pad * 2 - gap * 2) / 3;
    int by = 8, bh = rc.bottom - 14;
    DrawBoxText(hdc, pad,                by, bw, bh,
      gMenuVisible ? ColPink() : ColCard(), ColPink(),
      gMenuVisible ? ColPinkFg() : ColText(),
      gMenuVisible ? L"Close" : L"Menu", 16, FALSE);
    DrawBoxText(hdc, pad + bw + gap,     by, bw, bh,
      gKbVisible ? ColGreen() : ColCard(), ColGreen(),
      gKbVisible ? ColGreenFg() : ColText(),
      gKbVisible ? L"Hide KB" : L"Keyboard", 16, FALSE);
    DrawBoxText(hdc, pad + (bw + gap)*2, by, bw, bh,
      ColCard(), gTouchOnline ? ColGreen() : ColBorder(), ColText(),
      gTouchOnline ? L"Touch: ON" : L"Touch: ...", 15, FALSE);
    EndPaint(hwnd, &ps);
    return 0;
  }
  if (msg == WM_LBUTTONDOWN) {
    RECT rc; GetClientRect(hwnd, &rc);
    int x = (int)(lp & 0xFFFF);
    int third = rc.right / 3;
    if (x < third) {
      gMenuVisible = !gMenuVisible;
      RepositionWindows();
    } else if (x < third * 2) {
      gKbVisible = !gKbVisible;
      RepositionWindows();
    } else {
      HWND hc = FindWindowW(L"ConsoleWindowClass", NULL);
      if (hc) SetForegroundWindow(hc);
      else LaunchCmdLine(L"cmd.exe");
    }
    return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

// ---------------------------------------------------------------------------
// Window 2: Minimalist Floating QWERTY On-Screen Keyboard (Hidden by default)
// ---------------------------------------------------------------------------
static LRESULT KbWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
  if (msg == WM_PAINT) {
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hwnd, &ps);
    RECT rc; GetClientRect(hwnd, &rc);
    int W = rc.right, H = rc.bottom;
    HBRUSH bg = CreateSolidBrush(ColBg());
    FillRect(hdc, &rc, bg);
    DeleteObject(bg);

    RECT hl = { 0, 0, W, 1 };
    HBRUSH bh = CreateSolidBrush(ColBorder());
    FillRect(hdc, &hl, bh);
    DeleteObject(bh);

    int rowH = (H - 8) / 5;
    int colW = (W - 8) / 12;
    int fontPx = gLargeKeys ? 22 : 17;

    for (int r = 0; r < 5; r++) {
      int cx = 4;
      int cy = 4 + r * rowH;
      for (int k = 0; k < gRowCounts[r]; k++) {
        const KB_KEY *K = &gRows[r][k];
        int kw = K->Span * colW;
        COLORREF kbg = ColCard(), kfg = ColText(), kbdr = ColBorder();
        if (K->Style == 1) { kbg = ColPink(); kfg = ColPinkFg(); kbdr = ColPink(); }
        else if (K->Style == 2) { kbg = ColGreen(); kfg = ColGreenFg(); kbdr = ColGreen(); }
        if (K->Vk == 0xFF01 && gShiftOn) { kbg = ColGreen(); kfg = ColGreenFg(); kbdr = ColGreen(); }
        DrawBoxText(hdc, cx + 2, cy + 2, kw - 4, rowH - 4, kbg, kbdr, kfg, gShiftOn ? K->Shf : K->Lbl, fontPx, FALSE);
        cx += kw;
      }
    }
    EndPaint(hwnd, &ps);
    return 0;
  }
  if (msg == WM_LBUTTONDOWN) {
    RECT rc; GetClientRect(hwnd, &rc);
    int x = (int)(lp & 0xFFFF);
    int y = (int)((lp >> 16) & 0xFFFF);
    int rowH = (rc.bottom - 8) / 5;
    int colW = (rc.right - 8) / 12;
    int r = (y - 4) / rowH;
    if (r >= 0 && r < 5) {
      int cx = 4;
      for (int k = 0; k < gRowCounts[r]; k++) {
        const KB_KEY *K = &gRows[r][k];
        int kw = K->Span * colW;
        if (x >= cx && x < cx + kw) {
          if (K->Vk == 0xFF01) {
            gShiftOn = !gShiftOn;
            InvalidateRect(hwnd, NULL, FALSE);
          } else if (K->Vk == 0xFF02) {
            SendVk('C', TRUE);
          } else if (K->Vk != 0) {
            SendVk(K->Vk, FALSE);
          } else {
            SendUnicodeChar(gShiftOn ? K->ShfCh : K->Ch);
            if (gShiftOn) { gShiftOn = FALSE; InvalidateRect(hwnd, NULL, FALSE); }
          }
          break;
        }
        cx += kw;
      }
    }
    return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

// ---------------------------------------------------------------------------
// Window 3: Compact Floating Accessibility & Quick Tools Menu (308x396)
// ---------------------------------------------------------------------------
static const WCHAR *gMenuItems[10] = {
  L"Toggle Keyboard",
  L"High Contrast",
  L"Large Keys",
  L"Command Prompt",
  L"Notepad",
  L"Task Manager",
  L"DiskPart",
  L"Save Log to microSD",
  L"Reboot",
  L"Shut Down"
};

static LRESULT MenuWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
  if (msg == WM_PAINT) {
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hwnd, &ps);
    RECT rc; GetClientRect(hwnd, &rc);
    HBRUSH bg = CreateSolidBrush(ColBg());
    FillRect(hdc, &rc, bg);
    DeleteObject(bg);
    DrawBoxText(hdc, 0, 0, rc.right, 34, ColPink(), ColPink(), ColPinkFg(), L"AmiaXf Tools", 16, FALSE);
    for (int i = 0; i < 10; i++) {
      int y = 40 + i * 35;
      COLORREF bdr = (i >= 8) ? ColPink() : ((i <= 2) ? ColGreen() : ColBorder());
      DrawBoxText(hdc, 6, y, rc.right - 12, 31, ColCard(), bdr, ColText(), gMenuItems[i], 15, TRUE);
    }
    EndPaint(hwnd, &ps);
    return 0;
  }
  if (msg == WM_LBUTTONDOWN) {
    int y = (int)((lp >> 16) & 0xFFFF);
    int idx = (y - 40) / 35;
    if (idx >= 0 && idx < 10) {
      gMenuVisible = FALSE;
      switch (idx) {
        case 0: gKbVisible = !gKbVisible; break;
        case 1: gHighContrast = !gHighContrast; break;
        case 2: gLargeKeys = !gLargeKeys; break;
        case 3: LaunchCmdLine(L"cmd.exe"); break;
        case 4: LaunchCmdLine(L"notepad.exe"); break;
        case 5: LaunchCmdLine(L"taskmgr.exe"); break;
        case 6: LaunchCmdLine(L"cmd.exe /k diskpart"); break;
        case 7: LaunchCmdLine(L"cmd.exe /c X:\\Windows\\System32\\savelog.cmd"); break;
        case 8: LaunchCmdLine(L"wpeutil reboot"); break;
        case 9: LaunchCmdLine(L"wpeutil shutdown"); break;
      }
      RepositionWindows();
    }
    return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

void WinMainCRTStartup(void) {
  WriteSmallLog(L"X:\\winpe_ui.log", "AmiaXfWinPE v6: ENTRY OK\r\n");
  HINSTANCE hInst = GetModuleHandleW(NULL);
  gScrW = GetSystemMetrics(SM_CXSCREEN);
  gScrH = GetSystemMetrics(SM_CYSCREEN);
  if (gScrW <= 0) gScrW = 720;
  if (gScrH <= 0) gScrH = 1520;

  // Position initial cmd.exe cleanly between notch (52px) and minimalist 52px bottom bar
  HWND hCmd = FindWindowW(L"ConsoleWindowClass", NULL);
  if (hCmd) {
    MoveWindow(hCmd, 0, 52, gScrW, gScrH - 52 - 54, TRUE);
  }

  WNDCLASSEXW wc;
  ZeroMemLocal(&wc, sizeof(wc));
  wc.cbSize = sizeof(wc);
  wc.style = CS_HREDRAW | CS_VREDRAW;
  wc.hInstance = hInst;

  wc.lpfnWndProc = DockWndProc; wc.lpszClassName = L"AmiaXfDock"; RegisterClassExW(&wc);
  wc.lpfnWndProc = KbWndProc;   wc.lpszClassName = L"AmiaXfKb";   RegisterClassExW(&wc);
  wc.lpfnWndProc = MenuWndProc; wc.lpszClassName = L"AmiaXfMenu"; RegisterClassExW(&wc);

  DWORD exStyle = WS_EX_TOPMOST | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW;
  gHwndDock = CreateWindowExW(exStyle, L"AmiaXfDock", L"Dock", WS_POPUP | WS_VISIBLE, 0, gScrH - 52, gScrW, 52, NULL, NULL, hInst, NULL);
  gHwndKb   = CreateWindowExW(exStyle, L"AmiaXfKb",   L"KB",   WS_POPUP,              0, gScrH - 348, gScrW, 296, NULL, NULL, hInst, NULL);
  gHwndMenu = CreateWindowExW(exStyle, L"AmiaXfMenu", L"Menu", WS_POPUP,              12, gScrH - 456, 308, 396, NULL, NULL, hInst, NULL);

  ShowWindow(gHwndDock, SW_SHOWNOACTIVATE);
  UpdateWindow(gHwndDock);

  SetTimer(gHwndDock, 1, 1000, NULL);
  RepositionWindows();
  WriteSmallLog(L"X:\\winpe_ui.log", (gHwndDock && gHwndKb) ? "AmiaXfWinPE v6: MINIMAL BAR READY (KB HIDDEN)\r\n" : "AmiaXfWinPE v6: CreateWindowExW FAILED\r\n");

  HANDLE hTh = CreateThread(NULL, 0, TouchThreadProc, NULL, 0, NULL);
  if (hTh) CloseHandle(hTh);

  MSG msg;
  while (GetMessageW(&msg, NULL, 0, 0) > 0) {
    TranslateMessage(&msg);
    DispatchMessageW(&msg);
  }
  ExitProcess(0);
}
""" + LOAD_CONFIG_C

(SRC_DIR / "AmiaXfWinPE.c").write_text(AMIAXF_WINPE_C.lstrip("\n"), encoding="utf-8")
run([
    "clang", "--target=aarch64-pc-windows-msvc", "-march=armv8-a", "-mno-outline-atomics",
    "-O2", "-fno-stack-protector", "-Wall", "-Wextra",
    "-c", str(SRC_DIR / "AmiaXfWinPE.c"), "-o", str(OUT_DIR / "AmiaXfWinPE.obj")
])
exe_out = OUT_DIR / "AmiaXfWinPE.exe"
run([
    "lld-link", "/MACHINE:ARM64", "/SUBSYSTEM:WINDOWS,10.0", "/VERSION:10.0",
    "/FIXED:NO", "/ENTRY:WinMainCRTStartup", "/NODEFAULTLIB", "/OPT:REF",
    "/INCLUDE:_load_config_used", "/STACK:1048576,262144", "/HEAP:1048576,65536", "/RELEASE",
    str(OUT_DIR / "AmiaXfWinPE.obj"),
    str(LIB_DIR / "kernel32.lib"), str(LIB_DIR / "user32.lib"), str(LIB_DIR / "gdi32.lib"),
    f"/OUT:{exe_out}"
])
verify_arm64_pe(exe_out, expect_driver=False)
print(f"WINPE ACCESSIBILITY & OSK READY: {exe_out} ({exe_out.stat().st_size} bytes)", flush=True)

# Also build tiny /SUBSYSTEM:CONSOLE probe WITH LoadConfig + .reloc so cmd.exe shows exact status!
AMIAXF_PROBE_C = r"""
#include <stdint.h>
typedef void *HANDLE;
typedef uint32_t DWORD;
typedef uint16_t WCHAR;
typedef int32_t BOOL;
#define INVALID_HANDLE_VALUE ((HANDLE)(intptr_t)-1)
__declspec(dllimport) HANDLE GetStdHandle(DWORD);
__declspec(dllimport) BOOL   WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL   ReadFile(HANDLE, void *, DWORD, DWORD *, void *);
__declspec(dllimport) HANDLE CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
__declspec(dllimport) BOOL   CloseHandle(HANDLE);
__declspec(dllimport) DWORD  GetLastError(void);
__declspec(dllimport) void   ExitProcess(uint32_t);
__declspec(dllimport) int    GetSystemMetrics(int);

static void Puts(HANDLE h, const char *s) {
  DWORD n = 0, bw = 0; while (s[n]) n++; WriteFile(h, s, n, &bw, 0);
}
static void PutU32(HANDLE h, uint32_t v) {
  char buf[16]; int i = 0;
  if (v == 0) { Puts(h, "0"); return; }
  while (v > 0 && i < 15) { buf[i++] = (char)('0' + (v % 10)); v /= 10; }
  for (int j = 0; j < i / 2; j++) { char t = buf[j]; buf[j] = buf[i-1-j]; buf[i-1-j] = t; }
  buf[i] = 0; Puts(h, buf);
}
static void PutHex32(HANDLE h, uint32_t v) {
  static const char hx[] = "0123456789ABCDEF";
  char buf[9];
  for (int i = 7; i >= 0; i--) { buf[i] = hx[v & 0xFU]; v >>= 4; }
  buf[8] = 0;
  Puts(h, buf);
}
void mainCRTStartup(void) {
  HANDLE hOut = GetStdHandle((DWORD)-11);
  Puts(hOut, "[PROBE] Screen=");
  PutU32(hOut, (uint32_t)GetSystemMetrics(0)); Puts(hOut, "x"); PutU32(hOut, (uint32_t)GetSystemMetrics(1));
  HANDLE hDev = CreateFileW(L"\\\\.\\OliveTouch", 0x80000000U, 3U, 0, 3U, 0, 0);
  if (hDev != INVALID_HANDLE_VALUE) {
    uint32_t d[16]; DWORD br = 0;
    for (int i = 0; i < 16; i++) d[i] = 0;
    Puts(hOut, " | OliveTouch=OPEN_OK!\r\n");
    if (ReadFile(hDev, d, 64, &br, 0) && br >= 48) {
      Puts(hOut, "[SDCC2] PSt="); PutHex32(hOut, d[4]);
      Puts(hOut, " Ctl="); PutHex32(hOut, d[5]);
      Puts(hOut, " Clk="); PutHex32(hOut, d[6]);
      Puts(hOut, " Int="); PutHex32(hOut, d[7]);
      Puts(hOut, "\r\n[SDCC2] En ="); PutHex32(hOut, d[8]);
      Puts(hOut, " Sig="); PutHex32(hOut, d[9]);
      Puts(hOut, " Gcc="); PutHex32(hOut, d[10]);
      Puts(hOut, " Vnd="); PutHex32(hOut, d[11]);
      if (br >= 64) {
        Puts(hOut, "\r\n[SDCC2] Arg="); PutHex32(hOut, d[12]);
        Puts(hOut, " Cmd="); PutHex32(hOut, d[13]);
        Puts(hOut, " Rsp="); PutHex32(hOut, d[14]);
        Puts(hOut, " Cap="); PutHex32(hOut, d[15]);
      }
      Puts(hOut, "\r\n");
    }
    CloseHandle(hDev);
  } else {
    Puts(hOut, " | OliveTouch=FAIL err=");
    PutU32(hOut, GetLastError());
    Puts(hOut, "\r\n");
  }
  ExitProcess(0);
}
""" + LOAD_CONFIG_C
(SRC_DIR / "AmiaXfProbe.c").write_text(AMIAXF_PROBE_C.lstrip("\n"), encoding="utf-8")
run([
    "clang", "--target=aarch64-pc-windows-msvc", "-march=armv8-a", "-mno-outline-atomics",
    "-O2", "-fno-stack-protector", "-Wall", "-Wextra",
    "-c", str(SRC_DIR / "AmiaXfProbe.c"), "-o", str(OUT_DIR / "AmiaXfProbe.obj")
])
probe_out = OUT_DIR / "AmiaXfProbe.exe"
run([
    "lld-link", "/MACHINE:ARM64", "/SUBSYSTEM:CONSOLE,10.0", "/VERSION:10.0",
    "/FIXED:NO", "/ENTRY:mainCRTStartup", "/NODEFAULTLIB", "/OPT:REF",
    "/INCLUDE:_load_config_used", "/STACK:1048576,65536", "/RELEASE",
    str(OUT_DIR / "AmiaXfProbe.obj"),
    str(LIB_DIR / "kernel32.lib"), str(LIB_DIR / "user32.lib"),
    f"/OUT:{probe_out}"
])
verify_arm64_pe(probe_out, expect_driver=False)
print(f"WINPE CONSOLE PROBE READY: {probe_out} ({probe_out.stat().st_size} bytes)", flush=True)


# ---------------------------------------------------------------------------
# 4. Patch BCD (enable testsigning + nointegritychecks) via python3-hivex
# ---------------------------------------------------------------------------
import hivex

bcd_orig = SD_STAGE / "EFI/Microsoft/Boot/BCD"
bcd_bak = WORK / "BCD.orig"
if not bcd_bak.exists():
    shutil.copy2(bcd_orig, bcd_bak)
else:
    shutil.copy2(bcd_bak, bcd_orig)

hb = hivex.Hivex(str(bcd_orig), write=True)
objs = hb.node_get_child(hb.root(), "Objects")
for guid in ("{7619dcc9-fafe-11d9-b411-000476eba25f}", "{9dea862c-5cdd-4e70-acc1-f32b344d4795}"):
    obj = hb.node_get_child(objs, guid)
    if obj:
        elems = hb.node_get_child(obj, "Elements")
        for elem_id in ("16000049", "16000048"):  # testsigning=1, nointegritychecks=1
            en = hb.node_get_child(elems, elem_id)
            if not en:
                en = hb.node_add_child(elems, elem_id)
            hb.node_set_value(en, {"key": "Element", "t": 3, "value": b"\x01"})
hb.commit(str(bcd_orig))
del hb
print("Patched BCD: testsigning=1, nointegritychecks=1!", flush=True)


# ---------------------------------------------------------------------------
# 5. Patch SYSTEM hive (register OliveTouch.sys service) & SOFTWARE hive
#    (install AmiaXf Test Root CA into ROOT & TrustedPublisher)
# ---------------------------------------------------------------------------
sys_orig = SYS_DIR / "SYSTEM"
sys_out = OUT_DIR / "SYSTEM"
shutil.copy2(sys_orig, sys_out)

hs = hivex.Hivex(str(sys_out), write=True)
cs1 = hs.node_get_child(hs.root(), "ControlSet001")
svcs = hs.node_get_child(cs1, "Services")
ot = hs.node_get_child(svcs, "OliveTouch") or hs.node_add_child(svcs, "OliveTouch")
hs.node_set_values(ot, [
    {"key": "Type",         "t": 4, "value": struct.pack("<I", 1)},  # SERVICE_KERNEL_DRIVER
    {"key": "Start",        "t": 4, "value": struct.pack("<I", 1)},  # SERVICE_SYSTEM_START
    {"key": "ErrorControl", "t": 4, "value": struct.pack("<I", 1)},  # SERVICE_ERROR_NORMAL
    {"key": "Group",        "t": 1, "value": "System Bus Extender\0".encode("utf-16le")},
    {"key": "Tag",          "t": 4, "value": struct.pack("<I", 1)},
    {"key": "ImagePath",    "t": 2, "value": "\\SystemRoot\\System32\\drivers\\OliveTouch.sys\0".encode("utf-16le")},
    {"key": "DisplayName",  "t": 1, "value": "AmiaXf Redmi 8 NT36525B Touch Driver\0".encode("utf-16le")},
])

# Disable inbox sdbus.sys so it NEVER conflicts with OliveSdStor.sys or BSODs ntoskrnl.exe!
sdbus_node = hs.node_get_child(svcs, "sdbus")
if sdbus_node:
    hs.node_set_value(sdbus_node, {"key": "Start", "t": 4, "value": struct.pack("<I", 4)})  # SERVICE_DISABLED

# Bump WinPE FBWF RAM scratch disk (X:\) from default 32 MB -> 512 MB (Redmi 8 has 3.6 GB RAM!)
# Required so step1_partition_sd.cmd can back up ~310 MB WinPE files to X:\esp_bak!
fbwf_node = hs.node_get_child(svcs, "FBWF")
if fbwf_node:
    hs.node_set_value(fbwf_node, {"key": "WinPECacheThreshold", "t": 4, "value": struct.pack("<I", 512)})

# Register native Windows 11 ARM64 Virtual Storport Miniport: OliveSdStor.sys (microSD SDCC2 ONLY!)
osd = hs.node_get_child(svcs, "OliveSdStor") or hs.node_add_child(svcs, "OliveSdStor")
hs.node_set_values(osd, [
    {"key": "Type",         "t": 4, "value": struct.pack("<I", 1)},  # SERVICE_KERNEL_DRIVER
    {"key": "Start",        "t": 4, "value": struct.pack("<I", 1)},  # SERVICE_SYSTEM_START (Start=0 for Full Win11!)
    {"key": "ErrorControl", "t": 4, "value": struct.pack("<I", 1)},  # SERVICE_ERROR_NORMAL
    {"key": "Group",        "t": 1, "value": "SCSI miniport\0".encode("utf-16le")},
    {"key": "Tag",          "t": 4, "value": struct.pack("<I", 1)},
    {"key": "ImagePath",    "t": 2, "value": "\\SystemRoot\\System32\\drivers\\OliveSdStor.sys\0".encode("utf-16le")},
    {"key": "DisplayName",  "t": 1, "value": "AmiaXf Redmi 8 SDCC2 MicroSD Storport Miniport\0".encode("utf-16le")},
])
osd_params = hs.node_get_child(osd, "Parameters") or hs.node_add_child(osd, "Parameters")
hs.node_set_values(osd_params, [
    {"key": "BusType", "t": 4, "value": struct.pack("<I", 1)},  # BusTypeScsi -> full disk/partition/NTFS/FAT32 support!
])
osd_pnp = hs.node_get_child(osd_params, "PnpInterface") or hs.node_add_child(osd_params, "PnpInterface")
hs.node_set_values(osd_pnp, [
    {"key": "0", "t": 4, "value": struct.pack("<I", 1)},  # Internal = 0
    {"key": "5", "t": 4, "value": struct.pack("<I", 1)},  # PCIBus = 5
])
# Pre-create Status subkey so OliveSdStor.sys RtlWriteRegistryValue always succeeds!
osd_sts = hs.node_get_child(osd, "Status") or hs.node_add_child(osd, "Status")
hs.node_set_value(osd_sts, {"key": "InitStage", "t": 4, "value": struct.pack("<I", 0)})

# Pre-seed ROOT\OLIVESD\0000 PnP device so Windows Kernel PnP automatically binds & starts OliveSdStor.sys at boot!
enum_n = hs.node_get_child(cs1, "Enum") or hs.node_add_child(cs1, "Enum")
root_n = hs.node_get_child(enum_n, "ROOT") or hs.node_add_child(enum_n, "ROOT")
olsd_n = hs.node_get_child(root_n, "OLIVESD") or hs.node_add_child(root_n, "OLIVESD")
inst_n = hs.node_get_child(olsd_n, "0000") or hs.node_add_child(olsd_n, "0000")
hs.node_set_values(inst_n, [
    {"key": "HardwareID",   "t": 7, "value": "ROOT\\OliveSdStor\0\0".encode("utf-16le")},
    {"key": "Service",      "t": 1, "value": "OliveSdStor\0".encode("utf-16le")},
    {"key": "ClassGUID",    "t": 1, "value": "{4d36e97b-e325-11ce-bfc1-08002be10318}\0".encode("utf-16le")},
    {"key": "Class",        "t": 1, "value": "SCSIAdapter\0".encode("utf-16le")},
    {"key": "DeviceDesc",   "t": 1, "value": "AmiaXf Redmi 8 SDCC2 MicroSD Storport Controller\0".encode("utf-16le")},
    {"key": "Mfg",          "t": 1, "value": "AmiaXf\0".encode("utf-16le")},
    {"key": "ConfigFlags",  "t": 4, "value": struct.pack("<I", 0)},
    {"key": "Capabilities", "t": 4, "value": struct.pack("<I", 0)},
])
hs.commit(str(sys_out))
del hs
print("Patched SYSTEM hive: registered OliveTouch.sys + OliveSdStor.sys (ROOT\\OLIVESD\\0000) & disabled sdbus!", flush=True)

# Add self-signed Test CA certificate to SOFTWARE\Microsoft\SystemCertificates\{ROOT,TrustedPublisher}\Certificates\<SHA1>
sw_orig = SYS_DIR / "SOFTWARE"
sw_out = OUT_DIR / "SOFTWARE"
shutil.copy2(sw_orig, sw_out)
cert_der = der_p.read_bytes()
thumb = hashlib.sha1(cert_der).hexdigest().upper()
# Windows CryptoAPI serialized cert blob: PropId=32 (CERT_CERT_PROP_ID), Reserved=1, Length, Data
cert_blob = struct.pack("<III", 32, 1, len(cert_der)) + cert_der

hsw = hivex.Hivex(str(sw_out), write=True)
ms = hsw.node_get_child(hsw.root(), "Microsoft")
sc = hsw.node_get_child(ms, "SystemCertificates") or hsw.node_add_child(ms, "SystemCertificates")
for store in ("ROOT", "TrustedPublisher"):
    st = hsw.node_get_child(sc, store) or hsw.node_add_child(sc, store)
    ct = hsw.node_get_child(st, "Certificates") or hsw.node_add_child(st, "Certificates")
    tn = hsw.node_get_child(ct, thumb) or hsw.node_add_child(ct, thumb)
    hsw.node_set_value(tn, {"key": "Blob", "t": 3, "value": cert_blob})
hsw.commit(str(sw_out))
del hsw
print(f"Patched SOFTWARE hive: trusted Test CA thumbprint {thumb}!", flush=True)


# ---------------------------------------------------------------------------
# 6. Write Bounded One-Shot Auto-Log (savelog.cmd) & Optimized startnet.cmd
#    - Strictly OVERWRITES (>), NEVER appends (>>), max ~10 KB (cannot bloat!)
# ---------------------------------------------------------------------------
SAVELOG_CMD = (
    "@echo off\r\n"
    "setlocal\r\n"
    "set OUT=X:\\winpe_log.txt\r\n"
    "(\r\n"
    "  echo === AmiaXf WinPE 11 22H2 ARM64 Snapshot ^(Redmi 8 olive^) ===\r\n"
    "  ver\r\n"
    "  echo Arch=%PROCESSOR_ARCHITECTURE% Cores=%NUMBER_OF_PROCESSORS%\r\n"
    "  echo --- [1] net start OliveTouch ---\r\n"
    "  if exist X:\\winpe_net.log type X:\\winpe_net.log\r\n"
    "  echo --- [2] AmiaXfWinPE UI ^& Touch Status ---\r\n"
    "  if exist X:\\winpe_ui.log type X:\\winpe_ui.log\r\n"
    "  if exist X:\\winpe_touch.log type X:\\winpe_touch.log\r\n"
    "  echo --- [3] OliveSdStor Telemetry ^& Mounted Drives ---\r\n"
    "  X:\\Windows\\System32\\AmiaXfProbe.exe\r\n"
    "  reg query HKLM\\SYSTEM\\CurrentControlSet\\Services\\OliveSdStor\\Status 2>nul\r\n"
    "  fsutil fsinfo drives\r\n"
    "  pnputil /enum-devices /class SCSIAdapter\r\n"
    "  pnputil /enum-devices /class DiskDrive\r\n"
    "  echo --- [4] ACPI Enumerated Devices ---\r\n"
    "  reg query HKLM\\SYSTEM\\CurrentControlSet\\Enum\\ACPI /s /v HardwareID 2>nul\r\n"
    "  echo === END SNAPSHOT ===\r\n"
    ") > \"%OUT%\"\r\n"
    "for %%d in (C D E F G H) do (\r\n"
    "  if exist %%d:\\EFI\\Microsoft\\Boot\\BCD (\r\n"
    "    copy /y \"%OUT%\" %%d:\\winpe_log.txt >nul\r\n"
    "  )\r\n"
    ")\r\n"
    "endlocal\r\n"
)
(OUT_DIR / "savelog.cmd").write_bytes(SAVELOG_CMD.encode("ascii"))

STARTNET = (
    "@echo off\r\n"
    "title AmiaXf Windows PE 11 22H2 ARM64 - Redmi 8 (olive)\r\n"
    "color 1F\r\n"
    "echo ============================================================\r\n"
    "echo   AmiaXf Windows PE 11 22H2 ARM64  ^|  Xiaomi Redmi 8 (olive)\r\n"
    "echo   Based on Project Silicium v3.14  ^|  SDM439 8x Cortex-A53\r\n"
    "echo ============================================================\r\n"
    "echo [1] Checking Touch Driver (OliveTouch.sys)...\r\n"
    "net start OliveTouch > X:\\winpe_net.log 2>&1\r\n"
    "type X:\\winpe_net.log\r\n"
    "echo [2] Launching Minimalist Bar ^& Touch immediately...\r\n"
    "X:\\Windows\\System32\\AmiaXfProbe.exe\r\n"
    "start \"\" X:\\Windows\\System32\\AmiaXfWinPE.exe\r\n"
    "echo [3] Starting wpeinit in background ^& scanning SCSI microSD...\r\n"
    "start /b wpeinit\r\n"
    "ping -n 6 127.0.0.1 >nul\r\n"
    "pnputil /scan-devices >nul 2>&1\r\n"
    "ping -n 4 127.0.0.1 >nul\r\n"
    "echo [4] OliveSdStor Native MicroSD Storport Status ^& Drives:\r\n"
    "reg query HKLM\\SYSTEM\\CurrentControlSet\\Services\\OliveSdStor\\Status 2>nul\r\n"
    "pnputil /enum-devices /class SCSIAdapter\r\n"
    "pnputil /enum-devices /class DiskDrive\r\n"
    "reg query HKLM\\SYSTEM\\CurrentControlSet\\Enum\\SCSI /s /v HardwareID 2>nul\r\n"
    "fsutil fsinfo drives\r\n"
    "call X:\\Windows\\System32\\savelog.cmd\r\n"
    "echo.\r\n"
    "echo READY! Tap [Menu] or [Keyboard] on the bottom bar.\r\n"
    "echo.\r\n"
)
(OUT_DIR / "startnet.cmd").write_bytes(STARTNET.encode("ascii"))

# Zero-Card-Reader Full Windows 11 21H2 ARM64 Deployer Scripts (100% microSD Disk 0 ONLY; Android eMMC is invisible!)
STEP1_PARTITION_CMD = (
    "@echo off\r\n"
    "setlocal\r\n"
    "echo ============================================================\r\n"
    "echo   STEP 1: Partition microSD (Disk 0) for Full Win11 21H2\r\n"
    "echo   Layout: [384MB FAT32 ESP] + [4.75GB NTFS] + [~2.36GB STAGE]\r\n"
    "echo   (Android internal eMMC is NOT connected and 100%% SAFE!)\r\n"
    "echo ============================================================\r\n"
    "set SRC=\r\n"
    "for %%d in (C D E F G) do (\r\n"
    "  if exist %%d:\\sources\\boot.wim set SRC=%%d:\r\n"
    ")\r\n"
    "if \"%SRC%\"==\"\" (\r\n"
    "  echo ERROR: \\sources\\boot.wim not found on any microSD drive! Aborting safely.\r\n"
    "  exit /b 1\r\n"
    ")\r\n"
    "echo [1/4] Backing up WinPE boot files (~310 MB) from %SRC% to RAM (X:\\esp_bak)...\r\n"
    "rmdir /s /q X:\\esp_bak >nul 2>&1\r\n"
    "mkdir X:\\esp_bak\\sources\r\n"
    "xcopy /e /i /h /y %SRC%\\EFI X:\\esp_bak\\EFI >nul || goto :err\r\n"
    "if exist %SRC%\\Boot xcopy /e /i /h /y %SRC%\\Boot X:\\esp_bak\\Boot >nul\r\n"
    "if exist %SRC%\\bootmgr.efi copy /y %SRC%\\bootmgr.efi X:\\esp_bak\\ >nul\r\n"
    "copy /y %SRC%\\sources\\boot.wim X:\\esp_bak\\sources\\boot.wim >nul || goto :err\r\n"
    "echo [2/4] Partitioning Disk 0 (microSD) as GPT...\r\n"
    "(\r\n"
    "  echo select disk 0\r\n"
    "  echo clean\r\n"
    "  echo convert gpt\r\n"
    "  echo create partition primary size=384\r\n"
    "  echo format fs=fat32 quick label=AMIAXF_ESP\r\n"
    "  echo assign letter=S\r\n"
    "  echo create partition primary size=4750\r\n"
    "  echo format fs=ntfs quick label=WIN11_ARM64\r\n"
    "  echo assign letter=W\r\n"
    "  echo create partition primary\r\n"
    "  echo format fs=fat32 quick label=WIN11_STAGE\r\n"
    "  echo assign letter=T\r\n"
    "  echo list partition\r\n"
    ") > X:\\dp_step1.txt\r\n"
    "diskpart /s X:\\dp_step1.txt || goto :err\r\n"
    "echo [3/4] Restoring WinPE rescue boot files to S:\\ (384MB ESP)...\r\n"
    "xcopy /e /i /h /y X:\\esp_bak\\EFI S:\\EFI >nul || goto :err\r\n"
    "if exist X:\\esp_bak\\Boot xcopy /e /i /h /y X:\\esp_bak\\Boot S:\\Boot >nul\r\n"
    "if exist X:\\esp_bak\\bootmgr.efi copy /y X:\\esp_bak\\bootmgr.efi S:\\ >nul\r\n"
    "mkdir S:\\sources >nul 2>&1\r\n"
    "copy /y X:\\esp_bak\\sources\\boot.wim S:\\sources\\boot.wim >nul || goto :err\r\n"
    "rmdir /s /q X:\\esp_bak >nul 2>&1\r\n"
    "echo [4/4] DONE! MicroSD partitioned cleanly:\r\n"
    "echo   S: = 384MB FAT32 ESP (WinPE + UEFI Boot)\r\n"
    "echo   W: = 4.75GB NTFS (Windows 11 21H2 target; expands to ~7.1GB in Step 2!)\r\n"
    "echo   T: = ~2.36GB FAT32 Staging (reboot to Android ^& push win11_21h2_ultralite.esd here!)\r\n"
    "exit /b 0\r\n"
    ":err\r\n"
    "echo FAILED! Check error above.\r\n"
    "exit /b 1\r\n"
)
(OUT_DIR / "step1_partition_sd.cmd").write_bytes(STEP1_PARTITION_CMD.encode("ascii"))

STEP2_INSTALL_CMD = (
    "@echo off\r\n"
    "setlocal enabledelayedexpansion\r\n"
    "echo ============================================================\r\n"
    "echo   STEP 2: Deploy Windows 11 21H2 ARM64 Ultra-Lite (CompactOS)\r\n"
    "echo ============================================================\r\n"
    "set ESD=\r\n"
    "for %%d in (T D E F G C) do (\r\n"
    "  if exist %%d:\\win11_21h2_ultralite.esd set ESD=%%d:\\win11_21h2_ultralite.esd\r\n"
    ")\r\n"
    "if \"%ESD%\"==\"\" (\r\n"
    "  echo ERROR: win11_21h2_ultralite.esd not found on any drive!\r\n"
    "  exit /b 1\r\n"
    ")\r\n"
    "echo Found ESD: %ESD%\r\n"
    "(\r\n"
    "  echo select disk 0\r\n"
    "  echo select partition 1\r\n"
    "  echo assign letter=S\r\n"
    "  echo select partition 2\r\n"
    "  echo format fs=ntfs quick label=WIN11_ARM64\r\n"
    "  echo assign letter=W\r\n"
    ") > X:\\dp_letters.txt\r\n"
    "diskpart /s X:\\dp_letters.txt >nul\r\n"
    "echo [1/3] Applying Windows 11 21H2 ARM64 Ultra-Lite with CompactOS LZX to W:\\ ...\r\n"
    "dism /Apply-Image /ImageFile:\"%ESD%\" /Index:1 /ApplyDir:W:\\ /Compact || goto :err\r\n"
    "echo [2/3] Configuring UEFI Bootloader (S:\\EFI) with testsigning + nointegritychecks...\r\n"
    "if exist S:\\EFI\\Microsoft\\Boot\\BCD copy /y S:\\EFI\\Microsoft\\Boot\\BCD S:\\EFI\\Microsoft\\Boot\\BCD.winpe >nul\r\n"
    "bcdboot W:\\Windows /s S: /f UEFI || goto :err\r\n"
    "bcdedit /store S:\\EFI\\Microsoft\\Boot\\BCD /set {default} testsigning on\r\n"
    "bcdedit /store S:\\EFI\\Microsoft\\Boot\\BCD /set {default} nointegritychecks on\r\n"
    "bcdedit /store S:\\EFI\\Microsoft\\Boot\\BCD /set {default} bootmenupolicy legacy\r\n"
    "bcdedit /store S:\\EFI\\Microsoft\\Boot\\BCD /set {bootmgr} timeout 5\r\n"
    "echo [3/3] Deleting temp staging partition 3 ^& expanding W:\\ to FULL 6.8 GB NTFS...\r\n"
    "(\r\n"
    "  echo select disk 0\r\n"
    "  echo select partition 3\r\n"
    "  echo delete partition override\r\n"
    "  echo select partition 2\r\n"
    "  echo extend\r\n"
    "  echo list volume\r\n"
    ") > X:\\dp_extend.txt\r\n"
    "diskpart /s X:\\dp_extend.txt\r\n"
    "echo.\r\n"
    "echo ============================================================\r\n"
    "echo   SUCCESS! Full Windows 11 21H2 ARM64 Ultra-Lite installed!\r\n"
    "echo   Reboot to fastboot & boot mu-silicium-olive.img to enter Win11!\r\n"
    "echo ============================================================\r\n"
    "exit /b 0\r\n"
    ":err\r\n"
    "echo INSTALL FAILED! Check output above.\r\n"
    "exit /b 1\r\n"
)
(OUT_DIR / "step2_install_win11.cmd").write_bytes(STEP2_INSTALL_CMD.encode("ascii"))

# Copy clean backups & mirror outputs to Windows scratch folder
for fn in ("OliveTouch.sys", "OliveSdStor.sys", "AmiaXfWinPE.exe", "AmiaXfProbe.exe", "startnet.cmd", "savelog.cmd", "step1_partition_sd.cmd", "step2_install_win11.cmd"):
    shutil.copy2(OUT_DIR / fn, WIN_MIRROR / fn)

# Update boot.wim (preserve clean backup first!)
boot_wim = SD_STAGE / "sources/boot.wim"
boot_wim_orig = WORK / "boot_22h2_clean.wim"
if not boot_wim_orig.exists():
    shutil.copy2(boot_wim, boot_wim_orig)
else:
    shutil.copy2(boot_wim_orig, boot_wim)

cmd_file = WORK / "wim_cmds.txt"
cmd_file.write_text(
    f"add {OUT_DIR / 'OliveTouch.sys'} /Windows/System32/drivers/OliveTouch.sys\n"
    f"add {OUT_DIR / 'OliveSdStor.sys'} /Windows/System32/drivers/OliveSdStor.sys\n"
    f"add {OUT_DIR / 'AmiaXfWinPE.exe'} /Windows/System32/AmiaXfWinPE.exe\n"
    f"add {OUT_DIR / 'AmiaXfProbe.exe'} /Windows/System32/AmiaXfProbe.exe\n"
    f"add {OUT_DIR / 'startnet.cmd'} /Windows/System32/startnet.cmd\n"
    f"add {OUT_DIR / 'savelog.cmd'} /Windows/System32/savelog.cmd\n"
    f"add {OUT_DIR / 'step1_partition_sd.cmd'} /Windows/System32/step1_partition_sd.cmd\n"
    f"add {OUT_DIR / 'step2_install_win11.cmd'} /Windows/System32/step2_install_win11.cmd\n"
    f"add {OUT_DIR / 'SYSTEM'} /Windows/System32/config/SYSTEM\n"
    f"add {OUT_DIR / 'SOFTWARE'} /Windows/System32/config/SOFTWARE\n",
    encoding="utf-8",
)
run(["wimupdate", str(boot_wim), "1"], stdin=cmd_file.open("rb"))
print(f"SUCCESS: Updated boot.wim ({boot_wim.stat().st_size} bytes) with OliveTouch.sys + OliveSdStor.sys + AmiaXfWinPE.exe + startnet.cmd!", flush=True)
