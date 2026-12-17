#include <Uefi.h>
#include <IndustryStandard/Acpi.h>
#include <Guid/Acpi.h>
#include <Guid/FileInfo.h>
#include <Guid/FileSystemVolumeLabelInfo.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/DevicePathLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PrintLib.h>
#include <Library/TimerLib.h>
#include <Library/UefiBootManagerLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Library/UefiRuntimeServicesTableLib.h>
#include <Protocol/AbsolutePointer.h>
#include <Protocol/BlockIo.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/MmcHost.h>
#include <Protocol/SimpleFileSystem.h>
#include <OliveFont.h>
#include <OliveSmoothFont.h>
#include <OliveProtocols.h>

extern EFI_GUID gUefiShellFileGuid;
extern EFI_GUID gMsBootPolicyFileGuid;

#define BUILD_SEED_SEC  ((20U * 3600U) + (41U * 60U) + 41U)

// Qualcomm SDM439 SPMI PMIC Arbiter (strictly READ-ONLY observer) + KPSS WDT
#define SPMI_CORE_BASE          0x0200F000ULL
#define SPMI_OBSRVR_BASE        0x02C00000ULL
#define SPMI_CHNLn_ADDR(n)      (SPMI_CORE_BASE + 0x800ULL + ((UINT64)(n) * 4ULL))
#define SPMI_OBSRVR_CH(ch)      (SPMI_OBSRVR_BASE + ((UINT64)(ch) * 0x8000ULL))
#define SPMI_CMD_OFF            0x00ULL
#define SPMI_STATUS_OFF         0x08ULL
#define SPMI_RDATA0_OFF         0x18ULL
#define QCOM_WDT0_RST           0x0B017004ULL
#define TLMM_GPIO67_IN          0x01043004ULL

// PM8953 (sid=0/1) & PMI632 (sid=2) exact PPIDs from Redmi 8 fdt.dts
#define PPID_PM8953_RTC         0x060U
#define PPID_PM8953_LDO11       0x14AU
#define PPID_PM8953_LDO12       0x14BU
#define PPID_PMI632_USB         0x213U
#define PPID_PMI632_QG          0x248U
#define PPID_PMI632_QG_SDAM     0x2B1U

// Shared SDHCI Diag snapshot from OliveSdhciDxe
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
  UINT32 RpmStage;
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

STATIC CONST EFI_GUID mEmmcSlotGuid = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x01 } };
STATIC CONST EFI_GUID mSdSlotGuid   = { 0x11112222, 0x3333, 0x4444, { 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0x02 } };

#define TAB_BOOT         0
#define TAB_FILES        1
#define TAB_SYSTEM       2
#define TAB_SETUP        3
#define TAB_COUNT        4

#define SUB_NONE         0
#define SUB_BOOTMGR      1
#define SUB_POWER        2
#define SUB_DRIVERS      3
#define SUB_FILEVIEW     4

#define MAX_CARDS        12
#define MAX_FILES        256
#define MAX_DRIVERS      96
#define MAX_VIEW_LINES   90
#define VIEW_PER_PAGE    18

#define STATUS_H         56
#define NAV_TOP_Y        1412
#define NAV_HEIGHT       108

typedef struct {
  UINT32 Left;
  UINT32 Top;
  UINT32 Width;
  UINT32 Height;
} UI_RECT;

typedef struct {
  CHAR16   Title[64];
  CHAR16   Subtitle[96];
  UINT32   ActionId;
  UINTN    Arg;
  BOOLEAN  IsGreen;
  BOOLEAN  IsDanger;
  BOOLEAN  HasInlineClock;
} UI_CARD;

typedef struct {
  CHAR16   Name[64];
  BOOLEAN  IsDir;
  BOOLEAN  IsEfi;
  UINT64   FileSize;
} FILE_ENTRY;

enum {
  ACT_NONE = 0,
  ACT_BOOT_INTERNAL,
  ACT_BOOT_SHELL,
  ACT_OPEN_BOOTMGR,
  ACT_OPEN_FILES,
  ACT_OPEN_POWER,
  ACT_OPEN_DRIVERS,
  ACT_TOGGLE_OSK,
  ACT_TOGGLE_AUTO_OSK,
  ACT_REBOOT,
  ACT_REBOOT_FASTBOOT,
  ACT_REBOOT_RECOVERY,
  ACT_POWEROFF,
  ACT_GOTO_BOOT,
  ACT_SUB_BACK,
  ACT_BOOT_ENTRY,
  ACT_OPEN_VOL,
  ACT_OPEN_FILE,
  ACT_FILE_UP,
  ACT_RESCAN_FS,
  ACT_PLAY_DOOM
};

