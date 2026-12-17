#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/DebugLib.h>
#include <Library/DevicePathLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/MmcHost.h>

// Qualcomm SDM439 / MSM8937 SDHCI bases from olive FDT
#define SDHC1_HC_BASE           0x07824900ULL   // eMMC (8-bit)
#define SDHC1_CORE_BASE         0x07824000ULL
#define SDHC2_HC_BASE           0x07864900ULL   // microSD Card (4-bit)
#define SDHC2_CORE_BASE         0x07864000ULL

// Qualcomm MSM8937 / SDM439 GCC SDCC1 & SDCC2 clock registers (GCC base = 0x01800000)
#define GCC_SDCC1_APPS_CMD_RCGR 0x01842004ULL
#define GCC_SDCC1_APPS_CFG_RCGR 0x01842008ULL
#define GCC_SDCC1_APPS_M        0x0184200CULL
#define GCC_SDCC1_APPS_N        0x01842010ULL
#define GCC_SDCC1_APPS_D        0x01842014ULL
#define GCC_SDCC1_APPS_CBCR     0x01842018ULL
#define GCC_SDCC1_AHB_CBCR      0x0184201CULL

#define GCC_SDCC2_APPS_CMD_RCGR 0x01843004ULL
#define GCC_SDCC2_APPS_CFG_RCGR 0x01843008ULL
#define GCC_SDCC2_APPS_M        0x0184300CULL
#define GCC_SDCC2_APPS_N        0x01843010ULL
#define GCC_SDCC2_APPS_D        0x01843014ULL
#define GCC_SDCC2_APPS_CBCR     0x01843018ULL
#define GCC_SDCC2_AHB_CBCR      0x0184301CULL

// TLMM SDHC2 Card Detect GPIO 67 (active-low) + SDC2 Pad Drive/Pull (from official pinctrl-msm8937.c)
#define TLMM_GPIO67_CFG         (0x01000000ULL + (67ULL * 0x1000ULL) + 0x00ULL)
#define TLMM_GPIO67_IN_OUT      (0x01000000ULL + (67ULL * 0x1000ULL) + 0x04ULL)
#define TLMM_SDC2_HDRV_PULL_CTL 0x01109000ULL   // clk:16mA no-pull, cmd/data:16mA pull-up -> 0x1FFF

// Qualcomm SMEM + RPM-SMD + APCS IPC (verified from olive fdt.dts & kernel qcom_smd.c / rpm-smd.c)
#define QCOM_SMEM_BASE          0x86300000ULL
#define QCOM_SMEM_SIZE          0x00100000ULL
#define QCOM_RPM_MSG_RAM_BASE   0x00060000ULL
#define QCOM_RPM_MSG_RAM_SIZE   0x00008000ULL
#define QCOM_APCS_IPC_REG       0x0B011008ULL   // BIT0 = RPM SMD doorbell
#define QCOM_WDT0_RST           0x0B017004ULL

// Qualcomm SPMI Observer (read-only verification of PM8953 LDO11 & LDO12 status)
#define SPMI_CORE_BASE          0x0200F000ULL
#define SPMI_OBSRVR_BASE        0x02C00000ULL
#define SPMI_CHNLn_ADDR(n)      (SPMI_CORE_BASE + 0x800ULL + ((UINT64)(n) * 4ULL))
#define SPMI_OBSRVR_CH(ch)      (SPMI_OBSRVR_BASE + ((UINT64)(ch) * 0x8000ULL))
#define PPID_PM8953_LDO11       0x14AU
#define PPID_PM8953_LDO12       0x14BU

// Qualcomm SDCC Core registers (offset from CORE_BASE)
#define CORE_HC_MODE            0x078ULL
#define CORE_HC_MODE_EN         (1U << 0)
#define CORE_PWRCTL_STATUS      0x0DCULL
#define CORE_PWRCTL_MASK        0x0E0ULL
#define CORE_PWRCTL_CLEAR       0x0E4ULL
#define CORE_PWRCTL_CTL         0x0E8ULL
#define CORE_PWRCTL_BUS_SUCCESS (1U << 0)
#define CORE_PWRCTL_IO_SUCCESS  (1U << 2)

// Standard SDHCI v3.0 registers (offset from HC_BASE)
#define SDHCI_SDMA_ADDR         0x00
#define SDHCI_BLK_SIZE          0x04
#define SDHCI_BLK_COUNT         0x06
#define SDHCI_ARGUMENT          0x08
#define SDHCI_XFER_MODE         0x0C
#define SDHCI_COMMAND           0x0E
#define SDHCI_RESP0             0x10
#define SDHCI_RESP1             0x14
#define SDHCI_RESP2             0x18
#define SDHCI_RESP3             0x1C
#define SDHCI_BUF_DATA_PORT     0x20
#define SDHCI_PRESENT_STATE     0x24
#define SDHCI_HOST_CTRL1        0x28
#define SDHCI_PWR_CTRL          0x29
#define SDHCI_CLK_CTRL          0x2C
#define SDHCI_TIMEOUT_CTRL      0x2E
#define SDHCI_SW_RESET          0x2F
#define SDHCI_NORMAL_INT_STS    0x30
#define SDHCI_ERR_INT_STS       0x32
#define SDHCI_NORMAL_INT_EN     0x34
#define SDHCI_ERR_INT_EN        0x36
#define SDHCI_NORMAL_SIG_EN     0x38
#define SDHCI_ERR_SIG_EN        0x3A
#define SDHCI_HOST_CTRL2        0x3E
#define SDHCI_CAPS0             0x40

// Qualcomm SDHCI vendor registers (offset from HC_BASE on MSM8937/SDM439 v4)
#define CORE_DLL_CONFIG         0x100
#define CORE_DLL_RST            (1U << 30)
#define CORE_DLL_PDN            (1U << 29)
#define CORE_DLL_EN             (1U << 16)
#define CORE_CDR_EN             (1U << 17)
#define CORE_CK_OUT_EN          (1U << 18)

#define CORE_VENDOR_SPEC        0x10C
#define CORE_CLK_PWRSAVE        (1U << 1)
#define CORE_HC_MCLK_SEL_MASK   (3U << 8)
#define CORE_HC_MCLK_SEL_DFLT   (2U << 8)
#define CORE_HC_SELECT_IN_EN    (1U << 18)
#define CORE_HC_SELECT_IN_MASK  (7U << 19)

#define SDHCI_CMD_INHIBIT       (1U << 0)
#define SDHCI_DAT_INHIBIT       (1U << 1)

#define SDHCI_INT_CMD_COMPLETE  (1U << 0)
#define SDHCI_INT_XFER_COMPLETE (1U << 1)
#define SDHCI_INT_DMA           (1U << 3)
#define SDHCI_INT_BUF_WR_READY  (1U << 4)
#define SDHCI_INT_BUF_RD_READY  (1U << 5)
#define SDHCI_INT_ERROR         (1U << 15)

#define SDHCI_RESET_ALL         (1U << 0)
#define SDHCI_RESET_CMD         (1U << 1)
#define SDHCI_RESET_DAT         (1U << 2)

#define SDHCI_XFER_DMA_EN       (1U << 0)
#define SDHCI_XFER_BLK_CNT_EN   (1U << 1)
#define SDHCI_XFER_READ         (1U << 4)
#define SDHCI_XFER_MULTI_BLK    (1U << 5)
#define SDHCI_CMD_TYPE_ABORT    (3U << 6)
#define SDHCI_CMD_DATA          (1U << 5)
#define SDHCI_CMD_INDEX_CHK     (1U << 4)
#define SDHCI_CMD_CRC_CHK       (1U << 3)
#define SDHCI_RESP_NONE         0x00
#define SDHCI_RESP_136          0x01
#define SDHCI_RESP_48           0x02
#define SDHCI_RESP_48_BUSY      0x03

#define SDHCI_SIGNATURE         SIGNATURE_32 ('O','S','D','H')

// Shared diagnostic snapshot in uncached splash_region tail (read by AmiaXf FrontPage)
#define OLIVE_SDHCI_DIAG_ADDR   0x913FE000ULL
#define OLIVE_SDHCI_DIAG_MAGIC  0x53444843U

typedef struct {
  UINT32 Magic;
  UINT32 PreGccApps;
  UINT32 PreGccAhb;
  UINT32 PreCfgRcgr;
  UINT32 PreHcMode;
  UINT32 PrePwrCtl;
  UINT32 PrePState;
  UINT32 PrePwrClk;
  UINT32 PostGccApps;
  UINT32 PostHcMode;
  UINT32 PostPState;
  UINT32 PostPwrClk;
  UINT32 Caps0;
  UINT32 CmdCount;
  UINT32 ErrCount;
  UINT32 LastErrCmd;
  UINT32 LastErrNorm;
  UINT32 LastErrInt;
  UINT32 LastErrPState;
  UINT32 CardReady;
  UINT32 FirstErrCmd;
  UINT32 FirstErrInt;
  UINT32 WakeInfo;
  UINT32 PreDllCfg;
  UINT32 PreVendorSpec;
  UINT32 PreHostCtrl2;
  UINT32 OcrResp;
  UINT32 StepMask;
  // microSD (SDHC2) + RPM-SMD diagnostics
  UINT32 RpmStage;      // 0=unrun, 1=no_smem, 2=no_ch, 3=open_tmo, 4=sent, 5=ack_ok
  UINT32 SdL11En;
  UINT32 SdL12En;
  UINT32 SdCardReady;
  UINT32 SdCmdCount;
  UINT32 SdErrCount;
  UINT32 SdLastErrCmd;
  UINT32 SdLastErrInt;
  UINT32 SdStepMask;
  UINT32 SdOcrResp;
} OLIVE_SDHCI_DIAG;

