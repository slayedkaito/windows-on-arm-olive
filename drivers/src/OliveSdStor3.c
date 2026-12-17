#include <stdint.h>

typedef int32_t   NTSTATUS;
typedef uint8_t   BOOLEAN;
typedef uint8_t   UCHAR;
typedef uint16_t  USHORT;
typedef uint16_t  WCHAR;
typedef uint32_t  ULONG;
typedef uint64_t  ULONG_PTR;
typedef int64_t   LONGLONG;
typedef void      *PVOID;

// Exact ARM64 Windows 11 22H2 NT kernel imports
__declspec(dllimport) PVOID    MmMapIoSpace(uint64_t PhysicalAddress, uint64_t NumberOfBytes, uint32_t CacheType);
__declspec(dllimport) void     MmUnmapIoSpace(PVOID BaseAddress, uint64_t NumberOfBytes);
__declspec(dllimport) void     KeStallExecutionProcessor(ULONG MicroSeconds);
__declspec(dllimport) void     KeInitializeSpinLock(uint64_t *SpinLock);
__declspec(dllimport) UCHAR    KeAcquireSpinLockRaiseToDpc(uint64_t *SpinLock);
__declspec(dllimport) void     KeReleaseSpinLock(uint64_t *SpinLock, UCHAR OldIrql);
__declspec(dllimport) void     KeInitializeSemaphore(PVOID Semaphore, int32_t Count, int32_t Limit);
__declspec(dllimport) int32_t  KeReleaseSemaphore(PVOID Semaphore, int32_t Increment, int32_t Adjustment, BOOLEAN Wait);
__declspec(dllimport) NTSTATUS KeWaitForSingleObject(PVOID Object, ULONG WaitReason, int8_t WaitMode, BOOLEAN Alertable, int64_t *Timeout);
__declspec(dllimport) NTSTATUS KeDelayExecutionThread(int8_t WaitMode, BOOLEAN Alertable, int64_t *Interval);
__declspec(dllimport) NTSTATUS PsCreateSystemThread(PVOID *ThreadHandle, ULONG DesiredAccess, PVOID ObjectAttributes, PVOID ProcessHandle, PVOID ClientId, void (*StartRoutine)(PVOID), PVOID StartContext);
__declspec(dllimport) NTSTATUS PsTerminateSystemThread(NTSTATUS ExitStatus);
__declspec(dllimport) NTSTATUS ZwClose(PVOID Handle);
__declspec(dllimport) NTSTATUS RtlWriteRegistryValue(ULONG RelativeTo, const WCHAR *Path, const WCHAR *ValueName, ULONG ValueType, PVOID ValueData, ULONG ValueLength);

// Exact ARM64 Windows 11 22H2 storport.sys imports (binary-verified against WinPE storport.sys)
__declspec(dllimport) ULONG    StorPortInitialize(PVOID DriverObject, PVOID RegistryPath, PVOID HwInitData, PVOID HwContext);
__declspec(dllimport) void     StorPortNotification(ULONG NotificationType, PVOID HwDeviceExtension, ...);
__declspec(dllimport) ULONG    StorPortExtendedFunction(ULONG FunctionCode, PVOID HwDeviceExtension, ...);

#define SP_RETURN_NOT_FOUND             0U
#define SP_RETURN_FOUND                 1U

#define RequestComplete                 0U
#define BusChangeDetected               7U  // Verified in WinPE vhdmp.sys @ 0x1c0024478!
#define ExtFunctionGetSystemAddress     5U  // Verified in WinPE storport.sys jump table @ 0x1c00073b8!

#define SRB_FUNCTION_EXECUTE_SCSI       0x00U
#define SRB_FUNCTION_CLAIM_DEVICE       0x02U
#define SRB_FUNCTION_IO_CONTROL         0x03U
#define SRB_FUNCTION_FLUSH              0x07U
#define SRB_FUNCTION_SHUTDOWN           0x08U
#define SRB_FUNCTION_RESET_BUS          0x10U
#define SRB_FUNCTION_RESET_DEVICE       0x11U
#define SRB_FUNCTION_PNP                0x12U
#define SRB_FUNCTION_POWER              0x13U
#define SRB_FUNCTION_WMI                0x17U
#define SRB_FUNCTION_RESET_LOGICAL_UNIT 0x20U

#define SRB_STATUS_PENDING              0x00U
#define SRB_STATUS_SUCCESS              0x01U
#define SRB_STATUS_ABORTED              0x02U
#define SRB_STATUS_ERROR                0x04U
#define SRB_STATUS_BUSY                 0x05U
#define SRB_STATUS_INVALID_REQUEST      0x06U
#define SRB_STATUS_INVALID_LUN          0x20U
#define SRB_STATUS_SELECTION_TIMEOUT    0x0AU
#define SRB_STATUS_AUTOSENSE_VALID      0x80U

#define SCSISTAT_GOOD                   0x00U
#define SCSISTAT_CHECK_CONDITION        0x02U

#define ScsiQuerySupportedControlTypes  0U
#define ScsiStopAdapter                 1U
#define ScsiRestartAdapter              2U
#define ScsiAdapterControlSuccess       0U
#define ScsiAdapterControlUnsuccessful  1U

// Binary-verified 64-bit ARM64 VIRTUAL_HW_INITIALIZATION_DATA (0xD0 bytes, checked against storport.sys & vhdmp.sys)
typedef struct _VIRTUAL_HW_INIT_DATA {
  uint32_t HwInitializationDataSize;  // +0x00 = 0xD0
  uint32_t AdapterInterfaceType;      // +0x04 = 0 (Internal)
  PVOID    HwInitialize;              // +0x08
  PVOID    HwStartIo;                 // +0x10
  PVOID    HwInterrupt;               // +0x18
  PVOID    HwFindAdapter;             // +0x20
  PVOID    HwResetBus;                // +0x28
  PVOID    HwDmaStarted;              // +0x30
  PVOID    HwAdapterState;            // +0x38
  uint32_t DeviceExtensionSize;       // +0x40
  uint32_t SpecificLuExtensionSize;   // +0x44
  uint32_t SrbExtensionSize;          // +0x48
  uint32_t NumberOfAccessRanges;      // +0x4C
  PVOID    Reserved;                  // +0x50
  uint8_t  MapBuffers;                // +0x58
  uint8_t  NeedPhysicalAddresses;     // +0x59
  uint8_t  TaggedQueuing;             // +0x5A
  uint8_t  AutoRequestSense;          // +0x5B
  uint8_t  MultipleRequestPerLu;      // +0x5C
  uint8_t  ReceiveEvent;              // +0x5D
  uint16_t VendorIdLength;            // +0x5E
  PVOID    VendorId;                  // +0x60
  uint16_t DeviceIdLength;            // +0x68
  uint16_t ReservedUshort;            // +0x6A
  uint32_t Pad6C;                     // +0x6C
  PVOID    DeviceId;                  // +0x70
  PVOID    HwAdapterControl;          // +0x78
  PVOID    HwBuildIo;                 // +0x80
  PVOID    HwFreeAdapterResources;    // +0x88
  PVOID    HwProcessServiceRequest;   // +0x90
  PVOID    HwCompleteServiceIrp;      // +0x98
  PVOID    HwInitializeTracing;       // +0xA0
  PVOID    HwCleanupTracing;          // +0xA8
  PVOID    HwTracingEnabled;          // +0xB0
  uint32_t FeatureSupport;            // +0xB8
  uint32_t SrbTypeFlags;              // +0xBC
  uint32_t AddressTypeFlags;          // +0xC0
  uint32_t Reserved2[3];              // +0xC4..+0xCF
} VIRTUAL_HW_INIT_DATA;
_Static_assert(sizeof(VIRTUAL_HW_INIT_DATA) == 0xD0, "VIRTUAL_HW_INIT_DATA must be 0xD0");