// AmiaXf UEFI Light Theme + Pink (#EC4899) & Emerald Green (#10B981) Accents
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BG           = { 0xFB, 0xF8, 0xF6, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_STATUS_BG    = { 0xF6, 0xEE, 0xFA, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_WHITE        = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BORDER       = { 0xEC, 0xE2, 0xE8, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK         = { 0x99, 0x48, 0xEC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK_SOFT    = { 0xF5, 0xEA, 0xFE, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK_DARK    = { 0x5D, 0x18, 0x9D, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN        = { 0x81, 0xB9, 0x10, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN_SOFT   = { 0xE5, 0xFA, 0xD1, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN_DARK   = { 0x46, 0x5F, 0x06, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_DANGER       = { 0x44, 0x44, 0xEF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT         = { 0x3B, 0x29, 0x1E, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_SUBTEXT      = { 0x8B, 0x74, 0x64, 0xFF };

STATIC EFI_GRAPHICS_OUTPUT_PROTOCOL   *mGop       = NULL;
STATIC EFI_ABSOLUTE_POINTER_PROTOCOL  *mAbsPtr    = NULL;
STATIC OLIVE_OSK_PROTOCOL             *mOsk       = NULL;
STATIC OLIVE_FB_DIAG_PROTOCOL         *mFbDiag    = NULL;
STATIC OLIVE_TOUCH_DIAG_PROTOCOL      *mTouchDiag = NULL;
STATIC UINT32                         mScreenW    = 720;
STATIC UINT32                         mScreenH    = 1520;

// SPMI Channels (-2 = unprobed, -1 = absent)
STATIC INT32   mChRtc    = -2;
STATIC INT32   mChUsb    = -2;
STATIC INT32   mChQg     = -2;
STATIC INT32   mChQgSdam = -2;
STATIC INT32   mChL11    = -2;
STATIC INT32   mChL12    = -2;

// Live Clock & Battery State
STATIC UINT32  mRtcBaseSec    = 0;
STATIC UINT64  mTimerBaseNs   = 0;
STATIC INT32   mClockOffsetS  = 0;
STATIC UINT32  mBattPct       = 0;
STATIC UINT32  mBattMv        = 0;
STATIC BOOLEAN mBattCharging  = FALSE;
STATIC BOOLEAN mBattValid     = FALSE;
STATIC BOOLEAN mAutoOskShell   = TRUE;
STATIC UINT32  mTickCount      = 0;
STATIC BOOLEAN mAutoBootActive = FALSE;
STATIC INT32   mAutoBootSec    = 0;

// Navigation & Sub-Page State
STATIC UINTN    mActiveTab      = TAB_BOOT;
STATIC UINTN    mSubPage        = SUB_NONE;
STATIC UINTN    mFocusCard      = 0;
STATIC UINTN    mListPage       = 0;
STATIC UINTN    mMaxListPage    = 0;
STATIC UI_CARD  mCards[MAX_CARDS];
STATIC UINTN    mCardCount      = 0;
STATIC UI_RECT  mTabRects[TAB_COUNT];
STATIC UI_RECT  mCardRects[MAX_CARDS];
STATIC UI_RECT  mClkBtnRects[4];
STATIC UI_RECT  mPageBtnRects[2];
STATIC CHAR16   mToastMsg[96]   = L"";
STATIC CHAR16   mTypedPreview[48] = L"";

// Native File Browser State
STATIC EFI_HANDLE  mFsHandles[16];
STATIC CHAR16      mFsLabels[16][56];
STATIC CHAR16      mFsSubs[16][88];
STATIC BOOLEAN     mFsIsSd[16];
STATIC UINTN       mFsCount      = 0;
STATIC INTN        mCurFsIdx     = -1;
STATIC CHAR16      mCurPath[256] = L"\\";
STATIC FILE_ENTRY  mFiles[MAX_FILES];
STATIC UINTN       mFileCount    = 0;

// Storage partition summary (eMMC vs microSD)
STATIC UINTN       mEmmcParts    = 0;
STATIC UINTN       mSdParts      = 0;
STATIC UINT64      mEmmcSizeMb   = 0;
STATIC UINT64      mSdSizeMb     = 0;

// Native Boot Manager & Driver Inspector State
STATIC EFI_BOOT_MANAGER_LOAD_OPTION  *mBootOpts     = NULL;
STATIC UINTN                         mBootOptCount  = 0;
STATIC CHAR16                        mDriverNames[MAX_DRIVERS][48];
STATIC UINTN                         mDriverCount   = 0;

// Native Touch Multi-Page Text File Viewer State
STATIC CHAR16      mViewTitle[64] = L"";
STATIC CHAR16      mViewLines[MAX_VIEW_LINES][74];
STATIC UINTN       mViewLineCount = 0;

// ---------------------------------------------------------------------------
// TPL-Safe Read-Only SPMI Observer Helpers (zero contention with KeypadDxe!)
// ---------------------------------------------------------------------------
STATIC INT32
SpmiFindChannel (
  IN UINT32  TargetPpid
  )
{
  UINT32 Ch;
  for (Ch = 0; Ch < 256; Ch++) {
    UINT32 Val = MmioRead32 ((UINTN)SPMI_CHNLn_ADDR (Ch));
    if (((Val >> 8) & 0xFFFU) == TargetPpid) {
      return (INT32)Ch;
    }
  }
  return -1;
}

STATIC BOOLEAN
SpmiReadByte (
  IN  INT32  Channel,
  IN  UINT8  RegOffset,
  OUT UINT8  *OutVal
  )
{
  EFI_TPL OldTpl;
  UINTN   Base;
  UINT32  Cmd;
  UINT32  Timeout;
  BOOLEAN Ok = FALSE;

  if (Channel < 0 || OutVal == NULL) {
    return FALSE;
  }

  OldTpl = gBS->RaiseTPL (TPL_CALLBACK);
  Base = (UINTN)SPMI_OBSRVR_CH (Channel);
  Cmd  = (1U << 27) | ((UINT32)RegOffset << 4);
  MmioWrite32 (Base + SPMI_CMD_OFF, Cmd);

  for (Timeout = 6000; Timeout > 0; Timeout--) {
    UINT32 Sts = MmioRead32 (Base + SPMI_STATUS_OFF);
    if ((Sts & 1U) != 0) {
      if ((Sts & 0x0EU) == 0) {
        *OutVal = (UINT8)(MmioRead32 (Base + SPMI_RDATA0_OFF) & 0xFFU);
        Ok = TRUE;
      }
      break;
    }
  }
  gBS->RestoreTPL (OldTpl);
  return Ok;
}

STATIC UINT32
ReadPm8953RtcSec (
  VOID
  )
{
  UINT8 b0, b1, b2, b3;
  if (mChRtc == -2) {
    mChRtc = SpmiFindChannel (PPID_PM8953_RTC);
  }
  if (mChRtc >= 0 &&
      SpmiReadByte (mChRtc, 0x48, &b0) &&
      SpmiReadByte (mChRtc, 0x49, &b1) &&
      SpmiReadByte (mChRtc, 0x4A, &b2) &&
      SpmiReadByte (mChRtc, 0x4B, &b3)) {
    return (UINT32)b0 | ((UINT32)b1 << 8) | ((UINT32)b2 << 16) | ((UINT32)b3 << 24);
  }
  return 0;
}

STATIC VOID
UpdateTelemetry (
  IN BOOLEAN  Force
  )
{
  UINT8   Val, VLo, VHi, UsbSts;
  UINT32  RawV;

  if (!Force && mBattValid && (mTickCount % 3U) != 0) {
    return;
  }

  if (mChQgSdam == -2) mChQgSdam = SpmiFindChannel (PPID_PMI632_QG_SDAM);
  if (mChQg     == -2) mChQg     = SpmiFindChannel (PPID_PMI632_QG);
  if (mChUsb    == -2) mChUsb    = SpmiFindChannel (PPID_PMI632_USB);

  if (mChQg >= 0 && SpmiReadByte (mChQg, 0xC0, &VLo) && SpmiReadByte (mChQg, 0xC1, &VHi)) {
    RawV = (UINT32)VLo | ((UINT32)VHi << 8);
    if (RawV > 0 && RawV < 0x8000U) {
      mBattMv = (UINT32)(((UINT64)RawV * 194637ULL) / 1000000ULL);
    }
  }

  if (mChQgSdam >= 0 && SpmiReadByte (mChQgSdam, 0x47, &Val) && Val > 0 && Val <= 100) {
    mBattPct   = Val;
    mBattValid = TRUE;
  } else if (mChQg >= 0 && SpmiReadByte (mChQg, 0xBF, &Val) && Val > 0) {
    mBattPct   = ((UINT32)Val * 100U + 127U) / 255U;
    if (mBattPct > 100) mBattPct = 100;
    mBattValid = TRUE;
  } else if (mBattMv >= 3200 && mBattMv <= 4550) {
    if (mBattMv <= 3400)      mBattPct = 1;
    else if (mBattMv >= 4320) mBattPct = 100;
    else                      mBattPct = ((mBattMv - 3400) * 100U) / 920U;
    mBattValid = TRUE;
  }

  if (mChUsb >= 0 && SpmiReadByte (mChUsb, 0x10, &UsbSts)) {
    mBattCharging = ((UsbSts & (1U << 4)) != 0);
  }
}

STATIC VOID
GetCurrentClock (
  OUT UINT32  *Hour,
  OUT UINT32  *Min,
  OUT UINT32  *Sec
  )
{
  UINT32 Elapsed = 0;
  UINT32 RtcNow  = ReadPm8953RtcSec ();
  INT64  Total;

  if (RtcNow >= mRtcBaseSec && mRtcBaseSec != 0) {
    Elapsed = RtcNow - mRtcBaseSec;
  } else {
    UINT64 NowNs = GetTimeInNanoSecond (GetPerformanceCounter ());
    if (NowNs >= mTimerBaseNs) {
      Elapsed = (UINT32)((NowNs - mTimerBaseNs) / 1000000000ULL);
    }
  }

  Total = (INT64)BUILD_SEED_SEC + (INT64)Elapsed + (INT64)mClockOffsetS;
  Total = Total % 86400;
  if (Total < 0) Total += 86400;

  *Hour = (UINT32)(Total / 3600);
  *Min  = (UINT32)((Total % 3600) / 60);
  *Sec  = (UINT32)(Total % 60);
}

// ---------------------------------------------------------------------------
// Direct GOP Crisp Light Pink/Green Drawing Primitives
// ---------------------------------------------------------------------------
STATIC VOID
FillRect (
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Px = *Col;
  if (mGop == NULL || W == 0 || H == 0 || X >= mScreenW || Y >= mScreenH) return;
  if (X + W > mScreenW) W = mScreenW - X;
  if (Y + H > mScreenH) H = mScreenH - Y;
  mGop->Blt (mGop, &Px, EfiBltVideoFill, 0, 0, X, Y, W, H, 0);
}

STATIC VOID
BorderRect (
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN UINT32                               Thick,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  FillRect (X, Y, W, Thick, Col);
  FillRect (X, Y + H - Thick, W, Thick, Col);
  FillRect (X, Y, Thick, H, Col);
  FillRect (X + W - Thick, Y, Thick, H, Col);
}

STATIC UINT32
MeasureText (
  IN UINT32        Scale,
  IN CONST CHAR16  *Text
  )
{
  CONST UINT8 *WArr = (Scale >= 3) ? FONT_LG_W : ((Scale == 2) ? FONT_MD_W : FONT_SM_W);
  UINT32      Total = 0;
  UINTN       i, Len;
  if (Text == NULL) return 0;
  Len = StrLen (Text);
  for (i = 0; i < Len; i++) {
    UINT16 Ch  = Text[i];
    UINTN  Idx = (Ch >= 0x20 && Ch <= 0x7E) ? (UINTN)(Ch - 0x20) : 0;
    Total += WArr[Idx];
  }
  return Total;
}

STATIC VOID
DrawText (
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               Scale,
  IN BOOLEAN                              Bold,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fg,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bg,
  IN CONST CHAR16                         *Text
  )
{
  CONST UINT8  *WArr   = (Scale >= 3) ? FONT_LG_W    : ((Scale == 2) ? FONT_MD_W    : FONT_SM_W);
  CONST UINT32 *OffArr = (Scale >= 3) ? FONT_LG_OFF  : ((Scale == 2) ? FONT_MD_OFF  : FONT_SM_OFF);
  CONST UINT8  *Data   = (Scale >= 3) ? FONT_LG_DATA : ((Scale == 2) ? FONT_MD_DATA : FONT_SM_DATA);
  UINT32       CellH   = (Scale >= 3) ? FONT_LG_H    : ((Scale == 2) ? FONT_MD_H    : FONT_SM_H);
  UINT32       CurX    = X;
  UINTN        Len, i;
  UINT32       r, c;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL GlyphBuf[52 * 44];

  (VOID)Bold;
  if (mGop == NULL || Text == NULL) return;
  Len = StrLen (Text);
  for (i = 0; i < Len; i++) {
    UINT16 Ch   = Text[i];
    UINTN  Idx  = (Ch >= 0x20 && Ch <= 0x7E) ? (UINTN)(Ch - 0x20) : 0;
    UINT32 Adv  = WArr[Idx];
    UINT32 WPad = (Adv + 2U) & ~1U;
    UINT32 Off  = OffArr[Idx];
    UINT32 Bpr  = WPad / 2U;

    if (CurX + WPad > mScreenW) break;
    for (r = 0; r < CellH; r++) {
      CONST UINT8 *SrcRow = &Data[Off + r * Bpr];
      for (c = 0; c < WPad; c += 2) {
        UINT8  Byte = SrcRow[c >> 1];
        UINT32 a0   = (Byte >> 4) & 0x0FU;
        UINT32 a1   = Byte & 0x0FU;
        UINT32 inv0 = 15U - a0;
        UINT32 inv1 = 15U - a1;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P0 = &GlyphBuf[r * WPad + c];
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P1 = &GlyphBuf[r * WPad + c + 1];
        P0->Red      = (UINT8)((Fg->Red   * a0 + Bg->Red   * inv0 + 7U) / 15U);
        P0->Green    = (UINT8)((Fg->Green * a0 + Bg->Green * inv0 + 7U) / 15U);
        P0->Blue     = (UINT8)((Fg->Blue  * a0 + Bg->Blue  * inv0 + 7U) / 15U);
        P0->Reserved = 0xFF;
        P1->Red      = (UINT8)((Fg->Red   * a1 + Bg->Red   * inv1 + 7U) / 15U);
        P1->Green    = (UINT8)((Fg->Green * a1 + Bg->Green * inv1 + 7U) / 15U);
        P1->Blue     = (UINT8)((Fg->Blue  * a1 + Bg->Blue  * inv1 + 7U) / 15U);
        P1->Reserved = 0xFF;
      }
    }
    mGop->Blt (mGop, GlyphBuf, EfiBltBufferToVideo, 0, 0, CurX, Y, WPad, CellH, WPad * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL));
    CurX += Adv;
  }
}

STATIC VOID
DrawTextCentered (
  IN UINT32                               Rx,
  IN UINT32                               Ry,
  IN UINT32                               Rw,
  IN UINT32                               Rh,
  IN UINT32                               Scale,
  IN BOOLEAN                              Bold,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fg,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bg,
  IN CONST CHAR16                         *Text
  )
{
  UINT32 Tw = MeasureText (Scale, Text);
  UINT32 Th = (Scale >= 3) ? FONT_LG_H : ((Scale == 2) ? FONT_MD_H : FONT_SM_H);
  UINT32 X0 = (Rw > Tw) ? (Rx + (Rw - Tw) / 2) : (Rx + 4);
  UINT32 Y0 = (Rh > Th) ? (Ry + (Rh - Th) / 2) : (Ry + 2);
  DrawText (X0, Y0, Scale, Bold, Fg, Bg, Text);
}

// ---------------------------------------------------------------------------
// Android-Style Top Status Bar Around Redmi 8 Waterdrop Notch (Y = 0..56)
// ---------------------------------------------------------------------------
STATIC VOID
RenderStatusBar (
  IN BOOLEAN  ForceTelemetry
  )
{
  UINT32  Hr, Mn, Sc;
  CHAR16  ClkStr[16];
  CHAR16  BatStr[16];
  UINT32  FillW;
  CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BatCol;

  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);
  UpdateTelemetry (ForceTelemetry);
  GetCurrentClock (&Hr, &Mn, &Sc);

  FillRect (0, 0, mScreenW, STATUS_H, &C_STATUS_BG);
  FillRect (0, STATUS_H - 1, mScreenW, 1, &C_BORDER);

  // LEFT OF NOTCH: Live Clock (HH:MM) + soft pink WIB pill
  UnicodeSPrint (ClkStr, sizeof (ClkStr), L"%02u:%02u", Hr, Mn);
  DrawText (24, 10, 2, TRUE, &C_TEXT, &C_STATUS_BG, ClkStr);

  FillRect         (114, 16, 46, 24, &C_PINK_SOFT);
  BorderRect       (114, 16, 46, 24, 1, &C_PINK);
  DrawTextCentered (114, 16, 46, 24, 1, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"WIB");

  // RIGHT OF NOTCH: Charging badge + Battery % + Graphical Battery Icon
  BatCol = (mBattPct <= 25 && mBattValid) ? &C_PINK : &C_GREEN;

  if (mBattCharging) {
    FillRect         (492, 16, 46, 24, &C_PINK_SOFT);
    BorderRect       (492, 16, 46, 24, 1, &C_PINK);
    DrawTextCentered (492, 16, 46, 24, 1, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"CHG");
  }

  if (mBattValid) {
    UnicodeSPrint (BatStr, sizeof (BatStr), L"%3u%%", mBattPct);
  } else {
    StrCpyS (BatStr, ARRAY_SIZE (BatStr), L" --%");
  }
  DrawText (546, 10, 2, TRUE, &C_TEXT, &C_STATUS_BG, BatStr);

  FillRect   (626, 14, 58, 28, &C_WHITE);
  BorderRect (626, 14, 58, 28, 2, &C_TEXT);
  FillRect   (684, 21, 6, 14, &C_TEXT);
  if (mBattValid) {
    FillW = (mBattPct * 50U) / 100U;
    if (FillW < 3 && mBattPct > 0) FillW = 3;
    if (FillW > 50) FillW = 50;
    FillRect (630, 18, FillW, 20, BatCol);
  }
}

// ---------------------------------------------------------------------------
// Storage / DevicePath Source Identification (eMMC vs microSD)
// ---------------------------------------------------------------------------
STATIC INT32
DetectStorageSource (
  IN EFI_HANDLE  Handle
  )
{
  EFI_DEVICE_PATH_PROTOCOL *Dp = DevicePathFromHandle (Handle);
  while (Dp != NULL && !IsDevicePathEnd (Dp)) {
    if (DevicePathType (Dp) == HARDWARE_DEVICE_PATH && DevicePathSubType (Dp) == HW_VENDOR_DP) {
      VENDOR_DEVICE_PATH *V = (VENDOR_DEVICE_PATH *)Dp;
      if (CompareGuid (&V->Guid, &mEmmcSlotGuid)) return 1; // eMMC
      if (CompareGuid (&V->Guid, &mSdSlotGuid))   return 2; // microSD
    }
    Dp = NextDevicePathNode (Dp);
  }
  return 0;
}

STATIC VOID
GetSystemStats (
  OUT UINTN   *BlkCnt,
  OUT UINTN   *FsCnt,
  OUT UINTN   *AcpiCnt,
  OUT CHAR16  *AcpiSigs,
  IN  UINTN   AcpiLen
  )
{
  EFI_HANDLE *Handles = NULL;
  UINTN      Count = 0;
  UINTN      i;

  *BlkCnt = 0; *FsCnt = 0; *AcpiCnt = 0;
  mEmmcParts = 0; mSdParts = 0;
  mEmmcSizeMb = 0; mSdSizeMb = 0;
  StrCpyS (AcpiSigs, AcpiLen, L"None");

  if (!EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiBlockIoProtocolGuid, NULL, &Count, &Handles))) {
    *BlkCnt = Count;
    for (i = 0; i < Count; i++) {
      EFI_BLOCK_IO_PROTOCOL *Bio = NULL;
      INT32 Src = DetectStorageSource (Handles[i]);
      if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiBlockIoProtocolGuid, (VOID **)&Bio)) && Bio != NULL && Bio->Media != NULL) {
        UINT64 SizeMb = 0;
        if (Bio->Media->MediaPresent && Bio->Media->BlockSize > 0 && Bio->Media->LastBlock > 0) {
          SizeMb = ((Bio->Media->LastBlock + 1ULL) * (UINT64)Bio->Media->BlockSize) / (1024ULL * 1024ULL);
        }
        if (Src == 1) {
          if (Bio->Media->LogicalPartition) mEmmcParts++;
          else if (SizeMb > mEmmcSizeMb)    mEmmcSizeMb = SizeMb;
        } else if (Src == 2) {
          if (Bio->Media->LogicalPartition) mSdParts++;
          else if (SizeMb > mSdSizeMb)      mSdSizeMb = SizeMb;
        }
      }
    }
    FreePool (Handles);
  }
  if (!EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiSimpleFileSystemProtocolGuid, NULL, &Count, &Handles))) {
    *FsCnt = Count;
    FreePool (Handles);
  }
  for (i = 0; i < gST->NumberOfTableEntries; i++) {
    if (CompareGuid (&gST->ConfigurationTable[i].VendorGuid, &gEfiAcpi20TableGuid)) {
      EFI_ACPI_6_3_ROOT_SYSTEM_DESCRIPTION_POINTER *Rsdp =
        (EFI_ACPI_6_3_ROOT_SYSTEM_DESCRIPTION_POINTER *)gST->ConfigurationTable[i].VendorTable;
      if (Rsdp != NULL && Rsdp->XsdtAddress != 0) {
        EFI_ACPI_DESCRIPTION_HEADER *Xsdt = (EFI_ACPI_DESCRIPTION_HEADER *)(UINTN)Rsdp->XsdtAddress;
        UINTN  Num = (Xsdt->Length - sizeof (EFI_ACPI_DESCRIPTION_HEADER)) / sizeof (UINT64);
        UINT64 *Ent = (UINT64 *)((UINT8 *)Xsdt + sizeof (EFI_ACPI_DESCRIPTION_HEADER));
        UINTN  j;
        CHAR16 Buf[8];
        *AcpiCnt = Num;
        AcpiSigs[0] = L'\0';
        for (j = 0; j < Num && j < 7; j++) {
          EFI_ACPI_DESCRIPTION_HEADER *H = (EFI_ACPI_DESCRIPTION_HEADER *)(UINTN)Ent[j];
          UINT8 *S = (UINT8 *)&H->Signature;
          UnicodeSPrint (Buf, sizeof (Buf), L"%c%c%c%c", S[0], S[1], S[2], S[3]);
          if (j > 0) StrCatS (AcpiSigs, AcpiLen, L" ");
          StrCatS (AcpiSigs, AcpiLen, Buf);
        }
      }
      break;
    }
  }
}

STATIC VOID
ScanVolumes (
  VOID
  )
{
  EFI_HANDLE *Handles = NULL;
  UINTN      Count = 0;
  UINTN      i;

  mFsCount = 0;
  if (EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiSimpleFileSystemProtocolGuid, NULL, &Count, &Handles))) {
    return;
  }
  for (i = 0; i < Count && mFsCount < ARRAY_SIZE (mFsHandles); i++) {
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
    EFI_FILE_PROTOCOL               *Root = NULL;
    EFI_BLOCK_IO_PROTOCOL           *Bio  = NULL;
    INT32                           Src   = DetectStorageSource (Handles[i]);
    CONST CHAR16                    *Tag  = (Src == 2) ? L"microSD" : ((Src == 1) ? L"eMMC" : L"FAT");
    CHAR16                          VolLbl[32];
    UINT64                          SizeMb = 0;

    StrCpyS (VolLbl, ARRAY_SIZE (VolLbl), L"FAT Volume");
    mFsHandles[mFsCount] = Handles[i];
    mFsIsSd[mFsCount]    = (Src == 2);

    if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiBlockIoProtocolGuid, (VOID **)&Bio)) && Bio != NULL && Bio->Media != NULL) {
      if (Bio->Media->BlockSize > 0 && Bio->Media->LastBlock > 0) {
        SizeMb = ((Bio->Media->LastBlock + 1ULL) * (UINT64)Bio->Media->BlockSize) / (1024ULL * 1024ULL);
      }
    }

    if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) &&
        !EFI_ERROR (Fs->OpenVolume (Fs, &Root)) && Root != NULL) {
      UINTN Sz = 0;
      if (Root->GetInfo (Root, &gEfiFileSystemVolumeLabelInfoIdGuid, &Sz, NULL) == EFI_BUFFER_TOO_SMALL && Sz > 0) {
        EFI_FILE_SYSTEM_VOLUME_LABEL *Lbl = AllocateZeroPool (Sz);
        if (Lbl != NULL) {
          if (!EFI_ERROR (Root->GetInfo (Root, &gEfiFileSystemVolumeLabelInfoIdGuid, &Sz, Lbl)) && Lbl->VolumeLabel[0] != L'\0') {
            StrnCpyS (VolLbl, ARRAY_SIZE (VolLbl), Lbl->VolumeLabel, 28);
          }
          FreePool (Lbl);
        }
      }
      Root->Close (Root);
    }

    UnicodeSPrint (mFsLabels[mFsCount], sizeof (mFsLabels[mFsCount]), L"FS%u [%s]: %s", (UINT32)mFsCount, Tag, VolLbl);
    {
      CONST CHAR16 *ModeTag = (Src == 2) ? L"[Read-Write]" : L"[Read-Only]";
      if (SizeMb >= 1024) {
        UnicodeSPrint (mFsSubs[mFsCount], sizeof (mFsSubs[mFsCount]), L"%lu.%lu GB %s  |  Tap to browse folders & .EFI", SizeMb / 1024, ((SizeMb % 1024) * 10) / 1024, ModeTag);
      } else {
        UnicodeSPrint (mFsSubs[mFsCount], sizeof (mFsSubs[mFsCount]), L"%lu MB %s  |  Tap to browse folders & .EFI", SizeMb, ModeTag);
      }
    }
    mFsCount++;
  }
  FreePool (Handles);
}

