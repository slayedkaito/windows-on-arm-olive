#include <Uefi.h>
#include <IndustryStandard/Acpi.h>
#include <Library/BaseLib.h>
#include <Library/DebugLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Protocol/AcpiTable.h>
#include <Protocol/FirmwareVolume2.h>

STATIC EFI_GUID mOliveAcpiTablesFileGuid = {
  0xaa11bb22, 0xcc33, 0x4d44, { 0xee, 0x55, 0xff, 0x66, 0x77, 0x88, 0x99, 0x00 }
};

EFI_STATUS
EFIAPI
OliveAcpiPlatformEntryPoint (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS                     Status;
  EFI_ACPI_TABLE_PROTOCOL        *AcpiTable;
  EFI_HANDLE                     *FvHandles = NULL;
  UINTN                          FvCount = 0;
  UINTN                          FvIdx;
  UINTN                          Installed = 0;

  Status = gBS->LocateProtocol (&gEfiAcpiTableProtocolGuid, NULL, (VOID **)&AcpiTable);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  Status = gBS->LocateHandleBuffer (
                  ByProtocol,
                  &gEfiFirmwareVolume2ProtocolGuid,
                  NULL,
                  &FvCount,
                  &FvHandles
                  );
  if (EFI_ERROR (Status)) {
    return Status;
  }

  for (FvIdx = 0; FvIdx < FvCount; FvIdx++) {
    EFI_FIRMWARE_VOLUME2_PROTOCOL *Fv2;
    UINTN                          Instance = 0;

    Status = gBS->HandleProtocol (FvHandles[FvIdx], &gEfiFirmwareVolume2ProtocolGuid, (VOID **)&Fv2);
    if (EFI_ERROR (Status)) {
      continue;
    }

    while (TRUE) {
      VOID   *Buffer = NULL;
      UINTN  Size = 0;
      UINT32 AuthStatus = 0;
      UINTN  TableKey = 0;

      Status = Fv2->ReadSection (
                      Fv2,
                      &mOliveAcpiTablesFileGuid,
                      EFI_SECTION_RAW,
                      Instance,
                      &Buffer,
                      &Size,
                      &AuthStatus
                      );
      if (EFI_ERROR (Status)) {
        break;
      }

      if (Buffer != NULL && Size >= sizeof (EFI_ACPI_DESCRIPTION_HEADER)) {
        EFI_ACPI_DESCRIPTION_HEADER *Hdr = (EFI_ACPI_DESCRIPTION_HEADER *)Buffer;
        UINTN TableLen = (Hdr->Length >= sizeof (EFI_ACPI_DESCRIPTION_HEADER) && Hdr->Length <= Size)
                           ? (UINTN)Hdr->Length
                           : Size;
        Status = AcpiTable->InstallAcpiTable (AcpiTable, Buffer, TableLen, &TableKey);
        if (!EFI_ERROR (Status)) {
          Installed++;
        } else {
          DEBUG ((DEBUG_ERROR, "OliveAcpi: InstallAcpiTable 0x%08x failed: %r\n", Hdr->Signature, Status));
        }
      }

      if (Buffer != NULL) {
        FreePool (Buffer);
      }
      Instance++;
    }
  }

  if (FvHandles != NULL) {
    FreePool (FvHandles);
  }

  DEBUG ((DEBUG_INFO, "OliveAcpiPlatformDxe: Installed %u ACPI tables\n", Installed));
  return EFI_SUCCESS;
}