// Binary-verified 64-bit ARM64 SCSI_REQUEST_BLOCK (0x58 bytes)
typedef struct _SCSI_REQUEST_BLOCK {
  uint16_t Length;                 // +0x00
  uint8_t  Function;               // +0x02
  uint8_t  SrbStatus;              // +0x03
  uint8_t  ScsiStatus;             // +0x04
  uint8_t  PathId;                 // +0x05
  uint8_t  TargetId;               // +0x06
  uint8_t  Lun;                    // +0x07
  uint8_t  QueueTag;               // +0x08
  uint8_t  QueueAction;            // +0x09
  uint8_t  CdbLength;              // +0x0A
  uint8_t  SenseInfoBufferLength;  // +0x0B
  uint32_t SrbFlags;               // +0x0C
  uint32_t DataTransferLength;     // +0x10
  uint32_t TimeOutValue;           // +0x14
  PVOID    DataBuffer;             // +0x18
  PVOID    SenseInfoBuffer;        // +0x20
  PVOID    NextSrb;                // +0x28
  PVOID    OriginalRequest;        // +0x30
  PVOID    SrbExtension;           // +0x38
  uint32_t InternalStatus;         // +0x40
  uint32_t Reserved;               // +0x44
  uint8_t  Cdb[16];                // +0x48..+0x57
} SCSI_REQUEST_BLOCK;
_Static_assert(sizeof(SCSI_REQUEST_BLOCK) == 0x58, "SCSI_REQUEST_BLOCK must be 0x58");

// Qualcomm SDM439 SDCC2 (microSD ONLY!) + GCC_SDCC2 physical bases
#define SDCC2_CORE_PHYS          0x07864000ULL
#define SDCC2_CORE_SIZE          0x00001000ULL
#define SDCC2_HC_OFF             0x00000900U
#define GCC_SDCC2_PHYS           0x01843000ULL
#define GCC_SDCC2_SIZE           0x00001000ULL

#define CORE_HC_MODE             0x078U
#define CORE_PWRCTL_STATUS       0x0DCU
#define CORE_PWRCTL_MASK         0x0E0U
#define CORE_PWRCTL_CLEAR        0x0E4U
#define CORE_PWRCTL_CTL          0x0E8U

#define GCC_CMD_RCGR             0x004U
#define GCC_CFG_RCGR             0x008U
#define GCC_M_REG                0x00CU
#define GCC_N_REG                0x010U
#define GCC_D_REG                0x014U
#define GCC_APPS_CBCR            0x018U
#define GCC_AHB_CBCR             0x01CU

#define SDHCI_BLK_SIZE           0x04U
#define SDHCI_BLK_COUNT          0x06U
#define SDHCI_ARGUMENT           0x08U
#define SDHCI_XFER_MODE          0x0CU
#define SDHCI_COMMAND            0x0EU
#define SDHCI_RESP0              0x10U
#define SDHCI_RESP1              0x14U
#define SDHCI_RESP2              0x18U
#define SDHCI_RESP3              0x1CU
#define SDHCI_BUF_DATA_PORT      0x20U
#define SDHCI_PRESENT_STATE      0x24U
#define SDHCI_HOST_CTRL1         0x28U
#define SDHCI_PWR_CTRL           0x29U
#define SDHCI_CLK_CTRL           0x2CU
#define SDHCI_TIMEOUT_CTRL       0x2EU
#define SDHCI_SW_RESET           0x2FU
#define SDHCI_NORMAL_INT_STS     0x30U
#define SDHCI_ERR_INT_STS        0x32U
#define SDHCI_NORMAL_INT_EN      0x34U
#define SDHCI_ERR_INT_EN         0x36U
#define SDHCI_NORMAL_SIG_EN      0x38U
#define SDHCI_ERR_SIG_EN         0x3AU
#define SDHCI_HOST_CTRL2         0x3EU
#define CORE_DLL_CONFIG          0x100U
#define CORE_VENDOR_SPEC         0x10CU

#define SDHCI_CMD_INHIBIT        (1U << 0)
#define SDHCI_DAT_INHIBIT        (1U << 1)
#define SDHCI_INT_CMD_COMPLETE   (1U << 0)
#define SDHCI_INT_XFER_COMPLETE  (1U << 1)
#define SDHCI_INT_BUF_WR_READY   (1U << 4)
#define SDHCI_INT_BUF_RD_READY   (1U << 5)
#define SDHCI_INT_ERROR          (1U << 15)
#define SDHCI_RESET_CMD          (1U << 1)
#define SDHCI_RESET_DAT          (1U << 2)
#define SDHCI_XFER_BLK_CNT_EN    (1U << 1)
#define SDHCI_XFER_AUTO_CMD12    (1U << 2)
#define SDHCI_XFER_READ          (1U << 4)
#define SDHCI_XFER_MULTI_BLK     (1U << 5)
#define SDHCI_CMD_TYPE_ABORT     (3U << 6)
#define SDHCI_CMD_DATA           (1U << 5)
#define SDHCI_CMD_INDEX_CHK      (1U << 4)
#define SDHCI_CMD_CRC_CHK        (1U << 3)
#define SDHCI_RESP_NONE          0x00U
#define SDHCI_RESP_136           0x01U
#define SDHCI_RESP_48            0x02U
#define SDHCI_RESP_48_BUSY       0x03U

#define SRB_RING_SIZE 64U

typedef struct _OLIVE_SD_DEVEXT {
  volatile uint8_t *CoreBase;
  volatile uint8_t *HcBase;
  volatile uint8_t *GccBase;
  uint32_t  InitStage;
  uint32_t  CardReady;
  uint32_t  IsSdhc;
  uint32_t  HighSpeed;
  uint32_t  Rca;
  uint32_t  Ocr;
  uint32_t  MbrSig;
  uint32_t  LastErr;
  uint32_t  ReadSectors;
  uint32_t  WriteSectors;
  uint32_t  ErrCount;
  volatile uint32_t StartIoCount;
  volatile uint32_t InqCount;
  volatile uint32_t RepLunCount;
  volatile uint32_t CapCount;
  volatile uint32_t LastSrbInfo;
  uint64_t  TotalSectors;
  uint64_t  QueueLock;
  uint8_t   QueueSem[64] __attribute__((aligned(16)));
  PVOID     Ring[SRB_RING_SIZE];
  uint32_t  RingHead;
  uint32_t  RingTail;
  volatile uint32_t StopWorker;
  PVOID     ThreadHandle;
} OLIVE_SD_DEVEXT;

static void ZeroMem(void *Dst, uint32_t Len) {
  volatile uint8_t *p = (volatile uint8_t *)Dst;
  for (uint32_t i = 0; i < Len; i++) p[i] = 0;
}

static void CopyMem(void *Dst, const void *Src, uint32_t Len) {
  uint8_t *d = (uint8_t *)Dst;
  const uint8_t *s = (const uint8_t *)Src;
  for (uint32_t i = 0; i < Len; i++) d[i] = s[i];
}

static void WriteRegDword(const WCHAR *Name, uint32_t Val) {
  RtlWriteRegistryValue(1U /* RTL_REGISTRY_SERVICES */, L"OliveSdStor\\Status", Name, 4U /* REG_DWORD */, &Val, sizeof(Val));
}

static void PublishStatus(OLIVE_SD_DEVEXT *Dev) {
  WriteRegDword(L"InitStage",    Dev->InitStage);
  WriteRegDword(L"CardReady",    Dev->CardReady);
  WriteRegDword(L"IsSdhc",       Dev->IsSdhc);
  WriteRegDword(L"Rca",          Dev->Rca);
  WriteRegDword(L"Ocr",          Dev->Ocr);
  WriteRegDword(L"TotalSectors", (uint32_t)Dev->TotalSectors);
  WriteRegDword(L"MbrSig",       Dev->MbrSig);
  WriteRegDword(L"LastErr",      Dev->LastErr);
  WriteRegDword(L"ReadSectors",  Dev->ReadSectors);
  WriteRegDword(L"WriteSectors", Dev->WriteSectors);
  WriteRegDword(L"ErrCount",     Dev->ErrCount);
  WriteRegDword(L"StartIoCount", Dev->StartIoCount);
  WriteRegDword(L"InqCount",     Dev->InqCount);
  WriteRegDword(L"RepLunCount",  Dev->RepLunCount);
  WriteRegDword(L"CapCount",     Dev->CapCount);
  WriteRegDword(L"LastSrbInfo",  Dev->LastSrbInfo);
}

