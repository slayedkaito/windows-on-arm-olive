#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/DxeServicesLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Protocol/AbsolutePointer.h>
#include <OliveProtocols.h>

// Xiaomi Redmi 8 (olive) Novatek NT36525B SPI3 TLMM Pins:
// GPIO 8 = MOSI, GPIO 9 = MISO, GPIO 10 = CS, GPIO 11 = SCLK, GPIO 65 = IRQ
// NOTE: NVT_TOUCH_SUPPORT_HW_RST == 0 on olive; NEVER hard-reset GPIO 64 (TDDI)!
#define TLMM_BASE           0x01000000ULL
#define TLMM_CFG(g)         ((UINTN)(TLMM_BASE + ((UINT64)(g) * 0x1000ULL) + 0x00ULL))
#define TLMM_IN_OUT(g)      ((UINTN)(TLMM_BASE + ((UINT64)(g) * 0x1000ULL) + 0x04ULL))

#define PIN_MOSI            8
#define PIN_MISO            9
#define PIN_CS              10
#define PIN_SCLK            11
#define PIN_IRQ             65

// Qualcomm KPSS Watchdog pet during firmware upload
#define QCOM_WDT0_RST       0x0B017004ULL

// Novatek NT36525B (NT36672A_memory_map, hw_crc=1) exact addresses from Xiaomi olive kernel
#define NVT_SWRST_N8_ADDR        0x3F0FEU
#define NVT_SPI_RD_FAST_ADDR     0x3F310U
#define NVT_EVENT_BUF_ADDR       0x21C00U
#define NVT_BOOT_RDY_ADDR        0x3F10DU
#define NVT_ILM_DES_ADDR         0x3F128U
#define NVT_DLM_DES_ADDR         0x3F12CU
#define NVT_ILM_LENGTH_ADDR      0x3F118U
#define NVT_DLM_LENGTH_ADDR      0x3F130U
#define NVT_G_ILM_CHECKSUM_ADDR  0x3F100U
#define NVT_G_DLM_CHECKSUM_ADDR  0x3F104U
#define NVT_BLD_CRC_EN_ADDR      0x3F30EU

#define EVENT_MAP_HOST_CMD       0x50U
#define EVENT_MAP_RESET_COMPLETE 0x60U
#define EVENT_MAP_FWINFO         0x78U

#define NVT_CHUNK_LEN            4096U
#define TOUCH_MAX_W              720U
#define TOUCH_MAX_H              1520U

// FILE FREEFORM GUID for novatek_ts_fw.bin in olive.fdf
STATIC EFI_GUID mNvtFwFileGuid = {
  0x99112233, 0x0010, 0x4010, { 0x80, 0x10, 0xAA, 0xBB, 0xCC, 0xDD, 0x01, 0x10 }
};

typedef struct {
  UINT32 BinAddr;
  UINT32 SramAddr;
  UINT32 Size;
  UINT32 Crc;
} NVT_BIN_PART;

STATIC EFI_ABSOLUTE_POINTER_PROTOCOL  mAbsPtr;
STATIC EFI_ABSOLUTE_POINTER_MODE      mAbsMode;
STATIC EFI_ABSOLUTE_POINTER_STATE     mAbsState;
STATIC BOOLEAN                        mStateChanged = FALSE;
STATIC EFI_EVENT                      mPollTimer    = NULL;
STATIC OLIVE_TOUCH_DIAG_PROTOCOL      mDiag;
STATIC UINT8                          mSpiBuf[NVT_CHUNK_LEN + 8];