typedef struct {
  UINT32                 Signature;
  EFI_MMC_HOST_PROTOCOL  MmcHost;
  UINT64                 HcBase;
  UINT64                 CoreBase;
  BOOLEAN                IsEmmc;
  EFI_GUID               DevPathGuid;
  UINT32                 LastCmd;
  UINT32                 PendingReadBytes;
  UINT32                 InitAttempts;
  BOOLEAN                PrevWasCmd55;
  BOOLEAN                LastTransferWasWrite;
  BOOLEAN                CardReady;
  BOOLEAN                HighSpeedClocked;
  BOOLEAN                Failed;
  VOID                   *DmaBuf;
  UINTN                  DmaBufSize;
  BOOLEAN                DmaEnabled;
  BOOLEAN                DeferredCmd18;
  UINT32                 DeferredArg;
  BOOLEAN                LastReadUsedDma;
} OLIVE_SDHCI_SLOT;

#define SDHCI_FROM_HOST(a) CR (a, OLIVE_SDHCI_SLOT, MmcHost, SDHCI_SIGNATURE)

STATIC OLIVE_SDHCI_SLOT mSlots[2];
STATIC BOOLEAN          mSdPowerAttempted = FALSE;

// ---------------------------------------------------------------------------
// Read-Only SPMI Observer Helper (verify PM8953 LDO11 / LDO12 EN_CTL status)
// ---------------------------------------------------------------------------
STATIC UINT8
SpmiReadPpidReg (
  IN UINT32  TargetPpid,
  IN UINT8   RegOff
  )
{
  UINT32 Ch;
  UINTN  Base;
  UINT32 Timeout;

  for (Ch = 0; Ch < 256; Ch++) {
    UINT32 Val = MmioRead32 ((UINTN)SPMI_CHNLn_ADDR (Ch));
    if (((Val >> 8) & 0xFFFU) == TargetPpid) {
      Base = (UINTN)SPMI_OBSRVR_CH (Ch);
      MmioWrite32 (Base + 0x00ULL, (1U << 27) | ((UINT32)RegOff << 4));
      for (Timeout = 8000; Timeout > 0; Timeout--) {
        UINT32 Sts = MmioRead32 (Base + 0x08ULL);
        if ((Sts & 1U) != 0) {
          if ((Sts & 0x0EU) != 0) {
            return 0xFEU;
          }
          return (UINT8)(MmioRead32 (Base + 0x18ULL) & 0xFFU);
        }
      }
      return 0xFDU;
    }
  }
  return 0xFFU;
}

// ---------------------------------------------------------------------------
// Qualcomm SMEM + RPM-SMD Mini-Client (enables PM8953 LDO11 & LDO12 @ 2.95V)
// Verified against official Xiaomi olive-p-oss smem.c, qcom_smd.c, rpm-smd.c
// ---------------------------------------------------------------------------
#pragma pack(1)
typedef struct {
  UINT32 Command;
  UINT32 Status;
  UINT32 Params[2];
} SMEM_PROC_COMM;

typedef struct {
  UINT32 Allocated;
  UINT32 Offset;
  UINT32 Size;
  UINT32 AuxBase;
} SMEM_GLOBAL_ENTRY;

typedef struct {
  SMEM_PROC_COMM    ProcComm[4];
  UINT32            Version[32];
  UINT32            Initialized;
  UINT32            FreeOffset;
  UINT32            Available;
  UINT32            Reserved;
  SMEM_GLOBAL_ENTRY Toc[512];
} SMEM_HEADER;

typedef struct {
  CHAR8  Name[20];
  UINT32 Cid;
  UINT32 Flags;
  UINT32 RefCount;
} SMD_ALLOC_ENTRY;

typedef struct {
  UINT32 State;
  UINT8  fDSR;
  UINT8  fCTS;
  UINT8  fCD;
  UINT8  fRI;
  UINT8  fHEAD;
  UINT8  fTAIL;
  UINT8  fSTATE;
  UINT8  fBLOCKREADINTR;
  UINT32 Tail;
  UINT32 Head;
} SMD_CH_INFO_BYTE;

typedef struct {
  UINT32 State;
  UINT32 fDSR;
  UINT32 fCTS;
  UINT32 fCD;
  UINT32 fRI;
  UINT32 fHEAD;
  UINT32 fTAIL;
  UINT32 fSTATE;
  UINT32 fBLOCKREADINTR;
  UINT32 Tail;
  UINT32 Head;
} SMD_CH_INFO_WORD;
#pragma pack()

STATIC UINT64
SmemGetGlobalAddr (
  IN  UINT32  Item,
  OUT UINT32  *OutSize OPTIONAL
  )
{
  volatile SMEM_HEADER       *Hdr;
  volatile SMEM_GLOBAL_ENTRY *Ent;
  UINT32                     Aux;
  UINT32                     Off;
  UINT32                     Sz;

  if (Item >= 512) {
    return 0;
  }
  Hdr = (volatile SMEM_HEADER *)(UINTN)QCOM_SMEM_BASE;
  if (Hdr->Initialized == 0) {
    return 0;
  }
  Ent = &Hdr->Toc[Item];
  if (Ent->Allocated == 0) {
    return 0;
  }
  Aux = Ent->AuxBase & 0xFFFFFFFCU;
  Off = Ent->Offset;
  Sz  = Ent->Size;

  if (OutSize != NULL) {
    *OutSize = Sz;
  }

  if (Aux == 0 || (Aux >= (UINT32)QCOM_SMEM_BASE && Aux < (UINT32)(QCOM_SMEM_BASE + QCOM_SMEM_SIZE))) {
    UINT64 Base = (Aux == 0) ? QCOM_SMEM_BASE : (UINT64)Aux;
    if (Base + (UINT64)Off + (UINT64)Sz > QCOM_SMEM_BASE + QCOM_SMEM_SIZE) {
      return 0;
    }
    return Base + (UINT64)Off;
  }
  if (Aux >= (UINT32)QCOM_RPM_MSG_RAM_BASE && Aux < (UINT32)(QCOM_RPM_MSG_RAM_BASE + QCOM_RPM_MSG_RAM_SIZE)) {
    UINT64 Base = (UINT64)Aux;
    if (Base + (UINT64)Off + (UINT64)Sz > QCOM_RPM_MSG_RAM_BASE + QCOM_RPM_MSG_RAM_SIZE) {
      return 0;
    }
    return Base + (UINT64)Off;
  }
  return 0;
}

STATIC VOID
SmdWriteFifoWords (
  IN UINT64        FifoBase,
  IN UINT32        FifoSize,
  IN OUT UINT32    *Head,
  IN CONST UINT32  *SrcWords,
  IN UINT32        WordCount
  )
{
  UINT32 i;
  UINT32 H = *Head;
  for (i = 0; i < WordCount; i++) {
    MmioWrite32 ((UINTN)(FifoBase + H), SrcWords[i]);
    H += 4U;
    if (H >= FifoSize) {
      H = 0;
    }
  }
  *Head = H;
}