STATIC VOID
ForceRescanStorage (
  VOID
  )
{
  EFI_HANDLE *MmcHandles = NULL;
  UINTN      MmcCount = 0;
  UINTN      i;

  // Only tear down & reconnect MMC controllers when microSD is NOT yet mounted;
  // avoids dropping an already-mounted microSD volume on Rescan!
  if (mSdSizeMb == 0) {
    if (!EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEmbeddedMmcHostProtocolGuid, NULL, &MmcCount, &MmcHandles))) {
      for (i = 0; i < MmcCount; i++) {
        gBS->DisconnectController (MmcHandles[i], NULL, NULL);
      }
      for (i = 0; i < MmcCount; i++) {
        gBS->ConnectController (MmcHandles[i], NULL, NULL, TRUE);
      }
      FreePool (MmcHandles);
    }
  }
  EfiBootManagerConnectAll ();
  ScanVolumes ();
}

STATIC BOOLEAN
EndsWithEfi (
  IN CONST CHAR16  *Name
  )
{
  UINTN L = StrLen (Name);
  if (L < 4) return FALSE;
  return ((Name[L-4] == L'.') &&
          (Name[L-3] == L'e' || Name[L-3] == L'E') &&
          (Name[L-2] == L'f' || Name[L-2] == L'F') &&
          (Name[L-1] == L'i' || Name[L-1] == L'I'));
}

STATIC VOID
ScanDirectory (
  VOID
  )
{
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
  EFI_FILE_PROTOCOL               *Root = NULL;
  EFI_FILE_PROTOCOL               *Dir  = NULL;
  UINT8                           InfoBuf[512];

  mFileCount = 0;
  mListPage  = 0;
  if (mCurFsIdx < 0 || (UINTN)mCurFsIdx >= mFsCount) return;

  if (EFI_ERROR (gBS->HandleProtocol (mFsHandles[mCurFsIdx], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) || Fs == NULL) return;
  if (EFI_ERROR (Fs->OpenVolume (Fs, &Root)) || Root == NULL) return;

  if (StrCmp (mCurPath, L"\\") == 0) {
    Dir = Root;
  } else {
    if (EFI_ERROR (Root->Open (Root, &Dir, mCurPath, EFI_FILE_MODE_READ, 0)) || Dir == NULL) {
      Root->Close (Root);
      return;
    }
  }

  while (mFileCount < MAX_FILES) {
    UINTN Sz = sizeof (InfoBuf);
    EFI_FILE_INFO *Info = (EFI_FILE_INFO *)InfoBuf;
    if (EFI_ERROR (Dir->Read (Dir, &Sz, InfoBuf)) || Sz == 0) break;
    if (StrCmp (Info->FileName, L".") == 0 || StrCmp (Info->FileName, L"..") == 0) continue;

    StrnCpyS (mFiles[mFileCount].Name, 64, Info->FileName, 63);
    mFiles[mFileCount].IsDir    = ((Info->Attribute & EFI_FILE_DIRECTORY) != 0);
    mFiles[mFileCount].IsEfi    = (!mFiles[mFileCount].IsDir && EndsWithEfi (Info->FileName));
    mFiles[mFileCount].FileSize = Info->FileSize;
    mFileCount++;
  }

  if (Dir != Root) Dir->Close (Dir);
  Root->Close (Root);

  // Sort: [DIR] folders first, then [EFI] executables, then regular files
  {
    UINTN a, b;
    for (a = 0; a < mFileCount; a++) {
      for (b = a + 1; b < mFileCount; b++) {
        UINTN RankA = mFiles[a].IsDir ? 0 : (mFiles[a].IsEfi ? 1 : 2);
        UINTN RankB = mFiles[b].IsDir ? 0 : (mFiles[b].IsEfi ? 1 : 2);
        if (RankB < RankA || (RankB == RankA && StrCmp (mFiles[b].Name, mFiles[a].Name) < 0)) {
          FILE_ENTRY Tmp = mFiles[a];
          mFiles[a] = mFiles[b];
          mFiles[b] = Tmp;
        }
      }
    }
  }
}

STATIC VOID
RefreshBootOptions (
  VOID
  )
{
  if (mBootOpts != NULL) {
    EfiBootManagerFreeLoadOptions (mBootOpts, mBootOptCount);
    mBootOpts     = NULL;
    mBootOptCount = 0;
  }
  EfiBootManagerRefreshAllBootOption ();
  mBootOpts = EfiBootManagerGetLoadOptions (&mBootOptCount, LoadOptionTypeBoot);
}

STATIC VOID
ScanDrivers (
  VOID
  )
{
  EFI_HANDLE *Handles = NULL;
  UINTN      Count = 0;
  UINTN      i;

  mDriverCount = 0;
  if (EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiLoadedImageProtocolGuid, NULL, &Count, &Handles))) {
    return;
  }
  for (i = 0; i < Count && mDriverCount < MAX_DRIVERS; i++) {
    EFI_LOADED_IMAGE_PROTOCOL *Img = NULL;
    if (!EFI_ERROR (gBS->HandleProtocol (Handles[i], &gEfiLoadedImageProtocolGuid, (VOID **)&Img)) && Img != NULL) {
      CHAR16 *Txt = (Img->FilePath != NULL) ? ConvertDevicePathToText (Img->FilePath, TRUE, TRUE) : NULL;
      if (Txt != NULL) {
        UnicodeSPrint (mDriverNames[mDriverCount], sizeof (mDriverNames[mDriverCount]), L"#%02u %s", (UINT32)(mDriverCount + 1), Txt);
        FreePool (Txt);
      } else {
        UnicodeSPrint (mDriverNames[mDriverCount], sizeof (mDriverNames[mDriverCount]), L"#%02u Image @ 0x%lX", (UINT32)(mDriverCount + 1), (UINT64)(UINTN)Img->ImageBase);
      }
      mDriverCount++;
    }
  }
  FreePool (Handles);
}