STATIC VOID
GpioSetupPins (
  VOID
  )
{
  // Output pins: func=0 (GPIO), drive=8mA (3<<6), OE=1 (1<<9), no pull
  UINT32 OutCfg = (1U << 9) | (3U << 6);
  // Input pins: func=0 (GPIO), pull-up (3<<0), OE=0
  UINT32 InCfg  = 3U;

  MmioWrite32 (TLMM_IN_OUT (PIN_CS),   2U); // CS HIGH (deasserted)
  MmioWrite32 (TLMM_IN_OUT (PIN_SCLK), 0U); // SCLK LOW (SPI Mode 0)
  MmioWrite32 (TLMM_IN_OUT (PIN_MOSI), 0U);

  MmioWrite32 (TLMM_CFG (PIN_CS),   OutCfg);
  MmioWrite32 (TLMM_CFG (PIN_SCLK), OutCfg);
  MmioWrite32 (TLMM_CFG (PIN_MOSI), OutCfg);
  MmioWrite32 (TLMM_CFG (PIN_MISO), InCfg);
  MmioWrite32 (TLMM_CFG (PIN_IRQ),  InCfg);
}

// Fast TLMM GPIO Bit-Bang SPI Mode 0 (CPOL=0, CPHA=0)
STATIC UINT8
SpiXferByte (
  IN UINT8 Tx
  )
{
  UINT8  Rx = 0;
  UINT32 Bit;
  for (Bit = 0; Bit < 8; Bit++) {
    MmioWrite32 (TLMM_IN_OUT (PIN_MOSI), (Tx & 0x80U) ? 2U : 0U);
    Tx <<= 1;
    MmioWrite32 (TLMM_IN_OUT (PIN_SCLK), 2U); // rising edge: sample MISO
    Rx = (UINT8)((Rx << 1) | (MmioRead32 (TLMM_IN_OUT (PIN_MISO)) & 1U));
    MmioWrite32 (TLMM_IN_OUT (PIN_SCLK), 0U); // falling edge
  }
  return Rx;
}

STATIC VOID
NvtSpiWrite (
  IN UINT8   *Buf,
  IN UINT32  Len
  )
{
  UINT32 i;
  Buf[0] = (UINT8)(Buf[0] | 0x80U);
  MmioWrite32 (TLMM_IN_OUT (PIN_CS), 0U);
  for (i = 0; i < Len; i++) {
    SpiXferByte (Buf[i]);
  }
  MmioWrite32 (TLMM_IN_OUT (PIN_CS), 2U);
}

// Novatek SPI Read: send (addr & 0x7F), 1 dummy byte, then read (Len - 1) bytes into Buf[1..Len-1]
STATIC VOID
NvtSpiRead (
  IN OUT UINT8   *Buf,
  IN     UINT32  Len
  )
{
  UINT32 i;
  UINT8  Addr = (UINT8)(Buf[0] & 0x7FU);
  MmioWrite32 (TLMM_IN_OUT (PIN_CS), 0U);
  SpiXferByte (Addr);
  SpiXferByte (0x00U); // DUMMY_BYTES = 1
  for (i = 1; i < Len; i++) {
    Buf[i] = SpiXferByte (0x00U);
  }
  MmioWrite32 (TLMM_IN_OUT (PIN_CS), 2U);
}

STATIC VOID
NvtSetPage (
  IN UINT32  Addr
  )
{
  UINT8 Buf[3];
  Buf[0] = 0xFFU;
  Buf[1] = (UINT8)((Addr >> 15) & 0xFFU);
  Buf[2] = (UINT8)((Addr >> 7) & 0xFFU);
  NvtSpiWrite (Buf, 3);
}

STATIC VOID
NvtWriteAddr (
  IN UINT32  Addr,
  IN UINT8   Data
  )
{
  UINT8 Buf[2];
  NvtSetPage (Addr);
  Buf[0] = (UINT8)(Addr & 0x7FU);
  Buf[1] = Data;
  NvtSpiWrite (Buf, 2);
}

STATIC VOID
NvtBootloaderReset (
  VOID
  )
{
  NvtWriteAddr (NVT_SWRST_N8_ADDR, 0x69U);
  gBS->Stall (5000);
  NvtWriteAddr (NVT_SPI_RD_FAST_ADDR, 0x00U);
}

