#include <stdint.h>

typedef int32_t   NTSTATUS;
typedef uint8_t   BOOLEAN;
typedef uint16_t  WCHAR;
typedef uint32_t  ULONG;
typedef uint64_t  ULONG_PTR;
typedef void     *PVOID;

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

#define OLIVE_MT_MAGIC  0x4F4D5432U
#define OLIVE_MAX_PTS   5U

typedef struct _OLIVE_TOUCH_POINT {
  uint32_t Id;
  uint32_t X;
  uint32_t Y;
  uint32_t Down;
} OLIVE_TOUCH_POINT;

typedef struct _OLIVE_MT_REPORT {
  uint32_t          Magic;
  uint32_t          ActiveCount;
  uint32_t          Samples;
  uint32_t          Reserved;
  OLIVE_TOUCH_POINT Points[OLIVE_MAX_PTS];
} OLIVE_MT_REPORT;

_Static_assert(sizeof(OLIVE_TOUCH_REPORT) == 16, "Legacy report must be 16 bytes");
_Static_assert(sizeof(OLIVE_MT_REPORT) == 96, "Multitouch report must be 96 bytes");

__declspec(dllimport) void     RtlInitUnicodeString(UNICODE_STRING *Dest, const WCHAR *Src);
__declspec(dllimport) NTSTATUS IoCreateDevice(PVOID DriverObject, ULONG DeviceExtensionSize, UNICODE_STRING *DeviceName, ULONG DeviceType, ULONG DeviceCharacteristics, BOOLEAN Exclusive, PVOID *DeviceObject);
__declspec(dllimport) void     IoDeleteDevice(PVOID DeviceObject);
__declspec(dllimport) NTSTATUS IoCreateSymbolicLink(UNICODE_STRING *SymLinkName, UNICODE_STRING *DeviceName);
__declspec(dllimport) NTSTATUS IoDeleteSymbolicLink(UNICODE_STRING *SymLinkName);
__declspec(dllimport) void     IofCompleteRequest(PVOID Irp, int8_t PriorityBoost);
__declspec(dllimport) PVOID    MmMapIoSpace(uint64_t PhysicalAddress, uint64_t NumberOfBytes, uint32_t CacheType);
__declspec(dllimport) void     MmUnmapIoSpace(PVOID BaseAddress, uint64_t NumberOfBytes);
__declspec(dllimport) void     KeStallExecutionProcessor(ULONG MicroSeconds);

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

static void OlivePollMultitouch(OLIVE_MT_REPORT *Rep) {
  uint8_t Pkt[32];
  Rep->Magic       = OLIVE_MT_MAGIC;
  Rep->ActiveCount = 0;
  Rep->Samples     = ++gSamples;
  Rep->Reserved    = 0;
  for (uint32_t i = 0; i < OLIVE_MAX_PTS; i++) {
    Rep->Points[i].Id   = 0;
    Rep->Points[i].X    = 0;
    Rep->Points[i].Y    = 0;
    Rep->Points[i].Down = 0;
  }

  if (gTlmmBase == (volatile uint8_t *)0) {
    return;
  }

  while (__atomic_exchange_n(&gSpiLock, 1, __ATOMIC_ACQUIRE) != 0) {
    KeStallExecutionProcessor(1);
  }

  NvtSetPage(NVT_EVENT_BUF_ADDR);
  for (int i = 0; i < 32; i++) Pkt[i] = 0;
  Pkt[0] = 0x00U;
  NvtSpiRead(Pkt, 32); // Pkt[1..30] = 5 Novatek finger slots x 6 bytes each

  __atomic_store_n(&gSpiLock, 0, __ATOMIC_RELEASE);

  uint32_t seenMask = 0;
  for (uint32_t slot = 0; slot < OLIVE_MAX_PTS; slot++) {
    uint8_t *p = &Pkt[1U + slot * 6U];
    uint8_t id  = (uint8_t)(p[0] >> 3);
    uint8_t sts = (uint8_t)(p[0] & 0x07U);
    if (id >= 1U && id <= 10U && (sts == 1U || sts == 2U)) {
      uint32_t x = ((uint32_t)p[1] << 4) | ((uint32_t)p[3] >> 4);
      uint32_t y = ((uint32_t)p[2] << 4) | ((uint32_t)p[3] & 0x0FU);
      if (x <= TOUCH_MAX_W && y <= TOUCH_MAX_H) {
        if (x >= TOUCH_MAX_W) x = TOUCH_MAX_W - 1U;
        if (y >= TOUCH_MAX_H) y = TOUCH_MAX_H - 1U;
        uint32_t normId = (uint32_t)(id - 1U);
        if ((seenMask & (1U << normId)) == 0U && Rep->ActiveCount < OLIVE_MAX_PTS) {
          seenMask |= (1U << normId);
          uint32_t idx = Rep->ActiveCount++;
          Rep->Points[idx].Id   = normId;
          Rep->Points[idx].X    = x;
          Rep->Points[idx].Y    = y;
          Rep->Points[idx].Down = 1U;
        }
      }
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

  OLIVE_MT_REPORT Mt;
  OlivePollMultitouch(&Mt);

  if (ReadLen >= sizeof(OLIVE_MT_REPORT)) {
    *(OLIVE_MT_REPORT *)SysBuf = Mt;
    *(NTSTATUS *)(IrpBytes + 0x30)  = STATUS_SUCCESS;
    *(ULONG_PTR *)(IrpBytes + 0x38) = sizeof(OLIVE_MT_REPORT);
  } else {
    OLIVE_TOUCH_REPORT Legacy;
    Legacy.X       = (Mt.ActiveCount > 0U) ? Mt.Points[0].X : 0U;
    Legacy.Y       = (Mt.ActiveCount > 0U) ? Mt.Points[0].Y : 0U;
    Legacy.Down    = (Mt.ActiveCount > 0U) ? 1U : 0U;
    Legacy.Samples = Mt.Samples;
    *(OLIVE_TOUCH_REPORT *)SysBuf = Legacy;
    *(NTSTATUS *)(IrpBytes + 0x30)  = STATUS_SUCCESS;
    *(ULONG_PTR *)(IrpBytes + 0x38) = sizeof(OLIVE_TOUCH_REPORT);
  }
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

  uint32_t *DevFlags = (uint32_t *)((uint8_t *)gDeviceObj + 0x30);
  *DevFlags |= DO_BUFFERED_IO;
  *DevFlags &= ~DO_DEVICE_INITIALIZING;

  uint8_t *Drv = (uint8_t *)DriverObject;
  *(PVOID *)(Drv + 0x68) = (PVOID)OliveUnload;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_CREATE  * 8) = (PVOID)OliveCreateClose;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_CLOSE   * 8) = (PVOID)OliveCreateClose;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_CLEANUP * 8) = (PVOID)OliveCreateClose;
  *(PVOID *)(Drv + 0x70 + IRP_MJ_READ    * 8) = (PVOID)OliveRead;

  MmioWr32(OFF_CS_IO, 2U);
  MmioWr32(OFF_SCLK_IO, 0U);
  return STATUS_SUCCESS;
}