// ---------------------------------------------------------------------------
// Build Cards for Active Tab / Sub-Page
// ---------------------------------------------------------------------------
STATIC VOID
BuildCards (
  VOID
  )
{
  UINTN                     Blk, Fs, Acpi;
  CHAR16                    AcpiSigs[64];
  BOOLEAN                   OskOpen = (mOsk != NULL && mOsk->IsVisible (mOsk));
  UINTN                     PerPage = OskOpen ? 4 : 5;
  UINTN                     Start, i;
  volatile OLIVE_SDHCI_DIAG *Diag = (volatile OLIVE_SDHCI_DIAG *)(UINTN)OLIVE_SDHCI_DIAG_ADDR;
  BOOLEAN                   HasDiag = (Diag->Magic == OLIVE_SDHCI_DIAG_MAGIC);

  ZeroMem (mCards, sizeof (mCards));
  ZeroMem (mClkBtnRects, sizeof (mClkBtnRects));
  ZeroMem (mPageBtnRects, sizeof (mPageBtnRects));
  mCardCount   = 0;
  mMaxListPage = 0;

  GetSystemStats (&Blk, &Fs, &Acpi, AcpiSigs, ARRAY_SIZE (AcpiSigs));

  // Sub-page: File Viewer (compute max page)
  if (mSubPage == SUB_FILEVIEW) {
    mMaxListPage = (mViewLineCount > 0) ? ((mViewLineCount - 1) / VIEW_PER_PAGE) : 0;
    if (mListPage > mMaxListPage) mListPage = mMaxListPage;
    return;
  }

  // Sub-page: Native Touch Boot Manager
  if (mSubPage == SUB_BOOTMGR) {
    mMaxListPage = (mBootOptCount > 0) ? ((mBootOptCount - 1) / PerPage) : 0;
    if (mListPage > mMaxListPage) mListPage = mMaxListPage;
    Start = mListPage * PerPage;
    for (i = 0; i < PerPage && (Start + i) < mBootOptCount; i++) {
      EFI_BOOT_MANAGER_LOAD_OPTION *O = &mBootOpts[Start + i];
      StrnCpyS (mCards[mCardCount].Title, 64, (O->Description != NULL) ? O->Description : L"Boot Entry", 63);
      UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"Boot%04X  |  Tap to launch entry", (UINT32)O->OptionNumber);
      mCards[mCardCount].ActionId = ACT_BOOT_ENTRY;
      mCards[mCardCount].Arg      = Start + i;
      mCards[mCardCount].IsGreen  = (i == 0);
      mCardCount++;
    }
    if (mCardCount == 0) {
      StrCpyS (mCards[0].Title, 64, L"No Boot Entries Found");
      StrCpyS (mCards[0].Subtitle, 96, L"Tap Back to return to AmiaXf UEFI");
      mCards[0].ActionId = ACT_SUB_BACK;
      mCardCount = 1;
    }
    if (mFocusCard >= mCardCount) mFocusCard = 0;
    return;
  }

  // Sub-page: Native Touch Power Menu (Android / Fastboot / Recovery / Power Off)
  if (mSubPage == SUB_POWER) {
    StrCpyS (mCards[0].Title, 64, L"Reboot to Android");
    StrCpyS (mCards[0].Subtitle, 96, L"Normal restart via Qualcomm PS_HOLD + PM8953 PON");
    mCards[0].ActionId = ACT_REBOOT;
    mCards[0].IsGreen  = TRUE;

    StrCpyS (mCards[1].Title, 64, L"Reboot to Fastboot");
    StrCpyS (mCards[1].Subtitle, 96, L"Sets PM8953 PON bootloader flag + IMEM 0x77665500");
    mCards[1].ActionId = ACT_REBOOT_FASTBOOT;

    StrCpyS (mCards[2].Title, 64, L"Reboot to Recovery");
    StrCpyS (mCards[2].Subtitle, 96, L"Boot into OrangeFox / TWRP recovery cleanly");
    mCards[2].ActionId = ACT_REBOOT_RECOVERY;

    StrCpyS (mCards[3].Title, 64, L"Power Off Device");
    StrCpyS (mCards[3].Subtitle, 96, L"Clean shutdown (TCSR cleared, prevents EDL)");
    mCards[3].ActionId = ACT_POWEROFF;
    mCards[3].IsDanger = TRUE;

    StrCpyS (mCards[4].Title, 64, L"< Back to AmiaXf UEFI");
    StrCpyS (mCards[4].Subtitle, 96, L"Cancel and return to main menu");
    mCards[4].ActionId = ACT_SUB_BACK;

    mCardCount = 5;
    if (mFocusCard >= mCardCount) mFocusCard = 0;
    return;
  }

  // Sub-page: Native Touch Hardware & UEFI Drivers
  if (mSubPage == SUB_DRIVERS) {
    mMaxListPage = (mDriverCount > 0) ? ((mDriverCount - 1) / PerPage) : 0;
    if (mListPage > mMaxListPage) mListPage = mMaxListPage;
    Start = mListPage * PerPage;
    for (i = 0; i < PerPage && (Start + i) < mDriverCount; i++) {
      StrnCpyS (mCards[mCardCount].Title, 64, mDriverNames[Start + i], 63);
      StrCpyS (mCards[mCardCount].Subtitle, 96, L"Loaded AArch64 UEFI Image / DXE Driver [Active]");
      mCards[mCardCount].IsGreen = TRUE;
      mCardCount++;
    }
    if (mFocusCard >= mCardCount) mFocusCard = 0;
    return;
  }

  // Main Tabs
  if (mActiveTab == TAB_BOOT) {
    StrCpyS (mCards[0].Title, 64, L"Boot Windows ARM64 / ESP");
    StrCpyS (mCards[0].Subtitle, 96, L"Auto-scan microSD & eMMC for bootmgfw.efi / BOOTAA64.EFI");
    mCards[0].ActionId = ACT_BOOT_INTERNAL;
    mCards[0].IsGreen  = TRUE;

    StrCpyS (mCards[1].Title, 64, L"UEFI Interactive Shell");
    StrCpyS (mCards[1].Subtitle, 96, L"With Light Pink/Green QWERTY + F1-F12 Keyboard");
    mCards[1].ActionId = ACT_BOOT_SHELL;

    StrCpyS (mCards[2].Title, 64, L"Boot Manager (Touch)");
    StrCpyS (mCards[2].Subtitle, 96, L"View & boot all UEFI Boot#### entries cleanly");
    mCards[2].ActionId = ACT_OPEN_BOOTMGR;

    StrCpyS (mCards[3].Title, 64, L"File Explorer & microSD");
    UnicodeSPrint (mCards[3].Subtitle, 96, L"%u FAT vol(s) ready  |  microSD [RW] & eMMC [RO]", (UINT32)Fs);
    mCards[3].ActionId = ACT_OPEN_FILES;
    mCards[3].IsGreen  = TRUE;

    StrCpyS (mCards[4].Title, 64, L"Power & Reboot");
    StrCpyS (mCards[4].Subtitle, 96, L"Android, Fastboot, Recovery, or Clean Power Off");
    mCards[4].ActionId = ACT_OPEN_POWER;
    mCards[4].IsDanger = TRUE;

    mCardCount = 5;
  } else if (mActiveTab == TAB_FILES) {
    if (mCurFsIdx < 0) {
      UINTN PageSz = (PerPage > 1) ? (PerPage - 1) : 1;
      UINT8 L11 = 0xFF, L12 = 0xFF;
      UINT32 Cd = MmioRead32 ((UINTN)TLMM_GPIO67_IN) & 1U;
      if (mChL11 == -2) mChL11 = SpmiFindChannel (PPID_PM8953_LDO11);
      if (mChL12 == -2) mChL12 = SpmiFindChannel (PPID_PM8953_LDO12);
      if (mChL11 >= 0) SpmiReadByte (mChL11, 0x46, &L11);
      if (mChL12 >= 0) SpmiReadByte (mChL12, 0x46, &L12);

      mMaxListPage = (mFsCount > 0) ? ((mFsCount - 1) / PageSz) : 0;
      if (mListPage > mMaxListPage) mListPage = mMaxListPage;

      StrCpyS (mCards[0].Title, 64, L"Rescan Storage & microSD");
      if (HasDiag) {
        UnicodeSPrint (mCards[0].Subtitle, 96, L"eMMC:%uP SD:%uP(%luMB) | CD=%u RPM=%u L11=%02X L12=%02X",
          (UINT32)mEmmcParts, (UINT32)mSdParts, mSdSizeMb, Cd, Diag->RpmStage, L11, L12);
      } else {
        UnicodeSPrint (mCards[0].Subtitle, 96, L"%u FAT | %u Blk | CD=%u L11=%02X L12=%02X",
          (UINT32)mFsCount, (UINT32)Blk, Cd, L11, L12);
      }
      mCards[0].ActionId = ACT_RESCAN_FS;
      mCardCount = 1;

      Start = mListPage * PageSz;
      for (i = 0; i < PageSz && (Start + i) < mFsCount; i++) {
        StrnCpyS (mCards[mCardCount].Title, 64, mFsLabels[Start + i], 63);
        StrnCpyS (mCards[mCardCount].Subtitle, 96, mFsSubs[Start + i], 95);
        mCards[mCardCount].ActionId = ACT_OPEN_VOL;
        mCards[mCardCount].Arg      = Start + i;
        mCards[mCardCount].IsGreen  = TRUE;
        mCardCount++;
      }

      // Helpful notice if microSD hardware is detected (block device ready) but has no FAT32 partition
      if (mSdSizeMb > 0 && mCardCount < PerPage) {
        BOOLEAN HasSdFat = FALSE;
        for (i = 0; i < mFsCount; i++) {
          if (mFsIsSd[i]) { HasSdFat = TRUE; break; }
        }
        if (!HasSdFat) {
          UnicodeSPrint (mCards[mCardCount].Title, 64, L"microSD Detected (%lu MB)", mSdSizeMb);
          UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"%u part(s) found - Format FAT32 for UEFI File Explorer", (UINT32)mSdParts);
          mCards[mCardCount].ActionId = ACT_RESCAN_FS;
          mCardCount++;
        }
      }
    } else {
      UINTN PageSz = OskOpen ? 3 : 9;
      mMaxListPage = (mFileCount > 0) ? ((mFileCount - 1) / PageSz) : 0;
      if (mListPage > mMaxListPage) mListPage = mMaxListPage;

      StrCpyS (mCards[0].Title, 64, L"..  (Up Directory)");
      UnicodeSPrint (mCards[0].Subtitle, 96, L"FS%u:%s  (%u items | Page %u/%u)",
        (UINT32)mCurFsIdx, mCurPath, (UINT32)mFileCount, (UINT32)(mListPage + 1), (UINT32)(mMaxListPage + 1));
      mCards[0].ActionId = ACT_FILE_UP;
      mCardCount = 1;

      Start = mListPage * PageSz;
      for (i = 0; i < PageSz && (Start + i) < mFileCount && mCardCount < MAX_CARDS; i++) {
        FILE_ENTRY *F = &mFiles[Start + i];
        UnicodeSPrint (mCards[mCardCount].Title, 64, L"%s %s",
          F->IsDir ? L"[DIR]" : (F->IsEfi ? L"[EFI]" : L"[FILE]"), F->Name);
        if (F->IsDir) {
          StrCpyS (mCards[mCardCount].Subtitle, 96, L"Folder  |  Tap to open");
        } else if (F->IsEfi) {
          UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"UEFI Executable (%lu KB)  |  Tap to BOOT!", (UINT64)(F->FileSize / 1024));
          mCards[mCardCount].IsGreen = TRUE;
        } else {
          CONST CHAR16 *RwTag = (mCurFsIdx >= 0 && mFsIsSd[mCurFsIdx]) ? L"[RW]" : L"[RO]";
          UnicodeSPrint (mCards[mCardCount].Subtitle, 96, L"File (%lu bytes) %s  |  Tap to view text", F->FileSize, RwTag);
        }
        mCards[mCardCount].ActionId = ACT_OPEN_FILE;
        mCards[mCardCount].Arg      = Start + i;
        mCardCount++;
      }
    }
  } else if (mActiveTab == TAB_SYSTEM) {
    UINT32 GopBpp = (mFbDiag != NULL && mFbDiag->Bpp == 4) ? 32U : 24U;
    UnicodeSPrint (mCards[0].Title, 64, L"AmiaXf UEFI v3.13a  |  GOP %ubpp %s",
      GopBpp, (GopBpp == 32U) ? L"Linear" : L"Blt");
    UnicodeSPrint (mCards[0].Subtitle, 96, L"Silicium | 3658MB | ACPI %u [%s]", (UINT32)Acpi, AcpiSigs);
    mCards[0].IsGreen = (GopBpp == 32U);

    UnicodeSPrint (mCards[1].Title, 64, L"Battery: %u%%  (%u mV)", mBattPct, mBattMv);
    UnicodeSPrint (mCards[1].Subtitle, 96, L"PMI632 QG + SMB5  |  Status: %s", mBattCharging ? L"USB Charging" : L"On Battery");
    mCards[1].IsGreen = (mBattPct > 25);

    if (HasDiag) {
      UnicodeSPrint (mCards[2].Title, 64, L"Storage: eMMC %s | SD %s",
        Diag->CardReady ? L"OK" : L"ERR", Diag->SdCardReady ? L"OK" : L"OFF");
      UnicodeSPrint (mCards[2].Subtitle, 96, L"eMMC:%luMB/%uP(e%u) SD:%luMB/%uP(r%u,c%u,e%u)",
        mEmmcSizeMb, (UINT32)mEmmcParts, Diag->LastErrCmd,
        mSdSizeMb, (UINT32)mSdParts, Diag->RpmStage, Diag->SdCmdCount, Diag->SdLastErrCmd);
      mCards[2].IsGreen = (Diag->CardReady != 0);
    } else {
      UnicodeSPrint (mCards[2].Title, 64, L"Storage: %u Blk | %u FAT", (UINT32)Blk, (UINT32)Fs);
      StrCpyS (mCards[2].Subtitle, 96, L"Strictly Read-Only eMMC + microSD");
    }

    if (mTouchDiag != NULL) {
      UnicodeSPrint (mCards[3].Title, 64, L"Touch NT36525B: %s", mTouchDiag->FwLoaded ? L"READY" : L"INIT");
      UnicodeSPrint (mCards[3].Subtitle, 96, L"FW:v%u  Events:%u  LastXY:%u,%u  Watchdog:OFF",
        mTouchDiag->FwVer, mTouchDiag->TouchEvents, mTouchDiag->LastX, mTouchDiag->LastY);
      mCards[3].IsGreen = mTouchDiag->FwLoaded;
    } else {
      StrCpyS (mCards[3].Title, 64, L"Touchscreen NT36525B");
      StrCpyS (mCards[3].Subtitle, 96, L"SPI3 Host-Download Ready");
    }

    UnicodeSPrint (mCards[4].Title, 64, L"UEFI Drivers & Devices >");
    UnicodeSPrint (mCards[4].Subtitle, 96, L"Inspect all loaded DXE drivers (%u Blk, %u FAT)", (UINT32)Blk, (UINT32)Fs);
    mCards[4].ActionId = ACT_OPEN_DRIVERS;

    mCardCount = 5;
  } else {
    UINT32 Hr, Mn, Sc;
    GetCurrentClock (&Hr, &Mn, &Sc);
    UnicodeSPrint (mCards[0].Title, 64, L"Clock: %02u:%02u:%02u (WIB)", Hr, Mn, Sc);
    StrCpyS (mCards[0].Subtitle, 96, L"Tap buttons below to adjust status bar time:");
    mCards[0].HasInlineClock = TRUE;

    StrCpyS (mCards[1].Title, 64, L"Secret: AmiaXf DOOM (E1M1)");
    StrCpyS (mCards[1].Subtitle, 96, L"Playable 3D Raycaster FPS Easter Egg + Touch Controls!");
    mCards[1].ActionId = ACT_PLAY_DOOM;

    UnicodeSPrint (mCards[2].Title, 64, L"Auto OSK in Shell: [%s]", mAutoOskShell ? L"ON" : L"OFF");
    StrCpyS (mCards[2].Subtitle, 96, L"Automatically show QWERTY + F1-F12 in UEFI Shell");
    mCards[2].ActionId = ACT_TOGGLE_AUTO_OSK;
    mCards[2].IsGreen  = mAutoOskShell;

    UnicodeSPrint (mCards[3].Title, 64, L"On-Screen Keyboard [%s]", OskOpen ? L"OPEN" : L"HIDDEN");
    StrCpyS (mCards[3].Subtitle, 96, L"Tap to open/test QWERTY + F1-F12 keyboard");
    mCards[3].ActionId = ACT_TOGGLE_OSK;

    StrCpyS (mCards[4].Title, 64, L"Storage: eMMC [RO] | SD [RW]");
    StrCpyS (mCards[4].Subtitle, 96, L"eMMC strictly read-only safe; microSD read-write");
    mCards[4].IsGreen = TRUE;

    StrCpyS (mCards[5].Title, 64, L"Power & Reboot Controls >");
    StrCpyS (mCards[5].Subtitle, 96, L"Android, Fastboot, Recovery, or Power Off");
    mCards[5].ActionId = ACT_OPEN_POWER;
    mCards[5].IsDanger = TRUE;

    mCardCount = 6;
  }

  if (mFocusCard >= mCardCount) mFocusCard = 0;
}

