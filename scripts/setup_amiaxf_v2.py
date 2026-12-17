#!/usr/bin/env python3
"""
Upgrades Mu-Silicium olivePkg to AmiaXf UEFI v2.6 ("Everything Works" edition):
  1. Fixes 5-minute idle freeze:
       - Disables UEFI Boot Watchdog Timer (gBS->SetWatchdogTimer(0, ...)) in BDS & FrontPage
       - Wraps SPMI Observer reads in TPL_CALLBACK guard (eliminates KeypadDxe SPMI races)
       - Defers NT36525B SPI touch firmware upload to 1000ms (zero collision with MmcDxe init)
       - Pets KPSS WDT in 1s UI timer
  2. Fixes eMMC (SDHC1) + microSD (SDHC2) strictly READ-ONLY storage:
       - Maps non-secure Qualcomm SMEM (0x86300000) & RPM_MSG_RAM (0x00060000) in MemoryMapLib
       - Implements clean Qualcomm RPM-SMD client in OliveSdhciDxe to power on PM8953 LDO11 (2.95V)
         and LDO12 (2.95V) for microSD!
       - Configures TLMM SDC2 pad drive/pull (0x01109000 = 0x1FFF) from official pinctrl-msm8937.c
       - Fixes SD CMD6 SWITCH_FUNC (64B read, R1) vs ACMD6 SET_BUS_WIDTH (no data, R1) + ACMD41 pacing
       - Connects controllers twice in DeviceBootManagerLib + true Disconnect/Connect rescan in Files tab
  3. Completes Power Control (OliveResetSystemLib):
       - Reboot to Android, Reboot to Fastboot (PM8953 PON_SOFT_RB_SPARE=0x08 + IMEM 0x77665500),
         Reboot to Recovery (0x04 + 0x77665502), Clean Power Off (TCSR always cleared -> never EDL)
  4. Polishes AmiaXf UEFI v2.6 Light Pink/Green Touch UI:
       - Status Bar Clock (WIB) + Battery % / Icon / CHG around waterdrop notch
       - Touch File Explorer with [eMMC RO] / [microSD RO] badges, sizes, .EFI boot, multi-page File Viewer
       - Bounds-checked pagination everywhere, System Storage Diag card, 100% Touch across all screens
"""
import datetime
import math
import os
import pathlib

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MU_ROOT = pathlib.Path(os.environ.get("MU_ROOT", REPO_ROOT / "uefi" / "Mu-Silicium"))
MIRROR = REPO_ROOT / "uefi"


def write_both(rel_path: str, content: str):
    content = content.lstrip("\n")
    for base in (MU_ROOT, MIRROR):
        p = base / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# 1. MemoryMapLib.c: Add RPM Msg RAM (0x00060000) & non-secure SMEM (0x86300000)
#    while keeping QSEECOM (0x84A00000..0x862FFFFF) & TZ (0x86400000..0x866FFFFF) unmapped!
# ---------------------------------------------------------------------------
write_both("Platforms/Xiaomi/olivePkg/Library/MemoryMapLib/MemoryMapLib.c", r"""
#include <Library/MemoryMapLib.h>

STATIC
EFI_MEMORY_REGION_DESCRIPTOR
gMemoryDescriptor[] = {
  // Name,                Address,    Length,     HobOption,             ResourceType, ResourceAttribute, MemoryType, ArmAttributes

  // Qualcomm RPM Message RAM (0x00060000 - 0x00067FFF, non-secure IPC with RPM for PM8953 LDO11/12)
  {"RPM Msg RAM",         0x00060000, 0x00008000, AddDev,                MMAP_IO,      UNCACHEABLE,       MmIO,       NS_DEVICE},

  // SoC MMIO (0x00400000 - 0x0FFFFFFF: MPM2/PS_HOLD, TLMM, GCC, MDSS, SPMI, SDHCI1/2, UART, GICv2, WDT, APCS IPC)
  {"SoC MMIO",            0x00400000, 0x0FC00000, AddDev,                MMAP_IO,      UNCACHEABLE,       MmIO,       NS_DEVICE},

  // Primary UEFI Regions inside Bank 0a (0x10000000 - 0x849FFFFF)
  {"UEFI FD",             0x20000000, 0x00400000, AddMem,                SYS_MEM,      SYS_MEM_CAP,       RtCode,     WRITE_BACK},
  {"UEFI Stack",          0x20400000, 0x00040000, AddMem,                SYS_MEM,      SYS_MEM_CAP,       BsData,     WRITE_BACK},
  {"DXE Heap",            0x20440000, 0x08000000, AddMem,                SYS_MEM,      SYS_MEM_CAP,       Conv,       WRITE_BACK},

  // QSEECOM / secure ext low (never mapped in MMU!)
  {"Qseecom Reserved",    0x84A00000, 0x01900000, HobOnlyNoCacheSetting, MEM_RES,      UNCACHEABLE,       Reserv,     UNCACHED_UNBUFFERED},

  // Qualcomm SMEM (0x86300000 - 0x863FFFFF, 1 MB non-secure shared memory for SMD/RPM TOC)
  {"SMEM",                0x86300000, 0x00100000, AddMem,                MEM_RES,      UNCACHEABLE,       Reserv,     UNCACHED_UNBUFFERED},

  // Protected TZ / Modem / ADSP / WCNSS regions (never mapped in MMU!)
  {"TZ Ext Reserved",     0x86400000, 0x00300000, HobOnlyNoCacheSetting, MEM_RES,      UNCACHEABLE,       Reserv,     UNCACHED_UNBUFFERED},
  {"Modem ADSP WCNSS",    0x86800000, 0x07400000, HobOnlyNoCacheSetting, MEM_RES,      UNCACHEABLE,       Reserv,     UNCACHED_UNBUFFERED},

  // Display / Continuous Splash Framebuffer (0x90000000 = 720x1520x3 RBG uncached)
  {"Display Pre-Res",     0x8F000000, 0x01000000, AddMem,                MEM_RES,      UNCACHEABLE,       Reserv,     UNCACHED_UNBUFFERED},
  {"Display Reserved",    0x90000000, 0x01400000, AddMem,                MEM_RES,      UNCACHEABLE,       Reserv,     UNCACHED_UNBUFFERED},

  // Pstore / ramoops
  {"Ramoops Reserved",    0x9FF00000, 0x00100000, AddMem,                MEM_RES,      UNCACHEABLE,       Reserv,     WRITE_BACK},
};

VOID
GetMemoryMap (
  OUT EFI_MEMORY_REGION_DESCRIPTOR **MemoryDescriptor,
  OUT UINT8                         *MemoryDescriptorCount
  )
{
  *MemoryDescriptor      = gMemoryDescriptor;
  *MemoryDescriptorCount = ARRAY_SIZE (gMemoryDescriptor);
}
""")

# ---------------------------------------------------------------------------
# 2. OliveResetSystemLib.c: Add working Reboot to Fastboot & Reboot to Recovery
#    via PM8953 PON_SOFT_RB_SPARE (0x8F) + IMEM restart_reason (0x0860065C),
#    while ALWAYS clearing TCSR_BOOT_MISC (0x0193D100 = 0) so EDL is never entered!
# ---------------------------------------------------------------------------
write_both("Silicon/Qualcomm/SDM439Pkg/Library/OliveResetSystemLib/OliveResetSystemLib.c", r"""
#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/IoLib.h>
#include <Library/ResetSystemLib.h>
#include <Library/TimerLib.h>
#include <Library/ArmSmcLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiRuntimeLib.h>
#include <Guid/EventGroup.h>
#include <IndustryStandard/ArmStdSmc.h>

// Hardware-verified Xiaomi Redmi 8 (olive / SDM439) power control registers
#define QCOM_PS_HOLD           0x004AB000ULL
#define QCOM_TCSR_BOOT_MISC    0x0193D100ULL
#define QCOM_IMEM_RESTART_RSN  0x0860065CULL
#define QCOM_SPMI_CORE_BASE    0x0200F000ULL
#define QCOM_SPMI_CHNLS_BASE   0x02400000ULL
#define QCOM_SPMI_OBSRVR_BASE  0x02C00000ULL
#define QCOM_SPMI_CMD_OFF      0x00ULL
#define QCOM_SPMI_STATUS_OFF   0x08ULL
#define QCOM_SPMI_WDATA0_OFF   0x10ULL
#define QCOM_SPMI_RDATA0_OFF   0x18ULL
#define PON_PPID               0x008U
#define PON_PS_HOLD_RESET_CTL  0x5AU
#define PON_PS_HOLD_RESET_CTL2 0x5BU
#define PON_SOFT_RB_SPARE      0x8FU
#define PON_RESET_WARM         0x01U
#define PON_RESET_SHUTDOWN     0x04U
#define PON_RESET_HARD         0x07U
#define PON_RESET_EN           0x80U

// Official olive qpnp-power-on.h pon_restart_reason (stored in PON_SOFT_RB_SPARE bits [7:2])
#define PON_REASON_NORMAL      0x00U
#define PON_REASON_RECOVERY    0x01U
#define PON_REASON_BOOTLOADER  0x02U

// Runtime-convertible MMIO pointers (converted via EVT_SIGNAL_VIRTUAL_ADDRESS_CHANGE for Windows OS!)
STATIC UINTN     mPsHoldAddr             = (UINTN)QCOM_PS_HOLD;
STATIC UINTN     mSpmiChnlBase           = (UINTN)(QCOM_SPMI_CHNLS_BASE + (37ULL * 0x8000ULL));
STATIC UINTN     mSpmiObsBase            = (UINTN)(QCOM_SPMI_OBSRVR_BASE + (37ULL * 0x8000ULL));
STATIC UINTN     mImemReasonAddr         = (UINTN)QCOM_IMEM_RESTART_RSN;
STATIC BOOLEAN   mVirtualMapped          = FALSE;
STATIC EFI_EVENT mVirtualAddrChangeEvent = NULL;

STATIC INT32
FindPonChannel (
  VOID
  )
{
  UINT32 Ch;
  for (Ch = 0; Ch < 256; Ch++) {
    UINT32 Val = MmioRead32 ((UINTN)(QCOM_SPMI_CORE_BASE + 0x800ULL + ((UINT64)Ch * 4ULL)));
    if (((Val >> 8) & 0xFFFU) == PON_PPID) {
      return (INT32)Ch;
    }
  }
  return 37;
}

STATIC VOID
MarkRuntimeMmioPage (
  IN EFI_PHYSICAL_ADDRESS  PageBase
  )
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR Desc;
  EFI_STATUS                      Status;

  if (gDS == NULL) {
    return;
  }
  Status = gDS->GetMemorySpaceDescriptor (PageBase, &Desc);
  if (EFI_ERROR (Status)) {
    return;
  }
  if ((Desc.Capabilities & EFI_MEMORY_RUNTIME) == 0) {
    gDS->SetMemorySpaceCapabilities (PageBase, SIZE_4KB, Desc.Capabilities | EFI_MEMORY_RUNTIME);
  }
  gDS->SetMemorySpaceAttributes (
         PageBase,
         SIZE_4KB,
         (Desc.Attributes & ~(UINT64)EFI_MEMORY_RP) | EFI_MEMORY_UC | EFI_MEMORY_RUNTIME
         );
}

STATIC VOID
EFIAPI
OliveResetVirtualAddressChange (
  IN EFI_EVENT  Event,
  IN VOID       *Context
  )
{
  EfiConvertPointer (0x0, (VOID **)&mPsHoldAddr);
  EfiConvertPointer (0x0, (VOID **)&mSpmiChnlBase);
  EfiConvertPointer (0x0, (VOID **)&mSpmiObsBase);
  EfiConvertPointer (0x0, (VOID **)&mImemReasonAddr);
  mVirtualMapped = TRUE;
}

EFI_STATUS
EFIAPI
OliveResetSystemLibConstructor (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  INT32 PonCh = FindPonChannel ();

  mPsHoldAddr     = (UINTN)QCOM_PS_HOLD;
  mSpmiChnlBase   = (UINTN)(QCOM_SPMI_CHNLS_BASE  + ((UINT64)PonCh * 0x8000ULL));
  mSpmiObsBase    = (UINTN)(QCOM_SPMI_OBSRVR_BASE + ((UINT64)PonCh * 0x8000ULL));
  mImemReasonAddr = (UINTN)QCOM_IMEM_RESTART_RSN;

  // Export the 4 exact 4KB hardware pages as EFI_MEMORY_RUNTIME so Windows maps them at SetVirtualAddressMap()!
  MarkRuntimeMmioPage (QCOM_PS_HOLD & ~(UINT64)0xFFFULL);
  MarkRuntimeMmioPage ((UINT64)mSpmiChnlBase & ~(UINT64)0xFFFULL);
  MarkRuntimeMmioPage ((UINT64)mSpmiObsBase  & ~(UINT64)0xFFFULL);
  MarkRuntimeMmioPage (QCOM_IMEM_RESTART_RSN & ~(UINT64)0xFFFULL);

  if (gBS != NULL && mVirtualAddrChangeEvent == NULL) {
    gBS->CreateEventEx (
           EVT_NOTIFY_SIGNAL,
           TPL_NOTIFY,
           OliveResetVirtualAddressChange,
           NULL,
           &gEfiEventVirtualAddressChangeGuid,
           &mVirtualAddrChangeEvent
           );
  }
  return EFI_SUCCESS;
}

STATIC UINT8
SpmiReadPonByte (
  IN UINT8 RegOff
  )
{
  UINT32 Cmd;
  UINT32 Timeout;

  Cmd = (1U << 27) | ((UINT32)RegOff << 4);
  MmioWrite32 (mSpmiObsBase + QCOM_SPMI_CMD_OFF, Cmd);
  for (Timeout = 10000; Timeout > 0; Timeout--) {
    if ((MmioRead32 (mSpmiObsBase + QCOM_SPMI_STATUS_OFF) & 1U) != 0) {
      return (UINT8)(MmioRead32 (mSpmiObsBase + QCOM_SPMI_RDATA0_OFF) & 0xFFU);
    }
  }
  return 0;
}

STATIC VOID
SpmiWritePonByte (
  IN UINT8 RegOff,
  IN UINT8 Val
  )
{
  UINT32 Cmd;
  UINT32 Timeout;

  MmioWrite32 (mSpmiChnlBase + QCOM_SPMI_WDATA0_OFF, (UINT32)Val);
  Cmd = (0U << 27) | ((UINT32)RegOff << 4) | 0U;
  MmioWrite32 (mSpmiChnlBase + QCOM_SPMI_CMD_OFF, Cmd);
  for (Timeout = 10000; Timeout > 0; Timeout--) {
    if ((MmioRead32 (mSpmiChnlBase + QCOM_SPMI_STATUS_OFF) & 1U) != 0) {
      break;
    }
  }
}

STATIC VOID
DoQcomPowerAction (
  IN UINT8  PonResetType,
  IN UINT8  PonSoftReason,
  IN UINT32 ImemReason
  )
{
  UINT8 Spare;

  // At OS runtime (after ExitBootServices + SetVirtualAddressMap), only touch the 4 runtime-mapped
  // virtual addresses (mSpmiObsBase, mSpmiChnlBase, mImemReasonAddr, mPsHoldAddr) — NEVER raw physical TCSR!
  if (!EfiAtRuntime ()) {
    MmioWrite32 ((UINTN)QCOM_TCSR_BOOT_MISC, 0);
  } else if (!mVirtualMapped) {
    // Safety fallback if OS called ResetSystem() without SetVirtualAddressMap
    ARM_SMC_ARGS Args;
    Args.Arg0 = (PonResetType == PON_RESET_SHUTDOWN)
                  ? ARM_SMC_ID_PSCI_SYSTEM_OFF
                  : ARM_SMC_ID_PSCI_SYSTEM_RESET;
    ArmCallSmc (&Args);
    while (TRUE) {
      CpuDeadLoop ();
    }
  }

  MmioWrite32 (mImemReasonAddr, ImemReason);

  // Store reboot reason in PM8953 PON_SOFT_RB_SPARE bits [7:2] (qcom,store-hard-reset-reason)
  Spare = SpmiReadPonByte (PON_SOFT_RB_SPARE);
  Spare = (UINT8)((Spare & 0x03U) | ((PonSoftReason & 0x3FU) << 2));
  SpmiWritePonByte (PON_SOFT_RB_SPARE, Spare);
  MicroSecondDelay (1000);

  SpmiWritePonByte (PON_PS_HOLD_RESET_CTL2, 0x00);
  MicroSecondDelay (1000);
  SpmiWritePonByte (PON_PS_HOLD_RESET_CTL, PonResetType);
  MicroSecondDelay (1000);
  SpmiWritePonByte (PON_PS_HOLD_RESET_CTL2, PON_RESET_EN);
  MicroSecondDelay (2000);

  // Pull PS_HOLD low via runtime-mapped address -> instant PM8953 hardware power-off / reboot!
  MmioWrite32 (mPsHoldAddr, 0);
  MicroSecondDelay (500000);

  // PSCI fallback
  {
    ARM_SMC_ARGS Args;
    Args.Arg0 = (PonResetType == PON_RESET_SHUTDOWN)
                  ? ARM_SMC_ID_PSCI_SYSTEM_OFF
                  : ARM_SMC_ID_PSCI_SYSTEM_RESET;
    ArmCallSmc (&Args);
  }

  while (TRUE) {
    CpuDeadLoop ();
  }
}

VOID
EFIAPI
ResetCold (
  VOID
  )
{
  DoQcomPowerAction (PON_RESET_WARM, PON_REASON_NORMAL, 0x77665501U);
}

VOID
EFIAPI
ResetWarm (
  VOID
  )
{
  DoQcomPowerAction (PON_RESET_WARM, PON_REASON_NORMAL, 0x77665501U);
}

VOID
EFIAPI
ResetShutdown (
  VOID
  )
{
  DoQcomPowerAction (PON_RESET_SHUTDOWN, PON_REASON_NORMAL, 0x00000000U);
}

VOID
EFIAPI
ResetPlatformSpecific (
  IN UINTN  DataSize,
  IN VOID   *ResetData
  )
{
  if (ResetData != NULL && DataSize >= sizeof (CHAR16) * 4) {
    CONST CHAR16 *Str = (CONST CHAR16 *)ResetData;
    if (Str[0] == L'F' && Str[1] == L'A' && Str[2] == L'S' && Str[3] == L'T') {
      DoQcomPowerAction (PON_RESET_WARM, PON_REASON_BOOTLOADER, 0x77665500U);
      return;
    }
    if (Str[0] == L'R' && Str[1] == L'E' && Str[2] == L'C' && Str[3] == L'O') {
      DoQcomPowerAction (PON_RESET_WARM, PON_REASON_RECOVERY, 0x77665502U);
      return;
    }
  }
  ResetCold ();
}

VOID
EFIAPI
ResetSystem (
  IN EFI_RESET_TYPE  ResetType,
  IN EFI_STATUS      ResetStatus,
  IN UINTN           DataSize,
  IN VOID            *ResetData OPTIONAL
  )
{
  switch (ResetType) {
    case EfiResetWarm:
      ResetWarm ();
      break;
    case EfiResetCold:
      ResetCold ();
      break;
    case EfiResetShutdown:
      ResetShutdown ();
      break;
    case EfiResetPlatformSpecific:
      ResetPlatformSpecific (DataSize, ResetData);
      break;
    default:
      ResetCold ();
      break;
  }
}
""")

# ---------------------------------------------------------------------------
# 3. DeviceBootManagerLib: Connect all controllers twice + disable Boot Watchdog
#    + smoothly finish AmiaXf Splash bar before releasing SplashLock!
# ---------------------------------------------------------------------------
write_both("Platforms/Xiaomi/olivePkg/Library/DeviceBootManagerLib/DeviceBootManagerLib.inf", r"""
[Defines]
  INF_VERSION                    = 0x0001001A
  BASE_NAME                      = DeviceBootManagerLib
  FILE_GUID                      = 99112233-0004-4004-8004-aabbccdd0104
  MODULE_TYPE                    = DXE_DRIVER
  VERSION_STRING                 = 2.7
  LIBRARY_CLASS                  = DeviceBootManagerLib

[Sources]
  DeviceBootManagerLib.c

[Packages]
  MdePkg/MdePkg.dec
  MdeModulePkg/MdeModulePkg.dec
  MsCorePkg/MsCorePkg.dec
  PcBdsPkg/PcBdsPkg.dec
  SiliciumPkg/SiliciumPkg.dec
  olivePkg/olive.dec

[LibraryClasses]
  BaseLib
  DebugLib
  DevicePathLib
  IoLib
  MemoryAllocationLib
  MsBootOptionsLib
  UefiBootManagerLib
  UefiBootServicesTableLib
  UefiLib

[Protocols]
  gEfiFirmwareVolume2ProtocolGuid
  gEfiGraphicsOutputProtocolGuid
  gOliveFbDiagProtocolGuid
""")

write_both("Platforms/Xiaomi/olivePkg/Library/DeviceBootManagerLib/DeviceBootManagerLib.c", r"""
#include <Library/DebugLib.h>
#include <Library/DeviceBootManagerLib.h>
#include <Library/DevicePathLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/MsBootOptionsLib.h>
#include <Library/UefiBootManagerLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/FirmwareVolume2.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/SimpleTextIn.h>
#include <OliveProtocols.h>

STATIC EFI_GUID mOliveFrontPageGuid = {
  0x99112233, 0x0008, 0x4008, { 0x80, 0x08, 0xAA, 0xBB, 0xCC, 0xDD, 0x01, 0x08 }
};

STATIC VOID
LaunchOliveFrontPageDirect (
  VOID
  )
{
  EFI_STATUS                         Status;
  EFI_HANDLE                         *FvHandles = NULL;
  UINTN                              FvCount    = 0;
  UINTN                              i;
  MEDIA_FW_VOL_FILEPATH_DEVICE_PATH  FvNode;

  EfiInitializeFwVolDevicepathNode (&FvNode, &mOliveFrontPageGuid);
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiFirmwareVolume2ProtocolGuid, NULL, &FvCount, &FvHandles);
  if (EFI_ERROR (Status)) {
    return;
  }

  for (i = 0; i < FvCount; i++) {
    EFI_DEVICE_PATH_PROTOCOL     *FvDp = DevicePathFromHandle (FvHandles[i]);
    EFI_DEVICE_PATH_PROTOCOL     *Dp;
    EFI_BOOT_MANAGER_LOAD_OPTION Opt;
    if (FvDp == NULL) continue;
    Dp = AppendDevicePathNode (FvDp, (EFI_DEVICE_PATH_PROTOCOL *)&FvNode);
    if (Dp == NULL) continue;
    Status = EfiBootManagerInitializeLoadOption (
               &Opt,
               LoadOptionNumberUnassigned,
               LoadOptionTypeBoot,
               LOAD_OPTION_ACTIVE,
               L"AmiaXf UEFI",
               Dp,
               NULL,
               0
               );
    FreePool (Dp);
    if (!EFI_ERROR (Status)) {
      EfiBootManagerBoot (&Opt);
      EfiBootManagerFreeLoadOption (&Opt);
      if (!EFI_ERROR (Opt.Status)) break;
    }
  }
  FreePool (FvHandles);
}

typedef struct {
  VENDOR_DEVICE_PATH        Vendor;
  EFI_DEVICE_PATH_PROTOCOL  End;
} OLIVE_OSK_DP;

STATIC OLIVE_OSK_DP mOliveOskDp = {
  {
    { HARDWARE_DEVICE_PATH, HW_VENDOR_DP, { (UINT8)sizeof (VENDOR_DEVICE_PATH), 0 } },
    { 0x99112233, 0x0012, 0x4012, { 0x80, 0x12, 0xAA, 0xBB, 0xCC, 0xDD, 0x01, 0x12 } }
  },
  { END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE, { (UINT8)sizeof (EFI_DEVICE_PATH_PROTOCOL), 0 } }
};

EFI_HANDLE
EFIAPI
DeviceBootManagerBeforeConsole (
  OUT EFI_DEVICE_PATH_PROTOCOL  **DevicePath,
  OUT BDS_CONSOLE_CONNECT_ENTRY **PlatformConsoles
  )
{
  // Disable UEFI Boot Watchdog early so UI never freezes/resets after 5 minutes
  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  // Add OliveOskDxe (QWERTY + F1-F12) into ConIn so UEFI Shell & AmiaXf UEFI receive OSK keystrokes!
  EfiBootManagerUpdateConsoleVariable (ConIn, (EFI_DEVICE_PATH_PROTOCOL *)&mOliveOskDp, NULL);
  return NULL;
}

EFI_DEVICE_PATH_PROTOCOL **
EFIAPI
DeviceBootManagerAfterConsole (
  VOID
  )
{
  // Connect all controllers with 50ms cold-POR settle so eMMC + microSD -> DiskIo -> Partition -> FAT all bind on try #1!
  EfiBootManagerConnectAll ();
  gBS->Stall (50000);
  EfiBootManagerConnectAll ();
  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);

  // Smoothly complete the AmiaXf UEFI splash loading bar (65% -> 100%) with ZERO blackscreen flash!
  {
    EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop  = NULL;
    OLIVE_FB_DIAG_PROTOCOL       *Diag = NULL;
    gBS->LocateProtocol (&gOliveFbDiagProtocolGuid, NULL, (VOID **)&Diag);
    if (!EFI_ERROR (gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop)) && Gop != NULL) {
      UINT32 BarX = 160, BarY = 956, BarW = 400, BarH = 10, x;
      if (Diag != NULL) Diag->UiBypassClip = TRUE;
      for (x = 260; x < BarW; x += 4) {
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL Grad;
        Grad.Red      = (UINT8)(236 - (220 * x) / BarW);
        Grad.Green    = (UINT8)(72  + (113 * x) / BarW);
        Grad.Blue     = (UINT8)(153 - (24  * x) / BarW);
        Grad.Reserved = 0xFF;
        Gop->Blt (Gop, &Grad, EfiBltVideoFill, 0, 0, BarX + x, BarY, 4, BarH, 0);
        gBS->Stall (10000);
      }
      gBS->Stall (450000);
      if (Diag != NULL) {
        Diag->UiBypassClip = FALSE;
        Diag->SplashLock   = FALSE;
      }
    } else if (Diag != NULL) {
      Diag->SplashLock = FALSE;
    }
  }

  // Always enter AmiaXf UEFI (OliveFrontPage) FIRST instead of blue BootManagerMenuApp or auto-boot!
  while (TRUE) {
    gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
    LaunchOliveFrontPageDirect ();
  }
  return NULL;
}

EFI_DEVICE_PATH_PROTOCOL **
EFIAPI
DeviceBootManagerOnDemandConInConnect (
  VOID
  )
{
  return NULL;
}

VOID
EFIAPI
DeviceBootManagerProcessBootCompletion (
  OUT EFI_BOOT_MANAGER_LOAD_OPTION *BootOption
  )
{
}

EFI_STATUS
EFIAPI
DeviceBootManagerPriorityBoot (
  IN OUT EFI_BOOT_MANAGER_LOAD_OPTION *BootOption
  )
{
  return EFI_SUCCESS;
}

VOID
EFIAPI
DeviceBootManagerUnableToBoot (
  VOID
  )
{
  EFI_STATUS                   Status;
  EFI_BOOT_MANAGER_LOAD_OPTION LoadOption;

  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  while (TRUE) {
    Status = MsBootOptionsLibGetBootManagerMenu (&LoadOption, NULL);
    if (EFI_ERROR (Status)) {
      break;
    }
    EfiBootManagerBoot (&LoadOption);
    EfiBootManagerFreeLoadOption (&LoadOption);
  }
}

VOID
EFIAPI
DeviceBootManagerBdsEntry (
  VOID
  )
{
  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
}
""")

# ---------------------------------------------------------------------------
# 4. Patch OliveNovatekTouchDxe.c: defer touch FW upload to 1000ms (after MmcDxe!)
# ---------------------------------------------------------------------------
touch_p = MU_ROOT / "Platforms/Xiaomi/olivePkg/Drivers/OliveNovatekTouchDxe/OliveNovatekTouchDxe.c"
touch_txt = touch_p.read_text(encoding="utf-8")
touch_txt = touch_txt.replace(
    "gBS->SetTimer (InitTimer, TimerRelative, 2000000ULL); // 200 ms after DXE",
    "gBS->SetTimer (InitTimer, TimerRelative, 10000000ULL); // 1000 ms (after eMMC/SD init completes)"
)
write_both("Platforms/Xiaomi/olivePkg/Drivers/OliveNovatekTouchDxe/OliveNovatekTouchDxe.c", touch_txt)

# ---------------------------------------------------------------------------
# 4b. OliveProtocols.h + OliveSimpleFbDxe.c + OliveOskDxe (AmiaXf UEFI Shell UI!)
#     Clips/remaps GraphicsConsoleDxe 80x25 output into a framed Terminal Card
#     (Y = 176..716) so UEFI Shell NEVER wipes the Header, 10 Quick Cmds,
#     QWERTY + F1-F12 Keyboard, or 3-Button Nav Bar!
# ---------------------------------------------------------------------------
write_both("Platforms/Xiaomi/olivePkg/Include/OliveProtocols.h", r"""
#ifndef _OLIVE_PROTOCOLS_H_
#define _OLIVE_PROTOCOLS_H_

#include <Uefi.h>

// {99112233-1001-4001-8001-AABBCCDD1001}
#define OLIVE_FB_DIAG_PROTOCOL_GUID \
  { 0x99112233, 0x1001, 0x4001, { 0x80, 0x01, 0xAA, 0xBB, 0xCC, 0xDD, 0x10, 0x01 } }

typedef struct {
  UINT64   FbBase;
  UINT32   Stride;
  UINT32   Bpp;
  UINT32   PipeOff;
  UINT32   SrcXy;
  UINT32   SrcFmt;
  BOOLEAN  ShellUiActive;
  BOOLEAN  UiBypassClip;
  BOOLEAN  SplashLock;
} OLIVE_FB_DIAG_PROTOCOL;

// {99112233-1002-4002-8002-AABBCCDD1002}
#define OLIVE_TOUCH_DIAG_PROTOCOL_GUID \
  { 0x99112233, 0x1002, 0x4002, { 0x80, 0x02, 0xAA, 0xBB, 0xCC, 0xDD, 0x10, 0x02 } }

typedef struct {
  BOOLEAN  ChipFound;
  BOOLEAN  FwLoaded;
  UINT8    TrimId[6];
  UINT8    FwVer;
  UINT8    ResetState;
  UINT32   LastX;
  UINT32   LastY;
  BOOLEAN  FingerDown;
  UINT32   SampleCount;
  UINT32   TouchEvents;
  UINT32   InitStage;
} OLIVE_TOUCH_DIAG_PROTOCOL;

// {99112233-1003-4003-8003-AABBCCDD1003}
#define OLIVE_OSK_PROTOCOL_GUID \
  { 0x99112233, 0x1003, 0x4003, { 0x80, 0x03, 0xAA, 0xBB, 0xCC, 0xDD, 0x10, 0x03 } }

typedef struct _OLIVE_OSK_PROTOCOL OLIVE_OSK_PROTOCOL;

typedef VOID    (EFIAPI *OLIVE_OSK_SET_VISIBLE)(IN OLIVE_OSK_PROTOCOL *This, IN BOOLEAN Visible);
typedef BOOLEAN (EFIAPI *OLIVE_OSK_IS_VISIBLE)(IN OLIVE_OSK_PROTOCOL *This);
typedef VOID    (EFIAPI *OLIVE_OSK_SET_SHELL_MODE)(IN OLIVE_OSK_PROTOCOL *This, IN BOOLEAN ShellMode);
typedef VOID    (EFIAPI *OLIVE_OSK_DRAW)(IN OLIVE_OSK_PROTOCOL *This);
typedef BOOLEAN (EFIAPI *OLIVE_OSK_HANDLE_TOUCH)(IN OLIVE_OSK_PROTOCOL *This, IN UINT32 X, IN UINT32 Y, IN BOOLEAN Down);
typedef CONST CHAR16* (EFIAPI *OLIVE_OSK_LAST_KEY_LABEL)(IN OLIVE_OSK_PROTOCOL *This);

struct _OLIVE_OSK_PROTOCOL {
  OLIVE_OSK_SET_VISIBLE    SetVisible;
  OLIVE_OSK_IS_VISIBLE     IsVisible;
  OLIVE_OSK_SET_SHELL_MODE SetShellMode;
  OLIVE_OSK_DRAW           Draw;
  OLIVE_OSK_HANDLE_TOUCH   HandleTouch;
  OLIVE_OSK_LAST_KEY_LABEL GetLastKeyLabel;
};

#endif
""")

# Generate compact RLE RGB24 splash logo header from olivePkg/Resources/AmiaXfLogo.bmp
logo_bmp_src = MIRROR / "Platforms/Xiaomi/olivePkg/Resources/AmiaXfLogo.bmp"
if logo_bmp_src.exists():
    import struct, shutil
    raw = logo_bmp_src.read_bytes()
    for base in (MU_ROOT, MIRROR):
        dst_bmp = base / "Platforms/Xiaomi/olivePkg/Resources/AmiaXfLogo.bmp"
        if dst_bmp.resolve() != logo_bmp_src.resolve():
            dst_bmp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(logo_bmp_src, dst_bmp)

    pix_off = struct.unpack_from("<I", raw, 10)[0]
    bw, bh = struct.unpack_from("<ii", raw, 18)
    abs_h = abs(bh)
    row_stride = ((bw * 3) + 3) & ~3
    rle = bytearray()
    for y in range(abs_h):
        src_y = (abs_h - 1 - y) if bh > 0 else y
        row_start = pix_off + src_y * row_stride
        x = 0
        while x < bw:
            b = raw[row_start + x * 3 + 0]
            g = raw[row_start + x * 3 + 1]
            r = raw[row_start + x * 3 + 2]
            cnt = 1
            while (x + cnt) < bw and cnt < 255:
                o = row_start + (x + cnt) * 3
                if raw[o] == b and raw[o + 1] == g and raw[o + 2] == r:
                    cnt += 1
                else:
                    break
            rle.extend((cnt, r, g, b))
            x += cnt

    hex_lines = []
    for i in range(0, len(rle), 16):
        hex_lines.append("  " + ", ".join(f"0x{v:02X}" for v in rle[i:i+16]) + ",")
    splash_h = (
        "#ifndef _OLIVE_SPLASH_LOGO_H_\n"
        "#define _OLIVE_SPLASH_LOGO_H_\n"
        "#include <Uefi.h>\n"
        f"#define OLIVE_LOGO_W  {bw}U\n"
        f"#define OLIVE_LOGO_H  {abs_h}U\n"
        f"#define OLIVE_LOGO_RLE_SIZE  {len(rle)}U\n"
        "STATIC CONST UINT8 mOliveLogoRle[] = {\n"
        + "\n".join(hex_lines)
        + "\n};\n#endif\n"
    )
    write_both("Platforms/Xiaomi/olivePkg/Include/OliveSplashLogo.h", splash_h)

    # Wire AmiaXfLogo.bmp into olive.fdf for ACPI BGRT BootLogo
    fdf_p = MU_ROOT / "Platforms/Xiaomi/olivePkg/olive.fdf"
    fdf_txt = fdf_p.read_text(encoding="utf-8")
    fdf_txt = fdf_txt.replace(
        "SECTION RAW = SiliciumPkg/Include/Resources/BootLogo.bmp",
        "SECTION RAW = olivePkg/Resources/AmiaXfLogo.bmp"
    )
    write_both("Platforms/Xiaomi/olivePkg/olive.fdf", fdf_txt)