STATIC UINT32
ReadLe32 (
  IN CONST UINT8  *P
  )
{
  return (UINT32)P[0] | ((UINT32)P[1] << 8) | ((UINT32)P[2] << 16) | ((UINT32)P[3] << 24);
}

STATIC VOID
NvtSetBldCrcBank (
  IN UINT32  DesAddr,
  IN UINT32  SramAddr,
  IN UINT32  LenAddr,
  IN UINT32  Size,
  IN UINT32  GChkAddr,
  IN UINT32  Crc
  )
{
  UINT8 Buf[5];

  NvtSetPage (DesAddr);
  Buf[0] = (UINT8)(DesAddr & 0x7FU);
  Buf[1] = (UINT8)(SramAddr & 0xFFU);
  Buf[2] = (UINT8)((SramAddr >> 8) & 0xFFU);
  Buf[3] = (UINT8)((SramAddr >> 16) & 0xFFU);
  NvtSpiWrite (Buf, 4);

  // hw_crc == 1 -> 2 length bytes (3 bytes total with reg)
  Buf[0] = (UINT8)(LenAddr & 0x7FU);
  Buf[1] = (UINT8)(Size & 0xFFU);
  Buf[2] = (UINT8)((Size >> 8) & 0xFFU);
  NvtSpiWrite (Buf, 3);

  Buf[0] = (UINT8)(GChkAddr & 0x7FU);
  Buf[1] = (UINT8)(Crc & 0xFFU);
  Buf[2] = (UINT8)((Crc >> 8) & 0xFFU);
  Buf[3] = (UINT8)((Crc >> 16) & 0xFFU);
  Buf[4] = (UINT8)((Crc >> 24) & 0xFFU);
  NvtSpiWrite (Buf, 5);
}

STATIC BOOLEAN
NvtCheckTrimId (
  VOID
  )
{
  UINTN Retry;
  UINT8 Buf[8];

  for (Retry = 0; Retry < 5; Retry++) {
    NvtBootloaderReset ();
    NvtSetPage (0x1F600U);
    ZeroMem (Buf, sizeof (Buf));
    Buf[0] = 0x4EU;
    NvtSpiRead (Buf, 7);
    CopyMem (mDiag.TrimId, &Buf[1], 6);

    // NT36525B trim ID: {0x0B/any, xx, xx, 0x25, 0x65, 0x03}
    if (Buf[4] == 0x25U && Buf[5] == 0x65U && Buf[6] == 0x03U) {
      return TRUE;
    }
    gBS->Stall (5000);
  }
  return FALSE;
}