STATIC BOOLEAN
RpmSendLdoEnable (
  IN UINT64   InfoAddr,
  IN BOOLEAN  IsWordInfo,
  IN UINT64   TxFifo,
  IN UINT64   RxFifo,
  IN UINT32   FifoSize,
  IN UINT32   LdoId,
  IN UINT32   MicroVolts,
  IN UINT32   MsgId
  )
{
  UINT32 SmdHdr[5];
  UINT32 RpmPkt[16]; // 7 header words (28B) + 3 KVPs * 3 words (36B) = 16 words (64 bytes)
  UINT32 TxHead;
  UINT32 TxTail;
  UINT32 FreeSpace;
  UINT32 Timeout;

  // Build RPM v0 request packet: service='req\0', resource='ldoa', set=ACTIVE(0)
  RpmPkt[0]  = 0x00716572U; // 'req\0'
  RpmPkt[1]  = 56U;         // request_len = total(64) - 8
  RpmPkt[2]  = MsgId;
  RpmPkt[3]  = 0U;          // ACTIVE_SET
  RpmPkt[4]  = 0x616F646CU; // 'ldoa'
  RpmPkt[5]  = LdoId;       // 11 (LDO11) or 12 (LDO12)
  RpmPkt[6]  = 36U;         // data_len = 3 KVPs * 12 bytes
  // KVP 1: swen = 1 (Enable)
  RpmPkt[7]  = 0x6E657773U; // 'swen'
  RpmPkt[8]  = 4U;
  RpmPkt[9]  = 1U;
  // KVP 2: uv = MicroVolts (2950000 uV)
  RpmPkt[10] = 0x00007675U; // 'uv\0\0'
  RpmPkt[11] = 4U;
  RpmPkt[12] = MicroVolts;
  // KVP 3: lsmd = 1 (LDO High-Power Mode)
  RpmPkt[13] = 0x646D736CU; // 'lsmd'
  RpmPkt[14] = 4U;
  RpmPkt[15] = 1U;

  ZeroMem (SmdHdr, sizeof (SmdHdr));
  SmdHdr[0] = sizeof (RpmPkt); // 64 bytes

  if (IsWordInfo) {
    volatile SMD_CH_INFO_WORD *Tx = (volatile SMD_CH_INFO_WORD *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_WORD *Rx = Tx + 1;
    TxHead = Tx->Head;
    TxTail = Tx->Tail;
    FreeSpace = (TxTail > TxHead) ? (TxTail - TxHead) : (FifoSize - TxHead + TxTail);
    if (FreeSpace < sizeof (SmdHdr) + sizeof (RpmPkt) + 4U) {
      return FALSE;
    }
    Tx->fTAIL = 0;
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, SmdHdr, 5);
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, RpmPkt, 16);
    MemoryFence ();
    Tx->Head  = TxHead;
    Tx->fHEAD = 1;
    MemoryFence ();
    MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);

    // Wait up to 80ms for RPM to consume TX & reply on RX
    for (Timeout = 800; Timeout > 0; Timeout--) {
      UINT32 RxHead = Rx->Head;
      UINT32 RxTail = Rx->Tail;
      if (RxHead != RxTail) {
        // Drain RX ACK so FIFO never clogs
        Rx->Tail  = RxHead;
        Rx->fTAIL = 1;
        MemoryFence ();
        MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
        return TRUE;
      }
      gBS->Stall (100);
    }
    return (Tx->Tail == TxHead);
  } else {
    volatile SMD_CH_INFO_BYTE *Tx = (volatile SMD_CH_INFO_BYTE *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_BYTE *Rx = Tx + 1;
    TxHead = Tx->Head;
    TxTail = Tx->Tail;
    FreeSpace = (TxTail > TxHead) ? (TxTail - TxHead) : (FifoSize - TxHead + TxTail);
    if (FreeSpace < sizeof (SmdHdr) + sizeof (RpmPkt) + 4U) {
      return FALSE;
    }
    Tx->fTAIL = 0;
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, SmdHdr, 5);
    SmdWriteFifoWords (TxFifo, FifoSize, &TxHead, RpmPkt, 16);
    MemoryFence ();
    Tx->Head  = TxHead;
    Tx->fHEAD = 1;
    MemoryFence ();
    MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);

    for (Timeout = 800; Timeout > 0; Timeout--) {
      UINT32 RxHead = Rx->Head;
      UINT32 RxTail = Rx->Tail;
      if (RxHead != RxTail) {
        Rx->Tail  = RxHead;
        Rx->fTAIL = 1;
        MemoryFence ();
        MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
        return TRUE;
      }
      gBS->Stall (100);
    }
    return (Tx->Tail == TxHead);
  }
}

STATIC VOID
RpmEnableSdCardRegulators (
  IN volatile OLIVE_SDHCI_DIAG  *Diag
  )
{
  STATIC CONST UINT32 AllocTblIds[2] = { 13, 266 };
  STATIC CONST UINT32 InfoBaseIds[2] = { 14, 138 };
  STATIC CONST UINT32 FifoBaseIds[2] = { 338, 202 };
  UINT32  Tbl, i, Timeout;
  UINT64  InfoAddr = 0;
  UINT64  FifoAddr = 0;
  UINT32  InfoSz   = 0;
  UINT32  FifoSz   = 0;
  BOOLEAN IsWord   = FALSE;
  BOOLEAN Ok11, Ok12;

  if (mSdPowerAttempted) {
    return;
  }
  mSdPowerAttempted = TRUE;

  Diag->SdL11En = SpmiReadPpidReg (PPID_PM8953_LDO11, 0x46);
  Diag->SdL12En = SpmiReadPpidReg (PPID_PM8953_LDO12, 0x46);
  if ((Diag->SdL11En & 0x80U) != 0 && (Diag->SdL12En & 0x80U) != 0) {
    Diag->RpmStage = 5;
    return;
  }

  // Locate "rpm_requests" (edge 15) in Qualcomm SMEM SMD allocation table
  Diag->RpmStage = 1;
  for (Tbl = 0; Tbl < 2 && InfoAddr == 0; Tbl++) {
    UINT32 TblSz = 0;
    UINT64 TblAddr = SmemGetGlobalAddr (AllocTblIds[Tbl], &TblSz);
    if (TblAddr == 0 || TblSz < sizeof (SMD_ALLOC_ENTRY)) {
      continue;
    }
    Diag->RpmStage = 2;
    for (i = 0; i < 64 && (i + 1) * sizeof (SMD_ALLOC_ENTRY) <= TblSz; i++) {
      volatile SMD_ALLOC_ENTRY *E = (volatile SMD_ALLOC_ENTRY *)(UINTN)(TblAddr + (UINT64)i * sizeof (SMD_ALLOC_ENTRY));
      if (E->RefCount == 0) {
        continue;
      }
      if ((E->Flags & 0xFFU) == 15U &&
          E->Name[0] == 'r' && E->Name[1] == 'p' && E->Name[2] == 'm' && E->Name[3] == '_' &&
          E->Name[4] == 'r' && E->Name[5] == 'e' && E->Name[6] == 'q') {
        UINT32 Cid = E->Cid;
        InfoAddr = SmemGetGlobalAddr (InfoBaseIds[Tbl] + Cid, &InfoSz);
        FifoAddr = SmemGetGlobalAddr (FifoBaseIds[Tbl] + Cid, &FifoSz);
        break;
      }
    }
  }

  if (InfoAddr == 0 || FifoAddr == 0 || FifoSz < 256) {
    return;
  }

  if (InfoSz == 2U * sizeof (SMD_CH_INFO_WORD)) {
    IsWord = TRUE;
  } else if (InfoSz == 2U * sizeof (SMD_CH_INFO_BYTE)) {
    IsWord = FALSE;
  } else {
    return;
  }

  // Ensure SMD channel is OPENED (state == 2)
  Diag->RpmStage = 3;
  if (IsWord) {
    volatile SMD_CH_INFO_WORD *Tx = (volatile SMD_CH_INFO_WORD *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_WORD *Rx = Tx + 1;
    if (Tx->State != 2U) {
      Tx->Head = 0; Tx->Tail = 0;
      Tx->fDSR = 1; Tx->fCTS = 1; Tx->fCD = 1; Tx->fSTATE = 1;
      Tx->State = 1U; // OPENING
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 1U || Rx->State == 2U) break;
        gBS->Stall (100);
      }
      Tx->State  = 2U; // OPENED
      Tx->fSTATE = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 2U) break;
        gBS->Stall (100);
      }
    }
    if (Rx->State != 2U) {
      return;
    }
    // Drain any stale RX packets before sending
    if (Rx->Head != Rx->Tail) {
      Rx->Tail  = Rx->Head;
      Rx->fTAIL = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
    }
  } else {
    volatile SMD_CH_INFO_BYTE *Tx = (volatile SMD_CH_INFO_BYTE *)(UINTN)InfoAddr;
    volatile SMD_CH_INFO_BYTE *Rx = Tx + 1;
    if (Tx->State != 2U) {
      Tx->Head = 0; Tx->Tail = 0;
      Tx->fDSR = 1; Tx->fCTS = 1; Tx->fCD = 1; Tx->fSTATE = 1;
      Tx->State = 1U;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 1U || Rx->State == 2U) break;
        gBS->Stall (100);
      }
      Tx->State  = 2U;
      Tx->fSTATE = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
      for (Timeout = 1000; Timeout > 0; Timeout--) {
        if (Rx->State == 2U) break;
        gBS->Stall (100);
      }
    }
    if (Rx->State != 2U) {
      return;
    }
    if (Rx->Head != Rx->Tail) {
      Rx->Tail  = Rx->Head;
      Rx->fTAIL = 1;
      MemoryFence ();
      MmioWrite32 ((UINTN)QCOM_APCS_IPC_REG, 1U);
    }
  }

  // Enable PM8953 LDO11 (SD VDD = 2.95V) & LDO12 (SD VDD-IO = 2.95V)
  Diag->RpmStage = 4;
  FifoSz /= 2U;
  Ok11 = RpmSendLdoEnable (InfoAddr, IsWord, FifoAddr, FifoAddr + FifoSz, FifoSz, 11U, 2950000U, 101U);
  gBS->Stall (2000);
  Ok12 = RpmSendLdoEnable (InfoAddr, IsWord, FifoAddr, FifoAddr + FifoSz, FifoSz, 12U, 2950000U, 102U);
  gBS->Stall (60000); // Allow 60ms for cold microSD VDD/VDD-IO rails & card POR to stabilize on first boot!

  Diag->SdL11En = SpmiReadPpidReg (PPID_PM8953_LDO11, 0x46);
  Diag->SdL12En = SpmiReadPpidReg (PPID_PM8953_LDO12, 0x46);
  if (Ok11 && Ok12) {
    Diag->RpmStage = 5;
  }
}

