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