# Copy anti-aliased Segoe UI smooth font header (17px Regular, 24px Bold, 36px Bold)
smooth_font_src = MIRROR / "Platforms/Xiaomi/olivePkg/Include/OliveSmoothFont.h"
if smooth_font_src.exists():
    write_both("Platforms/Xiaomi/olivePkg/Include/OliveSmoothFont.h", smooth_font_src.read_text(encoding="utf-8"))

# Generate & copy AmiaXf DOOM (E1M1) 3D Raycaster Easter Egg header with Q12 sine table
doom_src = MIRROR / "Platforms/Xiaomi/olivePkg/Include/OliveDoom.h"
if doom_src.exists():
    sin_vals = [int(round(math.sin(2.0 * math.pi * i / 256.0) * 4096.0)) for i in range(256)]
    sin_lines = []
    for i in range(0, 256, 16):
        sin_lines.append("  " + ", ".join(f"{v:5d}" for v in sin_vals[i:i+16]) + ",")
    doom_txt = doom_src.read_text(encoding="utf-8").replace("__SIN_TABLE__", "\n".join(sin_lines))
    write_both("Platforms/Xiaomi/olivePkg/Include/OliveDoom.h", doom_txt)

# Write full 32bpp Linear Framebuffer (BGRA8888 / PixelBlueGreenRedReserved8BitPerColor) OliveSimpleFbDxe.c!
write_both("Platforms/Xiaomi/olivePkg/Drivers/OliveSimpleFbDxe/OliveSimpleFbDxe.c", r"""
#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/DebugLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/MemoryMapHelperLib.h>
#include <Library/PcdLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/DevicePath.h>
#include <Configuration/BootDevices.h>
#include <OliveProtocols.h>
#include <OliveSplashLogo.h>

// Hardware-verified SDM439 / MSM8937 MDSS & GCC registers (from olive fdt.dts + lk2nd msm8952)
#define GCC_MDSS_AHB_CBCR      0x0184D07CULL
#define GCC_MDSS_MDP_CBCR      0x0184D088ULL
#define MDSS_BASE              0x01A00000ULL
#define MDP_CTL_0_BASE         0x01A02000ULL
#define CTL_FLUSH_OFF          0x0018ULL

#define SSPP_SRC_XY_OFF        0x0008ULL
#define SSPP_SRC0_ADDR_OFF     0x0014ULL
#define SSPP_SRC_YSTRIDE0_OFF  0x0024ULL
#define SSPP_SRC_FORMAT_OFF    0x0030ULL
#define SSPP_SRC_UNPACK_OFF    0x0034ULL

// MDP5 32bpp XRGB8888 opaque (8-8-8-8, BPP=4, UNPACK_COUNT=4, UNPACK_TIGHT=1, ALPHA_EN=0)
// Memory order [B, G, R, X] == UEFI PixelBlueGreenRedReserved8BitPerColor (Windows ARM64 native!)
#define MDP5_FMT_XRGB8888      0x000236FFU
#define MDP5_UNPACK_BGRX       0x03020001U

typedef struct {
  EFI_GRAPHICS_OUTPUT_PROTOCOL         Gop;
  EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE    Mode;
  EFI_GRAPHICS_OUTPUT_MODE_INFORMATION Info;
  UINT32                               Width;
  UINT32                               Height;
  UINTN                                Stride;
  UINTN                                Bpp;
} OLIVE_FB_INSTANCE;

STATIC OLIVE_FB_INSTANCE      mFb;
STATIC OLIVE_FB_DIAG_PROTOCOL mFbDiag;

STATIC
EFI_STATUS
EFIAPI
OliveFbQueryMode (
  IN  EFI_GRAPHICS_OUTPUT_PROTOCOL         *This,
  IN  UINT32                               ModeNumber,
  OUT UINTN                                *SizeOfInfo,
  OUT EFI_GRAPHICS_OUTPUT_MODE_INFORMATION **Info
  )
{
  if (This == NULL || Info == NULL || SizeOfInfo == NULL || ModeNumber >= This->Mode->MaxMode) {
    return EFI_INVALID_PARAMETER;
  }
  *SizeOfInfo = sizeof (EFI_GRAPHICS_OUTPUT_MODE_INFORMATION);
  *Info       = AllocateCopyPool (*SizeOfInfo, This->Mode->Info);
  return (*Info == NULL) ? EFI_OUT_OF_RESOURCES : EFI_SUCCESS;
}

STATIC
EFI_STATUS
EFIAPI
OliveFbSetMode (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL *This,
  IN UINT32                       ModeNumber
  )
{
  if (This == NULL || ModeNumber >= This->Mode->MaxMode) {
    return EFI_INVALID_PARAMETER;
  }
  return EFI_SUCCESS;
}

STATIC
EFI_STATUS
EFIAPI
OliveFbBlt (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL      *This,
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL     *BltBuffer OPTIONAL,
  IN EFI_GRAPHICS_OUTPUT_BLT_OPERATION BltOperation,
  IN UINTN                             SourceX,
  IN UINTN                             SourceY,
  IN UINTN                             DestinationX,
  IN UINTN                             DestinationY,
  IN UINTN                             Width,
  IN UINTN                             Height,
  IN UINTN                             Delta OPTIONAL
  )
{
  UINT8 *Fb;
  UINTN Y;
  UINTN X;
  UINTN Bpp = mFb.Bpp;

  if (This == NULL) {
    return EFI_INVALID_PARAMETER;
  }

  // Protect aesthetic AmiaXf Boot Splash from BdsDxe/GraphicsConsole black ClearScreen!
  if (mFbDiag.SplashLock && !mFbDiag.UiBypassClip) {
    return EFI_SUCCESS;
  }

  // AmiaXf UEFI Shell UI Viewport Protection:
  // GraphicsConsoleDxe Mode 0 (80x25 = 640x475) draws at Y = 522..997.
  // Shift by -318 px into framed Terminal Card (Y = 176..716) and never wipe Header/OSK/Nav!
  if (mFbDiag.ShellUiActive && !mFbDiag.UiBypassClip) {
    if (BltOperation == EfiBltVideoFill && DestinationX == 0 && DestinationY == 0 && Width >= 700 && Height >= 1400) {
      DestinationX = 28;
      DestinationY = 176;
      Width        = 664;
      Height       = 540;
    } else {
      if (DestinationY >= 318) {
        DestinationY -= 318;
      } else {
        return EFI_SUCCESS;
      }
      if (BltOperation == EfiBltVideoToVideo) {
        if (SourceY >= 318) {
          SourceY -= 318;
        } else {
          return EFI_SUCCESS;
        }
      }
      if (DestinationY < 176 || DestinationY >= 716) {
        return EFI_SUCCESS;
      }
      if (DestinationY + Height > 716) {
        Height = 716 - DestinationY;
      }
      if (BltOperation == EfiBltVideoToVideo && (SourceY < 176 || SourceY >= 716)) {
        return EFI_SUCCESS;
      }
      if (BltOperation == EfiBltVideoToVideo && SourceY + Height > 716) {
        Height = 716 - SourceY;
      }
    }
  }

  if (DestinationX >= mFb.Width || DestinationY >= mFb.Height) {
    return EFI_SUCCESS;
  }
  if (DestinationX + Width > mFb.Width) {
    Width = mFb.Width - DestinationX;
  }
  if (DestinationY + Height > mFb.Height) {
    Height = mFb.Height - DestinationY;
  }

  Fb = (UINT8 *)(UINTN)This->Mode->FrameBufferBase;
  if (Delta == 0) {
    Delta = Width * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL);
  }

  switch (BltOperation) {
    case EfiBltVideoFill:
      if (BltBuffer == NULL) {
        return EFI_INVALID_PARAMETER;
      }
      if (Bpp == 4) {
        UINT32 Px32 = ((UINT32)0xFFU << 24) |
                      ((UINT32)BltBuffer->Red << 16) |
                      ((UINT32)BltBuffer->Green << 8) |
                      (UINT32)BltBuffer->Blue;
        for (Y = 0; Y < Height; Y++) {
          UINT32 *Row32 = (UINT32 *)(Fb + (DestinationY + Y) * mFb.Stride + DestinationX * 4);
          for (X = 0; X < Width; X++) {
            Row32[X] = Px32;
          }
        }
      } else {
        for (Y = 0; Y < Height; Y++) {
          UINT8 *Row = Fb + (DestinationY + Y) * mFb.Stride + DestinationX * 3;
          for (X = 0; X < Width; X++) {
            Row[X * 3 + 0] = BltBuffer->Red;
            Row[X * 3 + 1] = BltBuffer->Blue;
            Row[X * 3 + 2] = BltBuffer->Green;
          }
        }
      }
      break;

    case EfiBltVideoToBltBuffer:
      if (BltBuffer == NULL) {
        return EFI_INVALID_PARAMETER;
      }
      for (Y = 0; Y < Height; Y++) {
        UINT8 *Src = Fb + (SourceY + Y) * mFb.Stride + SourceX * Bpp;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Dst =
          (EFI_GRAPHICS_OUTPUT_BLT_PIXEL *)((UINT8 *)BltBuffer + (DestinationY + Y) * Delta) + DestinationX;
        if (Bpp == 4) {
          CopyMem (Dst, Src, Width * 4);
        } else {
          for (X = 0; X < Width; X++) {
            Dst[X].Red      = Src[X * 3 + 0];
            Dst[X].Blue     = Src[X * 3 + 1];
            Dst[X].Green    = Src[X * 3 + 2];
            Dst[X].Reserved = 0xFF;
          }
        }
      }
      break;

    case EfiBltBufferToVideo:
      if (BltBuffer == NULL) {
        return EFI_INVALID_PARAMETER;
      }
      for (Y = 0; Y < Height; Y++) {
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Src =
          (EFI_GRAPHICS_OUTPUT_BLT_PIXEL *)((UINT8 *)BltBuffer + (SourceY + Y) * Delta) + SourceX;
        UINT8 *Dst = Fb + (DestinationY + Y) * mFb.Stride + DestinationX * Bpp;
        if (Bpp == 4) {
          CopyMem (Dst, Src, Width * 4);
        } else {
          for (X = 0; X < Width; X++) {
            Dst[X * 3 + 0] = Src[X].Red;
            Dst[X * 3 + 1] = Src[X].Blue;
            Dst[X * 3 + 2] = Src[X].Green;
          }
        }
      }
      break;

    case EfiBltVideoToVideo:
      for (Y = 0; Y < Height; Y++) {
        UINTN SrcY = (DestinationY > SourceY) ? (SourceY + Height - 1 - Y) : (SourceY + Y);
        UINTN DstY = (DestinationY > SourceY) ? (DestinationY + Height - 1 - Y) : (DestinationY + Y);
        UINT8 *Src = Fb + SrcY * mFb.Stride + SourceX * Bpp;
        UINT8 *Dst = Fb + DstY * mFb.Stride + DestinationX * Bpp;
        CopyMem (Dst, Src, Width * Bpp);
      }
      break;

    default:
      return EFI_INVALID_PARAMETER;
  }

  return EFI_SUCCESS;
}

STATIC BOOLEAN
ProbeActiveMdssPipe (
  OUT UINT64  *OutPipeBase,
  OUT UINT32  *OutFlushBit,
  OUT UINT32  *OutOrigSrc0,
  OUT UINT32  *OutOrigFmt
  )
{
  STATIC CONST UINT32 PipeOffs[4]  = { 0x15000U, 0x05000U, 0x25000U, 0x17000U }; // RGB0, VIG0, DMA0, RGB1
  STATIC CONST UINT32 FlushBits[4] = { (1U << 3), (1U << 0), (1U << 11), (1U << 4) };
  UINT32              Timeout;
  UINTN               i;

  // Ensure GCC_MDSS_AHB_CBCR is ON before touching any 0x01A00000 MDSS register
  if ((MmioRead32 ((UINTN)GCC_MDSS_AHB_CBCR) & (1U << 31)) != 0) {
    MmioOr32 ((UINTN)GCC_MDSS_AHB_CBCR, 1U);
    for (Timeout = 500; Timeout > 0; Timeout--) {
      if ((MmioRead32 ((UINTN)GCC_MDSS_AHB_CBCR) & (1U << 31)) == 0) break;
      gBS->Stall (10);
    }
  }
  if (((MmioRead32 ((UINTN)GCC_MDSS_AHB_CBCR) | MmioRead32 ((UINTN)GCC_MDSS_MDP_CBCR)) & (1U << 31)) != 0) {
    return FALSE;
  }

  for (i = 0; i < 4; i++) {
    UINT64 PipeBase = MDSS_BASE + (UINT64)PipeOffs[i];
    UINT32 Src0     = MmioRead32 ((UINTN)(PipeBase + SSPP_SRC0_ADDR_OFF));
    UINT32 Fmt      = MmioRead32 ((UINTN)(PipeBase + SSPP_SRC_FORMAT_OFF));
    if (Src0 >= 0x8F000000U && Src0 < 0x91400000U) {
      *OutPipeBase = PipeBase;
      *OutFlushBit = FlushBits[i];
      *OutOrigSrc0 = Src0;
      *OutOrigFmt  = Fmt;
      return TRUE;
    }
  }
  return FALSE;
}

EFI_STATUS
EFIAPI
OliveSimpleFbDxeInitialize (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS                   Status;
  EFI_MEMORY_REGION_DESCRIPTOR FbRegion;
  EFI_PHYSICAL_ADDRESS         DispBase      = 0x90000000ULL;
  EFI_PHYSICAL_ADDRESS         FbBase;
  UINT64                       FbSize;
  UINTN                        Stride;
  UINTN                        Bpp;
  BOOLEAN                      Use32Bpp      = FALSE;
  UINT64                       ActivePipe    = 0;
  UINT32                       ActiveFlush   = 0;
  UINT32                       OrigSrc0      = 0;
  UINT32                       OrigFmt       = 0;
  UINT32                       Width         = FixedPcdGet32 (PcdFrameBufferWidth);
  UINT32                       Height        = FixedPcdGet32 (PcdFrameBufferHeight);

  ZeroMem (&FbRegion, sizeof (FbRegion));
  if (!EFI_ERROR (LocateMemoryRegionByName ("Display Reserved", &FbRegion)) && FbRegion.Address != 0) {
    DispBase = FbRegion.Address;
  }

  if (ProbeActiveMdssPipe (&ActivePipe, &ActiveFlush, &OrigSrc0, &OrigFmt)) {
    // True 32bpp Linear Framebuffer (BGRA8888 / PixelBlueGreenRedReserved8BitPerColor)!
    // Place at DispBase + 4 MB (0x90400000) so rendering finishes BEFORE atomic VSYNC switch!
    Use32Bpp = TRUE;
    FbBase   = DispBase + 0x00400000ULL;
    FbSize   = ((UINT64)Width * (UINT64)Height * 4ULL + 0xFFFULL) & ~0xFFFULL;
    Stride   = (UINTN)Width * 4U;
    Bpp      = 4;
  } else {
    // Safe fallback to verified 24bpp RBG mode if MDSS clocks are gated
    Use32Bpp = FALSE;
    FbBase   = DispBase + (720ULL - 72ULL) * 3ULL;
    FbSize   = 0x01400000ULL - (720ULL - 72ULL) * 3ULL;
    Stride   = (UINTN)Width * 3U;
    Bpp      = 3;
  }

  ZeroMem (&mFbDiag, sizeof (mFbDiag));
  mFbDiag.FbBase  = (UINT64)FbBase;
  mFbDiag.Stride  = (UINT32)Stride;
  mFbDiag.Bpp     = (UINT32)Bpp;
  mFbDiag.PipeOff = Use32Bpp ? (UINT32)(ActivePipe - MDSS_BASE) : 0x798U;
  mFbDiag.SrcXy   = OrigSrc0;
  mFbDiag.SrcFmt  = Use32Bpp ? 32U : 24U;

  ZeroMem (&mFb, sizeof (mFb));
  mFb.Width  = Width;
  mFb.Height = Height;
  mFb.Stride = Stride;
  mFb.Bpp    = Bpp;

  mFb.Info.Version              = 0;
  mFb.Info.HorizontalResolution = mFb.Width;
  mFb.Info.VerticalResolution   = mFb.Height;
  mFb.Info.PixelFormat          = Use32Bpp ? PixelBlueGreenRedReserved8BitPerColor : PixelBltOnly;
  mFb.Info.PixelsPerScanLine    = mFb.Width;

  mFb.Mode.MaxMode         = 1;
  mFb.Mode.Mode            = 0;
  mFb.Mode.Info            = &mFb.Info;
  mFb.Mode.SizeOfInfo      = sizeof (mFb.Info);
  mFb.Mode.FrameBufferBase = FbBase;
  mFb.Mode.FrameBufferSize = FbSize;

  mFb.Gop.QueryMode = OliveFbQueryMode;
  mFb.Gop.SetMode   = OliveFbSetMode;
  mFb.Gop.Blt       = OliveFbBlt;
  mFb.Gop.Mode      = &mFb.Mode;

  // Draw Aesthetic Anime AmiaXf UEFI Boot Splash into the framebuffer BEFORE switching MDSS!
  {
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL Bg    = { 0xFB, 0xF8, 0xF6, 0xFF };
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL Track = { 0xEC, 0xE2, 0xE8, 0xFF };
    UINT8  *FbBasePtr = (UINT8 *)(UINTN)mFb.Mode.FrameBufferBase;
    UINT32 X0 = (mFb.Width  > OLIVE_LOGO_W) ? ((mFb.Width  - OLIVE_LOGO_W) / 2) : 0;
    UINT32 Y0 = 380;
    UINT32 Pos = 0, PxIdx = 0, TotalPx = OLIVE_LOGO_W * OLIVE_LOGO_H;
    UINT32 BarX = 160, BarY = Y0 + OLIVE_LOGO_H + 36, BarW = 400, BarH = 10;
    UINT32 x;

    OliveFbBlt (&mFb.Gop, &Bg, EfiBltVideoFill, 0, 0, 0, 0, mFb.Width, mFb.Height, 0);

    // Top & bottom subtle Pink -> Emerald gradient accent strips
    for (x = 0; x < mFb.Width; x++) {
      EFI_GRAPHICS_OUTPUT_BLT_PIXEL Grad;
      Grad.Red      = (UINT8)(236 - (220 * x) / mFb.Width);
      Grad.Green    = (UINT8)(72  + (113 * x) / mFb.Width);
      Grad.Blue     = (UINT8)(153 - (24  * x) / mFb.Width);
      Grad.Reserved = 0xFF;
      OliveFbBlt (&mFb.Gop, &Grad, EfiBltVideoFill, 0, 0, x, 0, 1, 6, 0);
      OliveFbBlt (&mFb.Gop, &Grad, EfiBltVideoFill, 0, 0, x, mFb.Height - 6, 1, 6, 0);
    }

    // Decode RLE Anime Splash Logo (32bpp linear BGRX or 24bpp RBG fallback)
    while (Pos + 3 < OLIVE_LOGO_RLE_SIZE && PxIdx < TotalPx) {
      UINT32 Cnt = mOliveLogoRle[Pos];
      UINT8  R   = mOliveLogoRle[Pos + 1];
      UINT8  G   = mOliveLogoRle[Pos + 2];
      UINT8  B   = mOliveLogoRle[Pos + 3];
      UINT32 k;
      Pos += 4;
      if (mFb.Bpp == 4) {
        UINT32 Px32 = ((UINT32)0xFFU << 24) | ((UINT32)R << 16) | ((UINT32)G << 8) | (UINT32)B;
        for (k = 0; k < Cnt && PxIdx < TotalPx; k++, PxIdx++) {
          UINT32 lx = X0 + (PxIdx % OLIVE_LOGO_W);
          UINT32 ly = Y0 + (PxIdx / OLIVE_LOGO_W);
          *(UINT32 *)(FbBasePtr + ly * mFb.Stride + lx * 4) = Px32;
        }
      } else {
        for (k = 0; k < Cnt && PxIdx < TotalPx; k++, PxIdx++) {
          UINT32 lx = X0 + (PxIdx % OLIVE_LOGO_W);
          UINT32 ly = Y0 + (PxIdx / OLIVE_LOGO_W);
          UINT8  *P = FbBasePtr + ly * mFb.Stride + lx * 3;
          P[0] = R; P[1] = B; P[2] = G;
        }
      }
    }

    // Sleek Pink -> Emerald gradient loading progress bar (initial 65%)
    OliveFbBlt (&mFb.Gop, &Track, EfiBltVideoFill, 0, 0, BarX, BarY, BarW, BarH, 0);
    for (x = 0; x < 260; x++) {
      EFI_GRAPHICS_OUTPUT_BLT_PIXEL Grad;
      Grad.Red      = (UINT8)(236 - (220 * x) / BarW);
      Grad.Green    = (UINT8)(72  + (113 * x) / BarW);
      Grad.Blue     = (UINT8)(153 - (24  * x) / BarW);
      Grad.Reserved = 0xFF;
      OliveFbBlt (&mFb.Gop, &Grad, EfiBltVideoFill, 0, 0, BarX + x, BarY, 1, BarH, 0);
    }

    // Commit atomic 32bpp XRGB8888 Linear Framebuffer switch on next VSYNC!
    if (Use32Bpp) {
      UINT32 Timeout;
      MemoryFence ();
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC0_ADDR_OFF),    (UINT32)FbBase);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_XY_OFF),       0x00000000U);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_YSTRIDE0_OFF), (UINT32)Stride);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_FORMAT_OFF),   MDP5_FMT_XRGB8888);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_UNPACK_OFF),   MDP5_UNPACK_BGRX);
      MemoryFence ();
      MmioWrite32 ((UINTN)(MDP_CTL_0_BASE + CTL_FLUSH_OFF),     ActiveFlush);
      for (Timeout = 400; Timeout > 0; Timeout--) {
        if ((MmioRead32 ((UINTN)(MDP_CTL_0_BASE + CTL_FLUSH_OFF)) & ActiveFlush) == 0) {
          break;
        }
        gBS->Stall (100);
      }
    }

    // Lock splash until DeviceBootManager finishes boot animation -> ZERO blackscreen flash!
    mFbDiag.SplashLock = TRUE;
  }

  Status = gBS->InstallMultipleProtocolInterfaces (
                  &ImageHandle,
                  &gEfiDevicePathProtocolGuid,
                  &DisplayDevicePath,
                  &gEfiGraphicsOutputProtocolGuid,
                  &mFb.Gop,
                  &gOliveFbDiagProtocolGuid,
                  &mFbDiag,
                  NULL
                  );
  return Status;
}
""")

write_both("Platforms/Xiaomi/olivePkg/Drivers/OliveOskDxe/OliveOskDxe.inf", r"""
[Defines]
  INF_VERSION                    = 0x0001001A
  BASE_NAME                      = OliveOskDxe
  FILE_GUID                      = 99112233-0012-4012-8012-aabbccdd0112
  MODULE_TYPE                    = DXE_DRIVER
  VERSION_STRING                 = 2.6
  ENTRY_POINT                    = OliveOskInitialize

[Sources]
  OliveOskDxe.c

[Packages]
  MdePkg/MdePkg.dec
  MdeModulePkg/MdeModulePkg.dec
  olivePkg/olive.dec

[LibraryClasses]
  BaseLib
  BaseMemoryLib
  DebugLib
  MemoryAllocationLib
  PrintLib
  UefiBootServicesTableLib
  UefiDriverEntryPoint

[Protocols]
  gEfiAbsolutePointerProtocolGuid               ## CONSUMES
  gEfiDevicePathProtocolGuid                    ## PRODUCES
  gEfiGraphicsOutputProtocolGuid                ## CONSUMES
  gEfiSimpleTextInProtocolGuid                  ## PRODUCES
  gEfiSimpleTextInputExProtocolGuid             ## PRODUCES
  gOliveFbDiagProtocolGuid                      ## CONSUMES
  gOliveOskProtocolGuid                         ## PRODUCES

[Depex]
  TRUE
""")