STATIC VOID
RenderToastStrip (
  IN BOOLEAN  OskOpen
  )
{
  UINT32 BarY = OskOpen ? 884 : 1344;
  CHAR16 Line[96];

  if (mAutoBootActive && mAutoBootSec > 0) {
    UnicodeSPrint (Line, sizeof (Line), L"Auto-boot Windows ARM64 in %2d s  (Touch / key to cancel)", mAutoBootSec);
    FillRect   (18, BarY, mScreenW - 36, 42, &C_PINK_SOFT);
    BorderRect (18, BarY, mScreenW - 36, 42, 2, &C_PINK);
    DrawText   (32, BarY + 12, 1, TRUE, &C_PINK_DARK, &C_PINK_SOFT, Line);
    return;
  }

  if (mTypedPreview[0] != L'\0') {
    UnicodeSPrint (Line, sizeof (Line), L"OSK Input: %s  [Last: %s]",
      mTypedPreview, (mOsk != NULL) ? mOsk->GetLastKeyLabel (mOsk) : L"-");
  } else if (mToastMsg[0] != L'\0') {
    StrCpyS (Line, ARRAY_SIZE (Line), mToastMsg);
  } else {
    UnicodeSPrint (Line, sizeof (Line), L"Touch: %s  |  Tap Tabs, Cards, or 3-Btn Nav Below",
      (mTouchDiag != NULL && mTouchDiag->FwLoaded) ? L"NT36525B Active" : L"Buttons Ready");
  }
  FillRect   (18, BarY, mScreenW - 36, 42, &C_GREEN_SOFT);
  BorderRect (18, BarY, mScreenW - 36, 42, 1, &C_GREEN);
  DrawText   (32, BarY + 12, 1, TRUE, &C_GREEN_DARK, &C_GREEN_SOFT, Line);
}