static inline uint8_t  HcRd8 (OLIVE_SD_DEVEXT *d, uint32_t o) { return *(volatile uint8_t  *)(d->HcBase + o); }
static inline uint16_t HcRd16(OLIVE_SD_DEVEXT *d, uint32_t o) { return *(volatile uint16_t *)(d->HcBase + o); }
static inline uint32_t HcRd32(OLIVE_SD_DEVEXT *d, uint32_t o) { return *(volatile uint32_t *)(d->HcBase + o); }
static inline void HcWr8 (OLIVE_SD_DEVEXT *d, uint32_t o, uint8_t  v) { *(volatile uint8_t  *)(d->HcBase + o) = v; __asm__ volatile("dsb sy" ::: "memory"); }
static inline void HcWr16(OLIVE_SD_DEVEXT *d, uint32_t o, uint16_t v) { *(volatile uint16_t *)(d->HcBase + o) = v; __asm__ volatile("dsb sy" ::: "memory"); }
static inline void HcWr32(OLIVE_SD_DEVEXT *d, uint32_t o, uint32_t v) { *(volatile uint32_t *)(d->HcBase + o) = v; __asm__ volatile("dsb sy" ::: "memory"); }

static void DelayMs(uint32_t Ms) {
  int64_t iv = -10000LL * (int64_t)Ms;
  KeDelayExecutionThread(0 /* KernelMode */, 0, &iv);
}

static void SdcAckPwrCtl(OLIVE_SD_DEVEXT *d) {
  for (uint32_t t = 0; t < 200; t++) {
    uint32_t sts = *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_STATUS);
    if (sts == 0U) return;
    *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_CLEAR) = sts;
    __asm__ volatile("dsb sy" ::: "memory");
    *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_CTL) = 0x05U;
    __asm__ volatile("dsb sy" ::: "memory");
    KeStallExecutionProcessor(50);
  }
}

static void GccEnableCbcr(volatile uint8_t *Gcc, uint32_t Off) {
  *(volatile uint32_t *)(Gcc + Off) |= 1U;
  __asm__ volatile("dsb sy" ::: "memory");
  for (uint32_t t = 0; t < 500; t++) {
    if ((*(volatile uint32_t *)(Gcc + Off) & (1U << 31)) == 0U) break;
    KeStallExecutionProcessor(10);
  }
}

static void GccSetRate(OLIVE_SD_DEVEXT *d, uint32_t Low400k) {
  uint32_t cbcr = *(volatile uint32_t *)(d->GccBase + GCC_AHB_CBCR) | *(volatile uint32_t *)(d->GccBase + GCC_APPS_CBCR);
  uint32_t hcReady = ((cbcr & (1U << 31)) == 0U);
  uint16_t clkCtrl = 0;
  if (hcReady) {
    clkCtrl = HcRd16(d, SDHCI_CLK_CTRL);
    HcWr16(d, SDHCI_CLK_CTRL, (uint16_t)(clkCtrl & ~0x0004U));
  }
  if (Low400k) {
    *(volatile uint32_t *)(d->GccBase + GCC_M_REG)    = 1U;
    *(volatile uint32_t *)(d->GccBase + GCC_N_REG)    = (~(4U - 1U)) & 0xFFU;
    *(volatile uint32_t *)(d->GccBase + GCC_D_REG)    = (~4U) & 0xFFU;
    *(volatile uint32_t *)(d->GccBase + GCC_CFG_RCGR) = (2U << 12) | 23U;
  } else {
    *(volatile uint32_t *)(d->GccBase + GCC_M_REG)    = 0U;
    *(volatile uint32_t *)(d->GccBase + GCC_N_REG)    = 0U;
    *(volatile uint32_t *)(d->GccBase + GCC_D_REG)    = 0U;
    *(volatile uint32_t *)(d->GccBase + GCC_CFG_RCGR) = 0U;
  }
  __asm__ volatile("dsb sy" ::: "memory");
  *(volatile uint32_t *)(d->GccBase + GCC_CMD_RCGR) |= 1U;
  __asm__ volatile("dsb sy" ::: "memory");
  for (uint32_t t = 0; t < 500; t++) {
    if ((*(volatile uint32_t *)(d->GccBase + GCC_CMD_RCGR) & 1U) == 0U) break;
    KeStallExecutionProcessor(10);
  }
  if (hcReady && (clkCtrl & 0x0004U) != 0U) {
    HcWr16(d, SDHCI_CLK_CTRL, clkCtrl);
    KeStallExecutionProcessor(1000);
  }
}

static void SdhciClearInt(OLIVE_SD_DEVEXT *d, uint16_t Norm, uint16_t Err) {
  uint16_t w1c = Norm & 0x00FFU;
  if (Err) HcWr16(d, SDHCI_ERR_INT_STS, Err);
  if (w1c) HcWr16(d, SDHCI_NORMAL_INT_STS, w1c);
  for (uint32_t w = 0; w < 200; w++) {
    if (((HcRd16(d, SDHCI_NORMAL_INT_STS) & w1c) == 0U) && ((HcRd16(d, SDHCI_ERR_INT_STS) & Err) == 0U)) break;
    if (!d->HighSpeed) KeStallExecutionProcessor(10);
  }
}

static void SdhciResetLines(OLIVE_SD_DEVEXT *d, uint8_t Mask) {
  HcWr8(d, SDHCI_SW_RESET, (uint8_t)(HcRd8(d, SDHCI_SW_RESET) | Mask));
  for (uint32_t t = 0; t < 10000; t++) {
    if ((HcRd8(d, SDHCI_SW_RESET) & Mask) == 0U) break;
    if (!d->HighSpeed || t > 500) KeStallExecutionProcessor(2);
  }
}

static BOOLEAN SdhciSendCmd(OLIVE_SD_DEVEXT *d, uint32_t CmdIdx, uint32_t Arg, uint16_t Flags, uint16_t XferMode, uint16_t BlkCnt, uint32_t *OutR0) {
  uint32_t inhibit = SDHCI_CMD_INHIBIT;
  if ((Flags & SDHCI_CMD_DATA) || CmdIdx == 7U || (Flags & 0x03U) == SDHCI_RESP_48_BUSY) {
    inhibit |= SDHCI_DAT_INHIBIT;
  }
  uint32_t t;
  for (t = 0; t < 50000; t++) {
    if ((HcRd32(d, SDHCI_PRESENT_STATE) & inhibit) == 0U) break;
    if (!d->HighSpeed || t > 2000) KeStallExecutionProcessor(2);
  }
  if (t >= 50000) {
    d->LastErr = 0x10000000U | CmdIdx;
    SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
    return 0;
  }

  SdhciClearInt(d, 0xFFFFU, 0xFFFFU);
  if (Flags & SDHCI_CMD_DATA) {
    HcWr16(d, SDHCI_BLK_SIZE, (uint16_t)(512U | (7U << 12)));
    HcWr16(d, SDHCI_BLK_COUNT, BlkCnt);
  }
  HcWr32(d, SDHCI_ARGUMENT, Arg);
  HcWr16(d, SDHCI_XFER_MODE, XferMode);
  uint16_t cmdReg = (uint16_t)(((CmdIdx & 0x3FU) << 8) | Flags);
  HcWr16(d, SDHCI_COMMAND, cmdReg);

  for (t = 0; t < 50000; t++) {
    uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
    if (norm & SDHCI_INT_ERROR) {
      uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
      d->LastErr = 0x20000000U | ((CmdIdx & 0xFFU) << 16) | err;
      SdhciClearInt(d, norm, err);
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }
    if (norm & SDHCI_INT_CMD_COMPLETE) {
      SdhciClearInt(d, SDHCI_INT_CMD_COMPLETE, 0);
      if ((Flags & 0x03U) == SDHCI_RESP_48_BUSY) {
        for (uint32_t b = 0; b < 100000; b++) {
          uint16_t bn = HcRd16(d, SDHCI_NORMAL_INT_STS);
          if (bn & SDHCI_INT_XFER_COMPLETE) {
            SdhciClearInt(d, SDHCI_INT_XFER_COMPLETE, 0);
            break;
          }
          if (HcRd32(d, SDHCI_PRESENT_STATE) & (1U << 20)) break;
          if (!d->HighSpeed || b > 2000) KeStallExecutionProcessor(2);
        }
      }
      if (CmdIdx == 12U) {
        SdhciResetLines(d, SDHCI_RESET_DAT);
      }
      if (OutR0) *OutR0 = HcRd32(d, SDHCI_RESP0);
      return 1;
    }
    if (!d->HighSpeed || t > 2000) KeStallExecutionProcessor(2);
  }
  d->LastErr = 0x30000000U | CmdIdx;
  SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return 0;
}