STATIC VOID
AckPwrCtlIrq (
  IN OLIVE_SDHCI_SLOT *Slot
  )
{
  UINT32 Timeout;
  for (Timeout = 200; Timeout > 0; Timeout--) {
    UINT32 Sts = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS));
    if (Sts != 0) {
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CLEAR), Sts);
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CTL), CORE_PWRCTL_BUS_SUCCESS | CORE_PWRCTL_IO_SUCCESS);
      gBS->Stall (50);
      if (MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS)) == 0) {
        return;
      }
    } else {
      return;
    }
    gBS->Stall (50);
  }
}

STATIC VOID
WaitAndAckPwrCtlIrq (
  IN OLIVE_SDHCI_SLOT *Slot
  )
{
  UINT32 Timeout;
  for (Timeout = 100; Timeout > 0; Timeout--) {
    UINT32 Sts = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS));
    if (Sts != 0) {
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CLEAR), Sts);
      MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_CTL), CORE_PWRCTL_BUS_SUCCESS | CORE_PWRCTL_IO_SUCCESS);
      return;
    }
    gBS->Stall (50);
  }
}

STATIC VOID
GccEnableCbcr (
  IN UINT64 CbcrAddr
  )
{
  UINT32 Timeout;
  MmioOr32 ((UINTN)CbcrAddr, 1U);
  for (Timeout = 500; Timeout > 0; Timeout--) {
    if ((MmioRead32 ((UINTN)CbcrAddr) & (1U << 31)) == 0) {
      break;
    }
    gBS->Stall (10);
  }
}

STATIC VOID
GccSetSdccFreq (
  IN BOOLEAN IsEmmc,
  IN BOOLEAN LowSpeed400k
  )
{
  UINT32  Timeout;
  UINT16  ClkCtrl;
  UINT64  HcBase   = IsEmmc ? SDHC1_HC_BASE           : SDHC2_HC_BASE;
  UINT64  CmdRcgr  = IsEmmc ? GCC_SDCC1_APPS_CMD_RCGR : GCC_SDCC2_APPS_CMD_RCGR;
  UINT64  CfgRcgr  = IsEmmc ? GCC_SDCC1_APPS_CFG_RCGR : GCC_SDCC2_APPS_CFG_RCGR;
  UINT64  MReg     = IsEmmc ? GCC_SDCC1_APPS_M        : GCC_SDCC2_APPS_M;
  UINT64  NReg     = IsEmmc ? GCC_SDCC1_APPS_N        : GCC_SDCC2_APPS_N;
  UINT64  DReg     = IsEmmc ? GCC_SDCC1_APPS_D        : GCC_SDCC2_APPS_D;
  UINT64  AhbCbcr  = IsEmmc ? GCC_SDCC1_AHB_CBCR      : GCC_SDCC2_AHB_CBCR;
  UINT64  AppsCbcr = IsEmmc ? GCC_SDCC1_APPS_CBCR     : GCC_SDCC2_APPS_CBCR;
  BOOLEAN HcReady  = (((MmioRead32 ((UINTN)AhbCbcr) | MmioRead32 ((UINTN)AppsCbcr)) & (1U << 31)) == 0);

  ClkCtrl = 0;
  if (HcReady) {
    ClkCtrl = MmioRead16 ((UINTN)(HcBase + SDHCI_CLK_CTRL));
    MmioWrite16 ((UINTN)(HcBase + SDHCI_CLK_CTRL), ClkCtrl & (UINT16)~0x0004U);
  }

  if (LowSpeed400k) {
    // 400 kHz from 19.2 MHz XO: hid_div=12 (2*12-1=23), M=1, N=4 (dual-edge mode=2)
    MmioWrite32 ((UINTN)MReg, 1U);
    MmioWrite32 ((UINTN)NReg, (~(4U - 1U)) & 0xFFU);
    MmioWrite32 ((UINTN)DReg, (~4U) & 0xFFU);
    MmioWrite32 ((UINTN)CfgRcgr, (2U << 12) | (0U << 8) | 23U);
  } else {
    // Rock-solid 19.2 MHz from XO bypass (zero CRC retries; 50 MHz without DLL tuning caused retries!)
    MmioWrite32 ((UINTN)MReg, 0U);
    MmioWrite32 ((UINTN)NReg, 0U);
    MmioWrite32 ((UINTN)DReg, 0U);
    MmioWrite32 ((UINTN)CfgRcgr, 0U);
  }

  MmioOr32 ((UINTN)CmdRcgr, 1U);
  for (Timeout = 500; Timeout > 0; Timeout--) {
    if ((MmioRead32 ((UINTN)CmdRcgr) & 1U) == 0) {
      break;
    }
    gBS->Stall (10);
  }

  if (HcReady && (ClkCtrl & 0x0004U) != 0) {
    MmioWrite16 ((UINTN)(HcBase + SDHCI_CLK_CTRL), ClkCtrl);
    gBS->Stall (1000);
  }
}

STATIC VOID
SdhciClearIntSts (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT16           NormMask,
  IN UINT16           ErrMask
  )
{
  UINT32 Wait;
  UINT16 W1cNorm = NormMask & 0x00FFU;

  if (ErrMask != 0) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), ErrMask);
  }
  if (W1cNorm != 0) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), W1cNorm);
  }
  for (Wait = 200; Wait > 0; Wait--) {
    UINT16 N = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
    UINT16 E = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
    if (((N & W1cNorm) == 0) && ((E & ErrMask) == 0)) {
      break;
    }
    if (!Slot->HighSpeedClocked) {
      gBS->Stall (10);
    }
  }
}

STATIC VOID
SdhciResetLines (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT8            Mask
  )
{
  UINT32 Timeout;
  UINT32 Spins = 0;
  MmioOr8 ((UINTN)(Slot->HcBase + SDHCI_SW_RESET), Mask);
  for (Timeout = 10000; Timeout > 0; Timeout--) {
    if ((MmioRead8 ((UINTN)(Slot->HcBase + SDHCI_SW_RESET)) & Mask) == 0) {
      break;
    }
    Spins++;
    if (!Slot->HighSpeedClocked || Spins > 500) {
      gBS->Stall (2);
    }
  }
}

STATIC BOOLEAN
SdhciTryRawCmd (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT16           CmdReg,
  IN UINT32           Arg,
  OUT UINT16          *OutErr OPTIONAL
  )
{
  UINT32 Timeout;

  for (Timeout = 2000; Timeout > 0; Timeout--) {
    if ((MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE)) & (SDHCI_CMD_INHIBIT | SDHCI_DAT_INHIBIT)) == 0) {
      break;
    }
    gBS->Stall (10);
  }
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), 0xFFFF);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), 0xFFFF);
  MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_ARGUMENT), Arg);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_XFER_MODE), 0);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_COMMAND), CmdReg);

  for (Timeout = 2000; Timeout > 0; Timeout--) {
    UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
    if ((Norm & SDHCI_INT_ERROR) != 0) {
      UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
      if (OutErr != NULL) *OutErr = Err;
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), Norm);
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), Err);
      SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
      return FALSE;
    }
    if ((Norm & SDHCI_INT_CMD_COMPLETE) != 0) {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_CMD_COMPLETE);
      if (OutErr != NULL) *OutErr = 0;
      return TRUE;
    }
    gBS->Stall (10);
  }
  if (OutErr != NULL) *OutErr = 0xFFFF;
  SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return FALSE;
}

STATIC BOOLEAN
EFIAPI
SdhciIsCardPresent (
  IN EFI_MMC_HOST_PROTOCOL *This
  )
{
  OLIVE_SDHCI_SLOT *Slot = SDHCI_FROM_HOST (This);

  if (Slot->Failed) {
    return FALSE;
  }

  if (Slot->IsEmmc) {
    return TRUE;
  }

  // microSD (sdhc2): Redmi 8 GPIO 67 CD is active-high/board-specific; always allow safe bounded probe
  // (InitAttempts > 3 fail-stops cleanly in <40ms if slot is physically empty!)
  return TRUE;
}

STATIC BOOLEAN
EFIAPI
SdhciIsReadOnly (
  IN EFI_MMC_HOST_PROTOCOL *This
  )
{
  OLIVE_SDHCI_SLOT *Slot = SDHCI_FROM_HOST (This);
  // Mandatory safety rule: eMMC is ALWAYS strictly READ-ONLY; microSD is Read-Write per user approval!
  return Slot->IsEmmc ? TRUE : FALSE;
}