typedef struct {
  uint32_t Size;
  uint32_t TimeDateStamp;
  uint16_t MajorVersion;
  uint16_t MinorVersion;
  uint32_t GlobalFlagsClear;
  uint32_t GlobalFlagsSet;
  uint32_t CriticalSectionDefaultTimeout;
  uint64_t DeCommitFreeBlockThreshold;
  uint64_t DeCommitTotalFreeThreshold;
  uint64_t LockPrefixTable;
  uint64_t MaximumAllocationSize;
  uint64_t VirtualMemoryThreshold;
  uint64_t ProcessAffinityMask;
  uint32_t ProcessHeapFlags;
  uint16_t CSDVersion;
  uint16_t DependentLoadFlags;
  uint64_t EditList;
  uint64_t SecurityCookie;
  uint64_t SEHandlerTable;
  uint64_t SEHandlerCount;
  uint64_t GuardCFCheckFunctionPointer;
  uint64_t GuardCFDispatchFunctionPointer;
  uint64_t GuardCFFunctionTable;
  uint64_t GuardCFFunctionCount;
  uint32_t GuardFlags;
  uint16_t CodeIntegrityFlags;
  uint16_t CodeIntegrityCatalog;
  uint32_t CodeIntegrityCatalogOffset;
  uint32_t CodeIntegrityReserved;
  uint64_t GuardAddressTakenIatEntryTable;
  uint64_t GuardAddressTakenIatEntryCount;
  uint64_t GuardLongJumpTargetTable;
  uint64_t GuardLongJumpTargetCount;
  uint64_t DynamicValueRelocTable;
  uint64_t CHPEMetadataPointer;
  uint64_t GuardRFFailureRoutine;
  uint64_t GuardRFFailureRoutineFunctionPointer;
  uint32_t DynamicValueRelocTableOffset;
  uint16_t DynamicValueRelocTableSection;
  uint16_t Reserved2;
  uint64_t GuardRFVerifyStackPointerFunctionPointer;
  uint32_t HotPatchTableOffset;
  uint32_t Reserved3;
  uint64_t EnclaveConfigurationPointer;
  uint64_t VolatileMetadataPointer;
  uint64_t GuardEHContinuationTable;
  uint64_t GuardEHContinuationCount;
  uint64_t GuardXFGCheckFunctionPointer;
  uint64_t GuardXFGDispatchFunctionPointer;
  uint64_t GuardXFGTableDispatchFunctionPointer;
  uint64_t CastGuardOsDeterminedFailureMode;
  uint64_t GuardMemcpyFunctionPointer;
} IMAGE_LOAD_CONFIG_DIRECTORY64;

static volatile uint64_t gSecurityCookie = 0x00002B992DDFA232ULL;
__attribute__((used))
const IMAGE_LOAD_CONFIG_DIRECTORY64 _load_config_used = {
  .Size = sizeof(IMAGE_LOAD_CONFIG_DIRECTORY64),
  .SecurityCookie = (uint64_t)(uintptr_t)&gSecurityCookie,
};