static BOOLEAN OliveSdReadSectorsOnce(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, uint8_t *Buf) {
  if (!d->CardReady || Count == 0U) return 0;
  uint32_t arg = d->IsSdhc ? (uint32_t)Lba : (uint32_t)(Lba * 512ULL);
  uint32_t cmd = (Count > 1U) ? 18U : 17U;
  uint16_t xm  = (Count > 1U) ? (SDHCI_XFER_READ | SDHCI_XFER_MULTI_BLK | SDHCI_XFER_BLK_CNT_EN | SDHCI_XFER_AUTO_CMD12) : SDHCI_XFER_READ;
  uint16_t bc  = (uint16_t)Count;
  uint16_t flg = SDHCI_CMD_DATA | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;

  if (!SdhciSendCmd(d, cmd, arg, flg, xm, bc, (uint32_t *)0)) {
    return 0;
  }

  volatile uint32_t *dataPort = (volatile uint32_t *)(d->HcBase + SDHCI_BUF_DATA_PORT);
  for (uint32_t blk = 0; blk < Count; blk++) {
    uint32_t t;
    for (t = 0; t < 200000; t++) {
      uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
      if (norm & SDHCI_INT_ERROR) {
        uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
        d->LastErr = 0x40000000U | ((cmd & 0xFFU) << 16) | err;
        SdhciClearInt(d, norm, err);
        SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        if (Count > 1U) SdhciSendCmd(d, 12U, 0, SDHCI_CMD_TYPE_ABORT | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, (uint32_t *)0);
        return 0;
      }
      if (norm & SDHCI_INT_BUF_RD_READY) {
        HcWr16(d, SDHCI_NORMAL_INT_STS, SDHCI_INT_BUF_RD_READY);
        break;
      }
      if (t > 4000) KeStallExecutionProcessor(2);
    }
    if (t >= 200000) {
      d->LastErr = 0x41000000U | cmd;
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      if (Count > 1U) SdhciSendCmd(d, 12U, 0, SDHCI_CMD_TYPE_ABORT | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, (uint32_t *)0);
      return 0;
    }

    uint8_t *dst = Buf + (blk * 512U);
    if (((uintptr_t)dst & 3U) == 0U) {
      uint32_t *w = (uint32_t *)dst;
      for (uint32_t i = 0; i < 128U; i += 4U) {
        w[i]     = *dataPort;
        w[i + 1] = *dataPort;
        w[i + 2] = *dataPort;
        w[i + 3] = *dataPort;
      }
    } else {
      for (uint32_t i = 0; i < 128U; i++) {
        uint32_t v = *dataPort;
        dst[i * 4U + 0U] = (uint8_t)(v & 0xFFU);
        dst[i * 4U + 1U] = (uint8_t)((v >> 8) & 0xFFU);
        dst[i * 4U + 2U] = (uint8_t)((v >> 16) & 0xFFU);
        dst[i * 4U + 3U] = (uint8_t)((v >> 24) & 0xFFU);
      }
    }
    __asm__ volatile("dsb sy" ::: "memory");
  }

  for (uint32_t t = 0; t < 50000; t++) {
    uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
    if (norm & SDHCI_INT_XFER_COMPLETE) {
      SdhciClearInt(d, SDHCI_INT_XFER_COMPLETE, 0);
      return 1;
    }
    if (norm & SDHCI_INT_ERROR) {
      uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
      d->LastErr = 0x42000000U | ((cmd & 0xFFU) << 16) | err;
      SdhciClearInt(d, norm, err);
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }
    if (t > 2000) KeStallExecutionProcessor(2);
  }
  SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return 0;
}

static BOOLEAN OliveSdWriteSectorsOnce(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, const uint8_t *Buf) {
  if (!d->CardReady || Count == 0U) return 0;
  uint32_t arg = d->IsSdhc ? (uint32_t)Lba : (uint32_t)(Lba * 512ULL);
  uint32_t cmd = (Count > 1U) ? 25U : 24U;
  uint16_t xm  = (Count > 1U) ? (SDHCI_XFER_MULTI_BLK | SDHCI_XFER_BLK_CNT_EN | SDHCI_XFER_AUTO_CMD12) : 0U;
  uint16_t bc  = (uint16_t)Count;
  uint16_t flg = SDHCI_CMD_DATA | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;

  if (!SdhciSendCmd(d, cmd, arg, flg, xm, bc, (uint32_t *)0)) {
    return 0;
  }

  volatile uint32_t *dataPort = (volatile uint32_t *)(d->HcBase + SDHCI_BUF_DATA_PORT);
  for (uint32_t blk = 0; blk < Count; blk++) {
    uint32_t t;
    for (t = 0; t < 100000; t++) {
      uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
      if (norm & SDHCI_INT_ERROR) {
        uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
        d->LastErr = 0x50000000U | ((cmd & 0xFFU) << 16) | err;
        SdhciClearInt(d, norm, err);
        SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        if (Count > 1U) SdhciSendCmd(d, 12U, 0, SDHCI_CMD_TYPE_ABORT | SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, (uint32_t *)0);
        return 0;
      }
      if (norm & SDHCI_INT_BUF_WR_READY) {
        HcWr16(d, SDHCI_NORMAL_INT_STS, SDHCI_INT_BUF_WR_READY);
        break;
      }
      if (t > 4000) KeStallExecutionProcessor(2);
    }
    if (t >= 100000) {
      d->LastErr = 0x51000000U | cmd;
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }

    const uint8_t *src = Buf + (blk * 512U);
    if (((uintptr_t)src & 3U) == 0U) {
      const uint32_t *w = (const uint32_t *)src;
      for (uint32_t i = 0; i < 128U; i += 4U) {
        *dataPort = w[i];
        *dataPort = w[i + 1U];
        *dataPort = w[i + 2U];
        *dataPort = w[i + 3U];
      }
    } else {
      for (uint32_t i = 0; i < 128U; i++) {
        uint32_t v = (uint32_t)src[i * 4U]
                   | ((uint32_t)src[i * 4U + 1U] << 8)
                   | ((uint32_t)src[i * 4U + 2U] << 16)
                   | ((uint32_t)src[i * 4U + 3U] << 24);
        *dataPort = v;
      }
    }
    __asm__ volatile("dsb sy" ::: "memory");
  }

  for (uint32_t t = 0; t < 100000; t++) {
    uint16_t norm = HcRd16(d, SDHCI_NORMAL_INT_STS);
    if (norm & SDHCI_INT_XFER_COMPLETE) {
      SdhciClearInt(d, SDHCI_INT_XFER_COMPLETE, 0);
      break;
    }
    if (norm & SDHCI_INT_ERROR) {
      uint16_t err = HcRd16(d, SDHCI_ERR_INT_STS);
      d->LastErr = 0x52000000U | ((cmd & 0xFFU) << 16) | err;
      SdhciClearInt(d, norm, err);
      SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return 0;
    }
    if (t > 2000) KeStallExecutionProcessor(2);
  }
  // Wait for card busy (DAT0 high) after write
  for (uint32_t t = 0; t < 100000; t++) {
    if (HcRd32(d, SDHCI_PRESENT_STATE) & (1U << 20)) break;
    if (t > 2000) KeStallExecutionProcessor(2);
  }
  return 1;
}

static BOOLEAN OliveSdReadSectors(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, uint8_t *Buf) {
  uint32_t done = 0;
  while (done < Count) {
    uint32_t chunk = Count - done;
    if (chunk > 128U) chunk = 128U;
    BOOLEAN ok = 0;
    for (uint32_t retry = 0; retry < 3U && !ok; retry++) {
      ok = OliveSdReadSectorsOnce(d, Lba + done, chunk, Buf + (done * 512U));
      if (!ok) {
        d->ErrCount++;
        DelayMs(2);
      }
    }
    if (!ok) return 0;
    done += chunk;
  }
  d->ReadSectors += Count;
  return 1;
}

static BOOLEAN OliveSdWriteSectors(OLIVE_SD_DEVEXT *d, uint64_t Lba, uint32_t Count, const uint8_t *Buf) {
  uint32_t done = 0;
  while (done < Count) {
    uint32_t chunk = Count - done;
    if (chunk > 64U) chunk = 64U;
    BOOLEAN ok = 0;
    for (uint32_t retry = 0; retry < 3U && !ok; retry++) {
      ok = OliveSdWriteSectorsOnce(d, Lba + done, chunk, Buf + (done * 512U));
      if (!ok) {
        d->ErrCount++;
        DelayMs(2);
      }
    }
    if (!ok) return 0;
    done += chunk;
  }
  d->WriteSectors += Count;
  return 1;
}