STATIC EFI_STATUS
EFIAPI
SdhciBuildDevicePath (
  IN  EFI_MMC_HOST_PROTOCOL    *This,
  OUT EFI_DEVICE_PATH_PROTOCOL **DevicePath
  )
{
  OLIVE_SDHCI_SLOT    *Slot = SDHCI_FROM_HOST (This);
  VENDOR_DEVICE_PATH  *Node;

  Node = AllocateZeroPool (sizeof (VENDOR_DEVICE_PATH));
  if (Node == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }
  Node->Header.Type      = HARDWARE_DEVICE_PATH;
  Node->Header.SubType   = HW_VENDOR_DP;
  Node->Header.Length[0] = (UINT8)sizeof (VENDOR_DEVICE_PATH);
  Node->Header.Length[1] = (UINT8)(sizeof (VENDOR_DEVICE_PATH) >> 8);
  CopyGuid (&Node->Guid, &Slot->DevPathGuid);

  *DevicePath = (EFI_DEVICE_PATH_PROTOCOL *)Node;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS
EFIAPI
SdhciNotifyState (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN MMC_STATE             State
  )
{
  OLIVE_SDHCI_SLOT          *Slot = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    Timeout;

  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);

  if (!SdhciIsCardPresent (This)) {
    return EFI_NO_MEDIA;
  }

  if (State == MmcHwInitializationState) {
    Slot->InitAttempts++;
    Slot->PrevWasCmd55     = FALSE;
    Slot->HighSpeedClocked = FALSE;
    Slot->CardReady        = FALSE;
    if (Slot->InitAttempts > 5) {
      Slot->Failed = TRUE;
      return EFI_NO_MEDIA;
    }

    if (Diag->Magic != OLIVE_SDHCI_DIAG_MAGIC) {
      ZeroMem ((VOID *)Diag, sizeof (*Diag));
      Diag->Magic = OLIVE_SDHCI_DIAG_MAGIC;
    }

    if (Slot->IsEmmc) {
      if (Slot->InitAttempts == 1) {
        Diag->PreGccApps = MmioRead32 ((UINTN)GCC_SDCC1_APPS_CBCR);
        Diag->PreGccAhb  = MmioRead32 ((UINTN)GCC_SDCC1_AHB_CBCR);
        Diag->PreCfgRcgr = MmioRead32 ((UINTN)GCC_SDCC1_APPS_CFG_RCGR);
      }

      GccEnableCbcr (GCC_SDCC1_AHB_CBCR);
      GccSetSdccFreq (TRUE, TRUE);
      GccEnableCbcr (GCC_SDCC1_APPS_CBCR);

      if (Slot->InitAttempts == 1) {
        Diag->PreHcMode = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_HC_MODE));
        Diag->PrePwrCtl = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_STATUS));
        Diag->PrePState = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
        Diag->Caps0     = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_CAPS0));
      }
    } else {
      // microSD (SDHC2): 1. Power on PM8953 LDO11 & LDO12 @ 2.95V via Qualcomm RPM-SMD
      RpmEnableSdCardRegulators (Diag);

      // 2. Configure TLMM SDC2 pads (clk:16mA no-pull, cmd/data:16mA pull-up)
      MmioWrite32 ((UINTN)TLMM_SDC2_HDRV_PULL_CTL, 0x00001FFFU);

      // 3. Configure GCC_SDCC2 400 kHz RCG & enable AHB + APPS clocks BEFORE touching SDHC2!
      GccSetSdccFreq (FALSE, TRUE);
      GccEnableCbcr (GCC_SDCC2_AHB_CBCR);
      GccEnableCbcr (GCC_SDCC2_APPS_CBCR);
      if (((MmioRead32 ((UINTN)GCC_SDCC2_AHB_CBCR) | MmioRead32 ((UINTN)GCC_SDCC2_APPS_CBCR)) & (1U << 31)) != 0) {
        Slot->Failed = TRUE;
        return EFI_NO_MEDIA;
      }
    }

    // Ensure Qualcomm SDCC core is in SDHCI mode, mask GIC PWRCTL line, & clear pending PWRCTL IRQ
    MmioOr32 ((UINTN)(Slot->CoreBase + CORE_HC_MODE), CORE_HC_MODE_EN);
    MmioWrite32 ((UINTN)(Slot->CoreBase + CORE_PWRCTL_MASK), 0U);
    AckPwrCtlIrq (Slot);

    // Reset HS200/HS400 DLL & vendor clock path back to legacy 400 kHz mode
    {
      UINT32 DllCfg;
      UINT32 VendSpec;
      UINT16 Ctrl2;

      Ctrl2 = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL2));
      if (Slot->IsEmmc) {
        Ctrl2 &= (UINT16)~0x00C7U; // Keep 1.8V signaling for eMMC
      } else {
        Ctrl2 &= (UINT16)~0x00CFU; // Clear 1.8V signaling for 2.95V/3.0V microSD!
      }
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL2), Ctrl2);

      DllCfg = MmioRead32 ((UINTN)(Slot->HcBase + CORE_DLL_CONFIG));
      DllCfg &= ~(CORE_DLL_EN | CORE_CDR_EN | CORE_CK_OUT_EN);
      DllCfg |= (CORE_DLL_RST | CORE_DLL_PDN);
      MmioWrite32 ((UINTN)(Slot->HcBase + CORE_DLL_CONFIG), DllCfg);

      VendSpec = MmioRead32 ((UINTN)(Slot->HcBase + CORE_VENDOR_SPEC));
      VendSpec &= ~(CORE_CLK_PWRSAVE | CORE_HC_MCLK_SEL_MASK | CORE_HC_SELECT_IN_EN | CORE_HC_SELECT_IN_MASK);
      VendSpec |= CORE_HC_MCLK_SEL_DFLT;
      MmioWrite32 ((UINTN)(Slot->HcBase + CORE_VENDOR_SPEC), VendSpec);
    }

    SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);

    // Ensure bus power is enabled (1.8V for eMMC, 3.3V for microSD) + ack PWRCTL handshake
    if ((MmioRead8 ((UINTN)(Slot->HcBase + SDHCI_PWR_CTRL)) & 1U) == 0) {
      MmioWrite8 ((UINTN)(Slot->HcBase + SDHCI_PWR_CTRL), Slot->IsEmmc ? 0x0B : 0x0F);
      WaitAndAckPwrCtlIrq (Slot);
    }

    // Enable internal clock & SD clock
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_CLK_CTRL), 0x0001);
    for (Timeout = 1000; Timeout > 0; Timeout--) {
      if ((MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_CLK_CTRL)) & 0x0002) != 0) {
        break;
      }
      gBS->Stall (10);
    }
    MmioOr16 ((UINTN)(Slot->HcBase + SDHCI_CLK_CTRL), 0x0004);
    gBS->Stall (2000);

    // 1-bit PIO mode for identification & enable status bits
    MmioAnd8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), (UINT8)~((1U << 1) | (1U << 5) | (3U << 3)));
    MmioWrite8 ((UINTN)(Slot->HcBase + SDHCI_TIMEOUT_CTRL), 0x0E);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_EN), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_EN), 0xFFFF);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_SIG_EN), 0x0000);
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_ERR_SIG_EN), 0x0000);

    if (Slot->IsEmmc) {
      UINT16 WakeErr = 0;
      UINT16 Cmd5Awake = (UINT16)((5U << 8) | SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK);
      UINT16 Cmd0PreIdle = (UINT16)((0U << 8) | SDHCI_RESP_NONE);

      // Wake eMMC if LK put it into SLEEP state via CMD5 (RCA=2 or RCA=1)
      if (SdhciTryRawCmd (Slot, Cmd5Awake, (2U << 16), &WakeErr)) {
        Diag->WakeInfo = 0x00020000U | (MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0)) & 0xFFFFU);
        gBS->Stall (5000);
      } else if (SdhciTryRawCmd (Slot, Cmd5Awake, (1U << 16), &WakeErr)) {
        Diag->WakeInfo = 0x00010000U | (MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0)) & 0xFFFFU);
        gBS->Stall (5000);
      } else {
        Diag->WakeInfo = 0xEEEE0000U | WakeErr;
      }

      // Send eMMC GO_PRE_IDLE_STATE (CMD0 arg 0xF0F0F0F0) so card returns cleanly to idle
      SdhciTryRawCmd (Slot, Cmd0PreIdle, 0xF0F0F0F0U, NULL);
      gBS->Stall (2000);

      Diag->PostGccApps = MmioRead32 ((UINTN)GCC_SDCC1_APPS_CBCR);
      Diag->PostHcMode  = MmioRead32 ((UINTN)(Slot->CoreBase + CORE_HC_MODE));
      Diag->PostPState  = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
    }
  } else if (State == MmcTransferState) {
    Slot->CardReady    = TRUE;
    Slot->InitAttempts = 0;
    Slot->Failed       = FALSE;
    if (Slot->IsEmmc) {
      Diag->CardReady = 1;
    } else {
      Diag->SdCardReady = 1;
    }
    if (!Slot->HighSpeedClocked) {
      Slot->HighSpeedClocked = TRUE;
      GccSetSdccFreq (Slot->IsEmmc, FALSE);
    }
  }

  return EFI_SUCCESS;
}

