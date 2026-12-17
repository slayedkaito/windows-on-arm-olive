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