static BOOLEAN OliveSdInitCard(OLIVE_SD_DEVEXT *d) {
  d->InitStage = 1U;
  d->CardReady = 0U;
  d->HighSpeed = 0U;

  // 1. Ensure GCC_SDCC2 clocks ON & set 400 kHz identification clock
  GccSetRate(d, 1U);
  GccEnableCbcr(d->GccBase, GCC_AHB_CBCR);
  GccEnableCbcr(d->GccBase, GCC_APPS_CBCR);
  d->InitStage = 2U;

  // 2. Ensure SDCC2 core in SDHCI mode, mask PWRCTL GIC IRQ, ack any pending PWRCTL
  *(volatile uint32_t *)(d->CoreBase + CORE_HC_MODE) |= 1U;
  *(volatile uint32_t *)(d->CoreBase + CORE_PWRCTL_MASK) = 0U;
  __asm__ volatile("dsb sy" ::: "memory");
  SdcAckPwrCtl(d);

  // 3. Reset DLL & Vendor Spec to legacy 400 kHz / 19.2 MHz path (identical to OliveSdhciDxe.c)
  HcWr16(d, SDHCI_HOST_CTRL2, (uint16_t)(HcRd16(d, SDHCI_HOST_CTRL2) & ~0x00CFU));
  uint32_t dll = HcRd32(d, CORE_DLL_CONFIG);
  dll &= ~((1U << 16) | (1U << 17) | (1U << 18));
  dll |= ((1U << 30) | (1U << 29));
  HcWr32(d, CORE_DLL_CONFIG, dll);

  uint32_t vnd = HcRd32(d, CORE_VENDOR_SPEC);
  vnd &= ~((1U << 1) | (3U << 8) | (1U << 18) | (7U << 19));
  vnd |= (2U << 8); // CORE_HC_MCLK_SEL_DFLT
  HcWr32(d, CORE_VENDOR_SPEC, vnd);

  SdhciResetLines(d, SDHCI_RESET_CMD | SDHCI_RESET_DAT);

  if ((HcRd8(d, SDHCI_PWR_CTRL) & 1U) == 0U) {
    HcWr8(d, SDHCI_PWR_CTRL, 0x0FU); // 3.3V ON
    SdcAckPwrCtl(d);
  }

  HcWr16(d, SDHCI_CLK_CTRL, 0x0001U);
  for (uint32_t t = 0; t < 1000; t++) {
    if (HcRd16(d, SDHCI_CLK_CTRL) & 0x0002U) break;
    KeStallExecutionProcessor(10);
  }
  HcWr16(d, SDHCI_CLK_CTRL, (uint16_t)(HcRd16(d, SDHCI_CLK_CTRL) | 0x0004U));
  DelayMs(2);

  // 1-bit PIO, pure polling (SIG_EN = 0 -> ZERO GIC interrupts!)
  HcWr8(d, SDHCI_HOST_CTRL1, (uint8_t)(HcRd8(d, SDHCI_HOST_CTRL1) & ~0x3AU));
  HcWr8(d, SDHCI_TIMEOUT_CTRL, 0x0EU);
  HcWr16(d, SDHCI_NORMAL_INT_STS, 0xFFFFU);
  HcWr16(d, SDHCI_ERR_INT_STS, 0xFFFFU);
  HcWr16(d, SDHCI_NORMAL_INT_EN, 0xFFFFU);
  HcWr16(d, SDHCI_ERR_INT_EN, 0xFFFFU);
  HcWr16(d, SDHCI_NORMAL_SIG_EN, 0x0000U);
  HcWr16(d, SDHCI_ERR_SIG_EN, 0x0000U);
  d->InitStage = 3U;

  // 4. CMD0 GO_IDLE_STATE
  SdhciSendCmd(d, 0U, 0U, SDHCI_RESP_NONE, 0, 0, (uint32_t *)0);
  DelayMs(5);

  // 5. CMD8 SEND_IF_COND (2.7-3.6V, check pattern 0xAA)
  uint32_t r0 = 0;
  SdhciSendCmd(d, 8U, 0x000001AAU, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0);
  d->InitStage = 4U;

  // 6. ACMD41 OCR handshake (HCS=1, 3.0-3.4V)
  uint32_t ocr = 0;
  for (uint32_t tries = 0; tries < 150U; tries++) {
    if (!SdhciSendCmd(d, 55U, 0U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0)) {
      DelayMs(5);
      continue;
    }
    if (SdhciSendCmd(d, 41U, 0x40FF8000U, SDHCI_RESP_48, 0, 0, &ocr)) {
      if (ocr & 0x80000000U) break;
    }
    DelayMs(5);
  }
  d->Ocr = ocr;
  if ((ocr & 0x80000000U) == 0U) {
    return 0;
  }
  d->IsSdhc = (ocr & 0x40000000U) ? 1U : 0U;
  d->InitStage = 5U;

  // 7. CMD2 ALL_SEND_CID (R2 136-bit)
  if (!SdhciSendCmd(d, 2U, 0U, SDHCI_RESP_136 | SDHCI_CMD_CRC_CHK, 0, 0, (uint32_t *)0)) return 0;
  d->InitStage = 6U;

  // 8. CMD3 SEND_RELATIVE_ADDR
  uint32_t rcaResp = 0;
  if (!SdhciSendCmd(d, 3U, 0U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &rcaResp)) return 0;
  d->Rca = rcaResp & 0xFFFF0000U;
  d->InitStage = 7U;

  // 9. CMD9 SEND_CSD -> calculate exact TotalSectors
  if (!SdhciSendCmd(d, 9U, d->Rca, SDHCI_RESP_136 | SDHCI_CMD_CRC_CHK, 0, 0, (uint32_t *)0)) return 0;
  uint32_t csd1 = HcRd32(d, SDHCI_RESP1);
  uint32_t csd2 = HcRd32(d, SDHCI_RESP2);
  uint32_t csd3 = HcRd32(d, SDHCI_RESP3);
  uint32_t csdVer = (csd3 >> 22) & 0x3U;
  if (csdVer == 1U) {
    // CSD v2.0 (SDHC/SDXC): C_SIZE = CSD[69:48] = RESP1[29:8]
    uint64_t csize = (uint64_t)((csd1 >> 8) & 0x3FFFFFU);
    d->TotalSectors = (csize + 1ULL) * 1024ULL;
  } else {
    // CSD v1.0 (SDSC)
    uint32_t blLen = (csd2 >> 8) & 0xFU;
    uint32_t csize = ((csd2 & 0x3U) << 10) | ((csd1 >> 22) & 0x3FFU);
    uint32_t cmult = (csd1 >> 7) & 0x7U;
    uint64_t bytes = ((uint64_t)csize + 1ULL) << (cmult + 2U + blLen);
    d->TotalSectors = bytes / 512ULL;
  }
  d->InitStage = 8U;

  // 10. CMD7 SELECT_CARD
  if (!SdhciSendCmd(d, 7U, d->Rca, SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0)) return 0;
  d->InitStage = 9U;

  // 11. ACMD6 SET_BUS_WIDTH = 4-bit
  if (SdhciSendCmd(d, 55U, d->Rca, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0) &&
      SdhciSendCmd(d, 6U, 2U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0)) {
    HcWr8(d, SDHCI_HOST_CTRL1, (uint8_t)(HcRd8(d, SDHCI_HOST_CTRL1) | 0x02U)); // 4-bit width
  }

  // 12. CMD16 SET_BLOCKLEN = 512
  SdhciSendCmd(d, 16U, 512U, SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK, 0, 0, &r0);

  // 13. Switch GCC_SDCC2 to rock-solid 19.2 MHz XO bypass!
  GccSetRate(d, 0U);
  d->HighSpeed = 1U;
  d->CardReady = 1U;
  d->InitStage = 10U;

  // 14. Verify by reading LBA 0 (MBR signature 0xAA55)
  uint8_t mbr[512];
  ZeroMem(mbr, 512U);
  if (OliveSdReadSectors(d, 0ULL, 1U, mbr)) {
    d->MbrSig = (uint32_t)mbr[510] | ((uint32_t)mbr[511] << 8);
    d->InitStage = 11U;
  }
  return 1;
}