// ---------------------------------------------------------------------------
// Full Screen Render (Status Bar + Header + Tabs + Cards + Pager + OSK + 3-Btn Nav)
// ---------------------------------------------------------------------------
STATIC VOID
RenderScreen (
  VOID
  )
{
  STATIC CONST CHAR16 *TabNames[TAB_COUNT] = { L"Boot", L"Files", L"System", L"Setup" };
  BOOLEAN OskOpen = (mOsk != NULL && mOsk->IsVisible (mOsk));
  UINTN   i;

  BuildCards ();

  // 1. Android-style Top Status Bar around Waterdrop Notch
  RenderStatusBar (FALSE);

  // 2. Pearl Light Background
  FillRect (0, STATUS_H, mScreenW, NAV_TOP_Y - STATUS_H, &C_BG);

  // 3. Modern Light Header Card with Pink + Emerald Green Dual Accent Strip
  FillRect   (18, 66, mScreenW - 36, 110, &C_WHITE);
  BorderRect (18, 66, mScreenW - 36, 110, 2, &C_BORDER);
  FillRect   (18, 66, 10, 55, &C_PINK);
  FillRect   (18, 121, 10, 55, &C_GREEN);

  if (mSubPage == SUB_BOOTMGR) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"Boot Manager");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"AmiaXf UEFI  |  Tap any boot option to launch");
  } else if (mSubPage == SUB_POWER) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"Power Control");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"AmiaXf UEFI  |  Android / Fastboot / Recovery / Off");
  } else if (mSubPage == SUB_DRIVERS) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"UEFI Drivers");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"AmiaXf UEFI  |  Loaded DXE Drivers & Images");
  } else if (mSubPage == SUB_FILEVIEW) {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"File Viewer");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, mViewTitle);
  } else {
    DrawText (42, 76, 3, TRUE,  &C_TEXT,    &C_WHITE, L"AmiaXf UEFI");
    DrawText (42, 138, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"Based on Project Silicium  |  Redmi 8 (olive)  |  v3.5");
  }

  // Mint Green RO/RW Pill Badge
  FillRect         (mScreenW - 180, 82, 148, 32, &C_GREEN_SOFT);
  BorderRect       (mScreenW - 180, 82, 148, 32, 1, &C_GREEN);
  DrawTextCentered (mScreenW - 180, 82, 148, 32, 1, TRUE, &C_GREEN_DARK, &C_GREEN_SOFT, L"eMMC RO | SD RW");

  // 4. 4 Modern Pill Navigation Tabs
  {
    UINT32 TabW = (mScreenW - 36 - (TAB_COUNT - 1) * 10) / TAB_COUNT;
    for (i = 0; i < TAB_COUNT; i++) {
      UINT32 TX = 18 + (UINT32)i * (TabW + 10);
      UINT32 TY = 190;
      UINT32 TH = 56;
      BOOLEAN Active = (mSubPage == SUB_NONE && i == mActiveTab);
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg = Active ? &C_PINK : &C_WHITE;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Fg = Active ? &C_WHITE : &C_TEXT;

      mTabRects[i].Left = TX; mTabRects[i].Top = TY; mTabRects[i].Width = TabW; mTabRects[i].Height = TH;
      FillRect   (TX, TY, TabW, TH, Bg);
      BorderRect (TX, TY, TabW, TH, Active ? 2 : 1, Active ? &C_PINK : &C_BORDER);
      if (Active) FillRect (TX, TY + TH - 5, TabW, 5, &C_GREEN);
      DrawTextCentered (TX, TY, TabW, TH, 2, Active, Fg, Bg, TabNames[i]);
    }
  }

  // 5. Cards or Multi-Page Touch File Viewer
  if (mSubPage == SUB_FILEVIEW) {
    UINTN StartLine = mListPage * VIEW_PER_PAGE;
    FillRect   (18, 262, mScreenW - 36, 976, &C_WHITE);
    BorderRect (18, 262, mScreenW - 36, 976, 2, &C_GREEN);
    FillRect   (18, 262, 10, 976, &C_PINK);
    for (i = 0; i < VIEW_PER_PAGE && (StartLine + i) < mViewLineCount; i++) {
      DrawText (40, 280 + (UINT32)i * 52, 1, FALSE, &C_TEXT, &C_WHITE, mViewLines[StartLine + i]);
    }
  } else {
    BOOLEAN CompactFiles = (mSubPage == SUB_NONE && mActiveTab == TAB_FILES && mCurFsIdx >= 0 && !OskOpen);
    UINT32 CardH = CompactFiles ? 88 : (OskOpen ? 96 : ((mCardCount >= 6) ? 108 : 114));
    UINT32 Gap   = CompactFiles ? 8  : (OskOpen ? 10 : ((mCardCount >= 6) ? 12  : 14));
    UINT32 CY    = 262;
    UINT32 CardW = mScreenW - 36;

    for (i = 0; i < mCardCount; i++) {
      BOOLEAN Focused = (i == mFocusCard);
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg  = Focused ? &C_PINK_SOFT : &C_WHITE;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bar = mCards[i].IsDanger ? &C_DANGER : (mCards[i].IsGreen ? &C_GREEN : &C_PINK);
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bdr = Focused ? &C_PINK : &C_BORDER;
      UINT32 ThisH = mCards[i].HasInlineClock ? (OskOpen ? 116 : 132) : CardH;

      if (OskOpen && (CY + ThisH > 880)) {
        mCardRects[i].Width = 0;
        continue;
      }

      mCardRects[i].Left = 18; mCardRects[i].Top = CY; mCardRects[i].Width = CardW; mCardRects[i].Height = ThisH;

      FillRect   (18, CY, CardW, ThisH, Bg);
      BorderRect (18, CY, CardW, ThisH, Focused ? 3 : 1, Bdr);
      FillRect   (18, CY, 10, ThisH, Focused ? &C_PINK : Bar);

      DrawText (42, CY + (CompactFiles ? 11 : 14), 2, TRUE, &C_TEXT, Bg, mCards[i].Title);
      if (mCards[i].HasInlineClock) {
        STATIC CONST CHAR16 *BtnLbl[4] = { L"-1H", L"+1H", L"-1M", L"+1M" };
        UINTN b;
        for (b = 0; b < 4; b++) {
          UINT32 BX = 42 + (UINT32)b * 158;
          UINT32 BY = CY + 64;
          UINT32 BW = 144;
          UINT32 BH = 50;
          CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BBg = (b % 2 == 1) ? &C_GREEN_SOFT : &C_PINK_SOFT;
          CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BFg = (b % 2 == 1) ? &C_GREEN_DARK : &C_PINK_DARK;
          CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *BBd = (b % 2 == 1) ? &C_GREEN : &C_PINK;
          mClkBtnRects[b].Left = BX; mClkBtnRects[b].Top = BY; mClkBtnRects[b].Width = BW; mClkBtnRects[b].Height = BH;
          FillRect (BX, BY, BW, BH, BBg);
          BorderRect (BX, BY, BW, BH, 2, BBd);
          DrawTextCentered (BX, BY, BW, BH, 2, TRUE, BFg, BBg, BtnLbl[b]);
        }
      } else {
        DrawText (42, CY + (CompactFiles ? 52 : (OskOpen ? 58 : 64)), 1, FALSE, &C_SUBTEXT, Bg, mCards[i].Subtitle);
      }
      CY += ThisH + Gap;
    }
  }

  // 6. Pagination Bar (only shown when > 1 page exists, with current page indicator!)
  if (mMaxListPage > 0 && !OskOpen) {
    UINT32 PY = 1254;
    CHAR16 PrevTxt[24], NextTxt[24];
    mPageBtnRects[0].Left = 18;  mPageBtnRects[0].Top = PY; mPageBtnRects[0].Width = 330; mPageBtnRects[0].Height = 64;
    mPageBtnRects[1].Left = 372; mPageBtnRects[1].Top = PY; mPageBtnRects[1].Width = 330; mPageBtnRects[1].Height = 64;

    UnicodeSPrint (PrevTxt, sizeof (PrevTxt), L"< Prev (%u/%u)", (UINT32)(mListPage + 1), (UINT32)(mMaxListPage + 1));
    UnicodeSPrint (NextTxt, sizeof (NextTxt), L"Next (%u/%u) >", (UINT32)(mListPage + 1), (UINT32)(mMaxListPage + 1));

    FillRect   (18,  PY, 330, 64, (mListPage > 0) ? &C_WHITE : &C_BG);
    BorderRect (18,  PY, 330, 64, 2, (mListPage > 0) ? &C_PINK : &C_BORDER);
    DrawTextCentered (18, PY, 330, 64, 2, TRUE, (mListPage > 0) ? &C_PINK_DARK : &C_SUBTEXT, (mListPage > 0) ? &C_WHITE : &C_BG, PrevTxt);

    FillRect   (372, PY, 330, 64, (mListPage < mMaxListPage) ? &C_WHITE : &C_BG);
    BorderRect (372, PY, 330, 64, 2, (mListPage < mMaxListPage) ? &C_GREEN : &C_BORDER);
    DrawTextCentered (372, PY, 330, 64, 2, TRUE, (mListPage < mMaxListPage) ? &C_GREEN_DARK : &C_SUBTEXT, (mListPage < mMaxListPage) ? &C_WHITE : &C_BG, NextTxt);
  }

  // 7. Live Status / Auto-Boot Countdown / Keyboard Preview Strip
  RenderToastStrip (OskOpen);

  // 8. QWERTY + F1-F12 On-Screen Keyboard (if open)
  if (OskOpen && mOsk != NULL) {
    mOsk->Draw (mOsk);
  }

  // 9. 3-Button Bottom Navigation Bar (< Back | O Home | QWERTY / Hide KB)
  FillRect (0, NAV_TOP_Y, mScreenW, NAV_HEIGHT, &C_WHITE);
  FillRect (0, NAV_TOP_Y, mScreenW, 2, &C_BORDER);

  FillRect         (18,  NAV_TOP_Y + 18, 214, 72, &C_PINK_SOFT);
  BorderRect       (18,  NAV_TOP_Y + 18, 214, 72, 2, &C_PINK);
  DrawTextCentered (18,  NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"< Back");

  FillRect         (253, NAV_TOP_Y + 18, 214, 72, &C_PINK);
  DrawTextCentered (253, NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_WHITE, &C_PINK, L"O Home");

  FillRect         (488, NAV_TOP_Y + 18, 214, 72, &C_GREEN);
  DrawTextCentered (488, NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_WHITE, &C_GREEN, OskOpen ? L"Hide KB" : L"QWERTY");
}

// ---------------------------------------------------------------------------
// App / EFI Launchers
// ---------------------------------------------------------------------------
STATIC VOID
LaunchFvApp (
  IN EFI_GUID  *FileGuid,
  IN CHAR8     *OptionalData OPTIONAL,
  IN BOOLEAN   EnableShellUi,
  IN BOOLEAN   ShowKeyboardByDefault
  )
{
  EFI_STATUS                        Status;
  EFI_BOOT_MANAGER_LOAD_OPTION      Opt;
  EFI_DEVICE_PATH_PROTOCOL          *Dp;
  MEDIA_FW_VOL_FILEPATH_DEVICE_PATH FvNode;
  EFI_HANDLE                        *FvHandles = NULL;
  UINTN                             FvCount    = 0;
  UINTN                             i;

  if (EnableShellUi && mFbDiag != NULL && mOsk != NULL) {
    if (gST->ConOut != NULL) {
      gST->ConOut->SetMode (gST->ConOut, 0); // Lock to 80x25 (DeltaY = 522..997 -> remapped to 204..679)
      gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
    }
    mFbDiag->ShellUiActive = TRUE;
    mFbDiag->UiBypassClip  = FALSE;
    mOsk->SetVisible (mOsk, ShowKeyboardByDefault);
    mOsk->SetShellMode (mOsk, TRUE);
    if (gST->ConOut != NULL) {
      gST->ConOut->ClearScreen (gST->ConOut);
    }
  } else {
    if (mFbDiag != NULL) {
      mFbDiag->ShellUiActive = FALSE;
      mFbDiag->UiBypassClip  = FALSE;
    }
    if (gST->ConOut != NULL) {
      gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
      gST->ConOut->ClearScreen (gST->ConOut);
    }
    if (mOsk != NULL) {
      mOsk->SetVisible (mOsk, FALSE);
      mOsk->SetShellMode (mOsk, FALSE);
    }
  }

  EfiInitializeFwVolDevicepathNode (&FvNode, FileGuid);
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiFirmwareVolume2ProtocolGuid, NULL, &FvCount, &FvHandles);
  if (!EFI_ERROR (Status)) {
    for (i = 0; i < FvCount; i++) {
      EFI_DEVICE_PATH_PROTOCOL *FvDp = DevicePathFromHandle (FvHandles[i]);
      if (FvDp == NULL) continue;
      Dp = AppendDevicePathNode (FvDp, (EFI_DEVICE_PATH_PROTOCOL *)&FvNode);
      if (Dp == NULL) continue;
      Status = EfiBootManagerInitializeLoadOption (
                 &Opt,
                 LoadOptionNumberUnassigned,
                 LoadOptionTypeBoot,
                 LOAD_OPTION_ACTIVE,
                 L"App",
                 Dp,
                 (UINT8 *)OptionalData,
                 (OptionalData != NULL) ? (UINT32)AsciiStrSize (OptionalData) : 0
                 );
      FreePool (Dp);
      if (!EFI_ERROR (Status)) {
        EfiBootManagerBoot (&Opt);
        EfiBootManagerFreeLoadOption (&Opt);
        if (!EFI_ERROR (Opt.Status)) break;
      }
    }
    FreePool (FvHandles);
  }

  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  if (mOsk != NULL) {
    mOsk->SetShellMode (mOsk, FALSE);
    mOsk->SetVisible (mOsk, FALSE);
  }
  if (mFbDiag != NULL) {
    mFbDiag->ShellUiActive = FALSE;
    mFbDiag->UiBypassClip  = FALSE;
  }
}

STATIC VOID
LaunchEfiFile (
  IN EFI_HANDLE    FsHandle,
  IN CONST CHAR16  *FullPath
  )
{
  EFI_DEVICE_PATH_PROTOCOL *FileDp = FileDevicePath (FsHandle, FullPath);
  EFI_HANDLE               ImgHandle = NULL;
  EFI_STATUS               Status;

  if (FileDp == NULL) {
    StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Failed to build file device path.");
    return;
  }

  if (mOsk != NULL) {
    mOsk->SetVisible (mOsk, FALSE);
    mOsk->SetShellMode (mOsk, FALSE);
  }
  if (gST->ConOut != NULL) {
    gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
    gST->ConOut->ClearScreen (gST->ConOut);
    gST->ConOut->OutputString (gST->ConOut, L"\r\n  AmiaXf UEFI v3.3  |  Based on Project Silicium\r\n");
    gST->ConOut->OutputString (gST->ConOut, L"  Launching ");
    gST->ConOut->OutputString (gST->ConOut, (CHAR16 *)FullPath);
    gST->ConOut->OutputString (gST->ConOut, L" ...\r\n  Loading Windows RAMDISK from microSD (please wait ~15-20s)...\r\n");
  }

  Status = gBS->LoadImage (FALSE, gImageHandle, FileDp, NULL, 0, &ImgHandle);
  FreePool (FileDp);
  if (EFI_ERROR (Status)) {
    UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"LoadImage failed: %r", Status);
    return;
  }

  Status = gBS->StartImage (ImgHandle, NULL, NULL);
  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"EFI exited with status: %r", Status);
}