STATIC BOOLEAN
NvtUploadFirmware (
  IN CONST UINT8  *FwData,
  IN UINTN        FwSize
  )
{
  UINT32        End;
  UINT32        InfoSec;
  UINT32        OvlyInfo;
  UINT32        OvlySec;
  UINT32        TotalParts;
  NVT_BIN_PART  Parts[32];
  UINT32        i;
  UINTN         Retry;

  if (FwData == NULL || FwSize < 0x1000) {
    return FALSE;
  }

  End        = ReadLe32 (FwData);
  InfoSec    = (End > 0x30) ? ((End - 0x30) / 0x10) : 0;
  OvlyInfo   = (FwData[0x28] & 0x10U) >> 4;
  OvlySec    = OvlyInfo ? (FwData[0x28] & 0x0FU) : 0;
  TotalParts = 2 + InfoSec + OvlySec;
  if (TotalParts > ARRAY_SIZE (Parts)) {
    TotalParts = ARRAY_SIZE (Parts);
  }

  ZeroMem (Parts, sizeof (Parts));
  for (i = 0; i < TotalParts; i++) {
    if (i < 2) {
      Parts[i].BinAddr  = ReadLe32 (&FwData[0 + i * 12]);
      Parts[i].SramAddr = ReadLe32 (&FwData[4 + i * 12]);
      Parts[i].Size     = ReadLe32 (&FwData[8 + i * 12]);
      Parts[i].Crc      = ReadLe32 (&FwData[0x18 + i * 4]);
    } else if (i < 2 + InfoSec) {
      UINT32 Pos        = 0x30 + 0x10 * (i - 2);
      Parts[i].SramAddr = ReadLe32 (&FwData[Pos]);
      Parts[i].Size     = ReadLe32 (&FwData[Pos + 4]);
      Parts[i].BinAddr  = ReadLe32 (&FwData[Pos + 8]);
      Parts[i].Crc      = ReadLe32 (&FwData[Pos + 12]);
    } else {
      UINT32 Pos        = Parts[1].BinAddr + 0x10 * (i - 2 - InfoSec);
      Parts[i].SramAddr = ReadLe32 (&FwData[Pos]);
      Parts[i].Size     = ReadLe32 (&FwData[Pos + 4]);
      Parts[i].BinAddr  = ReadLe32 (&FwData[Pos + 8]);
      Parts[i].Crc      = ReadLe32 (&FwData[Pos + 12]);
    }
  }

  for (Retry = 0; Retry < 2; Retry++) {
    UINT8  Buf[8];
    UINTN  Poll;

    mDiag.InitStage = 3;
    NvtBootloaderReset ();

    // Write every non-zero partition into NT36525B SRAM in 4 KB chunks
    for (i = 0; i < TotalParts; i++) {
      UINT32 SramAddr = Parts[i].SramAddr;
      UINT32 BinAddr  = Parts[i].BinAddr;
      UINT32 Rem      = Parts[i].Size;

      if (Rem == 0) {
        continue;
      }
      Rem += 1;
      if ((UINTN)(BinAddr + Rem) > FwSize) {
        continue;
      }

      while (Rem > 0) {
        UINT32 Chunk = (Rem < NVT_CHUNK_LEN) ? Rem : NVT_CHUNK_LEN;
        MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);
        NvtSetPage (SramAddr);
        mSpiBuf[0] = (UINT8)(SramAddr & 0x7FU);
        CopyMem (&mSpiBuf[1], &FwData[BinAddr], Chunk);
        NvtSpiWrite (mSpiBuf, Chunk + 1);
        SramAddr += Chunk;
        BinAddr  += Chunk;
        Rem      -= Chunk;
      }
    }

    mDiag.InitStage = 4;
    // Set ILM & DLM BLD HW CRC banks
    NvtSetBldCrcBank (NVT_ILM_DES_ADDR, Parts[0].SramAddr, NVT_ILM_LENGTH_ADDR, Parts[0].Size, NVT_G_ILM_CHECKSUM_ADDR, Parts[0].Crc);
    NvtSetBldCrcBank (NVT_DLM_DES_ADDR, Parts[1].SramAddr, NVT_DLM_LENGTH_ADDR, Parts[1].Size, NVT_G_DLM_CHECKSUM_ADDR, Parts[1].Crc);

    // nvt_bld_crc_enable()
    NvtSetPage (NVT_BLD_CRC_EN_ADDR);
    Buf[0] = (UINT8)(NVT_BLD_CRC_EN_ADDR & 0x7FU);
    Buf[1] = 0xFFU;
    NvtSpiRead (Buf, 2);
    Buf[0] = (UINT8)(NVT_BLD_CRC_EN_ADDR & 0x7FU);
    Buf[1] |= 0x80U;
    NvtSpiWrite (Buf, 2);

    // nvt_fw_crc_enable()
    NvtSetPage (NVT_EVENT_BUF_ADDR);
    Buf[0] = (UINT8)(EVENT_MAP_RESET_COMPLETE & 0x7FU);
    Buf[1] = 0x00U;
    NvtSpiWrite (Buf, 2);
    Buf[0] = (UINT8)(EVENT_MAP_HOST_CMD & 0x7FU);
    Buf[1] = 0xAEU;
    NvtSpiWrite (Buf, 2);

    // nvt_boot_ready()
    NvtWriteAddr (NVT_BOOT_RDY_ADDR, 1U);
    gBS->Stall (5000);

    // Poll EVENT_MAP_RESET_COMPLETE for 0xA0..0xAF
    NvtSetPage (NVT_EVENT_BUF_ADDR | EVENT_MAP_RESET_COMPLETE);
    for (Poll = 0; Poll < 25; Poll++) {
      MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);
      ZeroMem (Buf, sizeof (Buf));
      Buf[0] = EVENT_MAP_RESET_COMPLETE;
      NvtSpiRead (Buf, 6);
      mDiag.ResetState = Buf[1];
      if (Buf[1] >= 0xA0U && Buf[1] <= 0xAFU) {
        // Read FW version
        NvtSetPage (NVT_EVENT_BUF_ADDR);
        Buf[0] = EVENT_MAP_FWINFO;
        NvtSpiRead (Buf, 4);
        mDiag.FwVer = Buf[1];
        mDiag.InitStage = 5;
        return TRUE;
      }
      gBS->Stall (10000);
    }
  }

  return FALSE;
}