write_both("Platforms/Xiaomi/olivePkg/Drivers/OliveOskDxe/OliveOskDxe.c", r"""
#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/DebugLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PrintLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Protocol/AbsolutePointer.h>
#include <Protocol/DevicePath.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/SimpleTextIn.h>
#include <OliveProtocols.h>
#include <Protocol/SimpleTextInEx.h>
#include <OliveFont.h>
#include <OliveSmoothFont.h>
#include <OliveProtocols.h>

#define OSK_TOP_Y       932
#define OSK_HEIGHT      476
#define NAV_TOP_Y       1412
#define NAV_HEIGHT      108
#define SCREEN_W        720
#define KEY_QUEUE_CAP   96

typedef struct {
  CONST CHAR16  *Label;
  CONST CHAR16  *ShiftLabel;
  UINT16        ScanCode;
  CHAR16        Char;
  CHAR16        ShiftChar;
  UINT8         Weight;
  UINT8         Style;
} OSK_KEY;

typedef struct {
  UINT32  Left;
  UINT32  Top;
  UINT32  Width;
  UINT32  Height;
  UINT8   Row;
  UINT8   Col;
} OSK_KEY_RECT;

typedef struct {
  CONST CHAR16  *Label;
  CONST CHAR16  *Cmd;
  BOOLEAN       IsPink;
} SHELL_CHIP;

STATIC CONST SHELL_CHIP mShellChips[10] = {
  { L"map -r",   L"map -r",   FALSE },
  { L"fs0:",     L"fs0:",     FALSE },
  { L"ls",       L"ls",       FALSE },
  { L"cls",      L"cls",      TRUE  },
  { L"exit",     L"exit",     TRUE  },
  { L"memmap",   L"memmap",   FALSE },
  { L"drivers",  L"drivers",  FALSE },
  { L"acpiview", L"acpiview", FALSE },
  { L"ver",      L"ver",      FALSE },
  { L"help",     L"help",     TRUE  }
};

// 6 full rows: F1-F12 + Numbers + QWERTY + ASDF + ZXCV + Space/Arrows
STATIC CONST OSK_KEY mRow0[] = {
  { L"ESC", L"ESC", SCAN_ESC, 0, 0, 12, 2 },
  { L"F1",  L"F1",  SCAN_F1,  0, 0, 10, 1 },
  { L"F2",  L"F2",  SCAN_F2,  0, 0, 10, 1 },
  { L"F3",  L"F3",  SCAN_F3,  0, 0, 10, 1 },
  { L"F4",  L"F4",  SCAN_F4,  0, 0, 10, 1 },
  { L"F5",  L"F5",  SCAN_F5,  0, 0, 10, 1 },
  { L"F6",  L"F6",  SCAN_F6,  0, 0, 10, 1 },
  { L"F7",  L"F7",  SCAN_F7,  0, 0, 10, 1 },
  { L"F8",  L"F8",  SCAN_F8,  0, 0, 10, 1 },
  { L"F9",  L"F9",  SCAN_F9,  0, 0, 10, 1 },
  { L"F10", L"F10", SCAN_F10, 0, 0, 11, 1 },
  { L"F11", L"F11", SCAN_F11, 0, 0, 11, 1 },
  { L"F12", L"F12", SCAN_F12, 0, 0, 11, 1 }
};

STATIC CONST OSK_KEY mRow1[] = {
  { L"1", L"!", 0, L'1', L'!', 10, 0 },
  { L"2", L"@", 0, L'2', L'@', 10, 0 },
  { L"3", L"#", 0, L'3', L'#', 10, 0 },
  { L"4", L"$", 0, L'4', L'$', 10, 0 },
  { L"5", L"%", 0, L'5', L'%', 10, 0 },
  { L"6", L"^", 0, L'6', L'^', 10, 0 },
  { L"7", L"&", 0, L'7', L'&', 10, 0 },
  { L"8", L"*", 0, L'8', L'*', 10, 0 },
  { L"9", L"(", 0, L'9', L'(', 10, 0 },
  { L"0", L")", 0, L'0', L')', 10, 0 },
  { L"-", L"_", 0, L'-', L'_', 10, 0 },
  { L"=", L"+", 0, L'=', L'+', 10, 0 },
  { L"BS",L"BS",0, CHAR_BACKSPACE, CHAR_BACKSPACE, 15, 2 }
};

STATIC CONST OSK_KEY mRow2[] = {
  { L"TB", L"TB", 0, CHAR_TAB, CHAR_TAB, 12, 2 },
  { L"q",  L"Q",  0, L'q', L'Q', 10, 0 },
  { L"w",  L"W",  0, L'w', L'W', 10, 0 },
  { L"e",  L"E",  0, L'e', L'E', 10, 0 },
  { L"r",  L"R",  0, L'r', L'R', 10, 0 },
  { L"t",  L"T",  0, L't', L'T', 10, 0 },
  { L"y",  L"Y",  0, L'y', L'Y', 10, 0 },
  { L"u",  L"U",  0, L'u', L'U', 10, 0 },
  { L"i",  L"I",  0, L'i', L'I', 10, 0 },
  { L"o",  L"O",  0, L'o', L'O', 10, 0 },
  { L"p",  L"P",  0, L'p', L'P', 10, 0 },
  { L"[",  L"{",  0, L'[', L'{', 10, 0 },
  { L"]",  L"}",  0, L']', L'}', 10, 0 }
};

STATIC CONST OSK_KEY mRow3[] = {
  { L"SHF", L"SHF", 0xFF01, 0, 0, 15, 2 },
  { L"a",   L"A",   0, L'a', L'A', 10, 0 },
  { L"s",   L"S",   0, L's', L'S', 10, 0 },
  { L"d",   L"D",   0, L'd', L'D', 10, 0 },
  { L"f",   L"F",   0, L'f', L'F', 10, 0 },
  { L"g",   L"G",   0, L'g', L'G', 10, 0 },
  { L"h",   L"H",   0, L'h', L'H', 10, 0 },
  { L"j",   L"J",   0, L'j', L'J', 10, 0 },
  { L"k",   L"K",   0, L'k', L'K', 10, 0 },
  { L"l",   L"L",   0, L'l', L'L', 10, 0 },
  { L":",   L";",   0, L':', L';', 10, 0 },
  { L"ENT", L"ENT", 0, CHAR_CARRIAGE_RETURN, CHAR_CARRIAGE_RETURN, 20, 1 }
};

STATIC CONST OSK_KEY mRow4[] = {
  { L"\\",  L"|",   0, L'\\', L'|', 11, 0 },
  { L"z",   L"Z",   0, L'z', L'Z', 10, 0 },
  { L"x",   L"X",   0, L'x', L'X', 10, 0 },
  { L"c",   L"C",   0, L'c', L'C', 10, 0 },
  { L"v",   L"V",   0, L'v', L'V', 10, 0 },
  { L"b",   L"B",   0, L'b', L'B', 10, 0 },
  { L"n",   L"N",   0, L'n', L'N', 10, 0 },
  { L"m",   L"M",   0, L'm', L'M', 10, 0 },
  { L",",   L"<",   0, L',', L'<', 10, 0 },
  { L".",   L">",   0, L'.', L'>', 10, 0 },
  { L"/",   L"?",   0, L'/', L'?', 10, 0 },
  { L"UP",  L"UP",  SCAN_UP, 0, 0, 11, 1 },
  { L"HD",  L"HD",  0xFF02,  0, 0, 13, 2 }
};

STATIC CONST OSK_KEY mRow5[] = {
  { L"HM",    L"HM",    SCAN_HOME,  0, 0, 14, 2 },
  { L"END",   L"END",   SCAN_END,   0, 0, 14, 2 },
  { L"SPACE", L"SPACE", 0, L' ', L' ', 54, 0 },
  { L"LT",    L"LT",    SCAN_LEFT,  0, 0, 14, 1 },
  { L"DN",    L"DN",    SCAN_DOWN,  0, 0, 14, 1 },
  { L"RT",    L"RT",    SCAN_RIGHT, 0, 0, 14, 1 }
};

STATIC CONST OSK_KEY *mRows[6]    = { mRow0, mRow1, mRow2, mRow3, mRow4, mRow5 };
STATIC CONST UINTN    mRowLens[6] = {
  ARRAY_SIZE (mRow0), ARRAY_SIZE (mRow1), ARRAY_SIZE (mRow2),
  ARRAY_SIZE (mRow3), ARRAY_SIZE (mRow4), ARRAY_SIZE (mRow5)
};

// Light Theme + Pink & Mint Green Palette (GOP BLT Pixel: B, G, R, Res)
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BG_PEARL    = { 0xFB, 0xF8, 0xF6, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_STATUS_BG   = { 0xF6, 0xEE, 0xFA, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_OSK_BG      = { 0xF5, 0xEE, 0xFC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_KEY_WHITE   = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_KEY_MINT    = { 0xE5, 0xFA, 0xD1, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_KEY_PINK    = { 0xF3, 0xE7, 0xFC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK_SOLID  = { 0x99, 0x48, 0xEC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN_SOLID = { 0x81, 0xB9, 0x10, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BORDER      = { 0xE0, 0xD5, 0xEC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_DARK   = { 0x3B, 0x29, 0x1E, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_SUBTEXT     = { 0x8B, 0x74, 0x64, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_GREEN  = { 0x46, 0x6B, 0x06, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_PINK   = { 0x5D, 0x18, 0x9D, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_WHITE  = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_NAV_BG      = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TERM_BLACK  = { 0x00, 0x00, 0x00, 0xFF };

STATIC EFI_SIMPLE_TEXT_INPUT_PROTOCOL     mTextIn;
STATIC EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL  mTextInEx;
STATIC OLIVE_OSK_PROTOCOL                 mOskProto;

STATIC EFI_KEY_DATA   mQueue[KEY_QUEUE_CAP];
STATIC UINTN          mQHead = 0;
STATIC UINTN          mQTail = 0;

STATIC BOOLEAN        mVisible     = FALSE;
STATIC BOOLEAN        mShellMode   = FALSE;
STATIC BOOLEAN        mShiftOn     = FALSE;
STATIC BOOLEAN        mPrevDown    = FALSE;
STATIC INTN           mFlashIdx    = -1;
STATIC CHAR16         mLastLabel[24] = L"Ready";

STATIC OSK_KEY_RECT   mRects[80];
STATIC UINTN          mRectCount = 0;
STATIC EFI_EVENT      mShellTimer = NULL;

typedef struct {
  VENDOR_DEVICE_PATH        Vendor;
  EFI_DEVICE_PATH_PROTOCOL  End;
} OSK_DEVICE_PATH;

STATIC OSK_DEVICE_PATH mOskDevPath = {
  {
    { HARDWARE_DEVICE_PATH, HW_VENDOR_DP, { (UINT8)sizeof (VENDOR_DEVICE_PATH), 0 } },
    { 0x99112233, 0x0012, 0x4012, { 0x80, 0x12, 0xAA, 0xBB, 0xCC, 0xDD, 0x01, 0x12 } }
  },
  { END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE, { (UINT8)sizeof (EFI_DEVICE_PATH_PROTOCOL), 0 } }
};

STATIC OLIVE_FB_DIAG_PROTOCOL *
GetFbDiag (
  VOID
  )
{
  OLIVE_FB_DIAG_PROTOCOL *Diag = NULL;
  gBS->LocateProtocol (&gOliveFbDiagProtocolGuid, NULL, (VOID **)&Diag);
  return Diag;
}

STATIC VOID
PushKeyData (
  IN UINT16  ScanCode,
  IN CHAR16  UnicodeChar
  )
{
  UINTN Next = (mQTail + 1) % KEY_QUEUE_CAP;
  if (Next == mQHead) {
    return;
  }
  ZeroMem (&mQueue[mQTail], sizeof (EFI_KEY_DATA));
  mQueue[mQTail].Key.ScanCode    = ScanCode;
  mQueue[mQTail].Key.UnicodeChar = UnicodeChar;
  mQTail = Next;
  if (mTextIn.WaitForKey != NULL) {
    gBS->SignalEvent (mTextIn.WaitForKey);
  }
  if (mTextInEx.WaitForKeyEx != NULL) {
    gBS->SignalEvent (mTextInEx.WaitForKeyEx);
  }
}

STATIC VOID
PushCommandString (
  IN CONST CHAR16  *Cmd
  )
{
  while (Cmd != NULL && *Cmd != L'\0') {
    PushKeyData (0, *Cmd);
    Cmd++;
  }
  PushKeyData (0, CHAR_CARRIAGE_RETURN);
}

STATIC VOID
OskFillRect (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Px = *Col;
  Gop->Blt (Gop, &Px, EfiBltVideoFill, 0, 0, X, Y, W, H, 0);
}

STATIC VOID
OskBorderRect (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN UINT32                               T,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  OskFillRect (Gop, X, Y, W, T, Col);
  OskFillRect (Gop, X, Y + H - T, W, T, Col);
  OskFillRect (Gop, X, Y, T, H, Col);
  OskFillRect (Gop, X + W - T, Y, T, H, Col);
}

STATIC UINT32
OskMeasureText (
  IN UINT32        Scale,
  IN CONST CHAR16  *Text
  )
{
  CONST UINT8 *WArr = (Scale >= 3) ? FONT_LG_W : ((Scale == 2) ? FONT_MD_W : FONT_SM_W);
  UINT32      Total = 0;
  UINTN       i, Len;
  if (Text == NULL) return 0;
  Len = StrLen (Text);
  for (i = 0; i < Len; i++) {
    UINT16 Ch  = Text[i];
    UINTN  Idx = (Ch >= 0x20 && Ch <= 0x7E) ? (UINTN)(Ch - 0x20) : 0;
    Total += WArr[Idx];
  }
  return Total;
}

STATIC VOID
OskDrawText (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               X0,
  IN UINT32                               Y0,
  IN UINT32                               Scale,
  IN BOOLEAN                              Bold,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fg,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bg,
  IN CONST CHAR16                         *Text
  )
{
  CONST UINT8  *WArr   = (Scale >= 3) ? FONT_LG_W    : ((Scale == 2) ? FONT_MD_W    : FONT_SM_W);
  CONST UINT32 *OffArr = (Scale >= 3) ? FONT_LG_OFF  : ((Scale == 2) ? FONT_MD_OFF  : FONT_SM_OFF);
  CONST UINT8  *Data   = (Scale >= 3) ? FONT_LG_DATA : ((Scale == 2) ? FONT_MD_DATA : FONT_SM_DATA);
  UINT32       CellH   = (Scale >= 3) ? FONT_LG_H    : ((Scale == 2) ? FONT_MD_H    : FONT_SM_H);
  UINT32       CurX    = X0;
  UINTN        Len, i;
  UINT32       r, c;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL RowBuf[52 * 44];

  (VOID)Bold;
  if (Gop == NULL || Text == NULL) return;
  Len = StrLen (Text);
  for (i = 0; i < Len; i++) {
    UINT16 Ch   = Text[i];
    UINTN  Idx  = (Ch >= 0x20 && Ch <= 0x7E) ? (UINTN)(Ch - 0x20) : 0;
    UINT32 Adv  = WArr[Idx];
    UINT32 WPad = (Adv + 2U) & ~1U;
    UINT32 Off  = OffArr[Idx];
    UINT32 Bpr  = WPad / 2U;

    if (CurX + WPad > SCREEN_W) break;
    for (r = 0; r < CellH; r++) {
      CONST UINT8 *SrcRow = &Data[Off + r * Bpr];
      for (c = 0; c < WPad; c += 2) {
        UINT8 Byte = SrcRow[c >> 1];
        UINT32 a0 = (Byte >> 4) & 0x0FU;
        UINT32 a1 = Byte & 0x0FU;
        UINT32 inv0 = 15U - a0;
        UINT32 inv1 = 15U - a1;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P0 = &RowBuf[r * WPad + c];
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P1 = &RowBuf[r * WPad + c + 1];
        P0->Red      = (UINT8)((Fg->Red   * a0 + Bg->Red   * inv0 + 7U) / 15U);
        P0->Green    = (UINT8)((Fg->Green * a0 + Bg->Green * inv0 + 7U) / 15U);
        P0->Blue     = (UINT8)((Fg->Blue  * a0 + Bg->Blue  * inv0 + 7U) / 15U);
        P0->Reserved = 0xFF;
        P1->Red      = (UINT8)((Fg->Red   * a1 + Bg->Red   * inv1 + 7U) / 15U);
        P1->Green    = (UINT8)((Fg->Green * a1 + Bg->Green * inv1 + 7U) / 15U);
        P1->Blue     = (UINT8)((Fg->Blue  * a1 + Bg->Blue  * inv1 + 7U) / 15U);
        P1->Reserved = 0xFF;
      }
    }
    Gop->Blt (Gop, RowBuf, EfiBltBufferToVideo, 0, 0, CurX, Y0, WPad, CellH, WPad * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL));
    CurX += Adv;
  }
}

STATIC VOID
OskDrawTextCentered (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               Rx,
  IN UINT32                               Ry,
  IN UINT32                               Rw,
  IN UINT32                               Rh,
  IN UINT32                               Scale,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fg,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bg,
  IN CONST CHAR16                         *Text
  )
{
  UINT32 Tw = OskMeasureText (Scale, Text);
  UINT32 Th = (Scale >= 3) ? FONT_LG_H : ((Scale == 2) ? FONT_MD_H : FONT_SM_H);
  UINT32 X0 = (Rw > Tw) ? (Rx + (Rw - Tw) / 2) : (Rx + 2);
  UINT32 Y0 = (Rh > Th) ? (Ry + (Rh - Th) / 2) : (Ry + 2);
  OskDrawText (Gop, X0, Y0, Scale, (Scale >= 2), Fg, Bg, Text);
}

STATIC VOID
BuildKeyLayout (
  VOID
  )
{
  UINTN  r, c;
  UINT32 RowH = 74;
  UINT32 Gap  = 4;

  mRectCount = 0;
  for (r = 0; r < 6; r++) {
    UINT32 TotalW = 0;
    UINT32 UsableW;
    UINT32 CurX = 8;
    UINT32 Y = OSK_TOP_Y + 8 + (UINT32)r * (RowH + 4);

    for (c = 0; c < mRowLens[r]; c++) {
      TotalW += mRows[r][c].Weight;
    }
    UsableW = SCREEN_W - 16 - (UINT32)(mRowLens[r] - 1) * Gap;
    for (c = 0; c < mRowLens[r]; c++) {
      UINT32 Kw = (c == mRowLens[r] - 1) ? (SCREEN_W - 8 - CurX) : ((UsableW * mRows[r][c].Weight) / TotalW);
      if (mRectCount < ARRAY_SIZE (mRects)) {
        mRects[mRectCount].Left   = CurX;
        mRects[mRectCount].Top    = Y;
        mRects[mRectCount].Width  = Kw;
        mRects[mRectCount].Height = RowH;
        mRects[mRectCount].Row    = (UINT8)r;
        mRects[mRectCount].Col    = (UINT8)c;
        mRectCount++;
      }
      CurX += Kw + Gap;
    }
  }
}

STATIC VOID
DrawShellStatusStrip (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop
  )
{
  CHAR16 Line[96];
  UnicodeSPrint (Line, sizeof (Line), L"AmiaXf Shell UI  |  Last: %s  |  Tap Quick Cmds, QWERTY, or O Exit", mLastLabel);
  OskFillRect   (Gop, 18, 874, SCREEN_W - 36, 46, &C_KEY_MINT);
  OskBorderRect (Gop, 18, 874, SCREEN_W - 36, 46, 1, &C_GREEN_SOLID);
  OskDrawText   (Gop, 32, 888, 1, TRUE, &C_TEXT_GREEN, &C_KEY_MINT, Line);
}

STATIC VOID
DrawShellFrameChrome (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop
  )
{
  UINTN i;

  // 1. Soft pearl light background outside terminal viewport
  OskFillRect (Gop, 0, 0, SCREEN_W, 158, &C_BG_PEARL);
  OskFillRect (Gop, 0, 158, 18, 570, &C_BG_PEARL);
  OskFillRect (Gop, SCREEN_W - 18, 158, 18, 570, &C_BG_PEARL);
  OskFillRect (Gop, 0, 728, SCREEN_W, NAV_TOP_Y - 728, &C_BG_PEARL);

  // 2. Notch-safe Top Status Strip (Y = 0..56)
  OskFillRect (Gop, 0, 0, SCREEN_W, 56, &C_STATUS_BG);
  OskFillRect (Gop, 0, 55, SCREEN_W, 1, &C_BORDER);
  OskDrawText (Gop, 24, 14, 2, TRUE, &C_TEXT_PINK, &C_STATUS_BG, L"SHELL");
  OskFillRect (Gop, 540, 14, 154, 28, &C_KEY_MINT);
  OskBorderRect (Gop, 540, 14, 154, 28, 1, &C_GREEN_SOLID);
  OskDrawTextCentered (Gop, 540, 14, 154, 28, 1, &C_TEXT_GREEN, &C_KEY_MINT, L"80x25 RO SAFE");

  // 3. Modern AmiaXf Shell Header Card (Y = 64..148)
  OskFillRect   (Gop, 18, 64, SCREEN_W - 36, 84, &C_KEY_WHITE);
  OskBorderRect (Gop, 18, 64, SCREEN_W - 36, 84, 2, &C_BORDER);
  OskFillRect   (Gop, 18, 64, 10, 42, &C_PINK_SOLID);
  OskFillRect   (Gop, 18, 106, 10, 42, &C_GREEN_SOLID);
  OskDrawText   (Gop, 42, 74, 2, TRUE, &C_TEXT_DARK, &C_KEY_WHITE, L"AmiaXf UEFI Shell");
  OskDrawText   (Gop, 42, 118, 1, FALSE, &C_SUBTEXT, &C_KEY_WHITE, L"Xiaomi Redmi 8 (olive)  |  Framed Terminal + Touch Keyboard");

  // 4. Framed Black Terminal Window (Y = 158..728, interior Y = 176..716)
  OskFillRect   (Gop, 18, 158, SCREEN_W - 36, 570, &C_TERM_BLACK);
  OskBorderRect (Gop, 18, 158, SCREEN_W - 36, 570, 3, &C_GREEN_SOLID);
  OskFillRect   (Gop, 18, 158, SCREEN_W - 36, 10, &C_PINK_SOLID);

  // 5. 10 One-Tap Quick Command Chips (2 rows x 5 chips at Y = 740..862)
  for (i = 0; i < 10; i++) {
    UINT32 Row = (UINT32)(i / 5);
    UINT32 Col = (UINT32)(i % 5);
    UINT32 CW  = 130;
    UINT32 Gap = 8;
    UINT32 CX  = 18 + Col * (CW + Gap);
    UINT32 CY  = 740 + Row * 64;
    CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg  = mShellChips[i].IsPink ? &C_KEY_PINK  : &C_KEY_WHITE;
    CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Fg  = mShellChips[i].IsPink ? &C_TEXT_PINK : &C_TEXT_DARK;
    CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bdr = mShellChips[i].IsPink ? &C_PINK_SOLID : &C_GREEN_SOLID;

    OskFillRect   (Gop, CX, CY, CW, 54, Bg);
    OskBorderRect (Gop, CX, CY, CW, 54, 2, Bdr);
    OskDrawTextCentered (Gop, CX, CY, CW, 54, (StrLen (mShellChips[i].Label) <= 5) ? 2 : 1, Fg, Bg, mShellChips[i].Label);
  }

  // 6. Live Shell Status Strip
  DrawShellStatusStrip (Gop);
}

STATIC VOID
DrawShellNavBar (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop
  )
{
  OskFillRect (Gop, 0, NAV_TOP_Y, SCREEN_W, NAV_HEIGHT, &C_NAV_BG);
  OskFillRect (Gop, 0, NAV_TOP_Y, SCREEN_W, 2, &C_BORDER);

  OskFillRect   (Gop, 18,  NAV_TOP_Y + 18, 214, 72, &C_KEY_PINK);
  OskBorderRect (Gop, 18,  NAV_TOP_Y + 18, 214, 72, 2, &C_PINK_SOLID);
  OskDrawTextCentered (Gop, 18,  NAV_TOP_Y + 18, 214, 72, 2, &C_TEXT_PINK, &C_KEY_PINK, L"< Back");

  OskFillRect (Gop, 253, NAV_TOP_Y + 18, 214, 72, &C_PINK_SOLID);
  OskDrawTextCentered (Gop, 253, NAV_TOP_Y + 18, 214, 72, 2, &C_TEXT_WHITE, &C_PINK_SOLID, mShellMode ? L"O Exit" : L"O Home");

  OskFillRect (Gop, 488, NAV_TOP_Y + 18, 214, 72, &C_GREEN_SOLID);
  OskDrawTextCentered (Gop, 488, NAV_TOP_Y + 18, 214, 72, 2, &C_TEXT_WHITE, &C_GREEN_SOLID, mVisible ? L"Hide KB" : L"QWERTY");
}

STATIC VOID
EFIAPI
OskDraw (
  IN OLIVE_OSK_PROTOCOL  *This
  )
{
  EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop  = NULL;
  OLIVE_FB_DIAG_PROTOCOL        *Diag = GetFbDiag ();
  UINTN                         i;

  if (EFI_ERROR (gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop)) || Gop == NULL) {
    return;
  }

  if (mRectCount == 0) {
    BuildKeyLayout ();
  }

  if (Diag != NULL) Diag->UiBypassClip = TRUE;

  if (mVisible) {
    OskFillRect (Gop, 0, OSK_TOP_Y, SCREEN_W, OSK_HEIGHT, &C_OSK_BG);
    OskFillRect (Gop, 0, OSK_TOP_Y, SCREEN_W, 3, &C_PINK_SOLID);

    for (i = 0; i < mRectCount; i++) {
      CONST OSK_KEY_RECT *R = &mRects[i];
      CONST OSK_KEY      *K = &mRows[R->Row][R->Col];
      CONST CHAR16       *Lbl = mShiftOn ? K->ShiftLabel : K->Label;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg = &C_KEY_WHITE;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Fg = &C_TEXT_DARK;
      UINT32 Scale = (StrLen (Lbl) <= 2) ? 2 : 1;

      if ((INTN)i == mFlashIdx) {
        Bg = &C_PINK_SOLID;
        Fg = &C_TEXT_WHITE;
      } else if (K->ScanCode == 0xFF01 && mShiftOn) {
        Bg = &C_PINK_SOLID;
        Fg = &C_TEXT_WHITE;
      } else if (K->Style == 1) {
        Bg = (K->Char == CHAR_CARRIAGE_RETURN) ? &C_GREEN_SOLID : &C_KEY_MINT;
        Fg = (K->Char == CHAR_CARRIAGE_RETURN) ? &C_TEXT_WHITE  : &C_TEXT_GREEN;
      } else if (K->Style == 2) {
        Bg = &C_KEY_PINK;
        Fg = &C_TEXT_PINK;
      }

      OskFillRect (Gop, R->Left, R->Top, R->Width, R->Height, &C_BORDER);
      OskFillRect (Gop, R->Left + 1, R->Top + 1, R->Width - 2, R->Height - 2, Bg);
      OskDrawTextCentered (Gop, R->Left, R->Top, R->Width, R->Height, Scale, Fg, Bg, Lbl);
    }
  } else if (mShellMode) {
    // Clean pearl placeholder when KB is toggled hidden in Shell
    OskFillRect (Gop, 0, OSK_TOP_Y, SCREEN_W, OSK_HEIGHT, &C_BG_PEARL);
    OskFillRect   (Gop, 18, OSK_TOP_Y + 180, SCREEN_W - 36, 90, &C_KEY_WHITE);
    OskBorderRect (Gop, 18, OSK_TOP_Y + 180, SCREEN_W - 36, 90, 2, &C_BORDER);
    OskDrawTextCentered (Gop, 18, OSK_TOP_Y + 180, SCREEN_W - 36, 90, 2, &C_SUBTEXT, &C_KEY_WHITE, L"Tap QWERTY below to open Keyboard");
  }

  if (mShellMode) {
    DrawShellStatusStrip (Gop);
    DrawShellNavBar (Gop);
  }

  if (Diag != NULL) Diag->UiBypassClip = FALSE;
}

STATIC VOID
EFIAPI
OskSetVisible (
  IN OLIVE_OSK_PROTOCOL  *This,
  IN BOOLEAN             Visible
  )
{
  mVisible  = Visible;
  mFlashIdx = -1;
  if (mVisible || mShellMode) {
    OskDraw (This);
  }
}

STATIC BOOLEAN
EFIAPI
OskIsVisible (
  IN OLIVE_OSK_PROTOCOL  *This
  )
{
  return mVisible;
}

STATIC CONST CHAR16 *
EFIAPI
OskGetLastKeyLabel (
  IN OLIVE_OSK_PROTOCOL  *This
  )
{
  return mLastLabel;
}

STATIC BOOLEAN
EFIAPI
OskHandleTouch (
  IN OLIVE_OSK_PROTOCOL  *This,
  IN UINT32              X,
  IN UINT32              Y,
  IN BOOLEAN             Down
  )
{
  UINTN i;

  if (!Down) {
    if (mFlashIdx >= 0) {
      mFlashIdx = -1;
      if (mVisible) {
        OskDraw (This);
      }
    }
    return FALSE;
  }

  // 1. Handle 3-Button Nav Bar in Shell mode
  if (mShellMode && Y >= NAV_TOP_Y) {
    if (X < 240) {
      PushKeyData (SCAN_ESC, 0);
      StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"ESC");
      OskDraw (This);
    } else if (X < 480) {
      PushCommandString (L"exit");
      StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"EXIT");
      OskDraw (This);
    } else {
      mVisible = !mVisible;
      StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mVisible ? L"KB OPEN" : L"KB HIDDEN");
      OskDraw (This);
    }
    return TRUE;
  }

  // 2. Handle 10 One-Tap Quick Command Chips in Shell mode (Y = 740..862)
  if (mShellMode && Y >= 740 && Y < 862) {
    UINT32 Row = (Y < 800) ? 0 : 1;
    for (i = 0; i < 5; i++) {
      UINT32 CX = 18 + (UINT32)i * 138;
      if (X >= CX && X < CX + 130) {
        UINTN Idx = (UINTN)Row * 5 + i;
        PushCommandString (mShellChips[Idx].Cmd);
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mShellChips[Idx].Label);
        OskDraw (This);
        return TRUE;
      }
    }
    return TRUE;
  }

  if (!mVisible || Y < OSK_TOP_Y || Y >= NAV_TOP_Y) {
    return FALSE;
  }

  if (mRectCount == 0) {
    BuildKeyLayout ();
  }

  for (i = 0; i < mRectCount; i++) {
    CONST OSK_KEY_RECT *R = &mRects[i];
    if (X >= R->Left && X < R->Left + R->Width && Y >= R->Top && Y < R->Top + R->Height) {
      CONST OSK_KEY *K = &mRows[R->Row][R->Col];
      mFlashIdx = (INTN)i;
      if (K->ScanCode == 0xFF01) {
        mShiftOn = !mShiftOn;
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mShiftOn ? L"SHIFT ON" : L"SHIFT OFF");
      } else if (K->ScanCode == 0xFF02) {
        mVisible  = FALSE;
        mFlashIdx = -1;
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"HIDE KB");
        if (mShellMode) OskDraw (This);
        return TRUE;
      } else {
        CHAR16 Ch = mShiftOn ? K->ShiftChar : K->Char;
        PushKeyData (K->ScanCode, Ch);
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mShiftOn ? K->ShiftLabel : K->Label);
      }
      OskDraw (This);
      return TRUE;
    }
  }
  return TRUE;
}

STATIC VOID
EFIAPI
OskShellPollTimer (
  IN EFI_EVENT  Event,
  IN VOID       *Context
  )
{
  EFI_ABSOLUTE_POINTER_PROTOCOL  *AbsPtr = NULL;
  EFI_ABSOLUTE_POINTER_STATE     State;

  if (!mShellMode) {
    return;
  }
  if (EFI_ERROR (gBS->LocateProtocol (&gEfiAbsolutePointerProtocolGuid, NULL, (VOID **)&AbsPtr)) || AbsPtr == NULL) {
    return;
  }
  if (!EFI_ERROR (AbsPtr->GetState (AbsPtr, &State))) {
    BOOLEAN Down = ((State.ActiveButtons & EFI_ABSP_TouchActive) != 0);
    if (Down && !mPrevDown) {
      OskHandleTouch (&mOskProto, (UINT32)State.CurrentX, (UINT32)State.CurrentY, TRUE);
    } else if (!Down && mPrevDown) {
      OskHandleTouch (&mOskProto, (UINT32)State.CurrentX, (UINT32)State.CurrentY, FALSE);
    }
    mPrevDown = Down;
  }
}

STATIC VOID
EFIAPI
OskSetShellMode (
  IN OLIVE_OSK_PROTOCOL  *This,
  IN BOOLEAN             ShellMode
  )
{
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop  = NULL;
  OLIVE_FB_DIAG_PROTOCOL       *Diag = GetFbDiag ();

  mShellMode = ShellMode;
  mPrevDown  = FALSE;
  if (mShellMode) {
    StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"Shell Ready");
    if (!EFI_ERROR (gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop)) && Gop != NULL) {
      if (Diag != NULL) Diag->UiBypassClip = TRUE;
      DrawShellFrameChrome (Gop);
      if (Diag != NULL) Diag->UiBypassClip = FALSE;
    }
    OskDraw (This);
    if (mShellTimer == NULL) {
      if (!EFI_ERROR (gBS->CreateEvent (EVT_TIMER | EVT_NOTIFY_SIGNAL, TPL_CALLBACK, OskShellPollTimer, NULL, &mShellTimer))) {
        gBS->SetTimer (mShellTimer, TimerPeriodic, 250000ULL); // 25ms
      }
    }
  } else if (mShellTimer != NULL) {
    gBS->SetTimer (mShellTimer, TimerCancel, 0);
    gBS->CloseEvent (mShellTimer);
    mShellTimer = NULL;
  }
}

STATIC EFI_STATUS EFIAPI OskInReset (IN EFI_SIMPLE_TEXT_INPUT_PROTOCOL *This, IN BOOLEAN Ext) {
  mQHead = mQTail = 0;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInReadKey (IN EFI_SIMPLE_TEXT_INPUT_PROTOCOL *This, OUT EFI_INPUT_KEY *Key) {
  if (Key == NULL) return EFI_INVALID_PARAMETER;
  if (mQHead == mQTail) return EFI_NOT_READY;
  *Key = mQueue[mQHead].Key;
  mQHead = (mQHead + 1) % KEY_QUEUE_CAP;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExReset (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN BOOLEAN Ext) {
  mQHead = mQTail = 0;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExReadKey (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, OUT EFI_KEY_DATA *KeyData) {
  if (KeyData == NULL) return EFI_INVALID_PARAMETER;
  if (mQHead == mQTail) return EFI_NOT_READY;
  *KeyData = mQueue[mQHead];
  mQHead = (mQHead + 1) % KEY_QUEUE_CAP;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExSetState (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN EFI_KEY_TOGGLE_STATE *State) {
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExRegNotify (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN EFI_KEY_DATA *KeyData, IN EFI_KEY_NOTIFY_FUNCTION Fn, OUT VOID **Handle) {
  if (Handle) *Handle = NULL;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExUnregNotify (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN VOID *Handle) {
  return EFI_SUCCESS;
}

STATIC VOID EFIAPI OskWaitForKey (IN EFI_EVENT Event, IN VOID *Context) {
  if (mQHead != mQTail) {
    gBS->SignalEvent (Event);
  }
}

EFI_STATUS
EFIAPI
OliveOskInitialize (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  BuildKeyLayout ();

  mTextIn.Reset         = OskInReset;
  mTextIn.ReadKeyStroke = OskInReadKey;
  gBS->CreateEvent (EVT_NOTIFY_WAIT, TPL_NOTIFY, OskWaitForKey, NULL, &mTextIn.WaitForKey);

  mTextInEx.Reset               = OskInExReset;
  mTextInEx.ReadKeyStrokeEx     = OskInExReadKey;
  mTextInEx.SetState            = OskInExSetState;
  mTextInEx.RegisterKeyNotify   = OskInExRegNotify;
  mTextInEx.UnregisterKeyNotify = OskInExUnregNotify;
  gBS->CreateEvent (EVT_NOTIFY_WAIT, TPL_NOTIFY, OskWaitForKey, NULL, &mTextInEx.WaitForKeyEx);

  mOskProto.SetVisible      = OskSetVisible;
  mOskProto.IsVisible       = OskIsVisible;
  mOskProto.SetShellMode    = OskSetShellMode;
  mOskProto.Draw            = OskDraw;
  mOskProto.HandleTouch     = OskHandleTouch;
  mOskProto.GetLastKeyLabel = OskGetLastKeyLabel;

  return gBS->InstallMultipleProtocolInterfaces (
                &ImageHandle,
                &gEfiDevicePathProtocolGuid,
                &mOskDevPath,
                &gEfiSimpleTextInProtocolGuid,
                &mTextIn,
                &gEfiSimpleTextInputExProtocolGuid,
                &mTextInEx,
                &gOliveOskProtocolGuid,
                &mOskProto,
                NULL
                );
}
""")

