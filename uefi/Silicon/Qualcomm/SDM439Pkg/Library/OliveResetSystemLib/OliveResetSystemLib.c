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