static void SetSense(SCSI_REQUEST_BLOCK *Srb, uint8_t Key, uint8_t Asc) {
  Srb->ScsiStatus = SCSISTAT_CHECK_CONDITION;
  Srb->SrbStatus  = SRB_STATUS_ERROR;
  if (Srb->SenseInfoBuffer && Srb->SenseInfoBufferLength >= 14U) {
    uint8_t *s = (uint8_t *)Srb->SenseInfoBuffer;
    ZeroMem(s, Srb->SenseInfoBufferLength);
    s[0]  = 0x70U; // Current errors, fixed format
    s[2]  = Key;
    s[7]  = 10U;   // Additional sense length
    s[12] = Asc;
    Srb->SrbStatus |= SRB_STATUS_AUTOSENSE_VALID;
  }
}

static void OliveSdWorkerThread(PVOID Ctx) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)Ctx;
  // Notify Storport after StartDevice finishes so virtual Target 0 LUN 0 is guaranteed enumerated!
  DelayMs(400);
  if (d->CardReady && !d->StopWorker) {
    StorPortNotification(BusChangeDetected, d, 0U);
  }
  uint32_t pubCount = 0;
  while (!d->StopWorker) {
    int64_t tmo = -20000000LL; // 2s periodic telemetry flush for first few ticks
    NTSTATUS ws = KeWaitForSingleObject(d->QueueSem, 0U, 0, 0, (pubCount < 4U) ? &tmo : (int64_t *)0);
    if (d->StopWorker) break;
    if (ws == 0x00000102L /* STATUS_TIMEOUT */) {
      pubCount++;
      PublishStatus(d);
      continue;
    }

    UCHAR oldIrql = KeAcquireSpinLockRaiseToDpc(&d->QueueLock);
    SCSI_REQUEST_BLOCK *srb = (SCSI_REQUEST_BLOCK *)0;
    if (d->RingTail != d->RingHead) {
      srb = (SCSI_REQUEST_BLOCK *)d->Ring[d->RingTail & (SRB_RING_SIZE - 1U)];
      d->RingTail++;
    }
    KeReleaseSpinLock(&d->QueueLock, oldIrql);
    if (!srb) continue;

    uint8_t op = srb->Cdb[0];
    uint64_t lba = 0;
    uint32_t blocks = 0;
    BOOLEAN isWrite = 0;
    if (op == 0x28U || op == 0x2AU) { // READ(10) / WRITE(10)
      lba    = ((uint64_t)srb->Cdb[2] << 24) | ((uint64_t)srb->Cdb[3] << 16)
             | ((uint64_t)srb->Cdb[4] << 8)  | (uint64_t)srb->Cdb[5];
      blocks = ((uint32_t)srb->Cdb[7] << 8)  | (uint32_t)srb->Cdb[8];
      isWrite = (op == 0x2AU);
    } else if (op == 0x88U || op == 0x8AU) { // READ(16) / WRITE(16)
      lba    = ((uint64_t)srb->Cdb[2] << 56) | ((uint64_t)srb->Cdb[3] << 48)
             | ((uint64_t)srb->Cdb[4] << 40) | ((uint64_t)srb->Cdb[5] << 32)
             | ((uint64_t)srb->Cdb[6] << 24) | ((uint64_t)srb->Cdb[7] << 16)
             | ((uint64_t)srb->Cdb[8] << 8)  | (uint64_t)srb->Cdb[9];
      blocks = ((uint32_t)srb->Cdb[10] << 24) | ((uint32_t)srb->Cdb[11] << 16)
             | ((uint32_t)srb->Cdb[12] << 8)  | (uint32_t)srb->Cdb[13];
      isWrite = (op == 0x8AU);
    }

    if (blocks == 0U) {
      srb->SrbStatus = SRB_STATUS_SUCCESS;
      srb->ScsiStatus = SCSISTAT_GOOD;
      StorPortNotification(RequestComplete, d, srb);
      continue;
    }

    if (!d->CardReady || (lba + blocks) > d->TotalSectors || srb->DataTransferLength < (blocks * 512U)) {
      SetSense(srb, 0x05U, 0x21U); // ILLEGAL REQUEST / LBA OUT OF RANGE
      StorPortNotification(RequestComplete, d, srb);
      continue;
    }

    PVOID sysAddr = (PVOID)0;
    ULONG st = StorPortExtendedFunction(ExtFunctionGetSystemAddress, d, srb, &sysAddr);
    if (st != 0U || sysAddr == (PVOID)0) {
      sysAddr = srb->DataBuffer;
    }
    if (sysAddr == (PVOID)0) {
      SetSense(srb, 0x04U, 0x00U); // HARDWARE ERROR
      StorPortNotification(RequestComplete, d, srb);
      continue;
    }

    BOOLEAN ok = isWrite
      ? OliveSdWriteSectors(d, lba, blocks, (const uint8_t *)sysAddr)
      : OliveSdReadSectors(d, lba, blocks, (uint8_t *)sysAddr);

    if (ok) {
      srb->SrbStatus  = SRB_STATUS_SUCCESS;
      srb->ScsiStatus = SCSISTAT_GOOD;
      srb->DataTransferLength = blocks * 512U;
      if (d->ReadSectors <= 64U) PublishStatus(d);
    } else {
      SetSense(srb, 0x03U, 0x11U); // MEDIUM ERROR
      PublishStatus(d);
    }
    StorPortNotification(RequestComplete, d, srb);
  }
  PsTerminateSystemThread(0);
}

// Binary-verified 7-arg VIRTUAL_HW_FIND_ADAPTER signature (ConfigInfo is x5!)
static ULONG OliveSdHwFindAdapter(
  PVOID DevExt, PVOID HwContext, PVOID BusInfo, PVOID LowerDevice,
  char *ArgStr, PVOID ConfigInfo, BOOLEAN *Again
) {
  (void)HwContext; (void)BusInfo; (void)LowerDevice; (void)ArgStr;
  if (Again) *Again = 0;

  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  ZeroMem(d, sizeof(*d));
  KeInitializeSpinLock(&d->QueueLock);
  KeInitializeSemaphore(d->QueueSem, 0, 0x7FFFFFFF);

  // Fill PORT_CONFIGURATION_INFORMATION (every offset verified against WinPE storport.sys 0x1c009c550 & 0x1c0034d98!)
  uint8_t *ci = (uint8_t *)ConfigInfo;
  *(uint32_t *)(ci + 0x18) = 0x00020000U; // MaximumTransferLength = 128 KB
  *(uint32_t *)(ci + 0x1C) = 0xFFFFFFFFU; // NumberOfPhysicalBreaks = SP_UNINITIALIZED_VALUE
  *(uint32_t *)(ci + 0x30) = 3U;          // AlignmentMask = DWORD (4-byte aligned buffers)
  *(uint8_t  *)(ci + 0x48) = 1U;          // NumberOfBuses = 1 (UCHAR @ +0x48!)
  for (uint32_t b = 0; b < 8U; b++) {
    *(uint8_t *)(ci + 0x49 + b) = 0xFFU;  // InitiatorBusId[0..7] = 0xFF (NEVER skip Target 0 as initiator!)
  }
  *(uint8_t  *)(ci + 0x51) = 1U;          // ScatterGather = TRUE (MANDATORY != 0 @ storport 0x1c0034da8)
  *(uint8_t  *)(ci + 0x52) = 1U;          // Master = TRUE (MANDATORY != 0 @ storport 0x1c0034db0)
  *(uint8_t  *)(ci + 0x53) = 0U;          // CachesData = FALSE
  *(uint8_t  *)(ci + 0x59) = 3U;          // MapBuffers = STOR_MAP_ALL_BUFFERS_INCLUDING_READ_WRITE_BUFFERS
  *(uint8_t  *)(ci + 0x5A) = 1U;          // NeedPhysicalAddresses = TRUE (MANDATORY != 0 @ storport 0x1c0034d98)
  *(uint8_t  *)(ci + 0x5B) = 1U;          // TaggedQueuing = TRUE (MANDATORY != 0 @ storport 0x1c0034da0)
  *(uint8_t  *)(ci + 0x5C) = 1U;          // AutoRequestSense = TRUE
  *(uint8_t  *)(ci + 0x5D) = 1U;          // MultipleRequestPerLu = TRUE
  *(uint8_t  *)(ci + 0x61) = 2U;          // MaximumNumberOfTargets = 2 (scans Target 0!)
  *(uint8_t  *)(ci + 0x90) = 3U;          // Dma64BitAddresses = FULL64BIT
  *(uint8_t  *)(ci + 0x91) = 1U;          // ResetTargetSupported = TRUE
  *(uint8_t  *)(ci + 0x92) = 1U;          // MaximumNumberOfLogicalUnits = 1
  *(uint8_t  *)(ci + 0x93) = 0U;          // WmiDataProvider = FALSE
  *(uint32_t *)(ci + 0x94) = 1U;          // SynchronizationModel = StorSynchronizeFullDuplex
  *(uint8_t  *)(ci + 0xC4) = 1U;          // VirtualDevice = TRUE

  d->CoreBase = (volatile uint8_t *)MmMapIoSpace(SDCC2_CORE_PHYS, SDCC2_CORE_SIZE, 0);
  d->GccBase  = (volatile uint8_t *)MmMapIoSpace(GCC_SDCC2_PHYS,  GCC_SDCC2_SIZE,  0);
  if (d->CoreBase && d->GccBase) {
    d->HcBase = d->CoreBase + SDCC2_HC_OFF;
    for (uint32_t attempt = 0; attempt < 3U; attempt++) {
      if (OliveSdInitCard(d)) break;
      DelayMs(20);
    }
    PsCreateSystemThread(&d->ThreadHandle, 0x001F03FFU, (PVOID)0, (PVOID)0, (PVOID)0, OliveSdWorkerThread, d);
  }
  PublishStatus(d);
  return SP_RETURN_FOUND;
}