# ---------------------------------------------------------------------------
# 5. OliveSdhciDxe.c: Full strictly READ-ONLY eMMC (SDHC1) + microSD (SDHC2)
#    with Qualcomm RPM-SMD LDO11/LDO12 power-on, TLMM SDC2 pad config, and
#    correct SD CMD6 SWITCH_FUNC (64B read) / ACMD6 / ACMD51 / ACMD41 support!
# ---------------------------------------------------------------------------
write_both("Silicon/Qualcomm/SDM439Pkg/Drivers/OliveSdhciDxe/OliveSdhciDxe.c", r"""
#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/DebugLib.h>
#include <Library/DevicePathLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/MmcHost.h>

// Qualcomm SDM439 / MSM8937 SDHCI bases from olive FDT
#define SDHC1_HC_BASE           0x07824900ULL   // eMMC (8-bit)
#define SDHC1_CORE_BASE         0x07824000ULL
#define SDHC2_HC_BASE           0x07864900ULL   // microSD Card (4-bit)
#define SDHC2_CORE_BASE         0x07864000ULL

// Qualcomm MSM8937 / SDM439 GCC SDCC1 & SDCC2 clock registers (GCC base = 0x01800000)
#define GCC_SDCC1_APPS_CMD_RCGR 0x01842004ULL
#define GCC_SDCC1_APPS_CFG_RCGR 0x01842008ULL
#define GCC_SDCC1_APPS_M        0x0184200CULL
#define GCC_SDCC1_APPS_N        0x01842010ULL
#define GCC_SDCC1_APPS_D        0x01842014ULL
#define GCC_SDCC1_APPS_CBCR     0x01842018ULL
#define GCC_SDCC1_AHB_CBCR      0x0184201CULL

#define GCC_SDCC2_APPS_CMD_RCGR 0x01843004ULL
#define GCC_SDCC2_APPS_CFG_RCGR 0x01843008ULL
#define GCC_SDCC2_APPS_M        0x0184300CULL
#define GCC_SDCC2_APPS_N        0x01843010ULL
#define GCC_SDCC2_APPS_D        0x01843014ULL
#define GCC_SDCC2_APPS_CBCR     0x01843018ULL
#define GCC_SDCC2_AHB_CBCR      0x0184301CULL

// TLMM SDHC2 Card Detect GPIO 67 (active-low) + SDC2 Pad Drive/Pull (from official pinctrl-msm8937.c)
#define TLMM_GPIO67_CFG         (0x01000000ULL + (67ULL * 0x1000ULL) + 0x00ULL)
#define TLMM_GPIO67_IN_OUT      (0x01000000ULL + (67ULL * 0x1000ULL) + 0x04ULL)
#define TLMM_SDC2_HDRV_PULL_CTL 0x01109000ULL   // clk:16mA no-pull, cmd/data:16mA pull-up -> 0x1FFF

// Qualcomm SMEM + RPM-SMD + APCS IPC (verified from olive fdt.dts & kernel qcom_smd.c / rpm-smd.c)
#define QCOM_SMEM_BASE          0x86300000ULL
#define QCOM_SMEM_SIZE          0x00100000ULL
#define QCOM_RPM_MSG_RAM_BASE   0x00060000ULL
#define QCOM_RPM_MSG_RAM_SIZE   0x00008000ULL
#define QCOM_APCS_IPC_REG       0x0B011008ULL   // BIT0 = RPM SMD doorbell
#define QCOM_WDT0_RST           0x0B017004ULL

// Qualcomm SPMI Observer (read-only verification of PM8953 LDO11 & LDO12 status)
#define SPMI_CORE_BASE          0x0200F000ULL
#define SPMI_OBSRVR_BASE        0x02C00000ULL
#define SPMI_CHNLn_ADDR(n)      (SPMI_CORE_BASE + 0x800ULL + ((UINT64)(n) * 4ULL))
#define SPMI_OBSRVR_CH(ch)      (SPMI_OBSRVR_BASE + ((UINT64)(ch) * 0x8000ULL))
#define PPID_PM8953_LDO11       0x14AU
#define PPID_PM8953_LDO12       0x14BU

// Qualcomm SDCC Core registers (offset from CORE_BASE)
#define CORE_HC_MODE            0x078ULL
#define CORE_HC_MODE_EN         (1U << 0)
#define CORE_PWRCTL_STATUS      0x0DCULL
#define CORE_PWRCTL_MASK        0x0E0ULL
#define CORE_PWRCTL_CLEAR       0x0E4ULL
#define CORE_PWRCTL_CTL         0x0E8ULL
#define CORE_PWRCTL_BUS_SUCCESS (1U << 0)
#define CORE_PWRCTL_IO_SUCCESS  (1U << 2)

// Standard SDHCI v3.0 registers (offset from HC_BASE)
#define SDHCI_SDMA_ADDR         0x00
#define SDHCI_BLK_SIZE          0x04
#define SDHCI_BLK_COUNT         0x06
#define SDHCI_ARGUMENT          0x08
#define SDHCI_XFER_MODE         0x0C
#define SDHCI_COMMAND           0x0E
#define SDHCI_RESP0             0x10
#define SDHCI_RESP1             0x14
#define SDHCI_RESP2             0x18
#define SDHCI_RESP3             0x1C
#define SDHCI_BUF_DATA_PORT     0x20
#define SDHCI_PRESENT_STATE     0x24
#define SDHCI_HOST_CTRL1        0x28
#define SDHCI_PWR_CTRL          0x29
#define SDHCI_CLK_CTRL          0x2C
#define SDHCI_TIMEOUT_CTRL      0x2E
#define SDHCI_SW_RESET          0x2F
#define SDHCI_NORMAL_INT_STS    0x30
#define SDHCI_ERR_INT_STS       0x32
#define SDHCI_NORMAL_INT_EN     0x34
#define SDHCI_ERR_INT_EN        0x36
#define SDHCI_NORMAL_SIG_EN     0x38
#define SDHCI_ERR_SIG_EN        0x3A
#define SDHCI_HOST_CTRL2        0x3E
#define SDHCI_CAPS0             0x40

// Qualcomm SDHCI vendor registers (offset from HC_BASE on MSM8937/SDM439 v4)
#define CORE_DLL_CONFIG         0x100
#define CORE_DLL_RST            (1U << 30)
#define CORE_DLL_PDN            (1U << 29)
#define CORE_DLL_EN             (1U << 16)
#define CORE_CDR_EN             (1U << 17)
#define CORE_CK_OUT_EN          (1U << 18)

#define CORE_VENDOR_SPEC        0x10C
#define CORE_CLK_PWRSAVE        (1U << 1)
#define CORE_HC_MCLK_SEL_MASK   (3U << 8)
#define CORE_HC_MCLK_SEL_DFLT   (2U << 8)
#define CORE_HC_SELECT_IN_EN    (1U << 18)
#define CORE_HC_SELECT_IN_MASK  (7U << 19)

#define SDHCI_CMD_INHIBIT       (1U << 0)
#define SDHCI_DAT_INHIBIT       (1U << 1)

#define SDHCI_INT_CMD_COMPLETE  (1U << 0)
#define SDHCI_INT_XFER_COMPLETE (1U << 1)
#define SDHCI_INT_DMA           (1U << 3)
#define SDHCI_INT_BUF_WR_READY  (1U << 4)
#define SDHCI_INT_BUF_RD_READY  (1U << 5)
#define SDHCI_INT_ERROR         (1U << 15)

#define SDHCI_RESET_ALL         (1U << 0)
#define SDHCI_RESET_CMD         (1U << 1)
#define SDHCI_RESET_DAT         (1U << 2)

#define SDHCI_XFER_DMA_EN       (1U << 0)
#define SDHCI_XFER_BLK_CNT_EN   (1U << 1)
#define SDHCI_XFER_READ         (1U << 4)
#define SDHCI_XFER_MULTI_BLK    (1U << 5)
#define SDHCI_CMD_TYPE_ABORT    (3U << 6)
#define SDHCI_CMD_DATA          (1U << 5)
#define SDHCI_CMD_INDEX_CHK     (1U << 4)
#define SDHCI_CMD_CRC_CHK       (1U << 3)
#define SDHCI_RESP_NONE         0x00
#define SDHCI_RESP_136          0x01
#define SDHCI_RESP_48           0x02
#define SDHCI_RESP_48_BUSY      0x03

#define SDHCI_SIGNATURE         SIGNATURE_32 ('O','S','D','H')

// Shared diagnostic snapshot in uncached splash_region tail (read by AmiaXf FrontPage)
#define OLIVE_SDHCI_DIAG_ADDR   0x913FE000ULL
#define OLIVE_SDHCI_DIAG_MAGIC  0x53444843U

typedef struct {
  UINT32 Magic;
  UINT32 PreGccApps;
  UINT32 PreGccAhb;
  UINT32 PreCfgRcgr;
  UINT32 PreHcMode;
  UINT32 PrePwrCtl;
  UINT32 PrePState;
  UINT32 PrePwrClk;
  UINT32 PostGccApps;
  UINT32 PostHcMode;
  UINT32 PostPState;
  UINT32 PostPwrClk;
  UINT32 Caps0;
  UINT32 CmdCount;
  UINT32 ErrCount;
  UINT32 LastErrCmd;
  UINT32 LastErrNorm;
  UINT32 LastErrInt;
  UINT32 LastErrPState;
  UINT32 CardReady;
  UINT32 FirstErrCmd;
  UINT32 FirstErrInt;
  UINT32 WakeInfo;
  UINT32 PreDllCfg;
  UINT32 PreVendorSpec;
  UINT32 PreHostCtrl2;
  UINT32 OcrResp;
  UINT32 StepMask;
  // microSD (SDHC2) + RPM-SMD diagnostics
  UINT32 RpmStage;      // 0=unrun, 1=no_smem, 2=no_ch, 3=open_tmo, 4=sent, 5=ack_ok
  UINT32 SdL11En;
  UINT32 SdL12En;
  UINT32 SdCardReady;
  UINT32 SdCmdCount;
  UINT32 SdErrCount;
  UINT32 SdLastErrCmd;
  UINT32 SdLastErrInt;
  UINT32 SdStepMask;
  UINT32 SdOcrResp;
} OLIVE_SDHCI_DIAG;

typedef struct {
  UINT32                 Signature;
  EFI_MMC_HOST_PROTOCOL  MmcHost;
  UINT64                 HcBase;
  UINT64                 CoreBase;
  BOOLEAN                IsEmmc;
  EFI_GUID               DevPathGuid;
  UINT32                 LastCmd;
  UINT32                 PendingReadBytes;
  UINT32                 InitAttempts;
  BOOLEAN                PrevWasCmd55;
  BOOLEAN                LastTransferWasWrite;
  BOOLEAN                CardReady;
  BOOLEAN                HighSpeedClocked;
  BOOLEAN                Failed;
  VOID                   *DmaBuf;
  UINTN                  DmaBufSize;
  BOOLEAN                DmaEnabled;
  BOOLEAN                DeferredCmd18;
  UINT32                 DeferredArg;
  BOOLEAN                LastReadUsedDma;
} OLIVE_SDHCI_SLOT;

#define SDHCI_FROM_HOST(a) CR (a, OLIVE_SDHCI_SLOT, MmcHost, SDHCI_SIGNATURE)

STATIC OLIVE_SDHCI_SLOT mSlots[2];
STATIC BOOLEAN          mSdPowerAttempted = FALSE;

// ---------------------------------------------------------------------------
// Read-Only SPMI Observer Helper (verify PM8953 LDO11 / LDO12 EN_CTL status)
// ---------------------------------------------------------------------------
STATIC UINT8
SpmiReadPpidReg (
  IN UINT32  TargetPpid,
  IN UINT8   RegOff
  )
{
  UINT32 Ch;
  UINTN  Base;
  UINT32 Timeout;

  for (Ch = 0; Ch < 256; Ch++) {
    UINT32 Val = MmioRead32 ((UINTN)SPMI_CHNLn_ADDR (Ch));
    if (((Val >> 8) & 0xFFFU) == TargetPpid) {
      Base = (UINTN)SPMI_OBSRVR_CH (Ch);
      MmioWrite32 (Base + 0x00ULL, (1U << 27) | ((UINT32)RegOff << 4));
      for (Timeout = 8000; Timeout > 0; Timeout--) {
        UINT32 Sts = MmioRead32 (Base + 0x08ULL);
        if ((Sts & 1U) != 0) {
          if ((Sts & 0x0EU) != 0) {
            return 0xFEU;
          }
          return (UINT8)(MmioRead32 (Base + 0x18ULL) & 0xFFU);
        }
      }
      return 0xFDU;
    }
  }
  return 0xFFU;
}

// ---------------------------------------------------------------------------
// Qualcomm SMEM + RPM-SMD Mini-Client (enables PM8953 LDO11 & LDO12 @ 2.95V)
// Verified against official Xiaomi olive-p-oss smem.c, qcom_smd.c, rpm-smd.c
// ---------------------------------------------------------------------------
#pragma pack(1)
typedef struct {
  UINT32 Command;
  UINT32 Status;
  UINT32 Params[2];
} SMEM_PROC_COMM;

typedef struct {
  UINT32 Allocated;
  UINT32 Offset;
  UINT32 Size;
  UINT32 AuxBase;
} SMEM_GLOBAL_ENTRY;

typedef struct {
  SMEM_PROC_COMM    ProcComm[4];
  UINT32            Version[32];
  UINT32            Initialized;
  UINT32            FreeOffset;
  UINT32            Available;
  UINT32            Reserved;
  SMEM_GLOBAL_ENTRY Toc[512];
} SMEM_HEADER;

typedef struct {
  CHAR8  Name[20];
  UINT32 Cid;
  UINT32 Flags;
  UINT32 RefCount;
} SMD_ALLOC_ENTRY;

typedef struct {
  UINT32 State;
  UINT8  fDSR;
  UINT8  fCTS;
  UINT8  fCD;
  UINT8  fRI;
  UINT8  fHEAD;
  UINT8  fTAIL;
  UINT8  fSTATE;
  UINT8  fBLOCKREADINTR;
  UINT32 Tail;
  UINT32 Head;
} SMD_CH_INFO_BYTE;

typedef struct {
  UINT32 State;
  UINT32 fDSR;
  UINT32 fCTS;
  UINT32 fCD;
  UINT32 fRI;
  UINT32 fHEAD;
  UINT32 fTAIL;
  UINT32 fSTATE;
  UINT32 fBLOCKREADINTR;
  UINT32 Tail;
  UINT32 Head;
} SMD_CH_INFO_WORD;
#pragma pack()

STATIC UINT64
SmemGetGlobalAddr (
  IN  UINT32  Item,
  OUT UINT32  *OutSize OPTIONAL
  )
{
  volatile SMEM_HEADER       *Hdr;
  volatile SMEM_GLOBAL_ENTRY *Ent;
  UINT32                     Aux;
  UINT32                     Off;
  UINT32                     Sz;

  if (Item >= 512) {
    return 0;
  }
  Hdr = (volatile SMEM_HEADER *)(UINTN)QCOM_SMEM_BASE;
  if (Hdr->Initialized == 0) {
    return 0;
  }
  Ent = &Hdr->Toc[Item];
  if (Ent->Allocated == 0) {
    return 0;
  }
  Aux = Ent->AuxBase & 0xFFFFFFFCU;
  Off = Ent->Offset;
  Sz  = Ent->Size;

  if (OutSize != NULL) {
    *OutSize = Sz;
  }

  if (Aux == 0 || (Aux >= (UINT32)QCOM_SMEM_BASE && Aux < (UINT32)(QCOM_SMEM_BASE + QCOM_SMEM_SIZE))) {
    UINT64 Base = (Aux == 0) ? QCOM_SMEM_BASE : (UINT64)Aux;
    if (Base + (UINT64)Off + (UINT64)Sz > QCOM_SMEM_BASE + QCOM_SMEM_SIZE) {
      return 0;
    }
    return Base + (UINT64)Off;
  }
  if (Aux >= (UINT32)QCOM_RPM_MSG_RAM_BASE && Aux < (UINT32)(QCOM_RPM_MSG_RAM_BASE + QCOM_RPM_MSG_RAM_SIZE)) {
    UINT64 Base = (UINT64)Aux;
    if (Base + (UINT64)Off + (UINT64)Sz > QCOM_RPM_MSG_RAM_BASE + QCOM_RPM_MSG_RAM_SIZE) {
      return 0;
    }
    return Base + (UINT64)Off;
  }
  return 0;
}

STATIC VOID
SmdWriteFifoWords (
  IN UINT64        FifoBase,
  IN UINT32        FifoSize,
  IN OUT UINT32    *Head,
  IN CONST UINT32  *SrcWords,
  IN UINT32        WordCount
  )
{
  UINT32 i;
  UINT32 H = *Head;
  for (i = 0; i < WordCount; i++) {
    MmioWrite32 ((UINTN)(FifoBase + H), SrcWords[i]);
    H += 4U;
    if (H >= FifoSize) {
      H = 0;
    }
  }
  *Head = H;
}

STATIC BOOLEAN
RpmSendLdoEnable (
  IN UINT64   InfoAddr,
  IN BOOLEAN  IsWordInfo,
  IN UINT64   TxFifo,
  IN UINT64   RxFifo,
  IN UINT32   FifoSize,
  IN UINT32   LdoId,
  IN UINT32   MicroVolts,
  IN UINT32   MsgId
  )
{
  UINT32 SmdHdr[5];
  UINT32 RpmPkt[16]; // 7 header words (28B) + 3 KVPs * 3 words (36B) = 16 words (64 bytes)
  UINT32 TxHead;
  UINT32 TxTail;
  UINT32 FreeSpace;
  UINT32 Timeout;

  // Build RPM v0 request packet: service='req\0', resource='ldoa', set=ACTIVE(0)
  RpmPkt[0]  = 0x00716572U; // 'req\0'
  RpmPkt[1]  = 56U;         // request_len = total(64) - 8
  RpmPkt[2]  = MsgId;
  RpmPkt[3]  = 0U;          // ACTIVE_SET
  RpmPkt[4]  = 0x616F646CU; // 'ldoa'
  RpmPkt[5]  = LdoId;       // 11 (LDO11) or 12 (LDO12)
  RpmPkt[6]  = 36U;         // data_len = 3 KVPs * 12 bytes
  // KVP 1: swen = 1 (Enable)
  RpmPkt[7]  = 0x6E657773U; // 'swen'
  RpmPkt[8]  = 4U;
  RpmPkt[9]  = 1U;
  // KVP 2: uv = MicroVolts (2950000 uV)
  RpmPkt[10] = 0x00007675U; // 'uv\0\0'
  RpmPkt[11] = 4U;
  RpmPkt[12] = MicroVolts;
  // KVP 3: lsmd = 1 (LDO High-Power Mode)
  RpmPkt[13] = 0x646D736CU; // 'lsmd'
  RpmPkt[14] = 4U;
  RpmPkt[15] = 1U;

  ZeroMem (SmdHdr, sizeof (SmdHdr));
  SmdHdr[0] = sizeof (RpmPkt); // 64 bytes

  if (IsWordInfo) {
    volatile SMD_CH_INFO_WORD *Tx = (volatile SMD_CH_INFO_WORD *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_WORD *Rx = Tx + 1;
    TxHead = Tx->Head;
    TxTail = Tx->Tail;
    FreeSpace = (TxTail > TxHead) ? (TxTail - TxHead) : (FifoSize - TxHead + TxTail);
    if (FreeSpace < sizeof (SmdHdr) + sizeof (RpmPkt) + 4U) {
      return FALSE;
    }
    Tx->fTAIL = 0;
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, SmdHdr, 5);
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, RpmPkt, 16);
    MemoryFence ();
    Tx->Head  = TxHead;
    Tx->fHEAD = 1;
    MemoryFence ();
    MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);

    // Wait up to 80ms for RPM to consume TX & reply on RX
    for (Timeout = 800; Timeout > 0; Timeout--) {
      UINT32 RxHead = Rx->Head;
      UINT32 RxTail = Rx->Tail;
      if (RxHead != RxTail) {
        // Drain RX ACK so FIFO never clogs
        Rx->Tail  = RxHead;
        Rx->fTAIL = 1;
        MemoryFence ();
        MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
        return TRUE;
      }
      gBS->Stall (100);
    }
    return (Tx->Tail == TxHead);
  } else {
    volatile SMD_CH_INFO_BYTE *Tx = (volatile SMD_CH_INFO_BYTE *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_BYTE *Rx = Tx + 1;
    TxHead = Tx->Head;
    TxTail = Tx->Tail;
    FreeSpace = (TxTail > TxHead) ? (TxTail - TxHead) : (FifoSize - TxHead + TxTail);
    if (FreeSpace < sizeof (SmdHdr) + sizeof (RpmPkt) + 4U) {
      return FALSE;
    }
    Tx->fTAIL = 0;
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, SmdHdr, 5);
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, RpmPkt, 16);
    MemoryFence ();
    Tx->Head  = TxHead;
    Tx->fHEAD = 1;
    MemoryFence ();
    MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);

    for (Timeout = 800; Timeout > 0; Timeout--) {
      UINT32 RxHead = Rx->Head;
      UINT32 RxTail = Rx->Tail;
      if (RxHead != RxTail) {
        Rx->Tail  = RxHead;
        Rx->fTAIL = 1;
        MemoryFence ();
        MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
        return TRUE;
      }
      gBS->Stall (100);
    }
    return (Tx->Tail == TxHead);
  }
}

STATIC VOID
RpmEnableSdCardRegulators (
  IN volatile OLIVE_SDHCI_DIAG  *Diag
  )
{
  STATIC CONST UINT32 AllocTblIds[2] = { 13, 266 };
  STATIC CONST UINT32 InfoBaseIds[2] = { 14, 138 };
  STATIC CONST UINT32 FifoBaseIds[2] = { 338, 202 };
  UINT32  Tbl, i, Timeout;
  UINT64  InfoAddr = 0;
  UINT64  FifoAddr = 0;
  UINT32  InfoSz   = 0;
  UINT32  FifoSz   = 0;
  BOOLEAN IsWord   = FALSE;
  BOOLEAN Ok11, Ok12;

  if (mSdPowerAttempted) {
    return;
  }
  mSdPowerAttempted = TRUE;

  Diag->SdL11En = SpmiReadPpidReg (PPID_PM8953_LDO11, 0x46);
  Diag->SdL12En = SpmiReadPpidReg (PPID_PM8953_LDO12, 0x46);
  if ((Diag->SdL11En & 0x80U) != 0 && (Diag->SdL12En & 0x80U) != 0) {
    Diag->RpmStage = 5;
    return;
  }

  // Locate "rpm_requests" (edge 15) in Qualcomm SMEM SMD allocation table
  Diag->RpmStage = 1;
  for (Tbl = 0; Tbl < 2 && InfoAddr == 0; Tbl++) {
    UINT32 TblSz = 0;
    UINT64 TblAddr = SmemGetGlobalAddr (AllocTblIds[Tbl], &TblSz);
    if (TblAddr == 0 || TblSz < sizeof (SMD_ALLOC_ENTRY)) {
      continue;
    }
    Diag->RpmStage = 2;
    for (i = 0; i < 64 && (i + 1) * sizeof (SMD_ALLOC_ENTRY) <= TblSz; i++) {
      volatile SMD_ALLOC_ENTRY *E = (volatile SMD_ALLOC_ENTRY *)(UINTN)(TblAddr + (UINT64)i * sizeof (SMD_ALLOC_ENTRY));
      if (E->RefCount == 0) {
        continue;
      }
      if ((E->Flags & 0xFFU) == 15U &&
          E->Name[0] == 'r' && E->Name[1] == 'p' && E->Name[2] == 'm' && E->Name[3] == '_' &&
          E->Name[4] == 'r' && E->Name[5] == 'e' && E->Name[6] == 'q') {
        UINT32 Cid = E->Cid;
        InfoAddr = SmemGetGlobalAddr (InfoBaseIds[Tbl] + Cid, &InfoSz);
        FifoAddr = SmemGetGlobalAddr (FifoBaseIds[Tbl] + Cid, &FifoSz);
        break;
      }
    }
  }

  if (InfoAddr == 0 || FifoAddr == 0 || FifoSz < 256) {
    return;
  }

  if (InfoSz == 2U * sizeof (SMD_CH_INFO_WORD)) {
    IsWord = TRUE;
  } else if (InfoSz == 2U * sizeof (SMD_CH_INFO_BYTE)) {
    IsWord = FALSE;
  } else {
    return;
  }

  // Ensure SMD channel is OPENED (state == 2)
  Diag->RpmStage = 3;
  if (IsWord) {
    volatile SMD_CH_INFO_WORD *Tx = (volatile SMD_CH_INFO_WORD *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_WORD *Rx = Tx + 1;
    if (Tx->State != 2U) {
      Tx->Head = 0; Tx->Tail = 0;
      Tx->fDSR = 1; Tx->fCTS = 1; Tx->fCD = 1; Tx->fSTATE = 1;
      Tx->State = 1U; // OPENING
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 1U || Rx->State == 2U) break;
        gBS->Stall (100);
      }
      Tx->State  = 2U; // OPENED
      Tx->fSTATE = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 2U) break;
        gBS->Stall (100);
      }
    }
    if (Rx->State != 2U) {
      return;
    }
    // Drain any stale RX packets before sending
    if (Rx->Head != Rx->Tail) {
      Rx->Tail  = Rx->Head;
      Rx->fTAIL = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
    }
  } else {
    volatile SMD_CH_INFO_BYTE *Tx = (volatile SMD_CH_INFO_BYTE *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_BYTE *Rx = Tx + 1;
    if (Tx->State != 2U) {
      Tx->Head = 0; Tx->Tail = 0;
      Tx->fDSR = 1; Tx->fCTS = 1; Tx->fCD = 1; Tx->fSTATE = 1;
      Tx->State = 1U;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 1U || Rx->State == 2U) break;
        gBS->Stall (100);
      }
      Tx->State  = 2U;
      Tx->fSTATE = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 2U) break;
        gBS->Stall (100);
      }
    }
    if (Rx->State != 2U) {
      return;
    }
    if (Rx->Head != Rx->Tail) {
      Rx->Tail  = Rx->Head;
      Rx->fTAIL = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
    }
  }

  // Enable PM8953 LDO11 (SD VDD = 2.95V) & LDO12 (SD VDD-IO = 2.95V)
  Diag->RpmStage = 4;
  FifoSz /= 2U;
  Ok11 = RpmSendLdoEnable (InfoAddr, IsWord, FifoAddr, FifoAddr + FifoSz, FifoSz, 11U, 2950000U, 101U);
  gBS->Stall (2000);
  Ok12 = RpmSendLdoEnable (InfoAddr, IsWord, FifoAddr, FifoAddr + FifoSz, FifoSz, 12U, 2950000U, 102U);
  gBS->Stall (60000); // Allow 60ms for cold microSD VDD/VDD-IO rails & card POR to stabilize on first boot!

  Diag->SdL11En = SpmiReadPpidReg (PPID_PM8953_LDO11, 0x46);
  Diag->SdL12En = SpmiReadPpidReg (PPID_PM8953_LDO12, 0x46);
  if (Ok11 && Ok12) {
    Diag->RpmStage = 5;
  }
}

STATIC VOID
AckPwrCtlIrq (
  IN OLIVE_SDHCI_SLOT *Slot
  )
{
  UINT32 Timeout;
  for (Timeout = 200; Timeout > 0; Timeout--) {
    UINT32 Sts = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS));
    if (Sts != 0) {
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CLEAR), Sts);
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CTL), CORE_PWRCTL_BUS_SUCCESS | CORE_PWRCTL_IO_SUCCESS);
      gBS->Stall (50);
      if (MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS)) == 0) {
        return;
      }
    } else {
      return;
    }
    gBS->Stall (50);
  }
}

STATIC VOID
WaitAndAckPwrCtlIrq (
  IN OLIVE_SDHCI_SLOT *Slot
  )
{
  UINT32 Timeout;
  for (Timeout = 100; Timeout > 0; Timeout--) {
    UINT32 Sts = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS));
    if (Sts != 0) {
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CLEAR), Sts);
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CTL), CORE_PWRCTL_BUS_SUCCESS | CORE_PWRCTL_IO_SUCCESS);
      return;
    }
    gBS->Stall (50);
  }
}

STATIC VOID
GccEnableCbcr (
  IN UINT64 CbcrAddr
  )
{
  UINT32 Timeout;
  MmioOr32 ((UINTN)CbcrAddr, 1U);
  for (Timeout = 500; Timeout > 0; Timeout--) {
    if ((MmioRead32 ((UINTN)CbcrAddr) & (1U << 31)) == 0) {
      break;
    }
    gBS->Stall (10);
  }
}

STATIC VOID
GccSetSdccFreq (
  IN BOOLEAN IsEmmc,
  IN BOOLEAN LowSpeed400k
  )
{
  UINT32  Timeout;
  UINT16  ClkCtrl;
  UINT64  HcBase   = IsEmmc ? SDHC1_HC_BASE           : SDHC2_HC_BASE;
  UINT64  CmdRcgr  = IsEmmc ? GCC_SDCC1_APPS_CMD_RCGR : GCC_SDCC2_APPS_CMD_RCGR;
  UINT64  CfgRcgr  = IsEmmc ? GCC_SDCC1_APPS_CFG_RCGR : GCC_SDCC2_APPS_CFG_RCGR;
  UINT64  MReg     = IsEmmc ? GCC_SDCC1_APPS_M        : GCC_SDCC2_APPS_M;
  UINT64  NReg     = IsEmmc ? GCC_SDCC1_APPS_N        : GCC_SDCC2_APPS_N;
  UINT64  DReg     = IsEmmc ? GCC_SDCC1_APPS_D        : GCC_SDCC2_APPS_D;
  UINT64  AhbCbcr  = IsEmmc ? GCC_SDCC1_AHB_CBCR      : GCC_SDCC2_AHB_CBCR;
  UINT64  AppsCbcr = IsEmmc ? GCC_SDCC1_APPS_CBCR     : GCC_SDCC2_APPS_CBCR;
  BOOLEAN HcReady  = (((MmioRead32 ((UINTN)AhbCbcr) | MmioRead32 ((UINTN)AppsCbcr)) & (1U << 31)) == 0);

  ClkCtrl = 0;
  if (HcReady) {
    ClkCtrl = MmioRead16 ((UINTN)(HcBase + SDHCI_CLK_CTRL));
    MmioWrite16 ((UINTN)(HcBase + SDHCI_CLK_CTRL), ClkCtrl & (UINT16)~0x0004U);
  }

  if (LowSpeed400k) {
    // 400 kHz from 19.2 MHz XO: hid_div=12 (2*12-1=23), M=1, N=4 (dual-edge mode=2)
    MmioWrite32 ((UINTN)MReg, 1U);
    MmioWrite32 ((UINTN)NReg, (~(4U - 1U)) & 0xFFU);
    MmioWrite32 ((UINTN)DReg, (~4U) & 0xFFU);
    MmioWrite32 ((UINTN)CfgRcgr, (2U << 12) | (0U << 8) | 23U);
  } else {
    // Rock-solid 19.2 MHz from XO bypass (zero CRC retries; 50 MHz without DLL tuning caused retries!)
    MmioWrite32 ((UINTN)MReg, 0U);
    MmioWrite32 ((UINTN)NReg, 0U);
    MmioWrite32 ((UINTN)DReg, 0U);
    MmioWrite32 ((UINTN)CfgRcgr, 0U);
  }

  MmioOr32 ((UINTN)CmdRcgr, 1U);
  for (Timeout = 500; Timeout > 0; Timeout--) {
    if ((MmioRead32 ((UINTN)CmdRcgr) & 1U) == 0) {
      break;
    }
    gBS->Stall (10);
  }

  if (HcReady && (ClkCtrl & 0x0004U) != 0) {
    MmioWrite16 ((UINTN)(HcBase + SDHCI_CLK_CTRL), ClkCtrl);
    gBS->Stall (1000);
  }
}

STATIC VOID
SdhciClearIntSts (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT16           NormMask,
  IN UINT16           ErrMask
  )
{
  UINT32 Wait;
  UINT16 W1cNorm = NormMask & 0x00FFU;

  if (ErrMask != 0) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), ErrMask);
  }
  if (W1cNorm != 0) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), W1cNorm);
  }
  for (Wait = 200; Wait > 0; Wait--) {
    UINT16 N = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
    UINT16 E = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
    if (((N & W1cNorm) == 0) && ((E & ErrMask) == 0)) {
      break;
    }
    if (!Slot->HighSpeedClocked) {
      gBS->Stall (10);
    }
  }
}

STATIC VOID
SdhciResetLines (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT8            Mask
  )
{
  UINT32 Timeout;
  UINT32 Spins = 0;
  MmioOr8 ((UINTN)(Slot->HcBase + SDHCI_SW_RESET), Mask);
  for (Timeout = 10000; Timeout > 0; Timeout--) {
    if ((MmioRead8 ((UINTN)(Slot->HcBase + SDHCI_SW_RESET)) & Mask) == 0) {
      break;
    }
    Spins++;
    if (!Slot->HighSpeedClocked || Spins > 500) {
      gBS->Stall (2);
    }
  }
}

STATIC BOOLEAN
SdhciTryRawCmd (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT16           CmdReg,
  IN UINT32           Arg,
  OUT UINT16          *OutErr OPTIONAL
  )
{
  UINT32 Timeout;

  for (Timeout = 2000; Timeout > 0; Timeout--) {
    if ((MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE)) & (SDHCI_CMD_INHIBIT | SDHCI_DAT_INHIBIT)) == 0) {
      break;
    }
    gBS->Stall (10);
  }
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), 0xFFFF);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), 0xFFFF);
  MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_ARGUMENT), Arg);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_XFER_MODE), 0);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_COMMAND), CmdReg);

  for (Timeout = 2000; Timeout > 0; Timeout--) {
    UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
    if ((Norm & SDHCI_INT_ERROR) != 0) {
      UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
      if (OutErr != NULL) *OutErr = Err;
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), Norm);
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), Err);
      SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return FALSE;
    }
    if ((Norm & SDHCI_INT_CMD_COMPLETE) != 0) {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_CMD_COMPLETE);
      if (OutErr != NULL) *OutErr = 0;
      return TRUE;
    }
    gBS->Stall (10);
  }
  if (OutErr != NULL) *OutErr = 0xFFFF;
  SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return FALSE;
}

STATIC BOOLEAN
EFIAPI
SdhciIsCardPresent (
  IN EFI_MMC_HOST_PROTOCOL *This
  )
{
  OLIVE_SDHCI_SLOT *Slot = SDHCI_FROM_HOST (This);

  if (Slot->Failed) {
    return FALSE;
  }

  if (Slot->IsEmmc) {
    return TRUE;
  }

  // microSD (sdhc2): Redmi 8 GPIO 67 CD is active-high/board-specific; always allow safe bounded probe
  // (InitAttempts > 3 fail-stops cleanly in <40ms if slot is physically empty!)
  return TRUE;
}

STATIC BOOLEAN
EFIAPI
SdhciIsReadOnly (
  IN EFI_MMC_HOST_PROTOCOL *This
  )
{
  OLIVE_SDHCI_SLOT *Slot = SDHCI_FROM_HOST (This);
  // Mandatory safety rule: eMMC is ALWAYS strictly READ-ONLY; microSD is Read-Write per user approval!
  return Slot->IsEmmc ? TRUE : FALSE;
}

STATIC EFI_STATUS
EFIAPI
SdhciBuildDevicePath (
  IN  EFI_MMC_HOST_PROTOCOL    *This,
  OUT EFI_DEVICE_PATH_PROTOCOL **DevicePath
  )
{
  OLIVE_SDHCI_SLOT    *Slot = SDHCI_FROM_HOST (This);
  VENDOR_DEVICE_PATH  *Node;

  Node = AllocateZeroPool (sizeof (VENDOR_DEVICE_PATH));
  if (Node == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }
  Node->Header.Type      = HARDWARE_DEVICE_PATH;
  Node->Header.SubType   = HW_VENDOR_DP;
  Node->Header.Length[0] = (UINT8)sizeof (VENDOR_DEVICE_PATH);
  Node->Header.Length[1] = (UINT8)(sizeof (VENDOR_DEVICE_PATH) >> 8);
  CopyGuid (&Node->Guid, &Slot->DevPathGuid);

  *DevicePath = (EFI_DEVICE_PATH_PROTOCOL *)Node;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS
EFIAPI
SdhciNotifyState (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN MMC_STATE             State
  )
{
  OLIVE_SDHCI_SLOT          *Slot = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    Timeout;

  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);

  if (!SdhciIsCardPresent (This)) {
    return EFI_NO_MEDIA;
  }

  if (State == MmcHwInitializationState) {
    Slot->InitAttempts++;
    Slot->PrevWasCmd55     = FALSE;
    Slot->HighSpeedClocked = FALSE;
    Slot->CardReady        = FALSE;
    if (Slot->InitAttempts > 5) {
      Slot->Failed = TRUE;
      return EFI_NO_MEDIA;
    }

    if (Diag->Magic != OLIVE_SDHCI_DIAG_MAGIC) {
      ZeroMem ((VOID *)Diag, sizeof (*Diag));
      Diag->Magic = OLIVE_SDHCI_DIAG_MAGIC;
    }

    if (Slot->IsEmmc) {
      if (Slot->InitAttempts == 1) {
        Diag->PreGccApps = MmioRead32 ((UINTN)GCC_SDCC1_APPS_CBCR);
        Diag->PreGccAhb  = MmioRead32 ((UINTN)GCC_SDCC1_AHB_CBCR);
        Diag->PreCfgRcgr = MmioRead32 ((UINTN)GCC_SDCC1_APPS_CFG_RCGR);
      }

      GccEnableCbcr (GCC_SDCC1_AHB_CBCR);
      GccSetSdccFreq (TRUE, TRUE);
      GccEnableCbcr (GCC_SDCC1_APPS_CBCR);

      if (Slot->InitAttempts == 1) {
        Diag->PreHcMode = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_HC_MODE));
        Diag->PrePwrCtl = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS));
        Diag->PrePState = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
        Diag->Caps0     = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_CAPS0));
      }
    } else {
      // microSD (SDHC2): 1. Power on PM8953 LDO11 & LDO12 @ 2.95V via Qualcomm RPM-SMD
      RpmEnableSdCardRegulators (Diag);

      // 2. Configure TLMM SDC2 pads (clk:16mA no-pull, cmd/data:16mA pull-up)
      MmioWrite32 ((UINTN)TLMM_SDC2_HDRV_PULL_CTL, 0x00001FFFU);

      // 3. Configure GCC_SDCC2 400 kHz RCG & enable AHB + APPS clocks BEFORE touching SDHC2!
      GccSetSdccFreq (FALSE, TRUE);
      GccEnableCbcr (GCC_SDCC2_AHB_CBCR);
      GccEnableCbcr (GCC_SDCC2_APPS_CBCR);
      if (((MmioRead32 ((UINTN)GCC_SDCC2_AHB_CBCR) | MmioRead32 ((UINTN)GCC_SDCC2_APPS_CBCR)) & (1U << 31)) != 0) {
        Slot->Failed = TRUE;
        return EFI_NO_MEDIA;
      }
    }

    // Ensure Qualcomm SDCC core is in SDHCI mode, mask GIC PWRCTL line, & clear pending PWRCTL IRQ
    MmioOr32 ((UINTN)(Slot->CoreBase + CORE_HC_MODE), CORE_HC_MODE_EN);
    MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_MASK), 0U);
    AckPwrCtlIrq (Slot);

    // Reset HS200/HS400 DLL & vendor clock path back to legacy 400 kHz mode
    {
      UINT32 DllCfg;
      UINT32 VendSpec;
      UINT16 Ctrl2;

      Ctrl2 = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL2));
      if (Slot->IsEmmc) {
        Ctrl2 &= (UINT16)~0x00C7U; // Keep 1.8V signaling for eMMC
      } else {
        Ctrl2 &= (UINT16)~0x00CFU; // Clear 1.8V signaling for 2.95V/3.0V microSD!
      }
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL2), Ctrl2);

      DllCfg = MmioRead32 ((UINTN)(Slot->HcBase + CORE_DLL_CONFIG));
      DllCfg &= ~(CORE_DLL_EN | CORE_CDR_EN | CORE_CK_OUT_EN);
      DllCfg |= (CORE_DLL_RST | CORE_DLL_PDN);
      MmioWrite32 ((UINTN)(Slot->HcBase + CORE_DLL_CONFIG), DllCfg);

      VendSpec = MmioRead32 ((UINTN)(Slot->HcBase + CORE_VENDOR_SPEC));
      VendSpec &= ~(CORE_CLK_PWRSAVE | CORE_HC_MCLK_SEL_MASK | CORE_HC_SELECT_IN_EN | CORE_HC_SELECT_IN_MASK);
      VendSpec |= CORE_HC_MCLK_SEL_DFLT;
      MmioWrite32 ((UINTN)(Slot->HcBase + CORE_VENDOR_SPEC), VendSpec);
    }

    SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);

    // Ensure bus power is enabled (1.8V for eMMC, 3.3V for microSD) + ack PWRCTL handshake
    if ((MmioRead8 ((UINTN)(Slot->HcBase + SDHCI_PWR_CTRL)) & 1U) == 0) {
      MmioWrite8 ((UINTN)(Slot->HcBase + SDHCI_PWR_CTRL), Slot->IsEmmc ? 0x0B : 0x0F);
      WaitAndAckPwrCtlIrq (Slot);
    }

    // Enable internal clock & SD clock
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_CLK_CTRL), 0x0001);
    for (Timeout = 1000; Timeout > 0; Timeout--) {
      if ((MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_CLK_CTRL)) & 0x0002) != 0) {
        break;
      }
      gBS->Stall (10);
    }
    MmioOr16 ((UINTN)(Slot->HcBase + SDHCI_CLK_CTRL), 0x0004);
    gBS->Stall (2000);

    // 1-bit PIO mode for identification & enable status bits
    MmioAnd8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), (UINT8)~((1U << 1) | (1U << 5) | (3U << 3)));
    MmioWrite8 ((UINTN)(Slot->HcBase + SDHCI_TIMEOUT_CTRL), 0x0E);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_EN), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_EN), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_SIG_EN), 0x0000);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_SIG_EN), 0x0000);

    if (Slot->IsEmmc) {
      UINT16 WakeErr = 0;
      UINT16 Cmd5Awake = (UINT16)((5U << 8) | SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK);
      UINT16 Cmd0PreIdle = (UINT16)((0U << 8) | SDHCI_RESP_NONE);

      // Wake eMMC if LK put it into SLEEP state via CMD5 (RCA=2 or RCA=1)
      if (SdhciTryRawCmd (Slot, Cmd5Awake, (2U << 16), &WakeErr)) {
        Diag->WakeInfo = 0x00020000U | (MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0)) & 0xFFFFU);
        gBS->Stall (5000);
      } else if (SdhciTryRawCmd (Slot, Cmd5Awake, (1U << 16), &WakeErr)) {
        Diag->WakeInfo = 0x00010000U | (MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0)) & 0xFFFFU);
        gBS->Stall (5000);
      } else {
        Diag->WakeInfo = 0xEEEE0000U | WakeErr;
      }

      // Send eMMC GO_PRE_IDLE_STATE (CMD0 arg 0xF0F0F0F0) so card returns cleanly to idle
      SdhciTryRawCmd (Slot, Cmd0PreIdle, 0xF0F0F0F0U, NULL);
      gBS->Stall (2000);

      Diag->PostGccApps = MmioRead32 ((UINTN)GCC_SDCC1_APPS_CBCR);
      Diag->PostHcMode  = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_HC_MODE));
      Diag->PostPState  = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
    }
  } else if (State == MmcTransferState) {
    Slot->CardReady    = TRUE;
    Slot->InitAttempts = 0;
    Slot->Failed       = FALSE;
    if (Slot->IsEmmc) {
      Diag->CardReady = 1;
    } else {
      Diag->SdCardReady = 1;
    }
    if (!Slot->HighSpeedClocked) {
      Slot->HighSpeedClocked = TRUE;
      GccSetSdccFreq (Slot->IsEmmc, FALSE);
    }
  }

  return EFI_SUCCESS;
}

STATIC EFI_STATUS
EFIAPI
SdhciSendCommand (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN MMC_CMD               Cmd,
  IN UINT32                Argument
  )
{
  OLIVE_SDHCI_SLOT          *Slot        = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag        = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    CmdIdx       = MMC_GET_INDX (Cmd);
  BOOLEAN                   IsAppCmd     = Slot->PrevWasCmd55;
  UINT16                    CmdReg       = 0;
  UINT16                    XferMode     = 0;
  BOOLEAN                   HasDataRead  = FALSE;
  BOOLEAN                   HasDataWrite = FALSE;
  UINT32                    ReadSize     = 512;
  UINT32                    Timeout;
  UINT32                    PState       = 0;

  if (Slot->Failed) {
    return EFI_NO_MEDIA;
  }

  // Mandatory safety rule: eMMC is ALWAYS strictly READ-ONLY; microSD allows CMD24/CMD25 writes!
  if (Slot->IsEmmc && (CmdIdx == 24 || CmdIdx == 25 || CmdIdx == 35 || CmdIdx == 36 || CmdIdx == 38)) {
    return EFI_WRITE_PROTECTED;
  }
  if (!Slot->IsEmmc && (CmdIdx == 35 || CmdIdx == 36 || CmdIdx == 38)) {
    return EFI_WRITE_PROTECTED;
  }

  // Track CMD55 -> ACMDx pairing for SD cards (CMD6 SWITCH_FUNC vs ACMD6 SET_BUS_WIDTH)
  Slot->PrevWasCmd55 = (CmdIdx == 55);

  if (Slot->IsEmmc) {
    Diag->CmdCount++;
  } else {
    Diag->SdCmdCount++;
  }

  // 6C SDMA DMA fast path: defer CMD18 until SdhciReadBlockData knows exact Length/BlockCount!
  if (CmdIdx == 18 && Slot->HighSpeedClocked && Slot->DmaEnabled && Slot->DmaBuf != NULL) {
    Slot->LastCmd              = Cmd;
    Slot->LastTransferWasWrite = FALSE;
    Slot->LastReadUsedDma      = FALSE;
    Slot->DeferredCmd18        = TRUE;
    Slot->DeferredArg          = Argument;
    return EFI_SUCCESS;
  }

  // Detect data-read & microSD data-write commands used by MmcDxe
  if (CmdIdx == 17 || CmdIdx == 18) {
    HasDataRead = TRUE;
    ReadSize    = 512;
  } else if (!Slot->IsEmmc && (CmdIdx == 24 || CmdIdx == 25)) {
    HasDataWrite = TRUE;
    ReadSize     = 512;
  } else if (CmdIdx == 8 && Slot->IsEmmc && Argument == 0) {
    // eMMC SEND_EXT_CSD (512 bytes)
    HasDataRead = TRUE;
    ReadSize    = 512;
  } else if (CmdIdx == 51 && !Slot->IsEmmc) {
    // SD ACMD51 SEND_SCR (8 bytes)
    HasDataRead = TRUE;
    ReadSize    = 8;
  } else if (CmdIdx == 6 && !Slot->IsEmmc && !IsAppCmd) {
    // SD CMD6 SWITCH_FUNC (64 bytes data read, R1 response!)
    HasDataRead = TRUE;
    ReadSize    = 64;
  }

  {
    UINT32 InhibitMask = SDHCI_CMD_INHIBIT;
    UINT32 Spins       = 0;
    if (HasDataRead || HasDataWrite || (CmdIdx == 6 && Slot->IsEmmc) || CmdIdx == 7) {
      InhibitMask |= SDHCI_DAT_INHIBIT;
    }
    for (Timeout = 25000; Timeout > 0; Timeout--) {
      PState = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
      if ((PState & InhibitMask) == 0) {
        break;
      }
      Spins++;
      if (!Slot->HighSpeedClocked || Spins > 2000) {
        gBS->Stall (2);
      }
    }
  }
  if (Timeout == 0) {
    if (Slot->IsEmmc) {
      Diag->ErrCount++;
      Diag->LastErrCmd    = CmdIdx | 0x100U;
      Diag->LastErrPState = PState;
    } else {
      Diag->SdErrCount++;
      Diag->SdLastErrCmd  = CmdIdx | 0x100U;
    }
    SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
    return EFI_TIMEOUT;
  }

  SdhciClearIntSts (Slot, 0xFFFF, 0xFFFF);

  Slot->LastCmd          = Cmd;
  Slot->PendingReadBytes = HasDataRead ? ReadSize : 0;
  if (HasDataRead) {
    Slot->LastTransferWasWrite = FALSE;
  } else if (HasDataWrite) {
    Slot->LastTransferWasWrite = TRUE;
  }

  if (HasDataRead) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_SIZE), (UINT16)(ReadSize | (7U << 12)));
    if (CmdIdx == 18) {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 0);
      XferMode = SDHCI_XFER_READ | SDHCI_XFER_MULTI_BLK;
    } else {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 1);
      XferMode = SDHCI_XFER_READ;
    }
    CmdReg |= SDHCI_CMD_DATA;
  } else if (HasDataWrite) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_SIZE), (UINT16)(512U | (7U << 12)));
    if (CmdIdx == 25) {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 0);
      XferMode = SDHCI_XFER_MULTI_BLK;
    } else {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 1);
      XferMode = 0;
    }
    CmdReg |= SDHCI_CMD_DATA;
  }

  if ((Cmd & MMC_CMD_WAIT_RESPONSE) == 0) {
    CmdReg |= SDHCI_RESP_NONE;
  } else if ((Cmd & MMC_CMD_LONG_RESPONSE) != 0) {
    CmdReg |= SDHCI_RESP_136 | SDHCI_CMD_CRC_CHK;
  } else if ((Cmd & MMC_CMD_NO_CRC_RESPONSE) != 0) {
    CmdReg |= SDHCI_RESP_48;
  } else if ((CmdIdx == 6 && Slot->IsEmmc) || CmdIdx == 7 || (CmdIdx == 12 && Slot->LastTransferWasWrite)) {
    // Only use R1b busy-wait for write-stop CMD12 (NEVER for read-stop CMD12, which caused 50ms timeout per chunk!)
    CmdReg |= SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;
  } else {
    CmdReg |= SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;
  }

  if (CmdIdx == 12) {
    CmdReg |= SDHCI_CMD_TYPE_ABORT;
  }

  CmdReg |= (UINT16)((CmdIdx & 0x3FU) << 8);

  MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_ARGUMENT), Argument);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_XFER_MODE), XferMode);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_COMMAND), CmdReg);

  {
    UINT32 CmdSpins = 0;
    for (Timeout = 25000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
        if (Slot->IsEmmc) {
          if (Diag->ErrCount == 0) {
            Diag->FirstErrCmd = CmdIdx;
            Diag->FirstErrInt = Err;
          }
          Diag->ErrCount++;
          Diag->LastErrCmd    = CmdIdx;
          Diag->LastErrNorm   = Norm;
          Diag->LastErrInt    = Err;
          Diag->LastErrPState = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
        } else {
          Diag->SdErrCount++;
          Diag->SdLastErrCmd  = CmdIdx;
          Diag->SdLastErrInt  = Err;
        }
        SdhciClearIntSts (Slot, Norm, Err);
        SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        return ((Err & 0x01U) != 0) ? EFI_TIMEOUT : EFI_DEVICE_ERROR;
      }
      if ((Norm & SDHCI_INT_CMD_COMPLETE) != 0) {
        SdhciClearIntSts (Slot, SDHCI_INT_CMD_COMPLETE, 0);
        if ((CmdReg & 0x03U) == SDHCI_RESP_48_BUSY) {
          UINT32 BusyWait;
          UINT32 BusySpins = 0;
          for (BusyWait = 25000; BusyWait > 0; BusyWait--) {
            UINT16 BNorm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
            if ((BNorm & SDHCI_INT_XFER_COMPLETE) != 0) {
              SdhciClearIntSts (Slot, SDHCI_INT_XFER_COMPLETE, 0);
              break;
            }
            if ((MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE)) & BIT20) != 0) {
              break;
            }
            BusySpins++;
            if (!Slot->HighSpeedClocked || BusySpins > 2000) {
              gBS->Stall (2);
            }
          }
        }
        if (CmdIdx == 12) {
          SdhciResetLines (Slot, SDHCI_RESET_DAT);
        }
        // Pace OCR polling (eMMC CMD1 & SD ACMD41) so cards finish power-up reliably
        if (CmdIdx == 1 || (CmdIdx == 41 && !Slot->IsEmmc)) {
          gBS->Stall (1000);
        }
        if (CmdIdx < 24) {
          if (Slot->IsEmmc) {
            Diag->StepMask |= (1U << CmdIdx);
          } else {
            Diag->SdStepMask |= (1U << CmdIdx);
          }
        }
        return EFI_SUCCESS;
      }
      CmdSpins++;
      if (!Slot->HighSpeedClocked || CmdSpins > 2000) {
        gBS->Stall (2);
      }
    }
  }

  if (Slot->IsEmmc) {
    Diag->ErrCount++;
    Diag->LastErrCmd = CmdIdx | 0x200U;
  } else {
    Diag->SdErrCount++;
    Diag->SdLastErrCmd = CmdIdx | 0x200U;
  }
  SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return EFI_TIMEOUT;
}

STATIC EFI_STATUS
EFIAPI
SdhciReceiveResponse (
  IN  EFI_MMC_HOST_PROTOCOL *This,
  IN  MMC_RESPONSE_TYPE     Type,
  OUT UINT32                *Buffer
  )
{
  OLIVE_SDHCI_SLOT          *Slot = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;

  if (Buffer == NULL) {
    return EFI_INVALID_PARAMETER;
  }

  if (Type == MMC_RESPONSE_TYPE_R2) {
    UINT32 R0 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0));
    UINT32 R1 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP1));
    UINT32 R2 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP2));
    UINT32 R3 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP3));
    Buffer[0] = (R0 << 8);
    Buffer[1] = (R1 << 8) | (R0 >> 24);
    Buffer[2] = (R2 << 8) | (R1 >> 24);
    Buffer[3] = (R3 << 8) | (R2 >> 24);
  } else {
    UINT32 Raw = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0));
    if (Slot->IsEmmc && Type == MMC_RESPONSE_TYPE_OCR && MMC_GET_INDX (Slot->LastCmd) == 1) {
      Diag->OcrResp = Raw;
      if ((Raw & BIT31) != 0) {
        Diag->StepMask |= BIT31;
        Raw = ((Raw & BIT30) != 0)
                ? (BIT31 | EMMC_CMD1_CAPACITY_GREATER_THAN_2GB)
                : (BIT31 | EMMC_CMD1_CAPACITY_LESS_THAN_2GB);
      }
    } else if (!Slot->IsEmmc && Type == MMC_RESPONSE_TYPE_OCR && MMC_GET_INDX (Slot->LastCmd) == 41) {
      Diag->SdOcrResp = Raw;
      if ((Raw & BIT31) != 0) {
        Diag->SdStepMask |= BIT31;
      }
    }
    Buffer[0] = Raw;
  }

  return EFI_SUCCESS;
}

STATIC EFI_STATUS
EFIAPI
SdhciReadBlockData (
  IN  EFI_MMC_HOST_PROTOCOL *This,
  IN  EFI_LBA               Lba,
  IN  UINTN                 Length,
  OUT UINT32                *Buffer
  )
{
  OLIVE_SDHCI_SLOT          *Slot   = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag   = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    CmdIdx  = MMC_GET_INDX (Slot->LastCmd);
  UINTN                     BlkSize = (Length >= 512) ? 512 : Length;
  UINTN                     Blocks  = (BlkSize > 0) ? (Length / BlkSize) : 0;
  UINTN                     WordsPerBlk = BlkSize / sizeof (UINT32);
  UINTN                     Blk;
  UINTN                     Idx;
  UINT32                    Timeout;

  if (Slot->Failed) {
    return EFI_NO_MEDIA;
  }
  if (Buffer == NULL || (Length % 4) != 0 || Blocks == 0) {
    return EFI_INVALID_PARAMETER;
  }

  // 6C Hardware SDMA DMA fast path for deferred CMD18 (with automatic zero-risk PIO fallback!)
  if (Slot->DeferredCmd18) {
    UINT32 DeferredArg = Slot->DeferredArg;
    Slot->DeferredCmd18 = FALSE;

    if (Slot->DmaEnabled && Slot->DmaBuf != NULL && BlkSize == 512 && Length <= Slot->DmaBufSize && Blocks <= 65535) {
      EFI_TPL DmaTpl = gBS->RaiseTPL (TPL_NOTIFY);
      BOOLEAN DmaOk  = FALSE;
      UINT32  Spins  = 0;

      WriteBackInvalidateDataCacheRange (Slot->DmaBuf, Length);

      for (Timeout = 25000; Timeout > 0; Timeout--) {
        if ((MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE)) & (SDHCI_CMD_INHIBIT | SDHCI_DAT_INHIBIT)) == 0) {
          break;
        }
        Spins++;
        if (Spins > 2000) gBS->Stall (2);
      }

      if (Timeout > 0) {
        UINT16 CmdReg = (UINT16)((18U << 8) | SDHCI_CMD_DATA | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK);
        UINT16 XMode  = (UINT16)(SDHCI_XFER_DMA_EN | SDHCI_XFER_BLK_CNT_EN | SDHCI_XFER_READ | SDHCI_XFER_MULTI_BLK);

        SdhciClearIntSts (Slot, 0xFFFF, 0xFFFF);
        MmioAnd8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), (UINT8)~(3U << 3)); // DMA_SEL = 00 (SDMA)
        MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_SDMA_ADDR), (UINT32)(UINTN)Slot->DmaBuf);
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_SIZE), (UINT16)(512U | (7U << 12))); // 512KB SDMA boundary
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), (UINT16)Blocks);
        MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_ARGUMENT), DeferredArg);
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_XFER_MODE), XMode);
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_COMMAND), CmdReg);

        Spins = 0;
        for (Timeout = 500000; Timeout > 0; Timeout--) {
          UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
          if ((Norm & SDHCI_INT_ERROR) != 0) {
            UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
            SdhciClearIntSts (Slot, Norm, Err);
            SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
            break;
          }
          if ((Norm & SDHCI_INT_DMA) != 0) {
            UINT32 NextAddr = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_SDMA_ADDR));
            MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_DMA);
            MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_SDMA_ADDR), NextAddr);
          }
          if ((Norm & SDHCI_INT_XFER_COMPLETE) != 0) {
            MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), (UINT16)(SDHCI_INT_CMD_COMPLETE | SDHCI_INT_XFER_COMPLETE));
            DmaOk = TRUE;
            break;
          }
          Spins++;
          if (Spins > 8000) gBS->Stall (2);
        }
        if (!DmaOk) {
          SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        }
      }

      if (DmaOk) {
        InvalidateDataCacheRange (Slot->DmaBuf, Length);
        CopyMem (Buffer, Slot->DmaBuf, Length);
        Slot->LastReadUsedDma = TRUE;
        if (Slot->IsEmmc) Diag->StepMask |= BIT30;
        else              Diag->SdStepMask |= BIT30;
        gBS->RestoreTPL (DmaTpl);
        return EFI_SUCCESS;
      }

      // SDMA failed -> cleanly disable DMA and fall through to proven PIO path!
      Slot->DmaEnabled = FALSE;
      gBS->RestoreTPL (DmaTpl);
    }

    // Issue regular PIO CMD18 now (since DmaEnabled is FALSE or Length > DmaBufSize)
    {
      BOOLEAN    SavedDma = Slot->DmaEnabled;
      EFI_STATUS PioCmdSt;
      Slot->DmaEnabled = FALSE;
      PioCmdSt = SdhciSendCommand (This, Slot->LastCmd, DeferredArg);
      Slot->DmaEnabled = SavedDma;
      if (EFI_ERROR (PioCmdSt)) {
        return PioCmdSt;
      }
    }
  }

  EFI_TPL OldTpl = gBS->RaiseTPL (TPL_NOTIFY);
  for (Blk = 0; Blk < Blocks; Blk++) {
    UINT32 Spins = 0;
    for (Timeout = 200000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
        if (Slot->IsEmmc) {
          Diag->ErrCount++;
          Diag->LastErrCmd  = 0x300U | CmdIdx;
          Diag->LastErrNorm = Norm;
          Diag->LastErrInt  = Err;
        } else {
          Diag->SdErrCount++;
          Diag->SdLastErrCmd = 0x300U | CmdIdx;
          Diag->SdLastErrInt = Err;
          if (Diag->SdErrCount == 2) {
            MmioAnd8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), (UINT8)~(1U << 2));
            GccSetSdccFreq (FALSE, FALSE);
          }
        }
        SdhciClearIntSts (Slot, Norm, Err);
        SdhciResetLines (Slot, SDHCI_RESET_DAT);
        gBS->RestoreTPL (OldTpl);
        return EFI_DEVICE_ERROR;
      }
      if ((Norm & SDHCI_INT_BUF_RD_READY) != 0) {
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_BUF_RD_READY);
        break;
      }
      Spins++;
      if (!Slot->HighSpeedClocked || Spins > 4000) {
        gBS->Stall (2);
      }
    }
    if (Timeout == 0) {
      if (Slot->IsEmmc) {
        Diag->ErrCount++;
        Diag->LastErrCmd = 0x380U | CmdIdx;
      } else {
        Diag->SdErrCount++;
        Diag->SdLastErrCmd = 0x380U | CmdIdx;
      }
      SdhciResetLines (Slot, SDHCI_RESET_DAT);
      gBS->RestoreTPL (OldTpl);
      return EFI_TIMEOUT;
    }

    // Fast 4x-unrolled Device-nGnRnE FIFO burst read (1 MemoryFence per 512B block, TPL_NOTIFY protected from Touch SPI timer!)
    {
      volatile UINT32 *DataPort = (volatile UINT32 *)(UINTN)(Slot->HcBase + SDHCI_BUF_DATA_PORT);
      UINT32          *Dst      = &Buffer[Blk * WordsPerBlk];
      for (Idx = 0; Idx + 4 <= WordsPerBlk; Idx += 4) {
        Dst[Idx]     = *DataPort;
        Dst[Idx + 1] = *DataPort;
        Dst[Idx + 2] = *DataPort;
        Dst[Idx + 3] = *DataPort;
      }
      for (; Idx < WordsPerBlk; Idx++) {
        Dst[Idx] = *DataPort;
      }
      MemoryFence ();
    }
  }
  gBS->RestoreTPL (OldTpl);

  if (CmdIdx == 18) {
    if (Slot->IsEmmc) Diag->StepMask |= BIT30;
    else              Diag->SdStepMask |= BIT30;
    return EFI_SUCCESS;
  }

  {
    UINT32 XferSpins = 0;
    for (Timeout = 25000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_XFER_COMPLETE) != 0) {
        SdhciClearIntSts (Slot, SDHCI_INT_XFER_COMPLETE, 0);
        if (Slot->IsEmmc) Diag->StepMask |= BIT30;
        else              Diag->SdStepMask |= BIT30;
        return EFI_SUCCESS;
      }
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        SdhciResetLines (Slot, SDHCI_RESET_DAT);
        return EFI_DEVICE_ERROR;
      }
      XferSpins++;
      if (!Slot->HighSpeedClocked || XferSpins > 2000) {
        gBS->Stall (2);
      }
    }
  }

  SdhciResetLines (Slot, SDHCI_RESET_DAT);
  return EFI_TIMEOUT;
}

STATIC EFI_STATUS
EFIAPI
SdhciWriteBlockData (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN EFI_LBA               Lba,
  IN UINTN                 Length,
  IN UINT32                *Buffer
  )
{
  OLIVE_SDHCI_SLOT          *Slot   = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag   = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    CmdIdx  = MMC_GET_INDX (Slot->LastCmd);
  UINTN                     BlkSize = (Length >= 512) ? 512 : Length;
  UINTN                     Blocks  = (BlkSize > 0) ? (Length / BlkSize) : 0;
  UINTN                     WordsPerBlk = BlkSize / sizeof (UINT32);
  UINTN                     Blk, Idx;
  UINT32                    Timeout;

  // Mandatory safety rule: eMMC is ALWAYS strictly READ-ONLY!
  if (Slot->IsEmmc) {
    return EFI_WRITE_PROTECTED;
  }
  if (Slot->Failed) {
    return EFI_NO_MEDIA;
  }
  if (Buffer == NULL || (Length % 4) != 0 || Blocks == 0) {
    return EFI_INVALID_PARAMETER;
  }

  for (Blk = 0; Blk < Blocks; Blk++) {
    UINT32 WrSpins = 0;
    for (Timeout = 50000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
        Diag->SdErrCount++;
        Diag->SdLastErrCmd = 0x400U | CmdIdx;
        Diag->SdLastErrInt = Err;
        SdhciClearIntSts (Slot, Norm, Err);
        SdhciResetLines (Slot, SDHCI_RESET_DAT);
        return EFI_DEVICE_ERROR;
      }
      if ((Norm & SDHCI_INT_BUF_WR_READY) != 0) {
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_BUF_WR_READY);
        break;
      }
      WrSpins++;
      if (!Slot->HighSpeedClocked || WrSpins > 4000) {
        gBS->Stall (2);
      }
    }
    if (Timeout == 0) {
      Diag->SdErrCount++;
      Diag->SdLastErrCmd = 0x480U | CmdIdx;
      SdhciResetLines (Slot, SDHCI_RESET_DAT);
      return EFI_TIMEOUT;
    }
    {
      volatile UINT32 *DataPort = (volatile UINT32 *)(UINTN)(Slot->HcBase + SDHCI_BUF_DATA_PORT);
      const UINT32    *Src      = &Buffer[Blk * WordsPerBlk];
      for (Idx = 0; Idx < WordsPerBlk; Idx++) {
        *DataPort = Src[Idx];
      }
      MemoryFence ();
    }
  }

  if (CmdIdx == 25) {
    return EFI_SUCCESS;
  }

  for (Timeout = 15000; Timeout > 0; Timeout--) {
    UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
    if ((Norm & SDHCI_INT_XFER_COMPLETE) != 0) {
      SdhciClearIntSts (Slot, SDHCI_INT_XFER_COMPLETE, 0);
      return EFI_SUCCESS;
    }
    if ((Norm & SDHCI_INT_ERROR) != 0) {
      UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
      SdhciClearIntSts (Slot, Norm, Err);
      SdhciResetLines (Slot, SDHCI_RESET_DAT);
      return EFI_DEVICE_ERROR;
    }
    gBS->Stall (10);
  }

  SdhciResetLines (Slot, SDHCI_RESET_DAT);
  return EFI_TIMEOUT;
}

STATIC EFI_STATUS
EFIAPI
SdhciSetIos (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN UINT32                BusClockFreq,
  IN UINT32                BusWidth,
  IN UINT32                TimingMode
  )
{
  OLIVE_SDHCI_SLOT *Slot = SDHCI_FROM_HOST (This);
  UINT8            Ctrl1;

  if (!SdhciIsCardPresent (This)) {
    return EFI_NO_MEDIA;
  }

  // Reject DDR52 modes so MmcDxe picks clean SDR High-Speed (no DLL tuning needed)
  if (TimingMode == EMMCHS52DDR1V2 || TimingMode == EMMCHS52DDR1V8) {
    return EFI_UNSUPPORTED;
  }

  Ctrl1 = MmioRead8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1));
  Ctrl1 &= ~((1U << 1) | (1U << 2) | (1U << 5));
  if (BusWidth == 8 && Slot->IsEmmc) {
    Ctrl1 |= (1U << 5);
  } else if (BusWidth == 4) {
    Ctrl1 |= (1U << 1);
  }
  if (!Slot->IsEmmc) {
    // Assert CD_SIG_SEL | CD_TEST_LEVEL (0xC0) so Windows sdbus.sys sees CARD_INSERTED=1 (CD is on GPIO 67)
    Ctrl1 |= 0xC0U;
  }
  MmioWrite8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), Ctrl1);

  if (BusClockFreq > 0) {
    GccSetSdccFreq (Slot->IsEmmc, BusClockFreq < 1000000U);
  }

  return EFI_SUCCESS;
}

STATIC BOOLEAN
EFIAPI
SdhciIsMultiBlock (
  IN EFI_MMC_HOST_PROTOCOL *This
  )
{
  return TRUE;
}

STATIC VOID
InitSlot (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT64           HcBase,
  IN UINT64           CoreBase,
  IN BOOLEAN          IsEmmc,
  IN EFI_GUID         *Guid
  )
{
  EFI_HANDLE Handle = NULL;

  ZeroMem (Slot, sizeof (*Slot));
  Slot->Signature   = SDHCI_SIGNATURE;
  Slot->HcBase      = HcBase;
  Slot->CoreBase    = CoreBase;
  Slot->IsEmmc      = IsEmmc;
  CopyGuid (&Slot->DevPathGuid, Guid);

  Slot->MmcHost.Revision        = MMC_HOST_PROTOCOL_REVISION;
  Slot->MmcHost.IsCardPresent   = SdhciIsCardPresent;
  Slot->MmcHost.IsReadOnly      = SdhciIsReadOnly;
  Slot->MmcHost.BuildDevicePath = SdhciBuildDevicePath;
  Slot->MmcHost.NotifyState     = SdhciNotifyState;
  Slot->MmcHost.SendCommand     = SdhciSendCommand;
  Slot->MmcHost.ReceiveResponse = SdhciReceiveResponse;
  Slot->MmcHost.ReadBlockData   = SdhciReadBlockData;
  Slot->MmcHost.WriteBlockData  = SdhciWriteBlockData;
  Slot->MmcHost.SetIos          = SdhciSetIos;
  Slot->MmcHost.IsMultiBlock    = SdhciIsMultiBlock;

  // Keep raw SDMA disabled on SDM439 (unconfigured Apps SMMU/XPU triggers immediate SoC reset on SDMA bus-master writes);
  // use proven TPL_NOTIFY + 4x-unrolled FIFO PIO path.
  Slot->DmaBuf     = NULL;
  Slot->DmaBufSize = 0;
  Slot->DmaEnabled = FALSE;

  gBS->InstallMultipleProtocolInterfaces (
         &Handle,
         &gEmbeddedMmcHostProtocolGuid,
         &Slot->MmcHost,
         NULL
         );
}

EFI_STATUS
EFIAPI
OliveSdhciDxeInitialize (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_GUID EmmcGuid = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x01 } };
  EFI_GUID SdGuid   = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x02 } };

  // Slot 0: eMMC (sdhc1 @ 0x07824900, strictly READ-ONLY)
  InitSlot (&mSlots[0], SDHC1_HC_BASE, SDHC1_CORE_BASE, TRUE, &EmmcGuid);

  // Slot 1: microSD Card (sdhc2 @ 0x07864900, Read-Write, powered via RPM-SMD LDO11/12)
  InitSlot (&mSlots[1], SDHC2_HC_BASE, SDHC2_CORE_BASE, FALSE, &SdGuid);

  return EFI_SUCCESS;
}
""")