STATIC VOID
EFIAPI
OliveTouchPollTimer (
  IN EFI_EVENT  Event,
  IN VOID       *Context
  )
{
  UINT8    Pkt[20];
  UINT8    Id;
  UINT8    Sts;
  UINT32   X;
  UINT32   Y;
  BOOLEAN  Down = FALSE;

  if (!mDiag.FwLoaded) {
    return;
  }

  mDiag.SampleCount++;
  NvtSetPage (NVT_EVENT_BUF_ADDR);
  ZeroMem (Pkt, sizeof (Pkt));
  Pkt[0] = 0x00U;
  NvtSpiRead (Pkt, 16);

  Id  = (UINT8)(Pkt[1] >> 3);
  Sts = (UINT8)(Pkt[1] & 0x07U);
  if (Id >= 1 && Id <= 10 && (Sts == 1 || Sts == 2)) {
    X = ((UINT32)Pkt[2] << 4) | ((UINT32)Pkt[4] >> 4);
    Y = ((UINT32)Pkt[3] << 4) | ((UINT32)Pkt[4] & 0x0FU);
    if (X <= TOUCH_MAX_W && Y <= TOUCH_MAX_H) {
      Down = TRUE;
      mAbsState.CurrentX      = X;
      mAbsState.CurrentY      = Y;
      mAbsState.CurrentZ      = 1;
      mAbsState.ActiveButtons = EFI_ABSP_TouchActive;
      mDiag.LastX             = X;
      mDiag.LastY             = Y;
      mDiag.TouchEvents++;
    }
  }

  if (!Down) {
    mAbsState.ActiveButtons = 0;
    mAbsState.CurrentZ      = 0;
  }

  if (Down != mDiag.FingerDown || Down) {
    mDiag.FingerDown = Down;
    mStateChanged    = TRUE;
    gBS->SignalEvent (mAbsPtr.WaitForInput);
  }
}

STATIC
EFI_STATUS
EFIAPI
OliveTouchReset (
  IN EFI_ABSOLUTE_POINTER_PROTOCOL  *This,
  IN BOOLEAN                        ExtendedVerification
  )
{
  mStateChanged = FALSE;
  return EFI_SUCCESS;
}

STATIC
EFI_STATUS
EFIAPI
OliveTouchGetState (
  IN  EFI_ABSOLUTE_POINTER_PROTOCOL  *This,
  OUT EFI_ABSOLUTE_POINTER_STATE     *State
  )
{
  if (State == NULL) {
    return EFI_INVALID_PARAMETER;
  }
  if (!mStateChanged) {
    return EFI_NOT_READY;
  }
  CopyMem (State, &mAbsState, sizeof (mAbsState));
  mStateChanged = FALSE;
  return EFI_SUCCESS;
}

