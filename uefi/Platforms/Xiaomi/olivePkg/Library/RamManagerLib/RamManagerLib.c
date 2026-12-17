#include <Uefi.h>
#include <Library/BaseMemoryLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/RamManagerLib.h>

// All usable System RAM banks on Xiaomi Redmi 8 (olive, 4 GB LPDDR3, ~3658 MB usable)
// RamManagerDxe automatically carves out already-mapped UEFI FD/Stack/Heap & Reserved regions.
STATIC CONST EFI_MEMORY_RANGE mOliveRamRanges[] = {
  { 0x10000000ULL, 0x74A00000ULL },  // Bank 0  (1866 MB, before other_ext_region 0x84A00000)
  { 0x86700000ULL, 0x00100000ULL },  // Bank 1  (1 MB, between other_ext and modem)
  { 0x8DC00000ULL, 0x01400000ULL },  // Bank 2a (20 MB, after wcnss_fw, before display)
  { 0x91400000ULL, 0x0EB00000ULL },  // Bank 2b (235 MB, after splash, before ramoops)
  { 0xA0000000ULL, 0x60000000ULL },  // Bank 2c (1536 MB, top of 4 GB RAM)
};

EFI_STATUS
GetUsableMemoryRanges (
  OUT EFI_MEMORY_RANGE **Range,
  OUT UINT8             *RangeCount
  )
{
  EFI_MEMORY_RANGE *Buf;

  if (Range == NULL || RangeCount == NULL) {
    return EFI_INVALID_PARAMETER;
  }

  Buf = AllocateCopyPool (sizeof (mOliveRamRanges), mOliveRamRanges);
  if (Buf == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }

  *Range      = Buf;
  *RangeCount = (UINT8)ARRAY_SIZE (mOliveRamRanges);
  return EFI_SUCCESS;
}
