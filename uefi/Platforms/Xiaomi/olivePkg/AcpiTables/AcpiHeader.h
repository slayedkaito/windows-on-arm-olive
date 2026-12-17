#ifndef _OLIVE_ACPI_HEADER_H_
#define _OLIVE_ACPI_HEADER_H_

#include <IndustryStandard/Acpi63.h>

#define OLIVE_ACPI_OEM_ID           {'Q','C','O','M',' ',' '}
#define OLIVE_ACPI_OEM_TABLE_ID     SIGNATURE_64 ('S','D','M','4','3','9',' ',' ')
#define OLIVE_ACPI_OEM_REVISION     0x00000001
#define OLIVE_ACPI_CREATOR_ID       SIGNATURE_32 ('O','L','I','V')
#define OLIVE_ACPI_CREATOR_REVISION 0x00000001

#define OLIVE_ACPI_HEADER(Signature, Type, Revision) { \
  Signature,                                           \
  sizeof (Type),                                       \
  Revision,                                            \
  0,                                                   \
  OLIVE_ACPI_OEM_ID,                                   \
  OLIVE_ACPI_OEM_TABLE_ID,                             \
  OLIVE_ACPI_OEM_REVISION,                             \
  OLIVE_ACPI_CREATOR_ID,                               \
  OLIVE_ACPI_CREATOR_REVISION                          \
}

#endif