STATIC VOID
HandleBackButton (
  VOID
  )
{
  if (mOsk != NULL && mOsk->IsVisible (mOsk)) {
    mOsk->SetVisible (mOsk, FALSE);
    return;
  }
  if (mSubPage != SUB_NONE) {
    mSubPage   = SUB_NONE;
    mListPage  = 0;
    mFocusCard = 0;
    return;
  }
  if (mActiveTab == TAB_FILES && mCurFsIdx >= 0) {
    if (StrCmp (mCurPath, L"\\") == 0) {
      mCurFsIdx = -1;
      mListPage = 0;
    } else {
      UINTN L = StrLen (mCurPath);
      while (L > 1 && mCurPath[L - 1] != L'\\') L--;
      if (L <= 1) StrCpyS (mCurPath, ARRAY_SIZE (mCurPath), L"\\");
      else mCurPath[L - 1] = L'\0';
      ScanDirectory ();
    }
    mFocusCard = 0;
    return;
  }
  mActiveTab = (mActiveTab == 0) ? (TAB_COUNT - 1) : (mActiveTab - 1);
  mFocusCard = 0;
  mListPage  = 0;
}

STATIC VOID
OpenTextFileViewer (
  IN EFI_HANDLE    FsHandle,
  IN CONST CHAR16  *FullPath,
  IN CONST CHAR16  *FileName,
  IN UINT64        FileSize
  )
{
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
  EFI_FILE_PROTOCOL               *Root = NULL;
  EFI_FILE_PROTOCOL               *File = NULL;
  UINT8                           Buf[6144];
  UINTN                           ReadSz = sizeof (Buf) - 1;
  UINTN                           i, col;

  ZeroMem (mViewLines, sizeof (mViewLines));
  mViewLineCount = 0;
  mListPage      = 0;
  UnicodeSPrint (mViewTitle, sizeof (mViewTitle), L"%s (%lu bytes) [Read-Only]", FileName, FileSize);

  if (!EFI_ERROR (gBS->HandleProtocol (FsHandle, &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) && Fs != NULL &&
      !EFI_ERROR (Fs->OpenVolume (Fs, &Root)) && Root != NULL) {
    if (!EFI_ERROR (Root->Open (Root, &File, (CHAR16 *)FullPath, EFI_FILE_MODE_READ, 0)) && File != NULL) {
      if (!EFI_ERROR (File->Read (File, &ReadSz, Buf)) && ReadSz > 0) {
        col = 0;
        for (i = 0; i < ReadSz && mViewLineCount < MAX_VIEW_LINES; i++) {
          UINT8 ch = Buf[i];
          if (ch == '\r') continue;
          if (ch == '\n' || col >= 70) {
            mViewLines[mViewLineCount][col] = L'\0';
            mViewLineCount++;
            col = 0;
            if (ch == '\n') continue;
            if (mViewLineCount >= MAX_VIEW_LINES) break;
          }
          if (ch >= 0x20 && ch <= 0x7E) {
            mViewLines[mViewLineCount][col++] = (CHAR16)ch;
          } else if (ch != 0) {
            mViewLines[mViewLineCount][col++] = L'.';
          }
        }
        if (col > 0 && mViewLineCount < MAX_VIEW_LINES) {
          mViewLines[mViewLineCount][col] = L'\0';
          mViewLineCount++;
        }
      }
      File->Close (File);
    }
    Root->Close (Root);
  }

  if (mViewLineCount == 0) {
    StrCpyS (mViewLines[0], 74, L"(Empty or unreadable file)");
    mViewLineCount = 1;
  }
  mSubPage = SUB_FILEVIEW;
}

STATIC BOOLEAN
HasBootableWindowsEsp (
  VOID
  )
{
  STATIC CONST CHAR16 *Candidates[] = {
    L"\\EFI\\Microsoft\\Boot\\bootmgfw.efi",
    L"\\EFI\\Boot\\bootaa64.efi",
    L"\\EFI\\Linux\\grubaa64.efi",
    L"\\bootmgfw.efi"
  };
  UINTN i, c;

  for (i = 0; i < mFsCount; i++) {
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
    EFI_FILE_PROTOCOL               *Root = NULL;
    if (EFI_ERROR (gBS->HandleProtocol (mFsHandles[i], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) || Fs == NULL) continue;
    if (EFI_ERROR (Fs->OpenVolume (Fs, &Root)) || Root == NULL) continue;
    for (c = 0; c < ARRAY_SIZE (Candidates); c++) {
      EFI_FILE_PROTOCOL *F = NULL;
      if (!EFI_ERROR (Root->Open (Root, &F, (CHAR16 *)Candidates[c], EFI_FILE_MODE_READ, 0)) && F != NULL) {
        F->Close (F);
        Root->Close (Root);
        return TRUE;
      }
    }
    Root->Close (Root);
  }
  return FALSE;
}

STATIC BOOLEAN
BootWindowsOrEsp (
  VOID
  )
{
  STATIC CONST CHAR16 *Candidates[] = {
    L"\\EFI\\Microsoft\\Boot\\bootmgfw.efi",
    L"\\EFI\\Boot\\bootaa64.efi",
    L"\\EFI\\Linux\\grubaa64.efi",
    L"\\bootmgfw.efi"
  };
  UINTN Pass, i, c;

  ScanVolumes ();
  // Pass 0: microSD first (Windows ARM64 / WinPE testing), Pass 1: eMMC / other FAT volumes
  for (Pass = 0; Pass < 2; Pass++) {
    for (i = 0; i < mFsCount; i++) {
      EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs   = NULL;
      EFI_FILE_PROTOCOL               *Root = NULL;
      if ((Pass == 0 && !mFsIsSd[i]) || (Pass == 1 && mFsIsSd[i])) continue;
      if (EFI_ERROR (gBS->HandleProtocol (mFsHandles[i], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs)) || Fs == NULL) continue;
      if (EFI_ERROR (Fs->OpenVolume (Fs, &Root)) || Root == NULL) continue;
      for (c = 0; c < ARRAY_SIZE (Candidates); c++) {
        EFI_FILE_PROTOCOL *F = NULL;
        if (!EFI_ERROR (Root->Open (Root, &F, (CHAR16 *)Candidates[c], EFI_FILE_MODE_READ, 0)) && F != NULL) {
          F->Close (F);
          Root->Close (Root);
          LaunchEfiFile (mFsHandles[i], Candidates[c]);
          return TRUE;
        }
      }
      Root->Close (Root);
    }
  }
  return FALSE;
}

#include <OliveDoom.h>

STATIC VOID
ExecuteAction (
  IN UINT32  ActionId,
  IN UINTN   Arg
  )
{
  mToastMsg[0] = L'\0';

  switch (ActionId) {
    case ACT_BOOT_INTERNAL:
      if (!BootWindowsOrEsp ()) {
        LaunchFvApp (&gMsBootPolicyFileGuid, "SSD", FALSE, FALSE);
        StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Put \\EFI\\Microsoft\\Boot\\bootmgfw.efi on microSD!");
      }
      break;

    case ACT_PLAY_DOOM:
      if (mOsk != NULL) {
        mOsk->SetVisible (mOsk, FALSE);
      }
      DoomRunEasterEgg ();
      StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Exited AmiaXf DOOM (E1M1) - Welcome back!");
      break;

    case ACT_BOOT_SHELL:
      LaunchFvApp (&gUefiShellFileGuid, NULL, TRUE, mAutoOskShell);
      break;

    case ACT_OPEN_BOOTMGR:
      RefreshBootOptions ();
      mSubPage   = SUB_BOOTMGR;
      mListPage  = 0;
      mFocusCard = 0;
      break;

    case ACT_OPEN_FILES:
      ScanVolumes ();
      mSubPage   = SUB_NONE;
      mActiveTab = TAB_FILES;
      mCurFsIdx  = -1;
      mListPage  = 0;
      mFocusCard = 0;
      break;

    case ACT_OPEN_POWER:
      mSubPage   = SUB_POWER;
      mFocusCard = 0;
      break;

    case ACT_OPEN_DRIVERS:
      ScanDrivers ();
      mSubPage   = SUB_DRIVERS;
      mListPage  = 0;
      mFocusCard = 0;
      break;

    case ACT_TOGGLE_OSK:
      if (mOsk != NULL) {
        mOsk->SetVisible (mOsk, !mOsk->IsVisible (mOsk));
      }
      break;

    case ACT_TOGGLE_AUTO_OSK:
      mAutoOskShell = !mAutoOskShell;
      break;

    case ACT_BOOT_ENTRY:
      if (mBootOpts != NULL && Arg < mBootOptCount) {
        BOOLEAN IsShellEntry = (mBootOpts[Arg].Description != NULL && StrStr (mBootOpts[Arg].Description, L"Shell") != NULL);
        if (IsShellEntry && mFbDiag != NULL && mOsk != NULL) {
          if (gST->ConOut != NULL) {
            gST->ConOut->SetMode (gST->ConOut, 0);
            gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
          }
          mFbDiag->ShellUiActive = TRUE;
          mFbDiag->UiBypassClip  = FALSE;
          mOsk->SetVisible (mOsk, mAutoOskShell);
          mOsk->SetShellMode (mOsk, TRUE);
          if (gST->ConOut != NULL) gST->ConOut->ClearScreen (gST->ConOut);
        } else {
          if (mFbDiag != NULL) { mFbDiag->ShellUiActive = FALSE; mFbDiag->UiBypassClip = FALSE; }
          if (mOsk != NULL) { mOsk->SetVisible (mOsk, FALSE); mOsk->SetShellMode (mOsk, FALSE); }
          if (gST->ConOut != NULL) {
            gST->ConOut->SetAttribute (gST->ConOut, EFI_TEXT_ATTR (EFI_LIGHTGRAY, EFI_BLACK));
            gST->ConOut->ClearScreen (gST->ConOut);
          }
        }
        EfiBootManagerBoot (&mBootOpts[Arg]);
        gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
        if (mOsk != NULL) { mOsk->SetShellMode (mOsk, FALSE); mOsk->SetVisible (mOsk, FALSE); }
        if (mFbDiag != NULL) { mFbDiag->ShellUiActive = FALSE; mFbDiag->UiBypassClip = FALSE; }
        UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"Boot entry returned: %r", mBootOpts[Arg].Status);
      }
      break;

    case ACT_OPEN_VOL:
      if (Arg < mFsCount) {
        mCurFsIdx = (INTN)Arg;
        StrCpyS (mCurPath, ARRAY_SIZE (mCurPath), L"\\");
        ScanDirectory ();
        mFocusCard = 0;
      }
      break;

    case ACT_FILE_UP:
      HandleBackButton ();
      break;

    case ACT_RESCAN_FS:
      ForceRescanStorage ();
      mFocusCard = 0;
      mListPage  = 0;
      UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"Rescanned: %u FAT volume(s) ready.", (UINT32)mFsCount);
      break;

    case ACT_OPEN_FILE:
      if (Arg < mFileCount && mCurFsIdx >= 0 && (UINTN)mCurFsIdx < mFsCount) {
        FILE_ENTRY *F = &mFiles[Arg];
        CHAR16     NextPath[256];
        if (StrCmp (mCurPath, L"\\") == 0) {
          UnicodeSPrint (NextPath, sizeof (NextPath), L"\\%s", F->Name);
        } else {
          UnicodeSPrint (NextPath, sizeof (NextPath), L"%s\\%s", mCurPath, F->Name);
        }
        if (F->IsDir) {
          StrCpyS (mCurPath, ARRAY_SIZE (mCurPath), NextPath);
          ScanDirectory ();
          mFocusCard = 0;
        } else if (F->IsEfi) {
          LaunchEfiFile (mFsHandles[mCurFsIdx], NextPath);
        } else {
          OpenTextFileViewer (mFsHandles[mCurFsIdx], NextPath, F->Name, F->FileSize);
        }
      }
      break;

    case ACT_REBOOT:
      gRT->ResetSystem (EfiResetCold, EFI_SUCCESS, 0, NULL);
      break;

    case ACT_REBOOT_FASTBOOT:
      gRT->ResetSystem (EfiResetPlatformSpecific, EFI_SUCCESS, sizeof (L"FASTBOOT"), L"FASTBOOT");
      break;

    case ACT_REBOOT_RECOVERY:
      gRT->ResetSystem (EfiResetPlatformSpecific, EFI_SUCCESS, sizeof (L"RECOVERY"), L"RECOVERY");
      break;

    case ACT_POWEROFF:
      gRT->ResetSystem (EfiResetShutdown, EFI_SUCCESS, 0, NULL);
      break;

    case ACT_GOTO_BOOT:
    case ACT_SUB_BACK:
      mSubPage   = SUB_NONE;
      mActiveTab = TAB_BOOT;
      mFocusCard = 0;
      mListPage  = 0;
      break;

    default:
      break;
  }
}

