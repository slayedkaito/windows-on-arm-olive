#include <Uefi.h>
#include <Guid/FileInfo.h>
#include <Library/PlatformBootOptionsLib.h>

extern EFI_GUID gUefiShellFileGuid;

// olivePkg/Applications/OliveFrontPage/OliveFrontPage.inf FILE_GUID
STATIC EFI_GUID mOliveFrontPageFileGuid = {
  0x99112233, 0x0008, 0x4008, { 0x80, 0x08, 0xAA, 0xBB, 0xCC, 0xDD, 0x01, 0x08 }
};

// MdeModulePkg/Application/UiApp/UiApp.inf FILE_GUID
STATIC EFI_GUID mUiAppFileGuid = {
  0x462CAA21, 0x7614, 0x4503, { 0x83, 0x6E, 0x8A, 0xB6, 0xF4, 0x66, 0x23, 0x31 }
};

// olivePkg/Applications/OlivePowerOffApp/OlivePowerOffApp.inf FILE_GUID
STATIC EFI_GUID mOlivePowerOffFileGuid = {
  0x99112233, 0x0007, 0x4007, { 0x80, 0x07, 0xAA, 0xBB, 0xCC, 0xDD, 0x01, 0x07 }
};

STATIC EFI_PLATFORM_BOOT_OPTION mOliveBootOptions[] = {
  {
    L"Project Mu Modern UEFI (FrontPage)",
    &mOliveFrontPageFileGuid,
    LOAD_OPTION_ACTIVE
  },
  {
    L"UEFI Interactive Shell (Hold VolUp 1.2s to Exit)",
    &gUefiShellFileGuid,
    LOAD_OPTION_ACTIVE
  },
  {
    L"Classic UEFI Setup (UiApp)",
    &mUiAppFileGuid,
    LOAD_OPTION_ACTIVE
  },
  {
    L"Power Off Device (Clean Shutdown)",
    &mOlivePowerOffFileGuid,
    LOAD_OPTION_ACTIVE
  }
};

VOID
GetPlatformBootOptions (
  OUT EFI_PLATFORM_BOOT_OPTION **BootOption,
  OUT UINT8                     *BootOptionCount
  )
{
  *BootOption      = mOliveBootOptions;
  *BootOptionCount = (UINT8)ARRAY_SIZE (mOliveBootOptions);
}
