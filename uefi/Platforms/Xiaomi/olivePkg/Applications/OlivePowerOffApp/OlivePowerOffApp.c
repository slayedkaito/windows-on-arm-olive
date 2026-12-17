#include <Uefi.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiRuntimeServicesTableLib.h>
#include <Library/UefiLib.h>

EFI_STATUS
EFIAPI
OlivePowerOffAppEntry (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_INPUT_KEY Key;
  UINTN         Index;

  if (gST->ConOut != NULL) {
    gST->ConOut->ClearScreen (gST->ConOut);
    Print (L"\n==================================================\n");
    Print (L"  Xiaomi Redmi 8 (olive) - Clean Power Off\n");
    Print (L"==================================================\n\n");
    Print (L"  Press POWER (Enter)   : Shut Down Now\n");
    Print (L"  Press VolUp / VolDown : Cancel & Return to Menu\n\n");
  }

  if (gST->ConIn != NULL) {
    gST->ConIn->Reset (gST->ConIn, FALSE);
    gBS->WaitForEvent (1, &gST->ConIn->WaitForKey, &Index);
    if (!EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key))) {
      if (Key.UnicodeChar == CHAR_CARRIAGE_RETURN) {
        Print (L"  Shutting down cleanly via PS_HOLD + PM8953 PON...\n");
        gBS->Stall (200000);
        gRT->ResetSystem (EfiResetShutdown, EFI_SUCCESS, 0, NULL);
      }
    }
  }

  return EFI_SUCCESS;
}