STATIC BOOLEAN
InRect (
  IN UINT32         X,
  IN UINT32         Y,
  IN CONST UI_RECT  *R
  )
{
  return (R->Width > 0 && X >= R->Left && X < R->Left + R->Width && Y >= R->Top && Y < R->Top + R->Height);
}

EFI_STATUS
EFIAPI
OliveFrontPageEntry (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS     Status;
  EFI_EVENT      WaitEvents[3];
  EFI_EVENT      StatusTimer = NULL;
  UINTN          EventCount;
  UINTN          Idx;
  EFI_INPUT_KEY  Key;
  BOOLEAN        PrevDown = FALSE;

  // CRITICAL: Disarm UEFI 5-minute Boot Watchdog Timer so AmiaXf UEFI NEVER freezes/resets when idle!
  gBS->SetWatchdogTimer (0, 0x0000, 0, NULL);
  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);

  Status = gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&mGop);
  if (EFI_ERROR (Status) || mGop == NULL) return Status;
  mScreenW = mGop->Mode->Info->HorizontalResolution;
  mScreenH = mGop->Mode->Info->VerticalResolution;

  gBS->LocateProtocol (&gEfiAbsolutePointerProtocolGuid, NULL, (VOID **)&mAbsPtr);
  gBS->LocateProtocol (&gOliveOskProtocolGuid, NULL, (VOID **)&mOsk);
  gBS->LocateProtocol (&gOliveFbDiagProtocolGuid, NULL, (VOID **)&mFbDiag);
  gBS->LocateProtocol (&gOliveTouchDiagProtocolGuid, NULL, (VOID **)&mTouchDiag);

  if (mFbDiag != NULL) {
    mFbDiag->SplashLock    = FALSE;
    mFbDiag->ShellUiActive = FALSE;
    mFbDiag->UiBypassClip  = FALSE;
  }

  mRtcBaseSec  = ReadPm8953RtcSec ();
  mTimerBaseNs = GetTimeInNanoSecond (GetPerformanceCounter ());
  UpdateTelemetry (TRUE);
  ScanVolumes ();

  if (gST->ConIn != NULL) {
    gST->ConIn->Reset (gST->ConIn, FALSE);
  }

  // 1-second periodic timer to refresh Status Bar (Clock + Battery %) and pet WDT
  if (!EFI_ERROR (gBS->CreateEvent (EVT_TIMER, TPL_CALLBACK, NULL, NULL, &StatusTimer))) {
    gBS->SetTimer (StatusTimer, TimerPeriodic, 10000000ULL);
  }

  // Arm 10-second interruptible Auto-Boot countdown if Windows ARM64 / ESP is present!
  if (HasBootableWindowsEsp ()) {
    mAutoBootActive = TRUE;
    mAutoBootSec    = 10;
  }

  RenderScreen ();

  while (TRUE) {
    EventCount = 0;
    if (gST->ConIn != NULL) {
      WaitEvents[EventCount++] = gST->ConIn->WaitForKey;
    }
    if (mAbsPtr != NULL && mAbsPtr->WaitForInput != NULL) {
      WaitEvents[EventCount++] = mAbsPtr->WaitForInput;
    }
    if (StatusTimer != NULL) {
      WaitEvents[EventCount++] = StatusTimer;
    }
    if (EventCount == 0) {
      gBS->Stall (50000);
      continue;
    }

    Status = gBS->WaitForEvent (EventCount, WaitEvents, &Idx);
    if (EFI_ERROR (Status)) continue;

    // 1-second live Status Bar refresh (Clock + Battery % + KPSS WDT pet + 10s Auto-Boot)
    if (StatusTimer != NULL && WaitEvents[Idx] == StatusTimer) {
      mTickCount++;
      RenderStatusBar (FALSE);
      if (mAutoBootActive) {
        if (mAutoBootSec > 1) {
          mAutoBootSec--;
          RenderToastStrip (mOsk != NULL && mOsk->IsVisible (mOsk));
        } else {
          mAutoBootActive = FALSE;
          mAutoBootSec    = 0;
          if (!BootWindowsOrEsp ()) {
            StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Auto-boot failed: Windows EFI not found.");
          }
          RenderScreen ();
        }
      }
      continue;
    }

    // Real Finger Touch Event (NT36525B AbsolutePointer)
    if (mAbsPtr != NULL && WaitEvents[Idx] == mAbsPtr->WaitForInput) {
      EFI_ABSOLUTE_POINTER_STATE St;
      if (!EFI_ERROR (mAbsPtr->GetState (mAbsPtr, &St))) {
        BOOLEAN Down = ((St.ActiveButtons & EFI_ABSP_TouchActive) != 0);
        UINT32  TX   = (UINT32)St.CurrentX;
        UINT32  TY   = (UINT32)St.CurrentY;

        if (Down && !PrevDown) {
          if (mAutoBootActive) {
            mAutoBootActive = FALSE;
            mAutoBootSec    = 0;
            StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Auto-boot cancelled (user activity).");
            RenderToastStrip (mOsk != NULL && mOsk->IsVisible (mOsk));
          }
          // 1. Bottom 3-Button Navigation Bar
          if (TY >= NAV_TOP_Y) {
            if (TX < 240) {
              HandleBackButton ();
              RenderScreen ();
            } else if (TX < 480) {
              mSubPage   = SUB_NONE;
              mActiveTab = TAB_BOOT;
              mFocusCard = 0;
              mListPage  = 0;
              mToastMsg[0] = L'\0';
              RenderScreen ();
            } else {
              if (mOsk != NULL) {
                mOsk->SetVisible (mOsk, !mOsk->IsVisible (mOsk));
              }
              RenderScreen ();
            }
          } else if (mOsk != NULL && mOsk->IsVisible (mOsk) && TY >= 932) {
            mOsk->HandleTouch (mOsk, TX, TY, TRUE);
            if (!mOsk->IsVisible (mOsk)) RenderScreen ();
          } else if (InRect (TX, TY, &mPageBtnRects[0])) {
            if (mListPage > 0) {
              mListPage--;
              mFocusCard = 0;
              RenderScreen ();
            }
          } else if (InRect (TX, TY, &mPageBtnRects[1])) {
            if (mListPage < mMaxListPage) {
              mListPage++;
              mFocusCard = 0;
              RenderScreen ();
            }
          } else {
            BOOLEAN Handled = FALSE;
            UINTN i;

            for (i = 0; i < 4; i++) {
              if (InRect (TX, TY, &mClkBtnRects[i])) {
                if (i == 0)      mClockOffsetS -= 3600;
                else if (i == 1) mClockOffsetS += 3600;
                else if (i == 2) mClockOffsetS -= 60;
                else             mClockOffsetS += 60;
                RenderScreen ();
                Handled = TRUE;
                break;
              }
            }

            if (!Handled) {
              for (i = 0; i < TAB_COUNT; i++) {
                if (InRect (TX, TY, &mTabRects[i])) {
                  mSubPage     = SUB_NONE;
                  mActiveTab   = i;
                  mFocusCard   = 0;
                  mListPage    = 0;
                  mToastMsg[0] = L'\0';
                  if (i == TAB_FILES) {
                    ScanVolumes ();
                    mCurFsIdx = -1;
                  }
                  RenderScreen ();
                  Handled = TRUE;
                  break;
                }
              }
            }

            if (!Handled) {
              for (i = 0; i < mCardCount; i++) {
                if (InRect (TX, TY, &mCardRects[i])) {
                  mFocusCard = i;
                  RenderScreen ();
                  if (mCards[i].ActionId != ACT_NONE) {
                    ExecuteAction (mCards[i].ActionId, mCards[i].Arg);
                    RenderScreen ();
                  }
                  break;
                }
              }
            }
          }
        } else if (!Down && PrevDown) {
          if (mOsk != NULL && mOsk->IsVisible (mOsk)) {
            mOsk->HandleTouch (mOsk, TX, TY, FALSE);
          }
        }
        PrevDown = Down;
      }
      continue;
    }

    // Physical Buttons (VolUp/VolDown/Power) or OSK Keystrokes
    if (gST->ConIn != NULL && WaitEvents[Idx] == gST->ConIn->WaitForKey) {
      if (!EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key))) {
        if (mAutoBootActive) {
          mAutoBootActive = FALSE;
          mAutoBootSec    = 0;
          StrCpyS (mToastMsg, ARRAY_SIZE (mToastMsg), L"Auto-boot cancelled (button pressed).");
          RenderToastStrip (mOsk != NULL && mOsk->IsVisible (mOsk));
        }
        if (mOsk != NULL && mOsk->IsVisible (mOsk) && Key.UnicodeChar >= 0x20 && Key.UnicodeChar <= 0x7E) {
          UINTN L = StrLen (mTypedPreview);
          if (L + 1 < ARRAY_SIZE (mTypedPreview)) {
            mTypedPreview[L]     = Key.UnicodeChar;
            mTypedPreview[L + 1] = L'\0';
          }
          RenderScreen ();
        } else if (mOsk != NULL && mOsk->IsVisible (mOsk) && Key.UnicodeChar == CHAR_BACKSPACE) {
          UINTN L = StrLen (mTypedPreview);
          if (L > 0) mTypedPreview[L - 1] = L'\0';
          RenderScreen ();
        } else if (Key.ScanCode >= SCAN_F1 && Key.ScanCode <= SCAN_F12) {
          UnicodeSPrint (mToastMsg, sizeof (mToastMsg), L"Function Key Pressed: F%u!", (UINT32)(Key.ScanCode - SCAN_F1 + 1));
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_UP && mCardCount > 0) {
          mFocusCard = (mFocusCard == 0) ? (mCardCount - 1) : (mFocusCard - 1);
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_DOWN && mCardCount > 0) {
          mFocusCard = (mFocusCard + 1) % mCardCount;
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_ESC) {
          HandleBackButton ();
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_RIGHT || Key.UnicodeChar == CHAR_TAB) {
          mSubPage     = SUB_NONE;
          mActiveTab   = (mActiveTab + 1) % TAB_COUNT;
          mFocusCard   = 0;
          mListPage    = 0;
          mToastMsg[0] = L'\0';
          if (mActiveTab == TAB_FILES) {
            ScanVolumes ();
            mCurFsIdx = -1;
          }
          RenderScreen ();
        } else if (Key.ScanCode == SCAN_LEFT) {
          mSubPage     = SUB_NONE;
          mActiveTab   = (mActiveTab == 0) ? (TAB_COUNT - 1) : (mActiveTab - 1);
          mFocusCard   = 0;
          mListPage    = 0;
          mToastMsg[0] = L'\0';
          RenderScreen ();
        } else if (Key.UnicodeChar == CHAR_CARRIAGE_RETURN) {
          if (mCardCount > 0 && mCards[mFocusCard].ActionId != ACT_NONE) {
            ExecuteAction (mCards[mFocusCard].ActionId, mCards[mFocusCard].Arg);
            RenderScreen ();
          }
        }
      }
    }
  }

  return EFI_SUCCESS;
}