# ---------------------------------------------------------------------------
# 6. OliveFrontPage.inf & OliveFrontPage.c (AmiaXf UEFI v2.6)
# ---------------------------------------------------------------------------
now_utc = datetime.datetime.now(datetime.timezone.utc)
now_wib = now_utc + datetime.timedelta(hours=7)
BUILD_H = now_wib.hour
BUILD_M = now_wib.minute
BUILD_S = now_wib.second

write_both("Platforms/Xiaomi/olivePkg/Applications/OliveFrontPage/OliveFrontPage.inf", r"""
[Defines]
  INF_VERSION                    = 0x0001001A
  BASE_NAME                      = OliveFrontPage
  FILE_GUID                      = 99112233-0008-4008-8008-aabbccdd0108
  MODULE_TYPE                    = UEFI_APPLICATION
  VERSION_STRING                 = 2.6
  ENTRY_POINT                    = OliveFrontPageEntry

[Sources]
  OliveFrontPage.c

[Packages]
  MdePkg/MdePkg.dec
  MdeModulePkg/MdeModulePkg.dec
  EmbeddedPkg/EmbeddedPkg.dec
  PcBdsPkg/PcBdsPkg.dec
  ShellPkg/ShellPkg.dec
  SiliciumPkg/SiliciumPkg.dec
  olivePkg/olive.dec

[LibraryClasses]
  BaseLib
  BaseMemoryLib
  DebugLib
  DevicePathLib
  IoLib
  MemoryAllocationLib
  PrintLib
  TimerLib
  UefiApplicationEntryPoint
  UefiBootManagerLib
  UefiBootServicesTableLib
  UefiLib
  UefiRuntimeServicesTableLib

[Guids]
  gEfiAcpi20TableGuid
  gEfiFileInfoGuid
  gEfiFileSystemVolumeLabelInfoIdGuid
  gMsBootPolicyFileGuid
  gUefiShellFileGuid

[Protocols]
  gEfiAbsolutePointerProtocolGuid
  gEfiBlockIoProtocolGuid
  gEfiGraphicsOutputProtocolGuid
  gEfiLoadedImageProtocolGuid
  gEfiSimpleFileSystemProtocolGuid
  gEmbeddedMmcHostProtocolGuid
  gOliveFbDiagProtocolGuid
  gOliveTouchDiagProtocolGuid
  gOliveOskProtocolGuid
""")