static BOOLEAN OliveSdHwInitialize(PVOID DevExt) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  if (d->CardReady) {
    StorPortNotification(BusChangeDetected, d, 0U);
  }
  return 1;
}

static BOOLEAN OliveSdHwResetBus(PVOID DevExt, ULONG PathId) {
  (void)DevExt; (void)PathId;
  return 1;
}

static ULONG OliveSdHwAdapterControl(PVOID DevExt, ULONG ControlType, PVOID Parameters) {
  (void)DevExt;
  if (ControlType == ScsiQuerySupportedControlTypes) {
    uint32_t maxType = *(uint32_t *)Parameters;
    uint8_t *list = (uint8_t *)Parameters + 4U;
    if (maxType >= 1U) list[0] = 1U;
    if (maxType >= 2U) list[1] = 1U;
    if (maxType >= 3U) list[2] = 1U;
    return ScsiAdapterControlSuccess;
  }
  if (ControlType == ScsiStopAdapter || ControlType == ScsiRestartAdapter) {
    return ScsiAdapterControlSuccess;
  }
  return ScsiAdapterControlUnsuccessful;
}

static void OliveSdHwFreeAdapterResources(PVOID DevExt) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  d->StopWorker = 1U;
  KeReleaseSemaphore(d->QueueSem, 0, 1, 0);
  if (d->ThreadHandle) {
    ZwClose(d->ThreadHandle);
    d->ThreadHandle = (PVOID)0;
  }
  if (d->GccBase) {
    MmUnmapIoSpace((PVOID)d->GccBase, GCC_SDCC2_SIZE);
    d->GccBase = (volatile uint8_t *)0;
  }
  if (d->CoreBase) {
    MmUnmapIoSpace((PVOID)d->CoreBase, SDCC2_CORE_SIZE);
    d->CoreBase = (volatile uint8_t *)0;
  }
}