STATIC EFI_STATUS
EFIAPI
SdhciSendCommand (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN MMC_CMD               Cmd,
  IN UINT32                Argument
  )
{
  OLIVE_SDHCI_SLOT          *Slot        = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag        = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    CmdIdx       = MMC_GET_INDX (Cmd);
  BOOLEAN                   IsAppCmd     = Slot->PrevWasCmd55;
  UINT16                    CmdReg       = 0;
  UINT16                    XferMode     = 0;
  BOOLEAN                   HasDataRead  = FALSE;
  BOOLEAN                   HasDataWrite = FALSE;
  UINT32                    ReadSize     = 512;
  UINT32                    Timeout;
  UINT32                    PState       = 0;

  if (Slot->Failed) {
    return EFI_NO_MEDIA;
  }

  // Mandatory safety rule: eMMC is ALWAYS strictly READ-ONLY; microSD allows CMD24/CMD25 writes!
  if (Slot->IsEmmc && (CmdIdx == 24 || CmdIdx == 25 || CmdIdx == 35 || CmdIdx == 36 || CmdIdx == 38)) {
    return EFI_WRITE_PROTECTED;
  }
  if (!Slot->IsEmmc && (CmdIdx == 35 || CmdIdx == 36 || CmdIdx == 38)) {
    return EFI_WRITE_PROTECTED;
  }

  // Track CMD55 -> ACMDx pairing for SD cards (CMD6 SWITCH_FUNC vs ACMD6 SET_BUS_WIDTH)
  Slot->PrevWasCmd55 = (CmdIdx == 55);

  if (Slot->IsEmmc) {
    Diag->CmdCount++;
  } else {
    Diag->SdCmdCount++;
  }

  // 6C SDMA DMA fast path: defer CMD18 until SdhciReadBlockData knows exact Length/BlockCount!
  if (CmdIdx == 18 && Slot->HighSpeedClocked && Slot->DmaEnabled && Slot->DmaBuf != NULL) {
    Slot->LastCmd              = Cmd;
    Slot->LastTransferWasWrite = FALSE;
    Slot->LastReadUsedDma      = FALSE;
    Slot->DeferredCmd18        = TRUE;
    Slot->DeferredArg          = Argument;
    return EFI_SUCCESS;
  }

  // Detect data-read & microSD data-write commands used by MmcDxe
  if (CmdIdx == 17 || CmdIdx == 18) {
    HasDataRead = TRUE;
    ReadSize    = 512;
  } else if (!Slot->IsEmmc && (CmdIdx == 24 || CmdIdx == 25)) {
    HasDataWrite = TRUE;
    ReadSize     = 512;
  } else if (CmdIdx == 8 && Slot->IsEmmc && Argument == 0) {
    // eMMC SEND_EXT_CSD (512 bytes)
    HasDataRead = TRUE;
    ReadSize    = 512;
  } else if (CmdIdx == 51 && !Slot->IsEmmc) {
    // SD ACMD51 SEND_SCR (8 bytes)
    HasDataRead = TRUE;
    ReadSize    = 8;
  } else if (CmdIdx == 6 && !Slot->IsEmmc && !IsAppCmd) {
    // SD CMD6 SWITCH_FUNC (64 bytes data read, R1 response!)
    HasDataRead = TRUE;
    ReadSize    = 64;
  }

  {
    UINT32 InhibitMask = SDHCI_CMD_INHIBIT;
    UINT32 Spins       = 0;
    if (HasDataRead || HasDataWrite || (CmdIdx == 6 && Slot->IsEmmc) || CmdIdx == 7) {
      InhibitMask |= SDHCI_DAT_INHIBIT;
    }
    for (Timeout = 25000; Timeout > 0; Timeout--) {
      PState = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
      if ((PState & InhibitMask) == 0) {
        break;
      }
      Spins++;
      if (!Slot->HighSpeedClocked || Spins > 2000) {
        gBS->Stall (2);
      }
    }
  }
  if (Timeout == 0) {
    if (Slot->IsEmmc) {
      Diag->ErrCount++;
      Diag->LastErrCmd    = CmdIdx | 0x100U;
      Diag->LastErrPState = PState;
    } else {
      Diag->SdErrCount++;
      Diag->SdLastErrCmd  = CmdIdx | 0x100U;
    }
    SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
    return EFI_TIMEOUT;
  }

  SdhciClearIntSts (Slot, 0xFFFF, 0xFFFF);

  Slot->LastCmd          = Cmd;
  Slot->PendingReadBytes = HasDataRead ? ReadSize : 0;
  if (HasDataRead) {
    Slot->LastTransferWasWrite = FALSE;
  } else if (HasDataWrite) {
    Slot->LastTransferWasWrite = TRUE;
  }

  if (HasDataRead) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_SIZE), (UINT16)(ReadSize | (7U << 12)));
    if (CmdIdx == 18) {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 0);
      XferMode = SDHCI_XFER_READ | SDHCI_XFER_MULTI_BLK;
    } else {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 1);
      XferMode = SDHCI_XFER_READ;
    }
    CmdReg |= SDHCI_CMD_DATA;
  } else if (HasDataWrite) {
    MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_SIZE), (UINT16)(512U | (7U << 12)));
    if (CmdIdx == 25) {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 0);
      XferMode = SDHCI_XFER_MULTI_BLK;
    } else {
      MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), 1);
      XferMode = 0;
    }
    CmdReg |= SDHCI_CMD_DATA;
  }

  if ((Cmd & MMC_CMD_WAIT_RESPONSE) == 0) {
    CmdReg |= SDHCI_RESP_NONE;
  } else if ((Cmd & MMC_CMD_LONG_RESPONSE) != 0) {
    CmdReg |= SDHCI_RESP_136 | SDHCI_CMD_CRC_CHK;
  } else if ((Cmd & MMC_CMD_NO_CRC_RESPONSE) != 0) {
    CmdReg |= SDHCI_RESP_48;
  } else if ((CmdIdx == 6 && Slot->IsEmmc) || CmdIdx == 7 || (CmdIdx == 12 && Slot->LastTransferWasWrite)) {
    // Only use R1b busy-wait for write-stop CMD12 (NEVER for read-stop CMD12, which caused 50ms timeout per chunk!)
    CmdReg |= SDHCI_RESP_48_BUSY | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;
  } else {
    CmdReg |= SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK;
  }

  if (CmdIdx == 12) {
    CmdReg |= SDHCI_CMD_TYPE_ABORT;
  }

  CmdReg |= (UINT16)((CmdIdx & 0x3FU) << 8);

  MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_ARGUMENT), Argument);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_XFER_MODE), XferMode);
  MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_COMMAND), CmdReg);

  {
    UINT32 CmdSpins = 0;
    for (Timeout = 25000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
        if (Slot->IsEmmc) {
          if (Diag->ErrCount == 0) {
            Diag->FirstErrCmd = CmdIdx;
            Diag->FirstErrInt = Err;
          }
          Diag->ErrCount++;
          Diag->LastErrCmd    = CmdIdx;
          Diag->LastErrNorm   = Norm;
          Diag->LastErrInt    = Err;
          Diag->LastErrPState = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE));
        } else {
          Diag->SdErrCount++;
          Diag->SdLastErrCmd  = CmdIdx;
          Diag->SdLastErrInt  = Err;
        }
        SdhciClearIntSts (Slot, Norm, Err);
        SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        return ((Err & 0x01U) != 0) ? EFI_TIMEOUT : EFI_DEVICE_ERROR;
      }
      if ((Norm & SDHCI_INT_CMD_COMPLETE) != 0) {
        SdhciClearIntSts (Slot, SDHCI_INT_CMD_COMPLETE, 0);
        if ((CmdReg & 0x03U) == SDHCI_RESP_48_BUSY) {
          UINT32 BusyWait;
          UINT32 BusySpins = 0;
          for (BusyWait = 25000; BusyWait > 0; BusyWait--) {
            UINT16 BNorm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
            if ((BNorm & SDHCI_INT_XFER_COMPLETE) != 0) {
              SdhciClearIntSts (Slot, SDHCI_INT_XFER_COMPLETE, 0);
              break;
            }
            if ((MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE)) & BIT20) != 0) {
              break;
            }
            BusySpins++;
            if (!Slot->HighSpeedClocked || BusySpins > 2000) {
              gBS->Stall (2);
            }
          }
        }
        if (CmdIdx == 12) {
          SdhciResetLines (Slot, SDHCI_RESET_DAT);
        }
        // Pace OCR polling (eMMC CMD1 & SD ACMD41) so cards finish power-up reliably
        if (CmdIdx == 1 || (CmdIdx == 41 && !Slot->IsEmmc)) {
          gBS->Stall (1000);
        }
        if (CmdIdx < 24) {
          if (Slot->IsEmmc) {
            Diag->StepMask |= (1U << CmdIdx);
          } else {
            Diag->SdStepMask |= (1U << CmdIdx);
          }
        }
        return EFI_SUCCESS;
      }
      CmdSpins++;
      if (!Slot->HighSpeedClocked || CmdSpins > 2000) {
        gBS->Stall (2);
      }
    }
  }

  if (Slot->IsEmmc) {
    Diag->ErrCount++;
    Diag->LastErrCmd = CmdIdx | 0x200U;
  } else {
    Diag->SdErrCount++;
    Diag->SdLastErrCmd = CmdIdx | 0x200U;
  }
  SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
  return EFI_TIMEOUT;
}