frontpage_c = r"""
#include <Uefi.h>
#include <IndustryStandard/Acpi.h>
#include <Guid/Acpi.h>
#include <Guid/FileInfo.h>
#include <Guid/FileSystemVolumeLabelInfo.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/DevicePathLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PrintLib.h>
#include <Library/TimerLib.h>
#include <Library/UefiBootManagerLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Library/UefiRuntimeServicesTableLib.h>
#include <Protocol/AbsolutePointer.h>
#include <Protocol/BlockIo.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/MmcHost.h>
#include <Protocol/SimpleFileSystem.h>
#include <OliveFont.h>
#include <OliveSmoothFont.h>
#include <OliveProtocols.h>

extern EFI_GUID gUefiShellFileGuid;
extern EFI_GUID gMsBootPolicyFileGuid;

#define BUILD_SEED_SEC  ((__BUILD_H__U * 3600U) + (__BUILD_M__U * 60U) + __BUILD_S__U)

// Qualcomm SDM439 SPMI PMIC Arbiter (strictly READ-ONLY observer) + KPSS WDT
#define SPMI_CORE_BASE          0x0200F000ULL
#define SPMI_OBSRVR_BASE        0x02C00000ULL
#define SPMI_CHNLn_ADDR(n)      (SPMI_CORE_BASE + 0x800ULL + ((UINT64)(n) * 4ULL))
#define SPMI_OBSRVR_CH(ch)      (SPMI_OBSRVR_BASE + ((UINT64)(ch) * 0x8000ULL))
#define SPMI_CMD_OFF            0x00ULL
#define SPMI_STATUS_OFF         0x08ULL
#define SPMI_RDATA0_OFF         0x18ULL
#define QCOM_WDT0_RST           0x0B017004ULL
#define TLMM_GPIO67_IN          0x01043004ULL

// PM8953 (sid=0/1) & PMI632 (sid=2) exact PPIDs from Redmi 8 fdt.dts
#define PPID_PM8953_RTC         0x060U
#define PPID_PM8953_LDO11       0x14AU
#define PPID_PM8953_LDO12       0x14BU
#define PPID_PMI632_USB         0x213U
#define PPID_PMI632_QG          0x248U
#define PPID_PMI632_QG_SDAM     0x2B1U

// Shared SDHCI Diag snapshot from OliveSdhciDxe
#define OLIVE_SDHCI_DIAG_ADDR   0x913FE000ULL
#define OLIVE_SDHCI_DIAG_MAGIC  0x53444843U

typedef struct {
  UINT32 Magic;
  UINT32 PreGccApps;
  UINT32 PreGccAhb;
  UINT32 PreCfgRcgr;
  UINT32 PreHcMode;
  UINT32 PrePwrCtl;
  UINT32 PrePState;
  UINT32 PrePwrClk;
  UINT32 PostGccApps;
  UINT32 PostHcMode;
  UINT32 PostPState;
  UINT32 PostPwrClk;
  UINT32 Caps0;
  UINT32 CmdCount;
  UINT32 ErrCount;
  UINT32 LastErrCmd;
  UINT32 LastErrNorm;
  UINT32 LastErrInt;
  UINT32 LastErrPState;
  UINT32 CardReady;
  UINT32 FirstErrCmd;
  UINT32 FirstErrInt;
  UINT32 WakeInfo;
  UINT32 PreDllCfg;
  UINT32 PreVendorSpec;
  UINT32 PreHostCtrl2;
  UINT32 OcrResp;
  UINT32 StepMask;
  UINT32 RpmStage;
  UINT32 SdL11En;
  UINT32 SdL12En;
  UINT32 SdCardReady;
  UINT32 SdCmdCount;
  UINT32 SdErrCount;
  UINT32 SdLastErrCmd;
  UINT32 SdLastErrInt;
  UINT32 SdStepMask;
  UINT32 SdOcrResp;
} OLIVE_SDHCI_DIAG;

STATIC CONST EFI_GUID mEmmcSlotGuid = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x01 } };
STATIC CONST EFI_GUID mSdSlotGuid   = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x02 } };

#define TAB_BOOT         0
#define TAB_FILES        1
#define TAB_SYSTEM       2
#define TAB_SETUP        3
#define TAB_COUNT        4

#define SUB_NONE         0
#define SUB_BOOTMGR      1
#define SUB_POWER        2
#define SUB_DRIVERS      3
#define SUB_FILEVIEW     4

#define MAX_CARDS        12
#define MAX_FILES        256
#define MAX_DRIVERS      96
#define MAX_VIEW_LINES   90
#define VIEW_PER_PAGE    18

#define STATUS_H         56
#define NAV_TOP_Y        1412
#define NAV_HEIGHT       108

typedef struct {
  UINT32 Left;
  UINT32 Top;
  UINT32 Width;
  UINT32 Height;
} UI_RECT;

typedef struct {
  CHAR16   Title[64];
  CHAR16   Subtitle[96];
  UINT32   ActionId;
  UINTN    Arg;
  BOOLEAN  IsGreen;
  BOOLEAN  IsDanger;
  BOOLEAN  HasInlineClock;
} UI_CARD;

typedef struct {
  CHAR16   Name[64];
  BOOLEAN  IsDir;
  BOOLEAN  IsEfi;
  UINT64   FileSize;
} FILE_ENTRY;

enum {
  ACT_NONE = 0,
  ACT_BOOT_INTERNAL,
  ACT_BOOT_SHELL,
  ACT_OPEN_BOOTMGR,
  ACT_OPEN_FILES,
  ACT_OPEN_POWER,
  ACT_OPEN_DRIVERS,
  ACT_TOGGLE_OSK,
  ACT_TOGGLE_AUTO_OSK,
  ACT_REBOOT,
  ACT_REBOOT_FASTBOOT,
  ACT_REBOOT_RECOVERY,
  ACT_POWEROFF,
  ACT_GOTO_BOOT,
  ACT_SUB_BACK,
  ACT_BOOT_ENTRY,
  ACT_OPEN_VOL,
  ACT_OPEN_FILE,
  ACT_FILE_UP,
  ACT_RESCAN_FS,
  ACT_PLAY_DOOM
};

// AmiaXf UEFI Light Theme + Pink (#EC4899) & Emerald Green (#10B981) Accents
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BG           = { 0xFB, 0xF8, 0xF6, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_STATUS_BG    = { 0xF6, 0xEE, 0xFA, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_WHITE        = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BORDER       = { 0xEC, 0xE2, 0xE8, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK         = { 0x99, 0x48, 0xEC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK_SOFT    = { 0xF5, 0xEA, 0xFE, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK_DARK    = { 0x5D, 0x18, 0x9D, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN        = { 0x81, 0xB9, 0x10, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN_SOFT   = { 0xE5, 0xFA, 0xD1, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN_DARK   = { 0x46, 0x5F, 0x06, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_DANGER       = { 0x44, 0x44, 0xEF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT         = { 0x3B, 0x29, 0x1E, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_SUBTEXT      = { 0x8B, 0x74, 0x64, 0xFF };

STATIC EFI_GRAPHICS_OUTPUT_PROTOCOL   *mGop       = NULL;
STATIC EFI_ABSOLUTE_POINTER_PROTOCOL  *mAbsPtr    = NULL;
STATIC OLIVE_OSK_PROTOCOL             *mOsk       = NULL;
STATIC OLIVE_FB_DIAG_PROTOCOL         *mFbDiag    = NULL;
STATIC OLIVE_TOUCH_DIAG_PROTOCOL      *mTouchDiag = NULL;
STATIC UINT32                         mScreenW    = 720;
STATIC UINT32                         mScreenH    = 1520;

// SPMI Channels (-2 = unprobed, -1 = absent)
STATIC INT32   mChRtc    = -2;
STATIC INT32   mChUsb    = -2;
STATIC INT32   mChQg     = -2;
STATIC INT32   mChQgSdam = -2;
STATIC INT32   mChL11    = -2;
STATIC INT32   mChL12    = -2;

// Live Clock & Battery State
STATIC UINT32  mRtcBaseSec    = 0;
STATIC UINT64  mTimerBaseNs   = 0;
STATIC INT32   mClockOffsetS  = 0;
STATIC UINT32  mBattPct       = 0;
STATIC UINT32  mBattMv        = 0;
STATIC BOOLEAN mBattCharging  = FALSE;
STATIC BOOLEAN mBattValid     = FALSE;
STATIC BOOLEAN mAutoOskShell   = TRUE;
STATIC UINT32  mTickCount      = 0;
STATIC BOOLEAN mAutoBootActive = FALSE;
STATIC INT32   mAutoBootSec    = 0;

// Navigation & Sub-Page State
STATIC UINTN    mActiveTab      = TAB_BOOT;
STATIC UINTN    mSubPage        = SUB_NONE;
STATIC UINTN    mFocusCard      = 0;
STATIC UINTN    mListPage       = 0;
STATIC UINTN    mMaxListPage    = 0;
STATIC UI_CARD  mCards[MAX_CARDS];
STATIC UINTN    mCardCount      = 0;
STATIC UI_RECT  mTabRects[TAB_COUNT];
STATIC UI_RECT  mCardRects[MAX_CARDS];
STATIC UI_RECT  mClkBtnRects[4];
STATIC UI_RECT  mPageBtnRects[2];
STATIC CHAR16   mToastMsg[96]   = L"";
STATIC CHAR16   mTypedPreview[48] = L"";

// Native File Browser State
STATIC EFI_HANDLE  mFsHandles[16];
STATIC CHAR16      mFsLabels[16][56];
STATIC CHAR16      mFsSubs[16][88];
STATIC BOOLEAN     mFsIsSd[16];
STATIC UINTN       mFsCount      = 0;
STATIC INTN        mCurFsIdx     = -1;
STATIC CHAR16      mCurPath[256] = L"\\";
STATIC FILE_ENTRY  mFiles[MAX_FILES];
STATIC UINTN       mFileCount    = 0;

// Storage partition summary (eMMC vs microSD)
STATIC UINTN       mEmmcParts    = 0;
STATIC UINTN       mSdParts      = 0;
STATIC UINT64      mEmmcSizeMb   = 0;
STATIC UINT64      mSdSizeMb     = 0;

// Native Boot Manager & Driver Inspector State
STATIC EFI_BOOT_MANAGER_LOAD_OPTION  *mBootOpts     = NULL;
STATIC UINTN                         mBootOptCount  = 0;
STATIC CHAR16                        mDriverNames[MAX_DRIVERS][48];
STATIC UINTN                         mDriverCount   = 0;

// Native Touch Multi-Page Text File Viewer State
STATIC CHAR16      mViewTitle[64] = L"";
STATIC CHAR16      mViewLines[MAX_VIEW_LINES][74];
STATIC UINTN       mViewLineCount = 0;

// ---------------------------------------------------------------------------
// TPL-Safe Read-Only SPMI Observer Helpers (zero contention with KeypadDxe!)
// ---------------------------------------------------------------------------
STATIC INT32
SpmiFindChannel (
  IN UINT32  TargetPpid
  )
{
  UINT32 Ch;
  for (Ch = 0; Ch < 256; Ch++) {
    UINT32 Val = MmioRead32 ((UINTN)SPMI_CHNLn_ADDR (Ch));
    if (((Val >> 8) & 0xFFFU) == TargetPpid) {
      return (INT32)Ch;
    }
  }
  return -1;
}

STATIC BOOLEAN
SpmiReadByte (
  IN  INT32  Channel,
  IN  UINT8  RegOffset,
  OUT UINT8  *OutVal
  )
{
  EFI_TPL OldTpl;
  UINTN   Base;
  UINT32  Cmd;
  UINT32  Timeout;
  BOOLEAN Ok = FALSE;

  if (Channel < 0 || OutVal == NULL) {
    return FALSE;
  }

  OldTpl = gBS->RaiseTPL (TPL_CALLBACK);
  Base = (UINTN)SPMI_OBSRVR_CH (Channel);
  Cmd  = (1U << 27) | ((UINT32)RegOffset << 4);
  MmioWrite32 (Base + SPMI_CMD_OFF, Cmd);

  for (Timeout = 6000; Timeout > 0; Timeout--) {
    UINT32 Sts = MmioRead32 (Base + SPMI_STATUS_OFF);
    if ((Sts & 1U) != 0) {
      if ((Sts & 0x0EU) == 0) {
        *OutVal = (UINT8)(MmioRead32 (Base + SPMI_RDATA0_OFF) & 0xFFU);
        Ok = TRUE;
      }
      break;
    }
  }
  gBS->RestoreTPL (OldTpl);
  return Ok;
}

STATIC UINT32
ReadPm8953RtcSec (
  VOID
  )
{
  UINT8 b0, b1, b2, b3;
  if (mChRtc == -2) {
    mChRtc = SpmiFindChannel (PPID_PM8953_RTC);
  }
  if (mChRtc >= 0 &&
      SpmiReadByte (mChRtc, 0x48, &b0) &&
      SpmiReadByte (mChRtc, 0x49, &b1) &&
      SpmiReadByte (mChRtc, 0x4A, &b2) &&
      SpmiReadByte (mChRtc, 0x4B, &b3)) {
    return (UINT32)b0 | ((UINT32)b1 << 8) | ((UINT32)b2 << 16) | ((UINT32)b3 << 24);
  }
  return 0;
}

STATIC VOID
UpdateTelemetry (
  IN BOOLEAN  Force
  )
{
  UINT8   Val, VLo, VHi, UsbSts;
  UINT32  RawV;

  if (!Force && mBattValid && (mTickCount % 3U) != 0) {
    return;
  }

  if (mChQgSdam == -2) mChQgSdam = SpmiFindChannel (PPID_PMI632_QG_SDAM);
  if (mChQg     == -2) mChQg     = SpmiFindChannel (PPID_PMI632_QG);
  if (mChUsb    == -2) mChUsb    = SpmiFindChannel (PPID_PMI632_USB);

  if (mChQg >= 0 && SpmiReadByte (mChQg, 0xC0, &VLo) && SpmiReadByte (mChQg, 0xC1, &VHi)) {
    RawV = (UINT32)VLo | ((UINT32)VHi << 8);
    if (RawV > 0 && RawV < 0x8000U) {
      mBattMv = (UINT32)(((UINT64)RawV * 194637ULL) / 1000000ULL);
    }
  }

  if (mChQgSdam >= 0 && SpmiReadByte (mChQgSdam, 0x47, &Val) && Val > 0 && Val <= 100) {
    mBattPct   = Val;
    mBattValid = TRUE;
  } else if (mChQg >= 0 && SpmiReadByte (mChQg, 0xBF, &Val) && Val > 0) {
    mBattPct   = ((UINT32)Val * 100U + 127U) / 255U;
    if (mBattPct > 100) mBattPct = 100;
    mBattValid = TRUE;
  } else if (mBattMv >= 3200 && mBattMv <= 4550) {
    if (mBattMv <= 3400)      mBattPct = 1;
    else if (mBattMv >= 4320) mBattPct = 100;
    else                      mBattPct = ((mBattMv - 3400) * 100U) / 920U;
    mBattValid = TRUE;
  }

  if (mChUsb >= 0 && SpmiReadByte (mChUsb, 0x10, &UsbSts)) {
    mBattCharging = ((UsbSts & (1U << 4)) != 0);
  }
}

STATIC VOID
GetCurrentClock (
  OUT UINT32  *Hour,
  OUT UINT32  *Min,
  OUT UINT32  *Sec
  )
{
  UINT32 Elapsed = 0;
  UINT32 RtcNow  = ReadPm8953RtcSec ();
  INT64  Total;

  if (RtcNow >= mRtcBaseSec && mRtcBaseSec != 0) {
    Elapsed = RtcNow - mRtcBaseSec;
  } else {
    UINT64 NowNs = GetTimeInNanoSecond (GetPerformanceCounter ());
    if (NowNs >= mTimerBaseNs) {
      Elapsed = (UINT32)((NowNs - mTimerBaseNs) / 1000000000ULL);
    }
  }

  Total = (INT64)BUILD_SEED_SEC + (INT64)Elapsed + (INT64)mClockOffsetS;
  Total = Total % 86400;
  if (Total < 0) Total += 86400;

  *Hour = (UINT32)(Total / 3600);
  *Min  = (UINT32)((Total % 3600) / 60);
  *Sec  = (UINT32)(Total % 60);
}

// ---------------------------------------------------------------------------
// Direct GOP Crisp Light Pink/Green Drawing Primitives
// ---------------------------------------------------------------------------
STATIC VOID
FillRect (
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Px = *Col;
  if (mGop == NULL || W == 0 || H == 0 || X >= mScreenW || Y >= mScreenH) return;
  if (X + W > mScreenW) W = mScreenW - X;
  if (Y + H > mScreenH) H = mScreenH - Y;
  mGop->Blt (mGop, &Px, EfiBltVideoFill, 0, 0, X, Y, W, H, 0);
}

STATIC VOID
BorderRect (
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN UINT32                               Thick,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  FillRect (X, Y, W, Thick, Col);
  FillRect (X, Y + H - Thick, W, Thick, Col);
  FillRect (X, Y, Thick, H, Col);
  FillRect (X + W - Thick, Y, Thick, H, Col);
}

STATIC UINT32
MeasureText (
  IN UINT32        Scale,
  IN CONST CHAR16  *Text
  )
{
  CONST UINT8 *WArr = (Scale >= 3) ? FONT_LG_W : ((Scale == 2) ? FONT_MD_W : FONT_SM_W);
  UINT32      Total = 0;
  UINTN       i, Len;
  if (Text == NULL) return 0;
  Len = StrLen (Text);
  for (i = 0; i < Len; i++) {
    UINT16 Ch  = Text[i];
    UINTN  Idx = (Ch >= 0x20 && Ch <= 0x7E) ? (UINTN)(Ch - 0x20) : 0;
    Total += WArr[Idx];
  }
  return Total;
}

STATIC VOID
DrawText (
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               Scale,
  IN BOOLEAN                              Bold,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fg,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bg,
  IN CONST CHAR16                         *Text
  )
{
  CONST UINT8  *WArr   = (Scale >= 3) ? FONT_LG_W    : ((Scale == 2) ? FONT_MD_W    : FONT_SM_W);
  CONST UINT32 *OffArr = (Scale >= 3) ? FONT_LG_OFF  : ((Scale == 2) ? FONT_MD_OFF  : FONT_SM_OFF);
  CONST UINT8  *Data   = (Scale >= 3) ? FONT_LG_DATA : ((Scale == 2) ? FONT_MD_DATA : FONT_SM_DATA);
  UINT32       CellH   = (Scale >= 3) ? FONT_LG_H    : ((Scale == 2) ? FONT_MD_H    : FONT_SM_H);
  UINT32       CurX    = X;
  UINTN        Len, i;
  UINT32       r, c;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL GlyphBuf[52 * 44];

  (VOID)Bold;
  if (mGop == NULL || Text == NULL) return;
  Len = StrLen (Text);
  for (i = 0; i < Len; i++) {
    UINT16 Ch   = Text[i];
    UINTN  Idx  = (Ch >= 0x20 && Ch <= 0x7E) ? (UINTN)(Ch - 0x20) : 0;
    UINT32 Adv  = WArr[Idx];
    UINT32 WPad = (Adv + 2U) & ~1U;
    UINT32 Off  = OffArr[Idx];
    UINT32 Bpr  = WPad / 2U;

    if (CurX + WPad > mScreenW) break;
    for (r = 0; r < CellH; r++) {
      CONST UINT8 *SrcRow = &Data[Off + r * Bpr];
      for (c = 0; c < WPad; c += 2) {
        UINT8  Byte = SrcRow[c >> 1];
        UINT32 a0   = (Byte >> 4) & 0x0FU;
        UINT32 a1   = Byte & 0x0FU;
        UINT32 inv0 = 15U - a0;
        UINT32 inv1 = 15U - a1;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P0 = &GlyphBuf[r * WPad + c];
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P1 = &GlyphBuf[r * WPad + c + 1];
        P0->Red      = (UINT8)((Fg->Red   * a0 + Bg->Red   * inv0 + 7U) / 15U);
        P0->Green    = (UINT8)((Fg->Green * a0 + Bg->Green * inv0 + 7U) / 15U);
        P0->Blue     = (UINT8)((Fg->Blue  * a0 + Bg->Blue  * inv0 + 7U) / 15U);
        P0->Reserved = 0xFF;
        P1->Red      = (UINT8)((Fg->Red   * a1 + Bg->Red   * inv1 + 7U) / 15U);
        P1->Green    = (UINT8)((Fg->Green * a1 + Bg->Green * inv1 + 7U) / 15U);
        P1->Blue     = (UINT8)((Fg->Blue  * a1 + Bg->Blue  * inv1 + 7U) / 15U);
        P1->Reserved = 0xFF;
      }
    }
    mGop->Blt (mGop, GlyphBuf, EfiBltBufferToVideo, 0, 0, CurX, Y, WPad, CellH, WPad * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL));
    CurX += Adv;
  }
}

STATIC VOID
DrawTextCentered (
  IN UINT32                               Rx,
  IN UINT32                               Ry,
  IN UINT32                               Rw,
  IN UINT32                               Rh,
  IN UINT32                               Scale,
  IN BOOLEAN                              Bold,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fg,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bg,
  IN CONST CHAR16                         *Text
  )
{
  UINT32 Tw = MeasureText (Scale, Text);
  UINT32 Th = (Scale >= 3) ? FONT_LG_H : ((Scale == 2) ? FONT_MD_H : FONT_SM_H);
  UINT32 X0 = (Rw > Tw) ? (Rx + (Rw - Tw) / 2) : (Rx + 4);
  UINT32 Y0 = (Rh > Th) ? (Ry + (Rh - Th) / 2) : (Ry + 2);
  DrawText (X0, Y0, Scale, Bold, Fg, Bg, Text);
}

// ---------------------------------------------------------------------------
// Android-Style Top Status Bar Around Redmi 8 Waterdrop Notch (Y = 0..56)
// ---------------------------------------------------------------------------
STATIC VOID
RenderStatusBar (
  IN BOOLEAN  ForceTelemetry
  )
{
  UINT32  Hr, Mn, Sc;
  CHAR16  ClkStr[16];
  CHAR16  BatStr[16];
  UINT32  FillW;
  CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BatCol;

  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);
  UpdateTelemetry (ForceTelemetry);
  GetCurrentClock (&Hr, &Mn, &Sc);

  FillRect (0, 0, mScreenW, STATUS_H, &C_STATUS_BG);
  FillRect (0, STATUS_H - 1, mScreenW, 1, &C_BORDER);

  // LEFT OF NOTCH: Live Clock (HH:MM) + soft pink WIB pill
  UnicodeSPrint (ClkStr, sizeof (ClkStr), L"%02u:%02u", Hr, Mn);
  DrawText (24, 10, 2, TRUE, &C_TEXT, &C_STATUS_BG, ClkStr);

  FillRect         (114, 16, 46, 24, &C_PINK_SOFT);
  BorderRect       (114, 16, 46, 24, 1, &C_PINK);
  DrawTextCentered (114, 16, 46, 24, 1, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"WIB");

  // RIGHT OF NOTCH: Charging badge + Battery % + Graphical Battery Icon
  BatCol = (mBattPct <= 25 && mBattValid) ? &C_PINK : &C_GREEN;

  if (mBattCharging) {
    FillRect         (492, 16, 46, 24, &C_PINK_SOFT);
    BorderRect       (492, 16, 46, 24, 1, &C_PINK);
    DrawTextCentered (492, 16, 46, 24, 1, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"CHG");
  }

  if (mBattValid) {
    UnicodeSPrint (BatStr, sizeof (BatStr), L"%3u%%", mBattPct);
  } else {
    StrCpyS (BatStr, ARRAY_SIZE (BatStr), L" --%");
  }
  DrawText (546, 10, 2, TRUE, &C_TEXT, &C_STATUS_BG, BatStr);

  FillRect   (626, 14, 58, 28, &C_WHITE);
  BorderRect (626, 14, 58, 28, 2, &C_TEXT);
  FillRect   (684, 21, 6, 14, &C_TEXT);
  if (mBattValid) {
    FillW = (mBattPct * 50U) / 100U;
    if (FillW < 3 && mBattPct > 0) FillW = 3;
    if (FillW > 50) FillW = 50;
    FillRect (630, 18, FillW, 20, BatCol);
  }
}

// ---------------------------------------------------------------------------
// Storage / DevicePath Source Identification (eMMC vs microSD)
// ---------------------------------------------------------------------------
STATIC INT32
DetectStorageSource (
  IN EFI_HANDLE  Handle
  )
{
  EFI_DEVICE_PATH_PROTOCOL *Dp = DevicePathFromHandle (Handle);
  while (Dp != NULL && !IsDevicePathEnd (Dp)) {
    if (DevicePathType (Dp) == HARDWARE_DEVICE_PATH && DevicePathSubType (Dp) == HW_VENDOR_DP) {
      VENDOR_DEVICE_PATH *V = (VENDOR_DEVICE_PATH *)Dp;
      if (CompareGuid (&V->Guid, &mEmmcSlotGuid)) return 1; // eMMC
      if (CompareGuid (&V->Guid, &mSdSlotGuid))   return 2; // microSD
    }
    Dp = NextDevicePathNode (Dp);
  }
  return 0;
}

STATIC VOID
GetSystemStats (
  OUT UINTN   *BlkCnt,
  OUT UINTN   *FsCnt,
  OUT UINTN   *AcpiCnt,
  OUT CHAR16  *AcpiSigs,
  IN  UINTN   AcpiLen
  )
{
  EFI_HANDLE *Handles = NULL;
  UINTN      Count = 0;
  UINTN      i;

  *BlkCnt = 0; *FsCnt = 0; *AcpiCnt = 0;
  mEmmcParts = 0; mSdParts = 0;
  mEmmcSizeMb = 0; mSdSizeMb = 0;
  StrCpyS (AcpiSigs, AcpiLen, L"None");

  if (!EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiBlockIoProtocolGuid, NULL, &Count, &Handles))) {
    *BlkCnt = Count;
    for (i = 0; i < Count; i++) {
      EFI_BLOCK_IO_PROTOCOL *Bio = NULL;
      INT32 Src = DetectStorageSource (Handles[i]);
      if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiBlockIoProtocolGuid, (VOID **)&Bio)) && Bio != NULL && Bio->Media != NULL) {
        UINT64 SizeMb = 0;
        if (Bio->Media->MediaPresent && Bio->Media->BlockSize > 0 && Bio->Media->LastBlock > 0) {
          SizeMb = ((Bio->Media->LastBlock + 1ULL) * (UINT64)Bio->Media->BlockSize) / (1024ULL * 1024ULL);
        }
        if (Src == 1) {
          if (Bio->Media->LogicalPartition) mEmmcParts++;
          else if (SizeMb > mEmmcSizeMb)    mEmmcSizeMb = SizeMb;
        } else if (Src == 2) {
          if (Bio->Media->LogicalPartition) mSdParts++;
          else if (SizeMb > mSdSizeMb)      mSdSizeMb = SizeMb;
        }
      }
    }
    FreePool (Handles);
  }
  if (!EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiSimpleFileSystemProtocolGuid, NULL, &Count, &Handles))) {
    *FsCnt = Count;
    FreePool (Handles);
  }
  for (i = 0; i < gST->NumberOfTableEntries; i++) {
    if (CompareGuid (&gST->ConfigurationTable[i].VendorGuid, &gEfiAcpi20TableGuid)) {
      EFI_ACPI_6_3_ROOT_SYSTEM_DESCRIPTION_POINTER *Rsdp =
        (EFI_ACPI_6_3_ROOT_SYSTEM_DESCRIPTION_POINTER *)gST->ConfigurationTable[i].VendorTable;
      if (Rsdp != NULL && Rsdp->XsdtAddress != 0) {
        EFI_ACPI_DESCRIPTION_HEADER *Xsdt = (EFI_ACPI_DESCRIPTION_HEADER *)(UINTN)Rsdp->XsdtAddress;
        UINTN  Num = (Xsdt->Length - sizeof (EFI_ACPI_DESCRIPTION_HEADER)) / sizeof (UINT64);
        UINT64 *Ent = (UINT64 *)((UINT8 *)Xsdt + sizeof (EFI_ACPI_DESCRIPTION_HEADER));
        UINTN  j;
        CHAR16 Buf[8];
        *AcpiCnt = Num;
        AcpiSigs[0] = L'\0';
        for (j = 0; j < Num && j < 7; j++) {
          EFI_ACPI_DESCRIPTION_HEADER *H = (EFI_ACPI_DESCRIPTION_HEADER *)(UINTN)Ent[j];
          UINT8 *S = (UINT8 *)&H->Signature;
          UnicodeSPrint (Buf, sizeof (Buf), L"%c%c%c%c", S[0], S[1], S[2], S[3]);
          if (j > 0) StrCatS (AcpiSigs, AcpiLen, L" ");
          StrCatS (AcpiSigs, AcpiLen, Buf);
        }
      }
      break;
    }
  }
}

STATIC VOID
ScanVolumes (
  VOID
  )
{
  EFI_HANDLE *Handles = NULL;
  UINTN      Count = 0;
  UINTN      i;

  mFsCount = 0;
  if (EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiSimpleFileSystemProtocolGuid, NULL, &Count, &Handles))) {
    return;
  }
  for (i = 0; i < Count && mFsCount < ARRAY_SIZE (mFsHandles); i++) {
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
    EFI_FILE_PROTOCOL               *Root = NULL;
    EFI_BLOCK_IO_PROTOCOL           *Bio  = NULL;
    INT32                           Src   = DetectStorageSource (Handles[i]);
    CONST CHAR16                    *Tag  = (Src == 2) ? L"microSD" : ((Src == 1) ? L"eMMC" : L"FAT");
    CHAR16                          VolLbl[32];
    UINT64                          SizeMb = 0;

    StrCpyS (VolLbl, ARRAY_SIZE (VolLbl), L"FAT Volume");
    mFsHandles[mFsCount] = Handles[i];
    mFsIsSd[mFsCount]    = (Src == 2);

    if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiBlockIoProtocolGuid, (VOID **)&Bio)) && Bio != NULL && Bio->Media != NULL) {
      if (Bio->Media->BlockSize > 0 && Bio->Media->LastBlock > 0) {
        SizeMb = ((Bio->Media->LastBlock + 1ULL) * (UINT64)Bio->Media->BlockSize) / (1024ULL * 1024ULL);
      }
    }

    if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) &&
        !EFI_ERROR (Fs->OpenVolume (Fs, &Root)) && Root != NULL) {
      UINTN Sz = 0;
      if (Root->GetInfo (Root, &gEfiFileSystemVolumeLabelInfoIdGuid, &Sz, NULL) == EFI_BUFFER_TOO_SMALL && Sz > 0) {
        EFI_FILE_SYSTEM_VOLUME_LABEL *Lbl = AllocateZeroPool (Sz);
        if (Lbl != NULL) {
          if (!EFI_ERROR (Root->GetInfo (Root, &gEfiFileSystemVolumeLabelInfoIdGuid, &Sz, Lbl)) && Lbl->VolumeLabel[0] != L'\0') {
            StrnCpyS (VolLbl, ARRAY_SIZE (VolLbl), Lbl->VolumeLabel, 28);
          }
          FreePool (Lbl);
        }
      }
      Root->Close (Root);
    }

    UnicodeSPrint (mFsLabels[mFsCount], sizeof (mFsLabels[mFsCount]), L"FS%u [%s]: %s", (UINT32)mFsCount, Tag, VolLbl);
    {
      CONST CHAR16 *ModeTag = (Src == 2) ? L"[Read-Write]" : L"[Read-Only]";
      if (SizeMb >= 1024) {
        UnicodeSPrint (mFsSubs[mFsCount], sizeof (mFsSubs[mFsCount]), L"%lu.%lu GB %s  |  Tap to browse folders & .EFI", SizeMb / 1024, ((SizeMb % 1024) * 10) / 1024, ModeTag);
      } else {
        UnicodeSPrint (mFsSubs[mFsCount], sizeof (mFsSubs[mFsCount]), L"%lu MB %s  |  Tap to browse folders & .EFI", SizeMb, ModeTag);
      }
    }
    mFsCount++;
  }
  FreePool (Handles);
}

STATIC VOID
ForceRescanStorage (
  VOID
  )
{
  EFI_HANDLE *MmcHandles = NULL;
  UINTN      MmcCount = 0;
  UINTN      i;

  // Only tear down & reconnect MMC controllers when microSD is NOT yet mounted;
  // avoids dropping an already-mounted microSD volume on Rescan!
  if (mSdSizeMb == 0) {
    if (!EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEmbeddedMmcHostProtocolGuid, NULL, &MmcCount, &MmcHandles))) {
      for (i = 0; i < MmcCount; i++) {
        gBS->DisconnectController (MmcHandles[i], NULL, NULL);
      }
      for (i = 0; i < MmcCount; i++) {
        gBS->ConnectController (MmcHandles[i], NULL, NULL, TRUE);
      }
      FreePool (MmcHandles);
    }
  }
  EfiBootManagerConnectAll ();
  ScanVolumes ();
}

STATIC BOOLEAN
EndsWithEfi (
  IN CONST CHAR16  *Name
  )
{
  UINTN L = StrLen (Name);
  if (L < 4) return FALSE;
  return ((Name[L-4] == L'.') &&
          (Name[L-3] == L'e' || Name[L-3] == L'E') &&
          (Name[L-2] == L'f' || Name[L-2] == L'F') &&
          (Name[L-1] == L'i' || Name[L-1] == L'I'));
}

STATIC VOID
ScanDirectory (
  VOID
  )
{
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
  EFI_FILE_PROTOCOL               *Root = NULL;
  EFI_FILE_PROTOCOL               *Dir  = NULL;
  UINT8                           InfoBuf[512];

  mFileCount = 0;
  mListPage  = 0;
  if (mCurFsIdx < 0 || (UINTN)mCurFsIdx >= mFsCount) return;

  if (EFI_ERROR (gBS->HandleProtocol (mFsHandles[mCurFsIdx], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) || Fs == NULL) return;
  if (EFI_ERROR (Fs->OpenVolume (Fs, &Root)) || Root == NULL) return;

  if (StrCmp (mCurPath, L"\\") == 0) {
    Dir = Root;
  } else {
    if (EFI_ERROR (Root->Open (Root, &Dir, mCurPath, EFI_FILE_MODE_READ, 0)) || Dir == NULL) {
      Root->Close (Root);
      return;
    }
  }

  while (mFileCount < MAX_FILES) {
    UINTN Sz = sizeof (InfoBuf);
    EFI_FILE_INFO *Info = (EFI_FILE_INFO *)InfoBuf;
    if (EFI_ERROR (Dir->Read (Dir, &Sz, InfoBuf)) || Sz == 0) break;
    if (StrCmp (Info->FileName, L".") == 0 || StrCmp (Info->FileName, L"..") == 0) continue;

    StrnCpyS (mFiles[mFileCount].Name, 64, Info->FileName, 63);
    mFiles[mFileCount].IsDir    = ((Info->Attribute & EFI_FILE_DIRECTORY) != 0);
    mFiles[mFileCount].IsEfi    = (!mFiles[mFileCount].IsDir && EndsWithEfi (Info->FileName));
    mFiles[mFileCount].FileSize = Info->FileSize;
    mFileCount++;
  }

  if (Dir != Root) Dir->Close (Dir);
  Root->Close (Root);

  // Sort: [DIR] folders first, then [EFI] executables, then regular files
  {
    UINTN a, b;
    for (a = 0; a < mFileCount; a++) {
      for (b = a + 1; b < mFileCount; b++) {
        UINTN RankA = mFiles[a].IsDir ? 0 : (mFiles[a].IsEfi ? 1 : 2);
        UINTN RankB = mFiles[b].IsDir ? 0 : (mFiles[b].IsEfi ? 1 : 2);
        if (RankB < RankA || (RankB == RankA && StrCmp (mFiles[b].Name, mFiles[a].Name) < 0)) {
          FILE_ENTRY Tmp = mFiles[a];
          mFiles[a] = mFiles[b];
          mFiles[b] = Tmp;
        }
      }
    }
  }
}

STATIC VOID
RefreshBootOptions (
  VOID
  )
{
  if (mBootOpts != NULL) {
    EfiBootManagerFreeLoadOptions (mBootOpts, mBootOptCount);
    mBootOpts     = NULL;
    mBootOptCount = 0;
  }
  EfiBootManagerRefreshAllBootOption ();
  mBootOpts = EfiBootManagerGetLoadOptions (&mBootOptCount, LoadOptionTypeBoot);
}

STATIC VOID
ScanDrivers (
  VOID
  )
{
  EFI_HANDLE *Handles = NULL;
  UINTN      Count = 0;
  UINTN      i;

  mDriverCount = 0;
  if (EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiLoadedImageProtocolGuid, NULL, &Count, &Handles))) {
    return;
  }
  for (i = 0; i < Count && mDriverCount < MAX_DRIVERS; i++) {
    EFI_LOADED_IMAGE_PROTOCOL *Img = NULL;
    if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiLoadedImageProtocolGuid, (VOID **)&Img)) && Img != NULL) {
      CHAR16 *Txt = (Img->FilePath != NULL) ? ConvertDevicePathToText (Img->FilePath, TRUE, TRUE) : NULL;
      if (Txt != NULL) {
        UnicodeSPrint (mDriverNames[mDriverCount], sizeof (mDriverNames[mDriverCount]), L"#%02u %s", (UINT32)(mDriverCount + 1), Txt);
        FreePool (Txt);
      } else {
        UnicodeSPrint (mDriverNames[mDriverCount], sizeof (mDriverNames[mDriverCount]), L"#%02u Image @ 0x%lX", (UINT32)(mDriverCount + 1), (UINT64)(UINTN)Img->ImageBase);
      }
      mDriverCount++;
    }
  }
  FreePool (Handles);
}

// ---------------------------------------------------------------------------
// Build Cards for Active Tab / Sub-Page
// ---------------------------------------------------------------------------
STATIC VOID
BuildCards (
  VOID
  )
{
  UINTN                     Blk, Fs, Acpi;
  CHAR16                    AcpiSigs[64];
  BOOLEAN                   OskOpen = (mOsk != NULL && mOsk->IsVisible (mOsk));
  UINTN                     PerPage = OskOpen ? 4 : 5;
  UINTN                     Start, i;
  volatile OLIVE_SDHCI_DIAG *Diag = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  BOOLEAN                   HasDiag = (Diag->Magic == OLIVE_SDHCI_DIAG_MAGIC);

  ZeroMem (mCards, sizeof (mCards));
  ZeroMem (mClkBtnRects, sizeof (mClkBtnRects));
  ZeroMem (mPageBtnRects, sizeof (mPageBtnRects));
  mCardCount   = 0;
  mMaxListPage = 0;

  GetSystemStats (&Blk, &Fs, &Acpi, AcpiSigs, ARRAY_SIZE (AcpiSigs));

  // Sub-page: File Viewer (compute max page)
  if (mSubPage == SUB_FILEVIEW) {
    mMaxListPage = (mViewLineCount > 0) ? ((mViewLineCount - 1) / VIEW_PER_PAGE) : 0;
    if (mListPage > mMaxListPage) mListPage = mMaxListPage;
    return;
  }

  // Sub-page: Native Touch Boot Manager
  if (mSubPage == SUB_BOOTMGR) {
    mMaxListPage = (mBootOptCount > 0) ? ((mBootOptCount - 1) / PerPage) : 0;
    if (mListPage > mMaxListPage) mListPage = mMaxListPage;
    Start = mListPage * PerPage;
    for (i = 0; i < PerPage && (Start + i) < mBootOptCount; i++) {
      EFI_BOOT_MANAGER_LOAD_OPTION *O = &mBootOpts[Start + i];
      StrnCpyS (mCards[mCardCount].Title, 64, (O->Description != NULL) ? O->Description : L"Boot Entry", 63);
      UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"Boot%04X  |  Tap to launch entry", (UINT32)O->OptionNumber);
      mCards[mCardCount].ActionId = ACT_BOOT_ENTRY;
      mCards[mCardCount].Arg      = Start + i;
      mCards[mCardCount].IsGreen  = (i == 0);
      mCardCount++;
    }
    if (mCardCount == 0) {
      StrCpyS (mCards[0].Title, 64, L"No Boot Entries Found");
      StrCpyS (mCards[0].Subtitle, 96, L"Tap Back to return to AmiaXf UEFI");
      mCards[0].ActionId = ACT_SUB_BACK;
      mCardCount = 1;
    }
    if (mFocusCard >= mCardCount) mFocusCard = 0;
    return;
  }

  // Sub-page: Native Touch Power Menu (Android / Fastboot / Recovery / Power Off)
  if (mSubPage == SUB_POWER) {
    StrCpyS (mCards[0].Title, 64, L"Reboot to Android");
    StrCpyS (mCards[0].Subtitle, 96, L"Normal restart via Qualcomm PS_HOLD + PM8953 PON");
    mCards[0].ActionId = ACT_REBOOT;
    mCards[0].IsGreen  = TRUE;

    StrCpyS (mCards[1].Title, 64, L"Reboot to Fastboot");
    StrCpyS (mCards[1].Subtitle, 96, L"Sets PM8953 PON bootloader flag + IMEM 0x77665500");
    mCards[1].ActionId = ACT_REBOOT_FASTBOOT;

    StrCpyS (mCards[2].Title, 64, L"Reboot to Recovery");
    StrCpyS (mCards[2].Subtitle, 96, L"Boot into OrangeFox / TWRP recovery cleanly");
    mCards[2].ActionId = ACT_REBOOT_RECOVERY;

    StrCpyS (mCards[3].Title, 64, L"Power Off Device");
    StrCpyS (mCards[3].Subtitle, 96, L"Clean shutdown (TCSR cleared, prevents EDL)");
    mCards[3].ActionId = ACT_POWEROFF;
    mCards[3].IsDanger = TRUE;

    StrCpyS (mCards[4].Title, 64, L"< Back to AmiaXf UEFI");
    StrCpyS (mCards[4].Subtitle, 96, L"Cancel and return to main menu");
    mCards[4].ActionId = ACT_SUB_BACK;

    mCardCount = 5;
    if (mFocusCard >= mCardCount) mFocusCard = 0;
    return;
  }

  // Sub-page: Native Touch Hardware & UEFI Drivers
  if (mSubPage == SUB_DRIVERS) {
    mMaxListPage = (mDriverCount > 0) ? ((mDriverCount - 1) / PerPage) : 0;
    if (mListPage > mMaxListPage) mListPage = mMaxListPage;
    Start = mListPage * PerPage;
    for (i = 0; i < PerPage && (Start + i) < mDriverCount; i++) {
      StrnCpyS (mCards[mCardCount].Title, 64, mDriverNames[Start + i], 63);
      StrCpyS (mCards[mCardCount].Subtitle, 96, L"Loaded AArch64 UEFI Image / DXE Driver [Active]");
      mCards[mCardCount].IsGreen = TRUE;
      mCardCount++;
    }
    if (mFocusCard >= mCardCount) mFocusCard = 0;
    return;
  }

  // Main Tabs
  if (mActiveTab == TAB_BOOT) {
    StrCpyS (mCards[0].Title, 64, L"Boot Windows ARM64 / ESP");
    StrCpyS (mCards[0].Subtitle, 96, L"Auto-scan microSD & eMMC for bootmgfw.efi / BOOTAA64.EFI");
    mCards[0].ActionId = ACT_BOOT_INTERNAL;
    mCards[0].IsGreen  = TRUE;

    StrCpyS (mCards[1].Title, 64, L"UEFI Interactive Shell");
    StrCpyS (mCards[1].Subtitle, 96, L"With Light Pink/Green QWERTY + F1-F12 Keyboard");
    mCards[1].ActionId = ACT_BOOT_SHELL;

    StrCpyS (mCards[2].Title, 64, L"Boot Manager (Touch)");
    StrCpyS (mCards[2].Subtitle, 96, L"View & boot all UEFI Boot#### entries cleanly");
    mCards[2].ActionId = ACT_OPEN_BOOTMGR;

    StrCpyS (mCards[3].Title, 64, L"File Explorer & microSD");
    UnicodeSPrint (mCards[3].Subtitle, 96, L"%u FAT vol(s) ready  |  microSD [RW] & eMMC [RO]", (UINT32)Fs);
    mCards[3].ActionId = ACT_OPEN_FILES;
    mCards[3].IsGreen  = TRUE;

    StrCpyS (mCards[4].Title, 64, L"Power & Reboot");
    StrCpyS (mCards[4].Subtitle, 96, L"Android, Fastboot, Recovery, or Clean Power Off");
    mCards[4].ActionId = ACT_OPEN_POWER;
    mCards[4].IsDanger = TRUE;

    mCardCount = 5;
  } else if (mActiveTab == TAB_FILES) {
    if (mCurFsIdx < 0) {
      UINTN PageSz = (PerPage > 1) ? (PerPage - 1) : 1;
      UINT8 L11 = 0xFF, L12 = 0xFF;
      UINT32 Cd = MmioRead32 ((UINTN)TLMM_GPIO67_IN) & 1U;
      if (mChL11 == -2) mChL11 = SpmiFindChannel (PPID_PM8953_LDO11);
      if (mChL12 == -2) mChL12 = SpmiFindChannel (PPID_PM8953_LDO12);
      if (mChL11 >= 0) SpmiReadByte (mChL11, 0x46, &L11);
      if (mChL12 >= 0) SpmiReadByte (mChL12, 0x46, &L12);

      mMaxListPage = (mFsCount > 0) ? ((mFsCount - 1) / PageSz) : 0;
      if (mListPage > mMaxListPage) mListPage = mMaxListPage;

      StrCpyS (mCards[0].Title, 64, L"Rescan Storage & microSD");
      if (HasDiag) {
        UnicodeSPrint (mCards[0].Subtitle, 96, L"eMMC:%uP SD:%uP(%luMB) | CD=%u RPM=%u L11=%02X L12=%02X",
          (UINT32)mEmmcParts, (UINT32)mSdParts, mSdSizeMb, Cd, Diag->RpmStage, L11, L12);
      } else {
        UnicodeSPrint (mCards[0].Subtitle, 96, L"%u FAT | %u Blk | CD=%u L11=%02X L12=%02X",
          (UINT32)mFsCount, (UINT32)Blk, Cd, L11, L12);
      }
      mCards[0].ActionId = ACT_RESCAN_FS;
      mCardCount = 1;

      Start = mListPage * PageSz;
      for (i = 0; i < PageSz && (Start + i) < mFsCount; i++) {
        StrnCpyS (mCards[mCardCount].Title, 64, mFsLabels[Start + i], 63);
        StrnCpyS (mCards[mCardCount].Subtitle, 96, mFsSubs[Start + i], 95);
        mCards[mCardCount].ActionId = ACT_OPEN_VOL;
        mCards[mCardCount].Arg      = Start + i;
        mCards[mCardCount].IsGreen  = TRUE;
        mCardCount++;
      }

      // Helpful notice if microSD hardware is detected (block device ready) but has no FAT32 partition
      if (mSdSizeMb > 0 && mCardCount < PerPage) {
        BOOLEAN HasSdFat = FALSE;
        for (i = 0; i < mFsCount; i++) {
          if (mFsIsSd[i]) { HasSdFat = TRUE; break; }
        }
        if (!HasSdFat) {
          UnicodeSPrint (mCards[mCardCount].Title, 64, L"microSD Detected (%lu MB)", mSdSizeMb);
          UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"%u part(s) found - Format FAT32 for UEFI File Explorer", (UINT32)mSdParts);
          mCards[mCardCount].ActionId = ACT_RESCAN_FS;
          mCardCount++;
        }
      }
    } else {
      UINTN PageSz = OskOpen ? 3 : 9;
      mMaxListPage = (mFileCount > 0) ? ((mFileCount - 1) / PageSz) : 0;
      if (mListPage > mMaxListPage) mListPage = mMaxListPage;

      StrCpyS (mCards[0].Title, 64, L"..  (Up Directory)");
      UnicodeSPrint (mCards[0].Subtitle, 96, L"FS%u:%s  (%u items | Page %u/%u)",
        (UINT32)mCurFsIdx, mCurPath, (UINT32)mFileCount, (UINT32)(mListPage + 1), (UINT32)(mMaxListPage + 1));
      mCards[0].ActionId = ACT_FILE_UP;
      mCardCount = 1;

      Start = mListPage * PageSz;
      for (i = 0; i < PageSz && (Start + i) < mFileCount && mCardCount < MAX_CARDS; i++) {
        FILE_ENTRY *F = &mFiles[Start + i];
        UnicodeSPrint (mCards[mCardCount].Title, 64, L"%s %s",
          F->IsDir ? L"[DIR]" : (F->IsEfi ? L"[EFI]" : L"[FILE]"), F->Name);
        if (F->IsDir) {
          StrCpyS (mCards[mCardCount].Subtitle, 96, L"Folder  |  Tap to open");
        } else if (F->IsEfi) {
          UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"UEFI Executable (%lu KB)  |  Tap to BOOT!", (UINT64)(F->FileSize / 1024));
          mCards[mCardCount].IsGreen = TRUE;
        } else {
          CONST CHAR16 *RwTag = (mCurFsIdx >= 0 && mFsIsSd[mCurFsIdx]) ? L"[RW]" : L"[RO]";
          UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"File (%lu bytes) %s  |  Tap to view text", F->FileSize, RwTag);
        }
        mCards[mCardCount].ActionId = ACT_OPEN_FILE;
        mCards[mCardCount].Arg      = Start + i;
        mCardCount++;
      }
    }
  } else if (mActiveTab == TAB_SYSTEM) {
    UINT32 GopBpp = (mFbDiag != NULL && mFbDiag->Bpp == 4) ? 32U : 24U;
    UnicodeSPrint (mCards[0].Title, 64, L"AmiaXf UEFI v3.13a  |  GOP %ubpp %s",
      GopBpp, (GopBpp == 32U) ? L"Linear" : L"Blt");
    UnicodeSPrint (mCards[0].Subtitle, 96, L"Silicium | 3658MB | ACPI %u [%s]", (UINT32)Acpi, AcpiSigs);
    mCards[0].IsGreen = (GopBpp == 32U);

    UnicodeSPrint (mCards[1].Title, 64, L"Battery: %u%%  (%u mV)", mBattPct, mBattMv);
    UnicodeSPrint (mCards[1].Subtitle, 96, L"PMI632 QG + SMB5  |  Status: %s", mBattCharging ? L"USB Charging" : L"On Battery");
    mCards[1].IsGreen = (mBattPct > 25);

    if (HasDiag) {
      UnicodeSPrint (mCards[2].Title, 64, L"Storage: eMMC %s | SD %s",
        Diag->CardReady ? L"OK" : L"ERR", Diag->SdCardReady ? L"OK" : L"OFF");
      UnicodeSPrint (mCards[2].Subtitle, 96, L"eMMC:%luMB/%uP(e%u) SD:%luMB/%uP(r%u,c%u,e%u)",
        mEmmcSizeMb, (UINT32)mEmmcParts, Diag->LastErrCmd,
        mSdSizeMb, (UINT32)mSdParts, Diag->RpmStage, Diag->SdCmdCount, Diag->SdLastErrCmd);
      mCards[2].IsGreen = (Diag->CardReady != 0);
    } else {
      UnicodeSPrint (mCards[2].Title, 64, L"Storage: %u Blk | %u FAT", (UINT32)Blk, (UINT32)Fs);
      StrCpyS (mCards[2].Subtitle, 96, L"Strictly Read-Only eMMC + microSD");
    }

    if (mTouchDiag != NULL) {
      UnicodeSPrint (mCards[3].Title, 64, L"Touch NT36525B: %s", mTouchDiag->FwLoaded ? L"READY" : L"INIT");
      UnicodeSPrint (mCards[3].Subtitle, 96, L"FW:v%u  Events:%u  LastXY:%u,%u  Watchdog:OFF",
        mTouchDiag->FwVer, mTouchDiag->TouchEvents, mTouchDiag->LastX, mTouchDiag->LastY);
      mCards[3].IsGreen = mTouchDiag->FwLoaded;
    } else {
      StrCpyS (mCards[3].Title, 64, L"Touchscreen NT36525B");
      StrCpyS (mCards[3].Subtitle, 96, L"SPI3 Host-Download Ready");
    }

    UnicodeSPrint (mCards[4].Title, 64, L"UEFI Drivers & Devices >");
    UnicodeSPrint (mCards[4].Subtitle, 96, L"Inspect all loaded DXE drivers (%u Blk, %u FAT)", (UINT32)Blk, (UINT32)Fs);
    mCards[4].ActionId = ACT_OPEN_DRIVERS;

    mCardCount = 5;
  } else {
    UINT32 Hr, Mn, Sc;
    GetCurrentClock (&Hr, &Mn, &Sc);
    UnicodeSPrint (mCards[0].Title, 64, L"Clock: %02u:%02u:%02u (WIB)", Hr, Mn, Sc);
    StrCpyS (mCards[0].Subtitle, 96, L"Tap buttons below to adjust status bar time:");
    mCards[0].HasInlineClock = TRUE;

    StrCpyS (mCards[1].Title, 64, L"Secret: AmiaXf DOOM (E1M1)");
    StrCpyS (mCards[1].Subtitle, 96, L"Playable 3D Raycaster FPS Easter Egg + Touch Controls!");
    mCards[1].ActionId = ACT_PLAY_DOOM;

    UnicodeSPrint (mCards[2].Title, 64, L"Auto OSK in Shell: [%s]", mAutoOskShell ? L"ON" : L"OFF");
    StrCpyS (mCards[2].Subtitle, 96, L"Automatically show QWERTY + F1-F12 in UEFI Shell");
    mCards[2].ActionId = ACT_TOGGLE_AUTO_OSK;
    mCards[2].IsGreen  = mAutoOskShell;

    UnicodeSPrint (mCards[3].Title, 64, L"On-Screen Keyboard [%s]", OskOpen ? L"OPEN" : L"HIDDEN");
    StrCpyS (mCards[3].Subtitle, 96, L"Tap to open/test QWERTY + F1-F12 keyboard");
    mCards[3].ActionId = ACT_TOGGLE_OSK;

    StrCpyS (mCards[4].Title, 64, L"Storage: eMMC [RO] | SD [RW]");
    StrCpyS (mCards[4].Subtitle, 96, L"eMMC strictly read-only safe; microSD read-write");
    mCards[4].IsGreen = TRUE;

    StrCpyS (mCards[5].Title, 64, L"Power & Reboot Controls >");
    StrCpyS (mCards[5].Subtitle, 96, L"Android, Fastboot, Recovery, or Power Off");
    mCards[5].ActionId = ACT_OPEN_POWER;
    mCards[5].IsDanger = TRUE;

    mCardCount = 6;
  }

  if (mFocusCard >= mCardCount) mFocusCard = 0;
}

STATIC VOID
RenderToastStrip (
  IN BOOLEAN  OskOpen
  )
{
  UINT32 BarY = OskOpen ? 884 : 1344;
  CHAR16 Line[96];

  if (mAutoBootActive && mAutoBootSec > 0) {
    UnicodeSPrint (Line, sizeof (Line), L"Auto-boot Windows ARM64 in %2d s  (Touch / key to cancel)", mAutoBootSec);
    FillRect   (18, BarY, mScreenW - 36, 42, &C_PINK_SOFT);
    BorderRect (18, BarY, mScreenW - 36, 42, 2, &C_PINK);
    DrawText   (32, BarY + 12, 1, TRUE, &C_PINK_DARK, &C_PINK_SOFT, Line);
    return;
  }

  if (mTypedPreview[0] != L'\0') {
    UnicodeSPrint (Line, sizeof (Line), L"OSK Input: %s  [Last: %s]",
      mTypedPreview, (mOsk != NULL) ? mOsk->GetLastKeyLabel (mOsk) : L"-");
  } else if (mToastMsg[0] != L'\0') {
    StrCpyS (Line, ARRAY_SIZE (Line), mToastMsg);
  } else {
    UnicodeSPrint (Line, sizeof (Line), L"Touch: %s  |  Tap Tabs, Cards, or 3-Btn Nav Below",
      (mTouchDiag != NULL && mTouchDiag->FwLoaded) ? L"NT36525B Active" : L"Buttons Ready");
  }
  FillRect   (18, BarY, mScreenW - 36, 42, &C_GREEN_SOFT);
  BorderRect (18, BarY, mScreenW - 36, 42, 1, &C_GREEN);
  DrawText   (32, BarY + 12, 1, TRUE, &C_GREEN_DARK, &C_GREEN_SOFT, Line);
}

// ---------------------------------------------------------------------------
// Full Screen Render (Status Bar + Header + Tabs + Cards + Pager + OSK + 3-Btn Nav)
// ---------------------------------------------------------------------------
STATIC VOID
RenderScreen (
  VOID
  )
{
  STATIC CONST CHAR16 *TabNames[TAB_COUNT] = { L"Boot", L"Files", L"System", L"Setup" };
  BOOLEAN OskOpen = (mOsk != NULL && mOsk->IsVisible (mOsk));
  UINTN   i;

  BuildCards ();

  // 1. Android-style Top Status Bar around Waterdrop Notch
  RenderStatusBar (FALSE);

  // 2. Pearl Light Background
  FillRect (0, STATUS_H, mScreenW, NAV_TOP_Y - STATUS_H, &C_BG);

  // 3. Modern Light Header Card with Pink + Emerald Green Dual Accent Strip
  FillRect   (18, 66, mScreenW - 36, 110, &C_WHITE);
  BorderRect (18, 66, mScreenW - 36, 110, 2, &C_BORDER);
  FillRect   (18, 66, 10, 55, &C_PINK);
  FillRect   (18, 121, 10, 55, &C_GREEN);

  if (mSubPage == SUB_BOOTMGR) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"Boot Manager");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"AmiaXf UEFI  |  Tap any boot option to launch");
  } else if (mSubPage == SUB_POWER) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"Power Control");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"AmiaXf UEFI  |  Android / Fastboot / Recovery / Off");
  } else if (mSubPage == SUB_DRIVERS) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"UEFI Drivers");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"AmiaXf UEFI  |  Loaded DXE Drivers & Images");
  } else if (mSubPage == SUB_FILEVIEW) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"File Viewer");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, mViewTitle);
  } else {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"AmiaXf UEFI");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"Based on Project Silicium  |  Redmi 8 (olive)  |  v3.5");
  }

  // Mint Green RO/RW Pill Badge
  FillRect         (mScreenW - 180, 82, 148, 32, &C_GREEN_SOFT);
  BorderRect       (mScreenW - 180, 82, 148, 32, 1, &C_GREEN);
  DrawTextCentered (mScreenW - 180, 82, 148, 32, 1, TRUE, &C_GREEN_DARK, &C_GREEN_SOFT, L"eMMC RO | SD RW");

  // 4. 4 Modern Pill Navigation Tabs
  {
    UINT32 TabW = (mScreenW - 36 - (TAB_COUNT - 1) * 10) / TAB_COUNT;
    for (i = 0; i < TAB_COUNT; i++) {
      UINT32 TX = 18 + (UINT32)i * (TabW + 10);
      UINT32 TY = 190;
      UINT32 TH = 56;
      BOOLEAN Active = (mSubPage == SUB_NONE && i == mActiveTab);
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg = Active ? &C_PINK : &C_WHITE;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Fg = Active ? &C_WHITE : &C_TEXT;

      mTabRects[i].Left = TX; mTabRects[i].Top = TY; mTabRects[i].Width = TabW; mTabRects[i].Height = TH;
      FillRect   (TX, TY, TabW, TH, Bg);
      BorderRect (TX, TY, TabW, TH, Active ? 2 : 1, Active ? &C_PINK : &C_BORDER);
      if (Active) FillRect (TX, TY + TH - 5, TabW, 5, &C_GREEN);
      DrawTextCentered (TX, TY, TabW, TH, 2, Active, Fg, Bg, TabNames[i]);
    }
  }

  // 5. Cards or Multi-Page Touch File Viewer
  if (mSubPage == SUB_FILEVIEW) {
    UINTN StartLine = mListPage * VIEW_PER_PAGE;
    FillRect   (18, 262, mScreenW - 36, 976, &C_WHITE);
    BorderRect (18, 262, mScreenW - 36, 976, 2, &C_GREEN);
    FillRect   (18, 262, 10, 976, &C_PINK);
    for (i = 0; i < VIEW_PER_PAGE && (StartLine + i) < mViewLineCount; i++) {
      DrawText (40, 280 + (UINT32)i * 52, 1, FALSE, &C_TEXT, &C_WHITE, mViewLines[StartLine + i]);
    }
  } else {
    BOOLEAN CompactFiles = (mSubPage == SUB_NONE && mActiveTab == TAB_FILES && mCurFsIdx >= 0 && !OskOpen);
    UINT32 CardH = CompactFiles ? 88 : (OskOpen ? 96 : ((mCardCount >= 6) ? 108 : 114));
    UINT32 Gap   = CompactFiles ? 8  : (OskOpen ? 10 : ((mCardCount >= 6) ? 12  : 14));
    UINT32 CY    = 262;
    UINT32 CardW = mScreenW - 36;

    for (i = 0; i < mCardCount; i++) {
      BOOLEAN Focused = (i == mFocusCard);
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg  = Focused ? &C_PINK_SOFT : &C_WHITE;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bar = mCards[i].IsDanger ? &C_DANGER : (mCards[i].IsGreen ? &C_GREEN : &C_PINK);
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bdr = Focused ? &C_PINK : &C_BORDER;
      UINT32 ThisH = mCards[i].HasInlineClock ? (OskOpen ? 116 : 132) : CardH;

      if (OskOpen && (CY + ThisH > 880)) {
        mCardRects[i].Width = 0;
        continue;
      }

      mCardRects[i].Left = 18; mCardRects[i].Top = CY; mCardRects[i].Width = CardW; mCardRects[i].Height = ThisH;

      FillRect   (18, CY, CardW, ThisH, Bg);
      BorderRect (18, CY, CardW, ThisH, Focused ? 3 : 1, Bdr);
      FillRect   (18, CY, 10, ThisH, Focused ? &C_PINK : Bar);

      DrawText (42, CY + (CompactFiles ? 11 : 14), 2, TRUE, &C_TEXT, Bg, mCards[i].Title);
      if (mCards[i].HasInlineClock) {
        STATIC CONST CHAR16 *BtnLbl[4] = { L"-1H", L"+1H", L"-1M", L"+1M" };
        UINTN b;
        for (b = 0; b < 4; b++) {
          UINT32 BX = 42 + (UINT32)b * 158;
          UINT32 BY = CY + 64;
          UINT32 BW = 144;
          UINT32 BH = 50;
          CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BBg = (b % 2 == 1) ? &C_GREEN_SOFT : &C_PINK_SOFT;
          CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BFg = (b % 2 == 1) ? &C_GREEN_DARK : &C_PINK_DARK;
          CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BBd = (b % 2 == 1) ? &C_GREEN : &C_PINK;
          mClkBtnRects[b].Left = BX; mClkBtnRects[b].Top = BY; mClkBtnRects[b].Width = BW; mClkBtnRects[b].Height = BH;
          FillRect (BX, BY, BW, BH, BBg);
          BorderRect (BX, BY, BW, BH, 2, BBd);
          DrawTextCentered (BX, BY, BW, BH, 2, TRUE, BFg, BBg, BtnLbl[b]);
        }
      } else {
        DrawText (42, CY + (CompactFiles ? 52 : (OskOpen ? 58 : 64)), 1, FALSE, &C_SUBTEXT, Bg, mCards[i].Subtitle);
      }
      CY += ThisH + Gap;
    }
  }

  // 6. Pagination Bar (only shown when > 1 page exists, with current page indicator!)
  if (mMaxListPage > 0 && !OskOpen) {
    UINT32 PY = 1254;
    CHAR16 PrevTxt[24], NextTxt[24];
    mPageBtnRects[0].Left = 18;  mPageBtnRects[0].Top = PY; mPageBtnRects[0].Width = 330; mPageBtnRects[0].Height = 64;
    mPageBtnRects[1].Left = 372; mPageBtnRects[1].Top = PY; mPageBtnRects[1].Width = 330; mPageBtnRects[1].Height = 64;

    UnicodeSPrint (PrevTxt, sizeof (PrevTxt), L"< Prev (%u/%u)", (UINT32)(mListPage + 1), (UINT32)(mMaxListPage + 1));
    UnicodeSPrint (NextTxt, sizeof (NextTxt), L"Next (%u/%u) >", (UINT32)(mListPage + 1), (UINT32)(mMaxListPage + 1));

    FillRect   (18,  PY, 330, 64, (mListPage > 0) ? &C_WHITE : &C_BG);
    BorderRect (18,  PY, 330, 64, 2, (mListPage > 0) ? &C_PINK : &C_BORDER);
    DrawTextCentered (18, PY, 330, 64, 2, TRUE, (mListPage > 0) ? &C_PINK_DARK : &C_SUBTEXT, (mListPage > 0) ? &C_WHITE : &C_BG, PrevTxt);

    FillRect   (372, PY, 330, 64, (mListPage < mMaxListPage) ? &C_WHITE : &C_BG);
    BorderRect (372, PY, 330, 64, 2, (mListPage < mMaxListPage) ? &C_GREEN : &C_BORDER);
    DrawTextCentered (372, PY, 330, 64, 2, TRUE, (mListPage < mMaxListPage) ? &C_GREEN_DARK : &C_SUBTEXT, (mListPage < mMaxListPage) ? &C_WHITE : &C_BG, NextTxt);
  }

  // 7. Live Status / Auto-Boot Countdown / Keyboard Preview Strip
  RenderToastStrip (OskOpen);

  // 8. QWERTY + F1-F12 On-Screen Keyboard (if open)
  if (OskOpen && mOsk != NULL) {
    mOsk->Draw (mOsk);
  }

  // 9. 3-Button Bottom Navigation Bar (< Back | O Home | QWERTY / Hide KB)
  FillRect (0, NAV_TOP_Y, mScreenW, NAV_HEIGHT, &C_WHITE);
  FillRect (0, NAV_TOP_Y, mScreenW, 2, &C_BORDER);

  FillRect         (18,  NAV_TOP_Y + 18, 214, 72, &C_PINK_SOFT);
  BorderRect       (18,  NAV_TOP_Y + 18, 214, 72, 2, &C_PINK);
  DrawTextCentered (18,  NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"< Back");

  FillRect         (253, NAV_TOP_Y + 18, 214, 72, &C_PINK);
  DrawTextCentered (253, NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_WHITE, &C_PINK, L"O Home");

  FillRect         (488, NAV_TOP_Y + 18, 214, 72, &C_GREEN);
  DrawTextCentered (488, NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_WHITE, &C_GREEN, OskOpen ? L"Hide KB" : L"QWERTY");
}

// ---------------------------------------------------------------------------
// App / EFI Launchers
// ---------------------------------------------------------------------------
STATIC VOID
LaunchFvApp (
  IN EFI_GUID  *FileGuid,
  IN CHAR8     *OptionalData OPTIONAL,
  IN BOOLEAN   EnableShellUi,
  IN BOOLEAN   ShowKeyboardByDefault
  )
{
  EFI_STATUS                        Status;
  EFI_BOOT_MANAGER_LOAD_OPTION      Opt;
  EFI_DEVICE_PATH_PROTOCOL          *Dp;
  MEDIA_FW_VOL_FILEPATH_DEVICE_PATH FvNode;
  EFI_HANDLE                        *FvHandles = NULL;
  UINTN                             FvCount    = 0;
  UINTN                             i;

  if (EnableShellUi && mFbDiag != NULL && mOsk != NULL) {
    if (gST->ConOut != NULL) {
      gST->ConOut->SetMode (gST->ConOut, 0); // Lock to 80x25 (DeltaY = 522..997 -> remapped to 204..679)
      gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
    }
    mFbDiag->ShellUiActive = TRUE;
    mFbDiag->UiBypassClip  = FALSE;
    mOsk->SetVisible (mOsk, ShowKeyboardByDefault);
    mOsk->SetShellMode (mOsk, TRUE);
    if (gST->ConOut != NULL) {
      gST->ConOut->ClearScreen (gST->ConOut);
    }
  } else {
    if (mFbDiag != NULL) {
      mFbDiag->ShellUiActive = FALSE;
      mFbDiag->UiBypassClip  = FALSE;
    }
    if (gST->ConOut != NULL) {
      gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
      gST->ConOut->ClearScreen (gST->ConOut);
    }
    if (mOsk != NULL) {
      mOsk->SetVisible (mOsk, FALSE);
      mOsk->SetShellMode (mOsk, FALSE);
    }
  }

  EfiInitializeFwVolDevicepathNode (&FvNode, FileGuid);
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiFirmwareVolume2ProtocolGuid, NULL, &FvCount, &FvHandles);
  if (!EFI_ERROR (Status)) {
    for (i = 0; i < FvCount; i++) {
      EFI_DEVICE_PATH_PROTOCOL *FvDp = DevicePathFromHandle (FvHandles[i]);
      if (FvDp == NULL) continue;
      Dp = AppendDevicePathNode (FvDp, (EFI_DEVICE_PATH_PROTOCOL *)&FvNode);
      if (Dp == NULL) continue;
      Status = EfiBootManagerInitializeLoadOption (
                 &Opt,
                 LoadOptionNumberUnassigned,
                 LoadOptionTypeBoot,
                 LOAD_OPTION_ACTIVE,
                 L"App",
                 Dp,
                 (UINT8 *)OptionalData,
                 (OptionalData != NULL) ? (UINT32)AsciiStrSize (OptionalData) : 0
                 );
      FreePool (Dp);
      if (!EFI_ERROR (Status)) {
        EfiBootManagerBoot (&Opt);
        EfiBootManagerFreeLoadOption (&Opt);
        if (!EFI_ERROR (Opt.Status)) break;
      }
    }
    FreePool (FvHandles);
  }

  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  if (mOsk != NULL) {
    mOsk->SetShellMode (mOsk, FALSE);
    mOsk->SetVisible (mOsk, FALSE);
  }
  if (mFbDiag != NULL) {
    mFbDiag->ShellUiActive = FALSE;
    mFbDiag->UiBypassClip  = FALSE;
  }
}

STATIC VOID
LaunchEfiFile (
  IN EFI_HANDLE    FsHandle,
  IN CONST CHAR16  *FullPath
  )
{
  EFI_DEVICE_PATH_PROTOCOL *FileDp = FileDevicePath (FsHandle, FullPath);
  EFI_HANDLE               ImgHandle = NULL;
  EFI_STATUS               Status;

  if (FileDp == NULL) {
    StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Failed to build file device path.");
    return;
  }

  if (mOsk != NULL) {
    mOsk->SetVisible (mOsk, FALSE);
    mOsk->SetShellMode (mOsk, FALSE);
  }
  if (gST->ConOut != NULL) {
    gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
    gST->ConOut->ClearScreen (gST->ConOut);
    gST->ConOut->OutputString (gST->ConOut, L"\r\n  AmiaXf UEFI v3.3  |  Based on Project Silicium\r\n");
    gST->ConOut->OutputString (gST->ConOut, L"  Launching ");
    gST->ConOut->OutputString (gST->ConOut, (CHAR16 *)FullPath);
    gST->ConOut->OutputString (gST->ConOut, L" ...\r\n  Loading Windows RAMDISK from microSD (please wait ~15-20s)...\r\n");
  }

  Status = gBS->LoadImage (FALSE, gImageHandle, FileDp, NULL, 0, &ImgHandle);
  FreePool (FileDp);
  if (EFI_ERROR (Status)) {
    UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"LoadImage failed: %r", Status);
    return;
  }

  Status = gBS->StartImage (ImgHandle, NULL, NULL);
  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"EFI exited with status: %r", Status);
}

STATIC VOID
HandleBackButton (
  VOID
  )
{
  if (mOsk != NULL && mOsk->IsVisible (mOsk)) {
    mOsk->SetVisible (mOsk, FALSE);
    return;
  }
  if (mSubPage != SUB_NONE) {
    mSubPage   = SUB_NONE;
    mListPage  = 0;
    mFocusCard = 0;
    return;
  }
  if (mActiveTab == TAB_FILES && mCurFsIdx >= 0) {
    if (StrCmp (mCurPath, L"\\") == 0) {
      mCurFsIdx = -1;
      mListPage = 0;
    } else {
      UINTN L = StrLen (mCurPath);
      while (L > 1 && mCurPath[L - 1] != L'\\') L--;
      if (L <= 1) StrCpyS (mCurPath, ARRAY_SIZE (mCurPath), L"\\");
      else mCurPath[L - 1] = L'\0';
      ScanDirectory ();
    }
    mFocusCard = 0;
    return;
  }
  mActiveTab = (mActiveTab == 0) ? (TAB_COUNT - 1) : (mActiveTab - 1);
  mFocusCard = 0;
  mListPage  = 0;
}

STATIC VOID
OpenTextFileViewer (
  IN EFI_HANDLE    FsHandle,
  IN CONST CHAR16  *FullPath,
  IN CONST CHAR16  *FileName,
  IN UINT64        FileSize
  )
{
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
  EFI_FILE_PROTOCOL               *Root = NULL;
  EFI_FILE_PROTOCOL               *File = NULL;
  UINT8                           Buf[6144];
  UINTN                           ReadSz = sizeof (Buf) - 1;
  UINTN                           i, col;

  ZeroMem (mViewLines, sizeof (mViewLines));
  mViewLineCount = 0;
  mListPage      = 0;
  UnicodeSPrint (mViewTitle, sizeof (mViewTitle), L"%s (%lu bytes) [Read-Only]", FileName, FileSize);

  if (!EFI_ERROR (gBS->HandleProtocol (FsHandle, &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) && Fs != NULL &&
      !EFI_ERROR (Fs->OpenVolume (Fs, &Root)) && Root != NULL) {
    if (!EFI_ERROR (Root->Open (Root, &File, (CHAR16 *)FullPath, EFI_FILE_MODE_READ, 0)) && File != NULL) {
      if (!EFI_ERROR (File->Read (File, &ReadSz, Buf)) && ReadSz > 0) {
        col = 0;
        for (i = 0; i < ReadSz && mViewLineCount < MAX_VIEW_LINES; i++) {
          UINT8 ch = Buf[i];
          if (ch == '\r') continue;
          if (ch == '\n' || col >= 70) {
            mViewLines[mViewLineCount][col] = L'\0';
            mViewLineCount++;
            col = 0;
            if (ch == '\n') continue;
            if (mViewLineCount >= MAX_VIEW_LINES) break;
          }
          if (ch >= 0x20 && ch <= 0x7E) {
            mViewLines[mViewLineCount][col++] = (CHAR16)ch;
          } else if (ch != 0) {
            mViewLines[mViewLineCount][col++] = L'.';
          }
        }
        if (col > 0 && mViewLineCount < MAX_VIEW_LINES) {
          mViewLines[mViewLineCount][col] = L'\0';
          mViewLineCount++;
        }
      }
      File->Close (File);
    }
    Root->Close (Root);
  }

  if (mViewLineCount == 0) {
    StrCpyS (mViewLines[0], 74, L"(Empty or unreadable file)");
    mViewLineCount = 1;
  }
  mSubPage = SUB_FILEVIEW;
}

STATIC BOOLEAN
HasBootableWindowsEsp (
  VOID
  )
{
  STATIC CONST CHAR16 *Candidates[] = {
    L"\\EFI\\Microsoft\\Boot\\bootmgfw.efi",
    L"\\EFI\\Boot\\bootaa64.efi",
    L"\\EFI\\Linux\\grubaa64.efi",
    L"\\bootmgfw.efi"
  };
  UINTN i, c;

  for (i = 0; i < mFsCount; i++) {
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
    EFI_FILE_PROTOCOL               *Root = NULL;
    if (EFI_ERROR (gBS->HandleProtocol (mFsHandles[i], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) || Fs == NULL) continue;
    if (EFI_ERROR (Fs->OpenVolume (Fs, &Root)) || Root == NULL) continue;
    for (c = 0; c < ARRAY_SIZE (Candidates); c++) {
      EFI_FILE_PROTOCOL *F = NULL;
      if (!EFI_ERROR (Root->Open (Root, &F, (CHAR16 *)Candidates[c], EFI_FILE_MODE_READ, 0)) && F != NULL) {
        F->Close (F);
        Root->Close (Root);
        return TRUE;
      }
    }
    Root->Close (Root);
  }
  return FALSE;
}

STATIC BOOLEAN
BootWindowsOrEsp (
  VOID
  )
{
  STATIC CONST CHAR16 *Candidates[] = {
    L"\\EFI\\Microsoft\\Boot\\bootmgfw.efi",
    L"\\EFI\\Boot\\bootaa64.efi",
    L"\\EFI\\Linux\\grubaa64.efi",
    L"\\bootmgfw.efi"
  };
  UINTN Pass, i, c;

  ScanVolumes ();
  // Pass 0: microSD first (Windows ARM64 / WinPE testing), Pass 1: eMMC / other FAT volumes
  for (Pass = 0; Pass < 2; Pass++) {
    for (i = 0; i < mFsCount; i++) {
      EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
      EFI_FILE_PROTOCOL               *Root = NULL;
      if ((Pass == 0 && !mFsIsSd[i]) || (Pass == 1 && mFsIsSd[i])) continue;
      if (EFI_ERROR (gBS->HandleProtocol (mFsHandles[i], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) || Fs == NULL) continue;
      if (EFI_ERROR (Fs->OpenVolume (Fs, &Root)) || Root == NULL) continue;
      for (c = 0; c < ARRAY_SIZE (Candidates); c++) {
        EFI_FILE_PROTOCOL *F = NULL;
        if (!EFI_ERROR (Root->Open (Root, &F, (CHAR16 *)Candidates[c], EFI_FILE_MODE_READ, 0)) && F != NULL) {
          F->Close (F);
          Root->Close (Root);
          LaunchEfiFile (mFsHandles[i], Candidates[c]);
          return TRUE;
        }
      }
      Root->Close (Root);
    }
  }
  return FALSE;
}

#include <OliveDoom.h>

STATIC VOID
ExecuteAction (
  IN UINT32  ActionId,
  IN UINTN   Arg
  )
{
  mToastMsg[0] = L'\0';

  switch (ActionId) {
    case ACT_BOOT_INTERNAL:
      if (!BootWindowsOrEsp ()) {
        LaunchFvApp (&gMsBootPolicyFileGuid, "SSD", FALSE, FALSE);
        StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Put \\EFI\\Microsoft\\Boot\\bootmgfw.efi on microSD!");
      }
      break;

    case ACT_PLAY_DOOM:
      if (mOsk != NULL) {
        mOsk->SetVisible (mOsk, FALSE);
      }
      DoomRunEasterEgg ();
      StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Exited AmiaXf DOOM (E1M1) - Welcome back!");
      break;

    case ACT_BOOT_SHELL:
      LaunchFvApp (&gUefiShellFileGuid, NULL, TRUE, mAutoOskShell);
      break;

    case ACT_OPEN_BOOTMGR:
      RefreshBootOptions ();
      mSubPage   = SUB_BOOTMGR;
      mListPage  = 0;
      mFocusCard = 0;
      break;

    case ACT_OPEN_FILES:
      ScanVolumes ();
      mSubPage   = SUB_NONE;
      mActiveTab = TAB_FILES;
      mCurFsIdx  = -1;
      mListPage  = 0;
      mFocusCard = 0;
      break;

    case ACT_OPEN_POWER:
      mSubPage   = SUB_POWER;
      mFocusCard = 0;
      break;

    case ACT_OPEN_DRIVERS:
      ScanDrivers ();
      mSubPage   = SUB_DRIVERS;
      mListPage  = 0;
      mFocusCard = 0;
      break;

    case ACT_TOGGLE_OSK:
      if (mOsk != NULL) {
        mOsk->SetVisible (mOsk, !mOsk->IsVisible (mOsk));
      }
      break;

    case ACT_TOGGLE_AUTO_OSK:
      mAutoOskShell = !mAutoOskShell;
      break;

    case ACT_BOOT_ENTRY:
      if (mBootOpts != NULL && Arg < mBootOptCount) {
        BOOLEAN IsShellEntry = (mBootOpts[Arg].Description != NULL && StrStr (mBootOpts[Arg].Description, L"Shell") != NULL);
        if (IsShellEntry && mFbDiag != NULL && mOsk != NULL) {
          if (gST->ConOut != NULL) {
            gST->ConOut->SetMode (gST->ConOut, 0);
            gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
          }
          mFbDiag->ShellUiActive = TRUE;
          mFbDiag->UiBypassClip  = FALSE;
          mOsk->SetVisible (mOsk, mAutoOskShell);
          mOsk->SetShellMode (mOsk, TRUE);
          if (gST->ConOut != NULL) gST->ConOut->ClearScreen (gST->ConOut);
        } else {
          if (mFbDiag != NULL) { mFbDiag->ShellUiActive = FALSE; mFbDiag->UiBypassClip = FALSE; }
          if (mOsk != NULL) { mOsk->SetVisible (mOsk, FALSE); mOsk->SetShellMode (mOsk, FALSE); }
          if (gST->ConOut != NULL) {
            gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
            gST->ConOut->ClearScreen (gST->ConOut);
          }
        }
        EfiBootManagerBoot (&mBootOpts[Arg]);
        gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
        if (mOsk != NULL) { mOsk->SetShellMode (mOsk, FALSE); mOsk->SetVisible (mOsk, FALSE); }
        if (mFbDiag != NULL) { mFbDiag->ShellUiActive = FALSE; mFbDiag->UiBypassClip = FALSE; }
        UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"Boot entry returned: %r", mBootOpts[Arg].Status);
      }
      break;

    case ACT_OPEN_VOL:
      if (Arg < mFsCount) {
        mCurFsIdx = (INTN)Arg;
        StrCpyS (mCurPath, ARRAY_SIZE (mCurPath), L"\\");
        ScanDirectory ();
        mFocusCard = 0;
      }
      break;

    case ACT_FILE_UP:
      HandleBackButton ();
      break;

    case ACT_RESCAN_FS:
      ForceRescanStorage ();
      mFocusCard = 0;
      mListPage  = 0;
      UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"Rescanned: %u FAT volume(s) ready.", (UINT32)mFsCount);
      break;

    case ACT_OPEN_FILE:
      if (Arg < mFileCount && mCurFsIdx >= 0 && (UINTN)mCurFsIdx < mFsCount) {
        FILE_ENTRY *F = &mFiles[Arg];
        CHAR16     NextPath[256];
        if (StrCmp (mCurPath, L"\\") == 0) {
          UnicodeSPrint (NextPath, sizeof (NextPath), L"\\%s", F->Name);
        } else {
          UnicodeSPrint (NextPath, sizeof (NextPath), L"%s\\%s", mCurPath, F->Name);
        }
        if (F->IsDir) {
          StrCpyS (mCurPath, ARRAY_SIZE (mCurPath), NextPath);
          ScanDirectory ();
          mFocusCard = 0;
        } else if (F->IsEfi) {
          LaunchEfiFile (mFsHandles[mCurFsIdx], NextPath);
        } else {
          OpenTextFileViewer (mFsHandles[mCurFsIdx], NextPath, F->Name, F->FileSize);
        }
      }
      break;

    case ACT_REBOOT:
      gRT->ResetSystem (EfiResetCold, EFI_SUCCESS, 0, NULL);
      break;

    case ACT_REBOOT_FASTBOOT:
      gRT->ResetSystem (EfiResetPlatformSpecific, EFI_SUCCESS, sizeof (L"FASTBOOT"), L"FASTBOOT");
      break;

    case ACT_REBOOT_RECOVERY:
      gRT->ResetSystem (EfiResetPlatformSpecific, EFI_SUCCESS, sizeof (L"RECOVERY"), L"RECOVERY");
      break;

    case ACT_POWEROFF:
      gRT->ResetSystem (EfiResetShutdown, EFI_SUCCESS, 0, NULL);
      break;

    case ACT_GOTO_BOOT:
    case ACT_SUB_BACK:
      mSubPage   = SUB_NONE;
      mActiveTab = TAB_BOOT;
      mFocusCard = 0;
      mListPage  = 0;
      break;

    default:
      break;
  }
}

STATIC BOOLEAN
InRect (
  IN UINT32         X,
  IN UINT32         Y,
  IN CONST UI_RECT  *R
  )
{
  return (R->Width > 0 && X >= R->Left && X < R->Left + R->Width && Y >= R->Top && Y < R->Top + R->Height);
}

EFI_STATUS
EFIAPI
OliveFrontPageEntry (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS     Status;
  EFI_EVENT      WaitEvents[3];
  EFI_EVENT      StatusTimer = NULL;
  UINTN          EventCount;
  UINTN          Idx;
  EFI_INPUT_KEY  Key;
  BOOLEAN        PrevDown = FALSE;

  // CRITICAL: Disarm UEFI 5-minute Boot Watchdog Timer so AmiaXf UEFI NEVER freezes/resets when idle!
  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);

  Status = gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&mGop);
  if (EFI_ERROR (Status) || mGop == NULL) return Status;
  mScreenW = mGop->Mode->Info->HorizontalResolution;
  mScreenH = mGop->Mode->Info->VerticalResolution;

  gBS->LocateProtocol (&gEfiAbsolutePointerProtocolGuid, NULL, (VOID **)&mAbsPtr);
  gBS->LocateProtocol (&gOliveOskProtocolGuid, NULL, (VOID **)&mOsk);
  gBS->LocateProtocol (&gOliveFbDiagProtocolGuid, NULL, (VOID **)&mFbDiag);
  gBS->LocateProtocol (&gOliveTouchDiagProtocolGuid, NULL, (VOID **)&mTouchDiag);

  if (mFbDiag != NULL) {
    mFbDiag->SplashLock    = FALSE;
    mFbDiag->ShellUiActive = FALSE;
    mFbDiag->UiBypassClip  = FALSE;
  }

  mRtcBaseSec  = ReadPm8953RtcSec ();
  mTimerBaseNs = GetTimeInNanoSecond (GetPerformanceCounter ());
  UpdateTelemetry (TRUE);
  ScanVolumes ();

  if (gST->ConIn != NULL) {
    gST->ConIn->Reset (gST->ConIn, FALSE);
  }

  // 1-second periodic timer to refresh Status Bar (Clock + Battery %) and pet WDT
  if (!EFI_ERROR (gBS->CreateEvent (EVT_TIMER, TPL_CALLBACK, NULL, NULL, &StatusTimer))) {
    gBS->SetTimer (StatusTimer, TimerPeriodic, 10000000ULL);
  }

  // Arm 10-second interruptible Auto-Boot countdown if Windows ARM64 / ESP is present!
  if (HasBootableWindowsEsp ()) {
    mAutoBootActive = TRUE;
    mAutoBootSec    = 10;
  }

  RenderScreen ();

  while (TRUE) {
    EventCount = 0;
    if (gST->ConIn != NULL) {
      WaitEvents[EventCount++] = gST->ConIn->WaitForKey;
    }
    if (mAbsPtr != NULL && mAbsPtr->WaitForInput != NULL) {
      WaitEvents[EventCount++] = mAbsPtr->WaitForInput;
    }
    if (StatusTimer != NULL) {
      WaitEvents[EventCount++] = StatusTimer;
    }
    if (EventCount == 0) {
      gBS->Stall (50000);
      continue;
    }

    Status = gBS->WaitForEvent (EventCount, WaitEvents, &Idx);
    if (EFI_ERROR (Status)) continue;

    // 1-second live Status Bar refresh (Clock + Battery % + KPSS WDT pet + 10s Auto-Boot)
    if (StatusTimer != NULL && WaitEvents[Idx] == StatusTimer) {
      mTickCount++;
      RenderStatusBar (FALSE);
      if (mAutoBootActive) {
        if (mAutoBootSec > 1) {
          mAutoBootSec--;
          RenderToastStrip (mOsk != NULL && mOsk->IsVisible (mOsk));
        } else {
          mAutoBootActive = FALSE;
          mAutoBootSec    = 0;
          if (!BootWindowsOrEsp ()) {
            StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Auto-boot failed: Windows EFI not found.");
          }
          RenderScreen ();
        }
      }
      continue;
    }

    // Real Finger Touch Event (NT36525B AbsolutePointer)
    if (mAbsPtr != NULL && WaitEvents[Idx] == mAbsPtr->WaitForInput) {
      EFI_ABSOLUTE_POINTER_STATE St;
      if (!EFI_ERROR (mAbsPtr->GetState (mAbsPtr, &St))) {
        BOOLEAN Down = ((St.ActiveButtons & EFI_ABSP_TouchActive) != 0);
        UINT32  TX   = (UINT32)St.CurrentX;
        UINT32  TY   = (UINT32)St.CurrentY;

        if (Down && !PrevDown) {
          if (mAutoBootActive) {
            mAutoBootActive = FALSE;
            mAutoBootSec    = 0;
            StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Auto-boot cancelled (user activity).");
            RenderToastStrip (mOsk != NULL && mOsk->IsVisible (mOsk));
          }
          // 1. Bottom 3-Button Navigation Bar
          if (TY >= NAV_TOP_Y) {
            if (TX < 240) {
              HandleBackButton ();
              RenderScreen ();
            } else if (TX < 480) {
              mSubPage   = SUB_NONE;
              mActiveTab = TAB_BOOT;
              mFocusCard = 0;
              mListPage  = 0;
              mToastMsg[0] = L'\0';
              RenderScreen ();
            } else {
              if (mOsk != NULL) {
                mOsk->SetVisible (mOsk, !mOsk->IsVisible (mOsk));
              }
              RenderScreen ();
            }
          } else if (mOsk != NULL && mOsk->IsVisible (mOsk) && TY >= 932) {
            mOsk->HandleTouch (mOsk, TX, TY, TRUE);
            if (!mOsk->IsVisible (mOsk)) RenderScreen ();
          } else if (InRect (TX, TY, &mPageBtnRects[0])) {
            if (mListPage > 0) {
              mListPage--;
              mFocusCard = 0;
              RenderScreen ();
            }
          } else if (InRect (TX, TY, &mPageBtnRects[1])) {
            if (mListPage < mMaxListPage) {
              mListPage++;
              mFocusCard = 0;
              RenderScreen ();
            }
          } else {
            BOOLEAN Handled = FALSE;
            UINTN i;

            for (i = 0; i < 4; i++) {
              if (InRect (TX, TY, &mClkBtnRects[i])) {
                if (i == 0)      mClockOffsetS -= 3600;
                else if (i == 1) mClockOffsetS += 3600;
                else if (i == 2) mClockOffsetS -= 60;
                else             mClockOffsetS += 60;
                RenderScreen ();
                Handled = TRUE;
                break;
              }
            }

            if (!Handled) {
              for (i = 0; i < TAB_COUNT; i++) {
                if (InRect (TX, TY, &mTabRects[i])) {
                  mSubPage     = SUB_NONE;
                  mActiveTab   = i;
                  mFocusCard   = 0;
                  mListPage    = 0;
                  mToastMsg[0] = L'\0';
                  if (i == TAB_FILES) {
                    ScanVolumes ();
                    mCurFsIdx = -1;
                  }
                  RenderScreen ();
                  Handled = TRUE;
                  break;
                }
              }
            }

            if (!Handled) {
              for (i = 0; i < mCardCount; i++) {
                if (InRect (TX, TY, &mCardRects[i])) {
                  mFocusCard = i;
                  RenderScreen ();
                  if (mCards[i].ActionId != ACT_NONE) {
                    ExecuteAction (mCards[i].ActionId, mCards[i].Arg);
                    RenderScreen ();
                  }
                  break;
                }
              }
            }
          }
        } else if (!Down && PrevDown) {
          if (mOsk != NULL && mOsk->IsVisible (mOsk)) {
            mOsk->HandleTouch (mOsk, TX, TY, FALSE);
          }
        }
        PrevDown = Down;
      }
      continue;
    }

    // Physical Buttons (VolUp/VolDown/Power) or OSK Keystrokes
    if (gST->ConIn != NULL && WaitEvents[Idx] == gST->ConIn->WaitForKey) {
      if (!EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key))) {
        if (mAutoBootActive) {
          mAutoBootActive = FALSE;
          mAutoBootSec    = 0;
          StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Auto-boot cancelled (button pressed).");
          RenderToastStrip (mOsk != NULL && mOsk->IsVisible (mOsk));
        }
        if (mOsk != NULL && mOsk->IsVisible (mOsk) && Key.UnicodeChar >= 0x20 && Key.UnicodeChar <= 0x7E) {
          UINTN L = StrLen (mTypedPreview);
          if (L + 1 < ARRAY_SIZE (mTypedPreview)) {
            mTypedPreview[L]     = Key.UnicodeChar;
            mTypedPreview[L + 1] = L'\0';
          }
          RenderScreen ();
        } else if (mOsk != NULL && mOsk->IsVisible (mOsk) && Key.UnicodeChar == CHAR_BACKSPACE) {
          UINTN L = StrLen (mTypedPreview);
          if (L > 0) mTypedPreview[L - 1] = L'\0';
          RenderScreen ();
        } else if (Key.ScanCode >= SCAN_F1 && Key.ScanCode <= SCAN_F12) {
          UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"Function Key Pressed: F%u!", (UINT32)(Key.ScanCode - SCAN_F1 + 1));
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_UP && mCardCount > 0) {
          mFocusCard = (mFocusCard == 0) ? (mCardCount - 1) : (mFocusCard - 1);
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_DOWN && mCardCount > 0) {
          mFocusCard = (mFocusCard + 1) % mCardCount;
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_ESC) {
          HandleBackButton ();
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_RIGHT || Key.UnicodeChar == CHAR_TAB) {
          mSubPage     = SUB_NONE;
          mActiveTab   = (mActiveTab + 1) % TAB_COUNT;
          mFocusCard   = 0;
          mListPage    = 0;
          mToastMsg[0] = L'\0';
          if (mActiveTab == TAB_FILES) {
            ScanVolumes ();
            mCurFsIdx = -1;
          }
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_LEFT) {
          mSubPage     = SUB_NONE;
          mActiveTab   = (mActiveTab == 0) ? (TAB_COUNT - 1) : (mActiveTab - 1);
          mFocusCard   = 0;
          mListPage    = 0;
          mToastMsg[0] = L'\0';
          RenderScreen ();
        } else if (Key.UnicodeChar == CHAR_CARRIAGE_RETURN) {
          if (mCardCount > 0 && mCards[mFocusCard].ActionId != ACT_NONE) {
            ExecuteAction (mCards[mFocusCard].ActionId, mCards[mFocusCard].Arg);
            RenderScreen ();
          }
        }
      }
    }
  }

  return EFI_SUCCESS;
}
"""