static BOOLEAN OliveSdHwStartIo(PVOID DevExt, SCSI_REQUEST_BLOCK *Srb) {
  OLIVE_SD_DEVEXT *d = (OLIVE_SD_DEVEXT *)DevExt;
  d->StartIoCount++;
  d->LastSrbInfo = ((uint32_t)Srb->Function << 24) | ((uint32_t)Srb->TargetId << 16)
                 | ((uint32_t)Srb->Lun << 8) | (uint32_t)Srb->Cdb[0];
  Srb->ScsiStatus = SCSISTAT_GOOD;

  if (Srb->Function == SRB_FUNCTION_PNP || Srb->Function == SRB_FUNCTION_POWER ||
      Srb->Function == SRB_FUNCTION_FLUSH || Srb->Function == SRB_FUNCTION_SHUTDOWN ||
      Srb->Function == SRB_FUNCTION_RESET_BUS || Srb->Function == SRB_FUNCTION_RESET_DEVICE ||
      Srb->Function == SRB_FUNCTION_RESET_LOGICAL_UNIT || Srb->Function == SRB_FUNCTION_CLAIM_DEVICE) {
    Srb->SrbStatus = SRB_STATUS_SUCCESS;
    StorPortNotification(RequestComplete, d, Srb);
    return 1;
  }

  if (Srb->Function != SRB_FUNCTION_EXECUTE_SCSI) {
    Srb->SrbStatus = SRB_STATUS_INVALID_REQUEST;
    StorPortNotification(RequestComplete, d, Srb);
    return 1;
  }

  if (Srb->PathId != 0U || Srb->TargetId != 0U || Srb->Lun != 0U || !d->CardReady) {
    Srb->SrbStatus = SRB_STATUS_SELECTION_TIMEOUT;
    StorPortNotification(RequestComplete, d, Srb);
    return 1;
  }

  uint8_t op = Srb->Cdb[0];

  // Queue READ(10)/(16) and WRITE(10)/(16) to PASSIVE_LEVEL worker thread!
  if (op == 0x28U || op == 0x2AU || op == 0x88U || op == 0x8AU) {
    UCHAR oldIrql = KeAcquireSpinLockRaiseToDpc(&d->QueueLock);
    if ((d->RingHead - d->RingTail) >= SRB_RING_SIZE) {
      KeReleaseSpinLock(&d->QueueLock, oldIrql);
      Srb->SrbStatus = SRB_STATUS_BUSY;
      StorPortNotification(RequestComplete, d, Srb);
      return 1;
    }
    d->Ring[d->RingHead & (SRB_RING_SIZE - 1U)] = (PVOID)Srb;
    d->RingHead++;
    KeReleaseSpinLock(&d->QueueLock, oldIrql);
    KeReleaseSemaphore(d->QueueSem, 0, 1, 0);
    return 1;
  }

  uint8_t *buf = (uint8_t *)Srb->DataBuffer;
  uint32_t len = Srb->DataTransferLength;
  if (!buf && len > 0U) {
    PVOID mapped = (PVOID)0;
    if (StorPortExtendedFunction(ExtFunctionGetSystemAddress, d, Srb, &mapped) == 0U && mapped) {
      buf = (uint8_t *)mapped;
    }
  }

  if (op == 0x00U || op == 0x1BU || op == 0x1EU || op == 0x2FU || op == 0x35U || op == 0x91U) {
    // TEST UNIT READY, START STOP UNIT, PREVENT ALLOW REMOVAL, VERIFY, SYNCHRONIZE CACHE
    Srb->SrbStatus = SRB_STATUS_SUCCESS;
  } else if (op == 0x12U) { // INQUIRY
    d->InqCount++;
    if (!buf || len < 4U) {
      Srb->SrbStatus = SRB_STATUS_INVALID_REQUEST;
    } else if (Srb->Cdb[1] & 1U) { // EVPD
      uint8_t page = Srb->Cdb[2];
      ZeroMem(buf, len);
      if (page == 0x00U) {
        static const uint8_t vpd00[7] = { 0x00, 0x00, 0x00, 0x03, 0x00, 0x80, 0x83 };
        uint32_t n = (len < 7U) ? len : 7U;
        CopyMem(buf, vpd00, n);
        Srb->DataTransferLength = n;
        Srb->SrbStatus = SRB_STATUS_SUCCESS;
      } else if (page == 0x80U) {
        static const uint8_t vpd80[20] = {
          0x00, 0x80, 0x00, 0x10,
          'O','L','I','V','E','-','S','D','C','C','2','-','0','0','0','1'
        };
        uint32_t n = (len < 20U) ? len : 20U;
        CopyMem(buf, vpd80, n);
        Srb->DataTransferLength = n;
        Srb->SrbStatus = SRB_STATUS_SUCCESS;
      } else if (page == 0x83U) {
        static const uint8_t vpd83[32] = {
          0x00, 0x83, 0x00, 0x1C,
          0x02, 0x01, 0x00, 0x18,
          'A','m','i','a','X','f',' ',' ',
          'O','L','I','V','E','-','M','I','C','R','O','S','D','-','0','1'
        };
        uint32_t n = (len < 32U) ? len : 32U;
        CopyMem(buf, vpd83, n);
        Srb->DataTransferLength = n;
        Srb->SrbStatus = SRB_STATUS_SUCCESS;
      } else {
        SetSense(Srb, 0x05U, 0x24U); // INVALID FIELD IN CDB
      }
    } else {
      uint8_t inq[36];
      ZeroMem(inq, 36U);
      inq[0] = 0x00U; // Direct-access block device (Disk)
      inq[1] = 0x00U; // Non-removable (Fixed) -> full Windows partitioning & install support!
      inq[2] = 0x05U; // SPC-3
      inq[3] = 0x02U; // Response data format 2
      inq[4] = 31U;   // Additional length
      CopyMem(inq + 8,  "AmiaXf  ", 8U);
      CopyMem(inq + 16, "Redmi8 microSD  ", 16U);
      CopyMem(inq + 32, "1.0 ", 4U);
      uint32_t n = (len < 36U) ? len : 36U;
      ZeroMem(buf, len);
      CopyMem(buf, inq, n);
      Srb->DataTransferLength = n;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    }
  } else if (op == 0xA0U) { // REPORT LUNS
    d->RepLunCount++;
    if (buf && len >= 16U) {
      ZeroMem(buf, len);
      buf[3] = 8U; // LUN list length = 8 bytes (1 LUN = 0)
      Srb->DataTransferLength = 16U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x25U) { // READ CAPACITY (10)
    d->CapCount++;
    if (buf && len >= 8U) {
      uint64_t last = (d->TotalSectors > 0ULL) ? (d->TotalSectors - 1ULL) : 0ULL;
      uint32_t last32 = (last > 0xFFFFFFFFULL) ? 0xFFFFFFFFU : (uint32_t)last;
      buf[0] = (uint8_t)(last32 >> 24);
      buf[1] = (uint8_t)(last32 >> 16);
      buf[2] = (uint8_t)(last32 >> 8);
      buf[3] = (uint8_t)(last32 & 0xFFU);
      buf[4] = 0x00U; buf[5] = 0x00U; buf[6] = 0x02U; buf[7] = 0x00U; // 512 bytes/sector
      Srb->DataTransferLength = 8U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x9EU && (Srb->Cdb[1] & 0x1FU) == 0x10U) { // READ CAPACITY (16)
    if (buf && len >= 12U) {
      uint64_t last = (d->TotalSectors > 0ULL) ? (d->TotalSectors - 1ULL) : 0ULL;
      uint32_t n = (len < 32U) ? len : 32U;
      ZeroMem(buf, n);
      buf[0] = (uint8_t)(last >> 56); buf[1] = (uint8_t)(last >> 48);
      buf[2] = (uint8_t)(last >> 40); buf[3] = (uint8_t)(last >> 32);
      buf[4] = (uint8_t)(last >> 24); buf[5] = (uint8_t)(last >> 16);
      buf[6] = (uint8_t)(last >> 8);  buf[7] = (uint8_t)(last & 0xFFU);
      buf[8] = 0x00U; buf[9] = 0x00U; buf[10] = 0x02U; buf[11] = 0x00U; // 512 bytes/sector
      Srb->DataTransferLength = n;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x1AU) { // MODE SENSE (6)
    if (buf && len >= 4U) {
      ZeroMem(buf, len);
      buf[0] = 3U; // Mode data length
      Srb->DataTransferLength = 4U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else if (op == 0x5AU) { // MODE SENSE (10)
    if (buf && len >= 8U) {
      ZeroMem(buf, len);
      buf[1] = 6U; // Mode data length
      Srb->DataTransferLength = 8U;
      Srb->SrbStatus = SRB_STATUS_SUCCESS;
    } else {
      SetSense(Srb, 0x05U, 0x24U);
    }
  } else {
    SetSense(Srb, 0x05U, 0x20U); // ILLEGAL REQUEST / INVALID COMMAND
  }

  StorPortNotification(RequestComplete, d, Srb);
  return 1;
}

NTSTATUS DriverEntry(PVOID DriverObject, PVOID RegistryPath) {
  VIRTUAL_HW_INIT_DATA init;
  ZeroMem(&init, sizeof(init));
  init.HwInitializationDataSize = sizeof(VIRTUAL_HW_INIT_DATA); // 0xD0
  init.AdapterInterfaceType     = 0U; // Internal
  init.HwInitialize             = (PVOID)OliveSdHwInitialize;
  init.HwStartIo                = (PVOID)OliveSdHwStartIo;
  init.HwFindAdapter            = (PVOID)OliveSdHwFindAdapter;
  init.HwResetBus               = (PVOID)OliveSdHwResetBus;
  init.HwAdapterControl         = (PVOID)OliveSdHwAdapterControl;
  init.HwFreeAdapterResources   = (PVOID)OliveSdHwFreeAdapterResources;
  init.DeviceExtensionSize      = sizeof(OLIVE_SD_DEVEXT);
  init.MapBuffers               = 3U; // STOR_MAP_ALL_BUFFERS_INCLUDING_READ_WRITE_BUFFERS
  init.NeedPhysicalAddresses    = 1U;
  init.TaggedQueuing            = 1U;
  init.AutoRequestSense         = 1U;
  init.MultipleRequestPerLu     = 1U;
  init.FeatureSupport           = 1U; // STOR_FEATURE_VIRTUAL_MINIPORT (MANDATORY for 0xD0 -> 7-arg VIRTUAL_HW_FIND_ADAPTER!)
  return (NTSTATUS)StorPortInitialize(DriverObject, RegistryPath, &init, (PVOID)0);
}

uint64_t __security_cookie = 0x2B992DDFA232ULL;
typedef struct _AMIAXF_LOAD_CONFIG64 {
  uint32_t Size; uint32_t TimeDateStamp; uint16_t MajorVersion; uint16_t MinorVersion;
  uint32_t GlobalFlagsClear; uint32_t GlobalFlagsSet; uint32_t CriticalSectionDefaultTimeout;
  uint64_t DeCommitFreeBlockThreshold; uint64_t DeCommitTotalFreeThreshold; uint64_t LockPrefixTable;
  uint64_t MaximumAllocationSize; uint64_t VirtualMemoryThreshold; uint64_t ProcessAffinityMask;
  uint32_t ProcessHeapFlags; uint16_t CSDVersion; uint16_t DependentLoadFlags; uint64_t EditList;
  uint64_t SecurityCookie; uint64_t SEHandlerTable; uint64_t SEHandlerCount;
  uint64_t GuardCFCheckFunctionPointer; uint64_t GuardCFDispatchFunctionPointer;
  uint64_t GuardCFFunctionTable; uint64_t GuardCFFunctionCount; uint32_t GuardFlags;
  uint16_t CodeIntegrityFlags; uint16_t CodeIntegrityCatalog; uint32_t CodeIntegrityCatalogOffset; uint32_t CodeIntegrityReserved;
  uint64_t GuardAddressTakenIatEntryTable; uint64_t GuardAddressTakenIatEntryCount;
  uint64_t GuardLongJumpTargetTable; uint64_t GuardLongJumpTargetCount;
  uint64_t DynamicValueRelocTable; uint64_t CHPEMetadataPointer;
  uint64_t GuardRFFailureRoutine; uint64_t GuardRFFailureRoutineFunctionPointer;
  uint32_t DynamicValueRelocTableOffset; uint16_t DynamicValueRelocTableSection; uint16_t Reserved2;
  uint64_t GuardRFVerifyStackPointerFunctionPointer; uint32_t HotPatchTableOffset; uint32_t Reserved3;
  uint64_t EnclaveConfigurationPointer; uint64_t VolatileMetadataPointer;
  uint64_t GuardEHContinuationTable; uint64_t GuardEHContinuationCount;
  uint64_t GuardXFGCheckFunctionPointer; uint64_t GuardXFGDispatchFunctionPointer;
  uint64_t GuardXFGTableDispatchFunctionPointer; uint64_t CastGuardOsDeterminedFailureMode;
  uint64_t GuardMemcpyFunctionPointer;
} AMIAXF_LOAD_CONFIG64;
_Static_assert(sizeof(AMIAXF_LOAD_CONFIG64) == 0x140, "LoadConfig must be 0x140 bytes");
__attribute__((used)) const AMIAXF_LOAD_CONFIG64 _load_config_used = {
  .Size = sizeof(AMIAXF_LOAD_CONFIG64),
  .SecurityCookie = (uint64_t)&__security_cookie,
};