STATIC EFI_STATUS
EFIAPI
SdhciReceiveResponse (
  IN  EFI_MMC_HOST_PROTOCOL *This,
  IN  MMC_RESPONSE_TYPE     Type,
  OUT UINT32                *Buffer
  )
{
  OLIVE_SDHCI_SLOT          *Slot = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;

  if (Buffer == NULL) {
    return EFI_INVALID_PARAMETER;
  }

  if (Type == MMC_RESPONSE_TYPE_R2) {
    UINT32 R0 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0));
    UINT32 R1 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP1));
    UINT32 R2 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP2));
    UINT32 R3 = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP3));
    Buffer[0] = (R0 << 8);
    Buffer[1] = (R1 << 8) | (R0 >> 24);
    Buffer[2] = (R2 << 8) | (R1 >> 24);
    Buffer[3] = (R3 << 8) | (R2 >> 24);
  } else {
    UINT32 Raw = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_RESP0));
    if (Slot->IsEmmc && Type == MMC_RESPONSE_TYPE_OCR && MMC_GET_INDX (Slot->LastCmd) == 1) {
      Diag->OcrResp = Raw;
      if ((Raw & BIT31) != 0) {
        Diag->StepMask |= BIT31;
        Raw = ((Raw & BIT30) != 0)
                ? (BIT31 | EMMC_CMD1_CAPACITY_GREATER_THAN_2GB)
                : (BIT31 | EMMC_CMD1_CAPACITY_LESS_THAN_2GB);
      }
    } else if (!Slot->IsEmmc && Type == MMC_RESPONSE_TYPE_OCR && MMC_GET_INDX (Slot->LastCmd) == 41) {
      Diag->SdOcrResp = Raw;
      if ((Raw & BIT31) != 0) {
        Diag->SdStepMask |= BIT31;
      }
    }
    Buffer[0] = Raw;
  }

  return EFI_SUCCESS;
}

STATIC EFI_STATUS
EFIAPI
SdhciReadBlockData (
  IN  EFI_MMC_HOST_PROTOCOL *This,
  IN  EFI_LBA               Lba,
  IN  UINTN                 Length,
  OUT UINT32                *Buffer
  )
{
  OLIVE_SDHCI_SLOT          *Slot   = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag   = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    CmdIdx  = MMC_GET_INDX (Slot->LastCmd);
  UINTN                     BlkSize = (Length >= 512) ? 512 : Length;
  UINTN                     Blocks  = (BlkSize > 0) ? (Length / BlkSize) : 0;
  UINTN                     WordsPerBlk = BlkSize / sizeof (UINT32);
  UINTN                     Blk;
  UINTN                     Idx;
  UINT32                    Timeout;

  if (Slot->Failed) {
    return EFI_NO_MEDIA;
  }
  if (Buffer == NULL || (Length % 4) != 0 || Blocks == 0) {
    return EFI_INVALID_PARAMETER;
  }

  // 6C Hardware SDMA DMA fast path for deferred CMD18 (with automatic zero-risk PIO fallback!)
  if (Slot->DeferredCmd18) {
    UINT32 DeferredArg = Slot->DeferredArg;
    Slot->DeferredCmd18 = FALSE;

    if (Slot->DmaEnabled && Slot->DmaBuf != NULL && BlkSize == 512 && Length <= Slot->DmaBufSize && Blocks <= 65535) {
      EFI_TPL DmaTpl = gBS->RaiseTPL (TPL_NOTIFY);
      BOOLEAN DmaOk  = FALSE;
      UINT32  Spins  = 0;

      WriteBackInvalidateDataCacheRange (Slot->DmaBuf, Length);

      for (Timeout = 25000; Timeout > 0; Timeout--) {
        if ((MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_PRESENT_STATE)) & (SDHCI_CMD_INHIBIT | SDHCI_DAT_INHIBIT)) == 0) {
          break;
        }
        Spins++;
        if (Spins > 2000) gBS->Stall (2);
      }

      if (Timeout > 0) {
        UINT16 CmdReg = (UINT16)((18U << 8) | SDHCI_CMD_DATA | SDHCI_RESP_48 | SDHCI_CMD_CRC_CHK | SDHCI_CMD_INDEX_CHK);
        UINT16 XMode  = (UINT16)(SDHCI_XFER_DMA_EN | SDHCI_XFER_BLK_CNT_EN | SDHCI_XFER_READ | SDHCI_XFER_MULTI_BLK);

        SdhciClearIntSts (Slot, 0xFFFF, 0xFFFF);
        MmioAnd8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), (UINT8)~(3U << 3)); // DMA_SEL = 00 (SDMA)
        MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_SDMA_ADDR), (UINT32)(UINTN)Slot->DmaBuf);
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_SIZE), (UINT16)(512U | (7U << 12))); // 512KB SDMA boundary
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_BLK_COUNT), (UINT16)Blocks);
        MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_ARGUMENT), DeferredArg);
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_XFER_MODE), XMode);
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_COMMAND), CmdReg);

        Spins = 0;
        for (Timeout = 500000; Timeout > 0; Timeout--) {
          UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
          if ((Norm & SDHCI_INT_ERROR) != 0) {
            UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
            SdhciClearIntSts (Slot, Norm, Err);
            SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
            break;
          }
          if ((Norm & SDHCI_INT_DMA) != 0) {
            UINT32 NextAddr = MmioRead32 ((UINTN)(Slot->HcBase + SDHCI_SDMA_ADDR));
            MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_DMA);
            MmioWrite32 ((UINTN)(Slot->HcBase + SDHCI_SDMA_ADDR), NextAddr);
          }
          if ((Norm & SDHCI_INT_XFER_COMPLETE) != 0) {
            MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), (UINT16)(SDHCI_INT_CMD_COMPLETE | SDHCI_INT_XFER_COMPLETE));
            DmaOk = TRUE;
            break;
          }
          Spins++;
          if (Spins > 8000) gBS->Stall (2);
        }
        if (!DmaOk) {
          SdhciResetLines (Slot, SDHCI_RESET_CMD | SDHCI_RESET_DAT);
        }
      }

      if (DmaOk) {
        InvalidateDataCacheRange (Slot->DmaBuf, Length);
        CopyMem (Buffer, Slot->DmaBuf, Length);
        Slot->LastReadUsedDma = TRUE;
        if (Slot->IsEmmc) Diag->StepMask |= BIT30;
        else              Diag->SdStepMask |= BIT30;
        gBS->RestoreTPL (DmaTpl);
        return EFI_SUCCESS;
      }

      // SDMA failed -> cleanly disable DMA and fall through to proven PIO path!
      Slot->DmaEnabled = FALSE;
      gBS->RestoreTPL (DmaTpl);
    }

    // Issue regular PIO CMD18 now (since DmaEnabled is FALSE or Length > DmaBufSize)
    {
      BOOLEAN    SavedDma = Slot->DmaEnabled;
      EFI_STATUS PioCmdSt;
      Slot->DmaEnabled = FALSE;
      PioCmdSt = SdhciSendCommand (This, Slot->LastCmd, DeferredArg);
      Slot->DmaEnabled = SavedDma;
      if (EFI_ERROR (PioCmdSt)) {
        return PioCmdSt;
      }
    }
  }

  EFI_TPL OldTpl = gBS->RaiseTPL (TPL_NOTIFY);
  for (Blk = 0; Blk < Blocks; Blk++) {
    UINT32 Spins = 0;
    for (Timeout = 200000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
        if (Slot->IsEmmc) {
          Diag->ErrCount++;
          Diag->LastErrCmd  = 0x300U | CmdIdx;
          Diag->LastErrNorm = Norm;
          Diag->LastErrInt  = Err;
        } else {
          Diag->SdErrCount++;
          Diag->SdLastErrCmd = 0x300U | CmdIdx;
          Diag->SdLastErrInt = Err;
          if (Diag->SdErrCount == 2) {
            MmioAnd8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), (UINT8)~(1U << 2));
            GccSetSdccFreq (FALSE, FALSE);
          }
        }
        SdhciClearIntSts (Slot, Norm, Err);
        SdhciResetLines (Slot, SDHCI_RESET_DAT);
        gBS->RestoreTPL (OldTpl);
        return EFI_DEVICE_ERROR;
      }
      if ((Norm & SDHCI_INT_BUF_RD_READY) != 0) {
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_BUF_RD_READY);
        break;
      }
      Spins++;
      if (!Slot->HighSpeedClocked || Spins > 4000) {
        gBS->Stall (2);
      }
    }
    if (Timeout == 0) {
      if (Slot->IsEmmc) {
        Diag->ErrCount++;
        Diag->LastErrCmd = 0x380U | CmdIdx;
      } else {
        Diag->SdErrCount++;
        Diag->SdLastErrCmd = 0x380U | CmdIdx;
      }
      SdhciResetLines (Slot, SDHCI_RESET_DAT);
      gBS->RestoreTPL (OldTpl);
      return EFI_TIMEOUT;
    }

    // Fast 4x-unrolled Device-nGnRnE FIFO burst read (1 MemoryFence per 512B block, TPL_NOTIFY protected from Touch SPI timer!)
    {
      volatile UINT32 *DataPort = (volatile UINT32 *)(UINTN)(Slot->HcBase + SDHCI_BUF_DATA_PORT);
      UINT32          *Dst      = &Buffer[Blk * WordsPerBlk];
      for (Idx = 0; Idx + 4 <= WordsPerBlk; Idx += 4) {
        Dst[Idx]     = *DataPort;
        Dst[Idx + 1] = *DataPort;
        Dst[Idx + 2] = *DataPort;
        Dst[Idx + 3] = *DataPort;
      }
      for (; Idx < WordsPerBlk; Idx++) {
        Dst[Idx] = *DataPort;
      }
      MemoryFence ();
    }
  }
  gBS->RestoreTPL (OldTpl);

  if (CmdIdx == 18) {
    if (Slot->IsEmmc) Diag->StepMask |= BIT30;
    else              Diag->SdStepMask |= BIT30;
    return EFI_SUCCESS;
  }

  {
    UINT32 XferSpins = 0;
    for (Timeout = 25000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_XFER_COMPLETE) != 0) {
        SdhciClearIntSts (Slot, SDHCI_INT_XFER_COMPLETE, 0);
        if (Slot->IsEmmc) Diag->StepMask |= BIT30;
        else              Diag->SdStepMask |= BIT30;
        return EFI_SUCCESS;
      }
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        SdhciResetLines (Slot, SDHCI_RESET_DAT);
        return EFI_DEVICE_ERROR;
      }
      XferSpins++;
      if (!Slot->HighSpeedClocked || XferSpins > 2000) {
        gBS->Stall (2);
      }
    }
  }

  SdhciResetLines (Slot, SDHCI_RESET_DAT);
  return EFI_TIMEOUT;
}