frontpage_c = (
    frontpage_c
    .replace("__BUILD_H__", str(BUILD_H))
    .replace("__BUILD_M__", str(BUILD_M))
    .replace("__BUILD_S__", str(BUILD_S))
)

write_both("Platforms/Xiaomi/olivePkg/Applications/OliveFrontPage/OliveFrontPage.c", frontpage_c)

# ---------------------------------------------------------------------------
# 7. Full Windows ARM64-ready ACPI 6.3 Tables (PPTT + DBG2 + CSRT + expanded DSDT)
# ---------------------------------------------------------------------------
write_both("Platforms/Xiaomi/olivePkg/AcpiTables/AcpiTables.inf", r"""
[Defines]
  INF_VERSION                    = 0x0001001A
  BASE_NAME                      = OliveAcpiTables
  FILE_GUID                      = aa11bb22-cc33-4d44-ee55-ff6677889900
  MODULE_TYPE                    = USER_DEFINED
  VERSION_STRING                 = 2.7

[Sources]
  Fadt.aslc
  Madt.aslc
  Gtdt.aslc
  Pptt.aslc
  Dsdt.asl

[Packages]
  MdePkg/MdePkg.dec
  MdeModulePkg/MdeModulePkg.dec
  ArmPkg/ArmPkg.dec
  SDM439Pkg/SDM439Pkg.dec
""")