STATIC VOID
EFIAPI
OliveTouchWaitForInput (
  IN EFI_EVENT  Event,
  IN VOID       *Context
  )
{
  if (mStateChanged) {
    gBS->SignalEvent (Event);
  }
}

STATIC VOID
EFIAPI
OliveTouchDeferredInit (
  IN EFI_EVENT  Event,
  IN VOID       *Context
  )
{
  EFI_STATUS  Status;
  VOID        *FwBuf = NULL;
  UINTN       FwSize = 0;

  gBS->CloseEvent (Event);

  mDiag.InitStage = 1;
  GpioSetupPins ();

  mDiag.ChipFound = NvtCheckTrimId ();
  if (mDiag.ChipFound) {
    mDiag.InitStage = 2;
    Status = GetSectionFromAnyFv (&mNvtFwFileGuid, EFI_SECTION_RAW, 0, &FwBuf, &FwSize);
    if (!EFI_ERROR (Status) && FwBuf != NULL && FwSize > 0x1000) {
      mDiag.FwLoaded = NvtUploadFirmware ((CONST UINT8 *)FwBuf, FwSize);
      FreePool (FwBuf);
    }
  }

  if (mDiag.FwLoaded) {
    Status = gBS->CreateEvent (EVT_TIMER | EVT_NOTIFY_SIGNAL, TPL_CALLBACK, OliveTouchPollTimer, NULL, &mPollTimer);
    if (!EFI_ERROR (Status)) {
      gBS->SetTimer (mPollTimer, TimerPeriodic, 200000ULL); // 20 ms
    }
  }
}

EFI_STATUS
EFIAPI
OliveNovatekTouchInitialize (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS  Status;
  EFI_EVENT   InitTimer = NULL;

  ZeroMem (&mDiag, sizeof (mDiag));
  ZeroMem (&mAbsMode, sizeof (mAbsMode));
  ZeroMem (&mAbsState, sizeof (mAbsState));

  mAbsMode.AbsoluteMinX = 0;
  mAbsMode.AbsoluteMinY = 0;
  mAbsMode.AbsoluteMinZ = 0;
  mAbsMode.AbsoluteMaxX = TOUCH_MAX_W;
  mAbsMode.AbsoluteMaxY = TOUCH_MAX_H;
  mAbsMode.AbsoluteMaxZ = 1;
  mAbsMode.Attributes   = 0;

  mAbsPtr.Reset    = OliveTouchReset;
  mAbsPtr.GetState = OliveTouchGetState;
  mAbsPtr.Mode     = &mAbsMode;

  Status = gBS->CreateEvent (
                  EVT_NOTIFY_WAIT,
                  TPL_NOTIFY,
                  OliveTouchWaitForInput,
                  NULL,
                  &mAbsPtr.WaitForInput
                  );
  if (EFI_ERROR (Status)) {
    return Status;
  }

  // Install protocol immediately, then run NT36525B SPI FW upload in a 200ms deferred timer
  // so display & boot logo appear instantaneously and never block early DXE!
  gBS->InstallMultipleProtocolInterfaces (
         &ImageHandle,
         &gEfiAbsolutePointerProtocolGuid,
         &mAbsPtr,
         &gOliveTouchDiagProtocolGuid,
         &mDiag,
         NULL
         );

  if (!EFI_ERROR (gBS->CreateEvent (EVT_TIMER | EVT_NOTIFY_SIGNAL, TPL_CALLBACK, OliveTouchDeferredInit, NULL, &InitTimer))) {
    gBS->SetTimer (InitTimer, TimerRelative, 10000000ULL); // 1000 ms (after eMMC/SD init completes)
  }

  return EFI_SUCCESS;
}