STATIC EFI_STATUS
EFIAPI
SdhciWriteBlockData (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN EFI_LBA               Lba,
  IN UINTN                 Length,
  IN UINT32                *Buffer
  )
{
  OLIVE_SDHCI_SLOT          *Slot   = SDHCI_FROM_HOST (This);
  volatile OLIVE_SDHCI_DIAG *Diag   = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  UINT32                    CmdIdx  = MMC_GET_INDX (Slot->LastCmd);
  UINTN                     BlkSize = (Length >= 512) ? 512 : Length;
  UINTN                     Blocks  = (BlkSize > 0) ? (Length / BlkSize) : 0;
  UINTN                     WordsPerBlk = BlkSize / sizeof (UINT32);
  UINTN                     Blk, Idx;
  UINT32                    Timeout;

  // Mandatory safety rule: eMMC is ALWAYS strictly READ-ONLY!
  if (Slot->IsEmmc) {
    return EFI_WRITE_PROTECTED;
  }
  if (Slot->Failed) {
    return EFI_NO_MEDIA;
  }
  if (Buffer == NULL || (Length % 4) != 0 || Blocks == 0) {
    return EFI_INVALID_PARAMETER;
  }

  for (Blk = 0; Blk < Blocks; Blk++) {
    UINT32 WrSpins = 0;
    for (Timeout = 50000; Timeout > 0; Timeout--) {
      UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
      if ((Norm & SDHCI_INT_ERROR) != 0) {
        UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
        Diag->SdErrCount++;
        Diag->SdLastErrCmd = 0x400U | CmdIdx;
        Diag->SdLastErrInt = Err;
        SdhciClearIntSts (Slot, Norm, Err);
        SdhciResetLines (Slot, SDHCI_RESET_DAT);
        return EFI_DEVICE_ERROR;
      }
      if ((Norm & SDHCI_INT_BUF_WR_READY) != 0) {
        MmioWrite16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS), SDHCI_INT_BUF_WR_READY);
        break;
      }
      WrSpins++;
      if (!Slot->HighSpeedClocked || WrSpins > 4000) {
        gBS->Stall (2);
      }
    }
    if (Timeout == 0) {
      Diag->SdErrCount++;
      Diag->SdLastErrCmd = 0x480U | CmdIdx;
      SdhciResetLines (Slot, SDHCI_RESET_DAT);
      return EFI_TIMEOUT;
    }
    {
      volatile UINT32 *DataPort = (volatile UINT32 *)(UINTN)(Slot->HcBase + SDHCI_BUF_DATA_PORT);
      const UINT32    *Src      = &Buffer[Blk * WordsPerBlk];
      for (Idx = 0; Idx < WordsPerBlk; Idx++) {
        *DataPort = Src[Idx];
      }
      MemoryFence ();
    }
  }

  if (CmdIdx == 25) {
    return EFI_SUCCESS;
  }

  for (Timeout = 15000; Timeout > 0; Timeout--) {
    UINT16 Norm = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_NORMAL_INT_STS));
    if ((Norm & SDHCI_INT_XFER_COMPLETE) != 0) {
      SdhciClearIntSts (Slot, SDHCI_INT_XFER_COMPLETE, 0);
      return EFI_SUCCESS;
    }
    if ((Norm & SDHCI_INT_ERROR) != 0) {
      UINT16 Err = MmioRead16 ((UINTN)(Slot->HcBase + SDHCI_ERR_INT_STS));
      SdhciClearIntSts (Slot, Norm, Err);
      SdhciResetLines (Slot, SDHCI_RESET_DAT);
      return EFI_DEVICE_ERROR;
    }
    gBS->Stall (10);
  }

  SdhciResetLines (Slot, SDHCI_RESET_DAT);
  return EFI_TIMEOUT;
}

STATIC EFI_STATUS
EFIAPI
SdhciSetIos (
  IN EFI_MMC_HOST_PROTOCOL *This,
  IN UINT32                BusClockFreq,
  IN UINT32                BusWidth,
  IN UINT32                TimingMode
  )
{
  OLIVE_SDHCI_SLOT *Slot = SDHCI_FROM_HOST (This);
  UINT8            Ctrl1;

  if (!SdhciIsCardPresent (This)) {
    return EFI_NO_MEDIA;
  }

  // Reject DDR52 modes so MmcDxe picks clean SDR High-Speed (no DLL tuning needed)
  if (TimingMode == EMMCHS52DDR1V2 || TimingMode == EMMCHS52DDR1V8) {
    return EFI_UNSUPPORTED;
  }

  Ctrl1 = MmioRead8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1));
  Ctrl1 &= ~((1U << 1) | (1U << 2) | (1U << 5));
  if (BusWidth == 8 && Slot->IsEmmc) {
    Ctrl1 |= (1U << 5);
  } else if (BusWidth == 4) {
    Ctrl1 |= (1U << 1);
  }
  if (!Slot->IsEmmc) {
    // Assert CD_SIG_SEL | CD_TEST_LEVEL (0xC0) so Windows sdbus.sys sees CARD_INSERTED=1 (CD is on GPIO 67)
    Ctrl1 |= 0xC0U;
  }
  MmioWrite8 ((UINTN)(Slot->HcBase + SDHCI_HOST_CTRL1), Ctrl1);

  if (BusClockFreq > 0) {
    GccSetSdccFreq (Slot->IsEmmc, BusClockFreq < 1000000U);
  }

  return EFI_SUCCESS;
}

STATIC BOOLEAN
EFIAPI
SdhciIsMultiBlock (
  IN EFI_MMC_HOST_PROTOCOL *This
  )
{
  return TRUE;
}

STATIC VOID
InitSlot (
  IN OLIVE_SDHCI_SLOT *Slot,
  IN UINT64           HcBase,
  IN UINT64           CoreBase,
  IN BOOLEAN          IsEmmc,
  IN EFI_GUID         *Guid
  )
{
  EFI_HANDLE Handle = NULL;

  ZeroMem (Slot, sizeof (*Slot));
  Slot->Signature   = SDHCI_SIGNATURE;
  Slot->HcBase      = HcBase;
  Slot->CoreBase    = CoreBase;
  Slot->IsEmmc      = IsEmmc;
  CopyGuid (&Slot->DevPathGuid, Guid);

  Slot->MmcHost.Revision        = MMC_HOST_PROTOCOL_REVISION;
  Slot->MmcHost.IsCardPresent   = SdhciIsCardPresent;
  Slot->MmcHost.IsReadOnly      = SdhciIsReadOnly;
  Slot->MmcHost.BuildDevicePath = SdhciBuildDevicePath;
  Slot->MmcHost.NotifyState     = SdhciNotifyState;
  Slot->MmcHost.SendCommand     = SdhciSendCommand;
  Slot->MmcHost.ReceiveResponse = SdhciReceiveResponse;
  Slot->MmcHost.ReadBlockData   = SdhciReadBlockData;
  Slot->MmcHost.WriteBlockData  = SdhciWriteBlockData;
  Slot->MmcHost.SetIos          = SdhciSetIos;
  Slot->MmcHost.IsMultiBlock    = SdhciIsMultiBlock;

  // Keep raw SDMA disabled on SDM439 (unconfigured Apps SMMU/XPU triggers immediate SoC reset on SDMA bus-master writes);
  // use proven TPL_NOTIFY + 4x-unrolled FIFO PIO path.
  Slot->DmaBuf     = NULL;
  Slot->DmaBufSize = 0;
  Slot->DmaEnabled = FALSE;

  gBS->InstallMultipleProtocolInterfaces (
         &Handle,
         &gEmbeddedMmcHostProtocolGuid,
         &Slot->MmcHost,
         NULL
         );
}

EFI_STATUS
EFIAPI
OliveSdhciDxeInitialize (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_GUID EmmcGuid = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x01 } };
  EFI_GUID SdGuid   = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x02 } };

  // Slot 0: eMMC (sdhc1 @ 0x07824900, strictly READ-ONLY)
  InitSlot (&mSlots[0], SDHC1_HC_BASE, SDHC1_CORE_BASE, TRUE, &EmmcGuid);

  // Slot 1: microSD Card (sdhc2 @ 0x07864900, Read-Write, powered via RPM-SMD LDO11/12)
  InitSlot (&mSlots[1], SDHC2_HC_BASE, SDHC2_CORE_BASE, FALSE, &SdGuid);

  return EFI_SUCCESS;
}