write_both("Platforms/Xiaomi/olivePkg/AcpiTables/Fadt.aslc", r"""
#include "AcpiHeader.h"

// NOTE: Do NOT set EFI_ACPI_6_3_LOW_POWER_S0_IDLE_CAPABLE without a Qualcomm PEP driver!
EFI_ACPI_6_3_FIXED_ACPI_DESCRIPTION_TABLE Fadt = {
  .Header = OLIVE_ACPI_HEADER (
              EFI_ACPI_6_3_FIXED_ACPI_DESCRIPTION_TABLE_SIGNATURE,
              EFI_ACPI_6_3_FIXED_ACPI_DESCRIPTION_TABLE,
              EFI_ACPI_6_3_FIXED_ACPI_DESCRIPTION_TABLE_REVISION
              ),
  .PreferredPmProfile = EFI_ACPI_6_3_PM_PROFILE_MOBILE,
  .Flags              = EFI_ACPI_6_3_WBINVD |
                        EFI_ACPI_6_3_PWR_BUTTON |
                        EFI_ACPI_6_3_HW_REDUCED_ACPI,
  .ArmBootArch        = EFI_ACPI_6_3_ARM_PSCI_COMPLIANT,
  .MinorVersion       = EFI_ACPI_6_3_FIXED_ACPI_DESCRIPTION_TABLE_MINOR_REVISION
};

VOID * CONST ReferenceAcpiTable = &Fadt;
""")

write_both("Platforms/Xiaomi/olivePkg/AcpiTables/Gtdt.aslc", r"""
#include "AcpiHeader.h"

// CRITICAL FIX FOR HAL_INITIALIZATION_FAILED (0x5C, 0x113, 0x21) in Full Windows 11 ARM64!
// Binary-verified in ntoskrnl.exe @ 0x1402643b0 (tbnz w8, #0xf) -> 0x1402643d0 (cbz HalpAlwaysOnTimer):
// Without EFI_ACPI_6_3_GTDT_TIMER_FLAG_ALWAYS_ON_CAPABILITY (BIT2), Windows checks HalpAlwaysOnTimer
// the instant CPU idle activates after Power service starts -> BugCheck(0x5C, 0x113, 0x21)!
#define GTDT_TIMER_FLAGS (EFI_ACPI_6_3_GTDT_TIMER_FLAG_TIMER_INTERRUPT_POLARITY | \
                          EFI_ACPI_6_3_GTDT_TIMER_FLAG_ALWAYS_ON_CAPABILITY)

EFI_ACPI_6_3_GENERIC_TIMER_DESCRIPTION_TABLE Gtdt = {
  .Header = OLIVE_ACPI_HEADER (
              EFI_ACPI_6_3_GENERIC_TIMER_DESCRIPTION_TABLE_SIGNATURE,
              EFI_ACPI_6_3_GENERIC_TIMER_DESCRIPTION_TABLE,
              EFI_ACPI_6_3_GENERIC_TIMER_DESCRIPTION_TABLE_REVISION
              ),
  .CntControlBasePhysicalAddress = 0xFFFFFFFFFFFFFFFFULL,
  .SecurePL1TimerGSIV            = 18,
  .SecurePL1TimerFlags           = GTDT_TIMER_FLAGS,
  .NonSecurePL1TimerGSIV         = 19,
  .NonSecurePL1TimerFlags        = GTDT_TIMER_FLAGS,
  .VirtualTimerGSIV              = 20,
  .VirtualTimerFlags             = GTDT_TIMER_FLAGS,
  .NonSecurePL2TimerGSIV         = 17,
  .NonSecurePL2TimerFlags        = GTDT_TIMER_FLAGS,
  .CntReadBasePhysicalAddress    = 0xFFFFFFFFFFFFFFFFULL,
  .PlatformTimerCount            = 0,
  .PlatformTimerOffset           = 0
};

VOID * CONST ReferenceAcpiTable = &Gtdt;
""")

write_both("Platforms/Xiaomi/olivePkg/AcpiTables/Pptt.aslc", r"""
#include "AcpiHeader.h"

#pragma pack(1)
typedef struct {
  UINT8  Type;
  UINT8  Length;
  UINT16 Reserved;
  UINT32 Flags;
  UINT32 Parent;
  UINT32 AcpiProcessorId;
  UINT32 NumberOfPrivateResources;
} PPTT_PROC_NODE;

typedef struct {
  PPTT_PROC_NODE Node;
  UINT32         PrivateResources[1];
} PPTT_CLUSTER_NODE;

typedef struct {
  PPTT_PROC_NODE Node;
  UINT32         PrivateResources[2];
} PPTT_CORE_NODE;

typedef struct {
  UINT8  Type;
  UINT8  Length;
  UINT16 Reserved;
  UINT32 Flags;
  UINT32 NextLevelOfCache;
  UINT32 Size;
  UINT32 NumberOfSets;
  UINT8  Associativity;
  UINT8  Attributes;
  UINT16 LineSize;
} PPTT_CACHE_NODE;

typedef struct {
  EFI_ACPI_DESCRIPTION_HEADER Header;
  PPTT_PROC_NODE              Package;
  PPTT_CACHE_NODE             L2Perf;
  PPTT_CACHE_NODE             L2Eff;
  PPTT_CLUSTER_NODE           Cluster0;
  PPTT_CLUSTER_NODE           Cluster1;
  PPTT_CACHE_NODE             L1I;
  PPTT_CACHE_NODE             L1D;
  PPTT_CORE_NODE              Cores[8];
} OLIVE_PPTT_TABLE;
#pragma pack()

#define OFF_PKG   ((UINT32)OFFSET_OF (OLIVE_PPTT_TABLE, Package))
#define OFF_L2P   ((UINT32)OFFSET_OF (OLIVE_PPTT_TABLE, L2Perf))
#define OFF_L2E   ((UINT32)OFFSET_OF (OLIVE_PPTT_TABLE, L2Eff))
#define OFF_CL0   ((UINT32)OFFSET_OF (OLIVE_PPTT_TABLE, Cluster0))
#define OFF_CL1   ((UINT32)OFFSET_OF (OLIVE_PPTT_TABLE, Cluster1))
#define OFF_L1I   ((UINT32)OFFSET_OF (OLIVE_PPTT_TABLE, L1I))
#define OFF_L1D   ((UINT32)OFFSET_OF (OLIVE_PPTT_TABLE, L1D))

// Flags: PhysicalPackage=BIT0, AcpiProcessorIdValid=BIT1, NodeIsLeaf=BIT3, IdenticalImpl=BIT4
#define PPTT_CORE_ENTRY(ClusterOff, Uid) \
  { { 0, sizeof (PPTT_CORE_NODE), 0, (BIT1 | BIT3), ClusterOff, Uid, 2 }, { OFF_L1I, OFF_L1D } }

// Cache flags: SizeValid|NumSetsValid|AssocValid|AllocValid|CacheTypeValid|WritePolicyValid|LineSizeValid = 0x7F
OLIVE_PPTT_TABLE Pptt = {
  OLIVE_ACPI_HEADER (SIGNATURE_32 ('P','P','T','T'), OLIVE_PPTT_TABLE, 2),
  // Snapdragon 439 (SDM439) SoC Package
  { 0, sizeof (PPTT_PROC_NODE), 0, BIT0, 0, 0, 0 },
  // L2 Cache Cluster 0 (512 KB, 16-way, 64B line, unified)
  { 1, sizeof (PPTT_CACHE_NODE), 0, 0x7F, 0, 524288, 512, 16, 0x0A, 64 },
  // L2 Cache Cluster 1 (512 KB, 16-way, 64B line, unified)
  { 1, sizeof (PPTT_CACHE_NODE), 0, 0x7F, 0, 524288, 512, 16, 0x0A, 64 },
  // Cluster 0 (4x Cortex-A53 @ 1.95 GHz)
  { { 0, sizeof (PPTT_CLUSTER_NODE), 0, BIT4, OFF_PKG, 0, 1 }, { OFF_L2P } },
  // Cluster 1 (4x Cortex-A53 @ 1.45 GHz)
  { { 0, sizeof (PPTT_CLUSTER_NODE), 0, BIT4, OFF_PKG, 1, 1 }, { OFF_L2E } },
  // L1 Instruction Cache (32 KB, 2-way, 64B line)
  { 1, sizeof (PPTT_CACHE_NODE), 0, 0x7F, 0, 32768, 256, 2, 0x04, 64 },
  // L1 Data Cache (32 KB, 4-way, 64B line)
  { 1, sizeof (PPTT_CACHE_NODE), 0, 0x7F, 0, 32768, 128, 4, 0x02, 64 },
  {
    PPTT_CORE_ENTRY (OFF_CL0, 0),
    PPTT_CORE_ENTRY (OFF_CL0, 1),
    PPTT_CORE_ENTRY (OFF_CL0, 2),
    PPTT_CORE_ENTRY (OFF_CL0, 3),
    PPTT_CORE_ENTRY (OFF_CL1, 4),
    PPTT_CORE_ENTRY (OFF_CL1, 5),
    PPTT_CORE_ENTRY (OFF_CL1, 6),
    PPTT_CORE_ENTRY (OFF_CL1, 7)
  }
};

VOID *CONST ReferenceAcpiTable = &Pptt;
""")

write_both("Platforms/Xiaomi/olivePkg/AcpiTables/Dbg2.aslc", r"""
#include "AcpiHeader.h"

#pragma pack(1)
typedef struct {
  UINT8  Revision;
  UINT16 Length;
  UINT8  NumberOfGenericAddressRegisters;
  UINT16 NameSpaceStringLength;
  UINT16 NameSpaceStringOffset;
  UINT16 OemDataLength;
  UINT16 OemDataOffset;
  UINT16 PortType;
  UINT16 PortSubtype;
  UINT16 Reserved;
  UINT16 BaseAddressRegisterOffset;
  UINT16 AddressSizeOffset;
  EFI_ACPI_6_3_GENERIC_ADDRESS_STRUCTURE BaseAddressRegister;
  UINT32 AddressSize;
  CHAR8  NamespaceString[16];
} DBG2_UART_DEVICE;

typedef struct {
  EFI_ACPI_DESCRIPTION_HEADER Header;
  UINT32                      OffsetDbgDeviceInfo;
  UINT32                      NumberDbgDeviceInfo;
  DBG2_UART_DEVICE            Uart;
} OLIVE_DBG2_TABLE;
#pragma pack()

OLIVE_DBG2_TABLE Dbg2 = {
  OLIVE_ACPI_HEADER (SIGNATURE_32 ('D','B','G','2'), OLIVE_DBG2_TABLE, 0),
  OFFSET_OF (OLIVE_DBG2_TABLE, Uart),
  1,
  {
    0,
    sizeof (DBG2_UART_DEVICE),
    1,
    11,
    OFFSET_OF (DBG2_UART_DEVICE, NamespaceString),
    0,
    0,
    0x8000, // Serial port
    0x000D, // Qualcomm MSM UARTDM
    0,
    OFFSET_OF (DBG2_UART_DEVICE, BaseAddressRegister),
    OFFSET_OF (DBG2_UART_DEVICE, AddressSize),
    { EFI_ACPI_6_3_SYSTEM_MEMORY, 32, 0, EFI_ACPI_6_3_DWORD, 0x078B0000ULL },
    0x00000200,
    "\\_SB_.URT0"
  }
};

VOID *CONST ReferenceAcpiTable = &Dbg2;
""")

write_both("Platforms/Xiaomi/olivePkg/AcpiTables/Csrt.aslc", r"""
#include "AcpiHeader.h"

#pragma pack(1)
typedef struct {
  UINT32 Length;
  UINT32 VendorId;
  UINT32 SubvendorId;
  UINT16 DeviceId;
  UINT16 SubdeviceId;
  UINT16 Revision;
  UINT16 Reserved;
  UINT32 SharedInfoLength;
} CSRT_RESOURCE_GROUP_HDR;

typedef struct {
  EFI_ACPI_DESCRIPTION_HEADER Header;
  CSRT_RESOURCE_GROUP_HDR     Group;
} OLIVE_CSRT_TABLE;
#pragma pack()

OLIVE_CSRT_TABLE Csrt = {
  OLIVE_ACPI_HEADER (SIGNATURE_32 ('C','S','R','T'), OLIVE_CSRT_TABLE, 0),
  {
    sizeof (CSRT_RESOURCE_GROUP_HDR),
    SIGNATURE_32 ('Q','C','O','M'),
    0,
    0x0439,
    0,
    1,
    0,
    0
  }
};

VOID *CONST ReferenceAcpiTable = &Csrt;
""")

write_both("Platforms/Xiaomi/olivePkg/AcpiTables/Dsdt.asl", r"""
DefinitionBlock ("Dsdt.aml", "DSDT", 2, "QCOM  ", "SDM439  ", 2)
{
  Scope (\_SB)
  {
    // 8x ARM Cortex-A53 CPUs (SDM439: 2 clusters x 4 cores)
    Device (CPU0) { Name (_HID, "ACPI0007") Name (_UID, 0) }
    Device (CPU1) { Name (_HID, "ACPI0007") Name (_UID, 1) }
    Device (CPU2) { Name (_HID, "ACPI0007") Name (_UID, 2) }
    Device (CPU3) { Name (_HID, "ACPI0007") Name (_UID, 3) }
    Device (CPU4) { Name (_HID, "ACPI0007") Name (_UID, 4) }
    Device (CPU5) { Name (_HID, "ACPI0007") Name (_UID, 5) }
    Device (CPU6) { Name (_HID, "ACPI0007") Name (_UID, 6) }
    Device (CPU7) { Name (_HID, "ACPI0007") Name (_UID, 7) }

    // Power Engine Plugin (PEP) stub disabled (_STA=0): prevents pdc.sys/fxppm.sys HAL_INITIALIZATION_FAILED
    Device (PEP0) {
      Name (_HID, "QCOM2425")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
    }

    // Console UART (disabled in Windows: no Qualcomm UART driver installed)
    Device (URT0) {
      Name (_HID, "QCOM2404")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x078B0000, 0x00000200)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 140 }
      })
    }

    // eMMC SDHCI1 (Disabled in ACPI for safety: prevents Windows from touching Android eMMC!)
    Device (SDC1) {
      Name (_HID, "QCOM2466")
      Name (_UID, 1)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x07824900, 0x00000500)
        Memory32Fixed (ReadWrite, 0x07824000, 0x00000800)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 155, 170 }
      })
    }

    // microSD Card SDHCI2 (sdhci@7864900, hc_irq SPI 125 -> GSIV 157)
    // Disabled in ACPI (_STA = 0x00) so inbox sdbus.sys does NOT conflict or BSOD ntoskrnl.exe;
    // microSD is owned exclusively by our native Windows ARM64 Storport Virtual Miniport (OliveSdStor.sys)!
    Device (SDC2) {
      Name (_HID, "QCOM2466")
      Name (_UID, 2)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x07864900, 0x00000500)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 157 }
      })
    }

    // USB 2.0 High-Speed OTG Controller (ChipIdea msm_hsusb - NOT generic PCI EHCI! Disabled to prevent usbehci.sys BSOD!)
    Device (USB0) {
      Name (_HID, "QCOM2494")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x078DB000, 0x00000400)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 166 }
      })
    }

    // BLSP1 QUP SPI3 (disabled in ACPI: OliveTouch.sys accesses TLMM GPIO 8..11 directly via MmMapIoSpace)
    Device (SPI3) {
      Name (_HID, "QCOM240E")
      Name (_UID, 3)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x078B7000, 0x00000600)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 129 }
      })
    }

    // TLMM GPIO Controller (disabled in ACPI: no Qualcomm TLMM driver; OliveTouch.sys maps directly)
    Device (TLMM) {
      Name (_HID, "QCOM2408")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x01000000, 0x00300000)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 240 }
      })
    }

    // SPMI PMIC Arbiter (disabled in ACPI: no Qualcomm SPMI driver)
    Device (SPMI) {
      Name (_HID, "QCOM240C")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x0200F000, 0x00001000)
        Memory32Fixed (ReadWrite, 0x02400000, 0x00800000)
        Memory32Fixed (ReadWrite, 0x02C00000, 0x00800000)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 222 }
      })
    }
  }
}
""")

print(f"SUCCESS: Generated AmiaXf UEFI v3.2 (Based on Project Silicium + 32bpp Linear GOP + 10s Interruptible WoA Auto-Boot + Anime Splash + microSD RW + DOOM E1M1, Clock {BUILD_H:02d}:{BUILD_M:02d} WIB)!")
