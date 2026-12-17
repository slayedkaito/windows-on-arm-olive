#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/DebugLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PrintLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Protocol/AbsolutePointer.h>
#include <Protocol/DevicePath.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/SimpleTextIn.h>
#include <OliveProtocols.h>
#include <Protocol/SimpleTextInEx.h>
#include <OliveFont.h>
#include <OliveSmoothFont.h>
#include <OliveProtocols.h>

#define OSK_TOP_Y       932
#define OSK_HEIGHT      476
#define NAV_TOP_Y       1412
#define NAV_HEIGHT      108
#define SCREEN_W        720
#define KEY_QUEUE_CAP   96

typedef struct {
  CONST CHAR16  *Label;
  CONST CHAR16  *ShiftLabel;
  UINT16        ScanCode;
  CHAR16        Char;
  CHAR16        ShiftChar;
  UINT8         Weight;
  UINT8         Style;
} OSK_KEY;

typedef struct {
  UINT32  Left;
  UINT32  Top;
  UINT32  Width;
  UINT32  Height;
  UINT8   Row;
  UINT8   Col;
} OSK_KEY_RECT;

typedef struct {
  CONST CHAR16  *Label;
  CONST CHAR16  *Cmd;
  BOOLEAN       IsPink;
} SHELL_CHIP;

STATIC CONST SHELL_CHIP mShellChips[10] = {
  { L"map -r",   L"map -r",   FALSE },
  { L"fs0:",     L"fs0:",     FALSE },
  { L"ls",       L"ls",       FALSE },
  { L"cls",      L"cls",      TRUE  },
  { L"exit",     L"exit",     TRUE  },
  { L"memmap",   L"memmap",   FALSE },
  { L"drivers",  L"drivers",  FALSE },
  { L"acpiview", L"acpiview", FALSE },
  { L"ver",      L"ver",      FALSE },
  { L"help",     L"help",     TRUE  }
};

// 6 full rows: F1-F12 + Numbers + QWERTY + ASDF + ZXCV + Space/Arrows
STATIC CONST OSK_KEY mRow0[] = {
  { L"ESC", L"ESC", SCAN_ESC, 0, 0, 12, 2 },
  { L"F1",  L"F1",  SCAN_F1,  0, 0, 10, 1 },
  { L"F2",  L"F2",  SCAN_F2,  0, 0, 10, 1 },
  { L"F3",  L"F3",  SCAN_F3,  0, 0, 10, 1 },
  { L"F4",  L"F4",  SCAN_F4,  0, 0, 10, 1 },
  { L"F5",  L"F5",  SCAN_F5,  0, 0, 10, 1 },
  { L"F6",  L"F6",  SCAN_F6,  0, 0, 10, 1 },
  { L"F7",  L"F7",  SCAN_F7,  0, 0, 10, 1 },
  { L"F8",  L"F8",  SCAN_F8,  0, 0, 10, 1 },
  { L"F9",  L"F9",  SCAN_F9,  0, 0, 10, 1 },
  { L"F10", L"F10", SCAN_F10, 0, 0, 11, 1 },
  { L"F11", L"F11", SCAN_F11, 0, 0, 11, 1 },
  { L"F12", L"F12", SCAN_F12, 0, 0, 11, 1 }
};

STATIC CONST OSK_KEY mRow1[] = {
  { L"1", L"!", 0, L'1', L'!', 10, 0 },
  { L"2", L"@", 0, L'2', L'@', 10, 0 },
  { L"3", L"#", 0, L'3', L'#', 10, 0 },
  { L"4", L"$", 0, L'4', L'$', 10, 0 },
  { L"5", L"%", 0, L'5', L'%', 10, 0 },
  { L"6", L"^", 0, L'6', L'^', 10, 0 },
  { L"7", L"&", 0, L'7', L'&', 10, 0 },
  { L"8", L"*", 0, L'8', L'*', 10, 0 },
  { L"9", L"(", 0, L'9', L'(', 10, 0 },
  { L"0", L")", 0, L'0', L')', 10, 0 },
  { L"-", L"_", 0, L'-', L'_', 10, 0 },
  { L"=", L"+", 0, L'=', L'+', 10, 0 },
  { L"BS",L"BS",0, CHAR_BACKSPACE, CHAR_BACKSPACE, 15, 2 }
};

STATIC CONST OSK_KEY mRow2[] = {
  { L"TB", L"TB", 0, CHAR_TAB, CHAR_TAB, 12, 2 },
  { L"q",  L"Q",  0, L'q', L'Q', 10, 0 },
  { L"w",  L"W",  0, L'w', L'W', 10, 0 },
  { L"e",  L"E",  0, L'e', L'E', 10, 0 },
  { L"r",  L"R",  0, L'r', L'R', 10, 0 },
  { L"t",  L"T",  0, L't', L'T', 10, 0 },
  { L"y",  L"Y",  0, L'y', L'Y', 10, 0 },
  { L"u",  L"U",  0, L'u', L'U', 10, 0 },
  { L"i",  L"I",  0, L'i', L'I', 10, 0 },
  { L"o",  L"O",  0, L'o', L'O', 10, 0 },
  { L"p",  L"P",  0, L'p', L'P', 10, 0 },
  { L"[",  L"{",  0, L'[', L'{', 10, 0 },
  { L"]",  L"}",  0, L']', L'}', 10, 0 }
};

STATIC CONST OSK_KEY mRow3[] = {
  { L"SHF", L"SHF", 0xFF01, 0, 0, 15, 2 },
  { L"a",   L"A",   0, L'a', L'A', 10, 0 },
  { L"s",   L"S",   0, L's', L'S', 10, 0 },
  { L"d",   L"D",   0, L'd', L'D', 10, 0 },
  { L"f",   L"F",   0, L'f', L'F', 10, 0 },
  { L"g",   L"G",   0, L'g', L'G', 10, 0 },
  { L"h",   L"H",   0, L'h', L'H', 10, 0 },
  { L"j",   L"J",   0, L'j', L'J', 10, 0 },
  { L"k",   L"K",   0, L'k', L'K', 10, 0 },
  { L"l",   L"L",   0, L'l', L'L', 10, 0 },
  { L":",   L";",   0, L':', L';', 10, 0 },
  { L"ENT", L"ENT", 0, CHAR_CARRIAGE_RETURN, CHAR_CARRIAGE_RETURN, 20, 1 }
};

STATIC CONST OSK_KEY mRow4[] = {
  { L"\\",  L"|",   0, L'\\', L'|', 11, 0 },
  { L"z",   L"Z",   0, L'z', L'Z', 10, 0 },
  { L"x",   L"X",   0, L'x', L'X', 10, 0 },
  { L"c",   L"C",   0, L'c', L'C', 10, 0 },
  { L"v",   L"V",   0, L'v', L'V', 10, 0 },
  { L"b",   L"B",   0, L'b', L'B', 10, 0 },
  { L"n",   L"N",   0, L'n', L'N', 10, 0 },
  { L"m",   L"M",   0, L'm', L'M', 10, 0 },
  { L",",   L"<",   0, L',', L'<', 10, 0 },
  { L".",   L">",   0, L'.', L'>', 10, 0 },
  { L"/",   L"?",   0, L'/', L'?', 10, 0 },
  { L"UP",  L"UP",  SCAN_UP, 0, 0, 11, 1 },
  { L"HD",  L"HD",  0xFF02,  0, 0, 13, 2 }
};

STATIC CONST OSK_KEY mRow5[] = {
  { L"HM",    L"HM",    SCAN_HOME,  0, 0, 14, 2 },
  { L"END",   L"END",   SCAN_END,   0, 0, 14, 2 },
  { L"SPACE", L"SPACE", 0, L' ', L' ', 54, 0 },
  { L"LT",    L"LT",    SCAN_LEFT,  0, 0, 14, 1 },
  { L"DN",    L"DN",    SCAN_DOWN,  0, 0, 14, 1 },
  { L"RT",    L"RT",    SCAN_RIGHT, 0, 0, 14, 1 }
};

STATIC CONST OSK_KEY *mRows[6]    = { mRow0, mRow1, mRow2, mRow3, mRow4, mRow5 };
STATIC CONST UINTN    mRowLens[6] = {
  ARRAY_SIZE (mRow0), ARRAY_SIZE (mRow1), ARRAY_SIZE (mRow2),
  ARRAY_SIZE (mRow3), ARRAY_SIZE (mRow4), ARRAY_SIZE (mRow5)
};

// Light Theme + Pink & Mint Green Palette (GOP BLT Pixel: B, G, R, Res)
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BG_PEARL    = { 0xFB, 0xF8, 0xF6, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_STATUS_BG   = { 0xF6, 0xEE, 0xFA, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_OSK_BG      = { 0xF5, 0xEE, 0xFC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_KEY_WHITE   = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_KEY_MINT    = { 0xE5, 0xFA, 0xD1, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_KEY_PINK    = { 0xF3, 0xE7, 0xFC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_PINK_SOLID  = { 0x99, 0x48, 0xEC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_GREEN_SOLID = { 0x81, 0xB9, 0x10, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_BORDER      = { 0xE0, 0xD5, 0xEC, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_DARK   = { 0x3B, 0x29, 0x1E, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_SUBTEXT     = { 0x8B, 0x74, 0x64, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_GREEN  = { 0x46, 0x6B, 0x06, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_PINK   = { 0x5D, 0x18, 0x9D, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TEXT_WHITE  = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_NAV_BG      = { 0xFF, 0xFF, 0xFF, 0xFF };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL C_TERM_BLACK  = { 0x00, 0x00, 0x00, 0xFF };

STATIC EFI_SIMPLE_TEXT_INPUT_PROTOCOL     mTextIn;
STATIC EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL  mTextInEx;
STATIC OLIVE_OSK_PROTOCOL                 mOskProto;

STATIC EFI_KEY_DATA   mQueue[KEY_QUEUE_CAP];
STATIC UINTN          mQHead = 0;
STATIC UINTN          mQTail = 0;

STATIC BOOLEAN        mVisible     = FALSE;
STATIC BOOLEAN        mShellMode   = FALSE;
STATIC BOOLEAN        mShiftOn     = FALSE;
STATIC BOOLEAN        mPrevDown    = FALSE;
STATIC INTN           mFlashIdx    = -1;
STATIC CHAR16         mLastLabel[24] = L"Ready";

STATIC OSK_KEY_RECT   mRects[80];
STATIC UINTN          mRectCount = 0;
STATIC EFI_EVENT      mShellTimer = NULL;

typedef struct {
  VENDOR_DEVICE_PATH        Vendor;
  EFI_DEVICE_PATH_PROTOCOL  End;
} OSK_DEVICE_PATH;

STATIC OSK_DEVICE_PATH mOskDevPath = {
  {
    { HARDWARE_DEVICE_PATH, HW_VENDOR_DP, { (UINT8)sizeof (VENDOR_DEVICE_PATH), 0 } },
    { 0x99112233, 0x0012, 0x4012, { 0x80, 0x12, 0xAA, 0xBB, 0xCC, 0xDD, 0x01, 0x12 } }
  },
  { END_DEVICE_PATH_TYPE, END_ENTIRE_DEVICE_PATH_SUBTYPE, { (UINT8)sizeof (EFI_DEVICE_PATH_PROTOCOL), 0 } }
};

STATIC OLIVE_FB_DIAG_PROTOCOL *
GetFbDiag (
  VOID
  )
{
  OLIVE_FB_DIAG_PROTOCOL *Diag = NULL;
  gBS->LocateProtocol (&gOliveFbDiagProtocolGuid, NULL, (VOID **)&Diag);
  return Diag;
}

STATIC VOID
PushKeyData (
  IN UINT16  ScanCode,
  IN CHAR16  UnicodeChar
  )
{
  UINTN Next = (mQTail + 1) % KEY_QUEUE_CAP;
  if (Next == mQHead) {
    return;
  }
  ZeroMem (&mQueue[mQTail], sizeof (EFI_KEY_DATA));
  mQueue[mQTail].Key.ScanCode    = ScanCode;
  mQueue[mQTail].Key.UnicodeChar = UnicodeChar;
  mQTail = Next;
  if (mTextIn.WaitForKey != NULL) {
    gBS->SignalEvent (mTextIn.WaitForKey);
  }
  if (mTextInEx.WaitForKeyEx != NULL) {
    gBS->SignalEvent (mTextInEx.WaitForKeyEx);
  }
}

STATIC VOID
PushCommandString (
  IN CONST CHAR16  *Cmd
  )
{
  while (Cmd != NULL && *Cmd != L'\0') {
    PushKeyData (0, *Cmd);
    Cmd++;
  }
  PushKeyData (0, CHAR_CARRIAGE_RETURN);
}

STATIC VOID
OskFillRect (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Px = *Col;
  Gop->Blt (Gop, &Px, EfiBltVideoFill, 0, 0, X, Y, W, H, 0);
}

STATIC VOID
OskBorderRect (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               X,
  IN UINT32                               Y,
  IN UINT32                               W,
  IN UINT32                               H,
  IN UINT32                               T,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Col
  )
{
  OskFillRect (Gop, X, Y, W, T, Col);
  OskFillRect (Gop, X, Y + H - T, W, T, Col);
  OskFillRect (Gop, X, Y, T, H, Col);
  OskFillRect (Gop, X + W - T, Y, T, H, Col);
}

STATIC UINT32
OskMeasureText (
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
OskDrawText (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               X0,
  IN UINT32                               Y0,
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
  UINT32       CurX    = X0;
  UINTN        Len, i;
  UINT32       r, c;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL RowBuf[52 * 44];

  (VOID)Bold;
  if (Gop == NULL || Text == NULL) return;
  Len = StrLen (Text);
  for (i = 0; i < Len; i++) {
    UINT16 Ch   = Text[i];
    UINTN  Idx  = (Ch >= 0x20 && Ch <= 0x7E) ? (UINTN)(Ch - 0x20) : 0;
    UINT32 Adv  = WArr[Idx];
    UINT32 WPad = (Adv + 2U) & ~1U;
    UINT32 Off  = OffArr[Idx];
    UINT32 Bpr  = WPad / 2U;

    if (CurX + WPad > SCREEN_W) break;
    for (r = 0; r < CellH; r++) {
      CONST UINT8 *SrcRow = &Data[Off + r * Bpr];
      for (c = 0; c < WPad; c += 2) {
        UINT8 Byte = SrcRow[c >> 1];
        UINT32 a0 = (Byte >> 4) & 0x0FU;
        UINT32 a1 = Byte & 0x0FU;
        UINT32 inv0 = 15U - a0;
        UINT32 inv1 = 15U - a1;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P0 = &RowBuf[r * WPad + c];
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *P1 = &RowBuf[r * WPad + c + 1];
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
    Gop->Blt (Gop, RowBuf, EfiBltBufferToVideo, 0, 0, CurX, Y0, WPad, CellH, WPad * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL));
    CurX += Adv;
  }
}

STATIC VOID
OskDrawTextCentered (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL         *Gop,
  IN UINT32                               Rx,
  IN UINT32                               Ry,
  IN UINT32                               Rw,
  IN UINT32                               Rh,
  IN UINT32                               Scale,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fg,
  IN CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bg,
  IN CONST CHAR16                         *Text
  )
{
  UINT32 Tw = OskMeasureText (Scale, Text);
  UINT32 Th = (Scale >= 3) ? FONT_LG_H : ((Scale == 2) ? FONT_MD_H : FONT_SM_H);
  UINT32 X0 = (Rw > Tw) ? (Rx + (Rw - Tw) / 2) : (Rx + 2);
  UINT32 Y0 = (Rh > Th) ? (Ry + (Rh - Th) / 2) : (Ry + 2);
  OskDrawText (Gop, X0, Y0, Scale, (Scale >= 2), Fg, Bg, Text);
}

STATIC VOID
BuildKeyLayout (
  VOID
  )
{
  UINTN  r, c;
  UINT32 RowH = 74;
  UINT32 Gap  = 4;

  mRectCount = 0;
  for (r = 0; r < 6; r++) {
    UINT32 TotalW = 0;
    UINT32 UsableW;
    UINT32 CurX = 8;
    UINT32 Y = OSK_TOP_Y + 8 + (UINT32)r * (RowH + 4);

    for (c = 0; c < mRowLens[r]; c++) {
      TotalW += mRows[r][c].Weight;
    }
    UsableW = SCREEN_W - 16 - (UINT32)(mRowLens[r] - 1) * Gap;
    for (c = 0; c < mRowLens[r]; c++) {
      UINT32 Kw = (c == mRowLens[r] - 1) ? (SCREEN_W - 8 - CurX) : ((UsableW * mRows[r][c].Weight) / TotalW);
      if (mRectCount < ARRAY_SIZE (mRects)) {
        mRects[mRectCount].Left   = CurX;
        mRects[mRectCount].Top    = Y;
        mRects[mRectCount].Width  = Kw;
        mRects[mRectCount].Height = RowH;
        mRects[mRectCount].Row    = (UINT8)r;
        mRects[mRectCount].Col    = (UINT8)c;
        mRectCount++;
      }
      CurX += Kw + Gap;
    }
  }
}

STATIC VOID
DrawShellStatusStrip (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop
  )
{
  CHAR16 Line[96];
  UnicodeSPrint (Line, sizeof (Line), L"AmiaXf Shell UI  |  Last: %s  |  Tap Quick Cmds, QWERTY, or O Exit", mLastLabel);
  OskFillRect   (Gop, 18, 874, SCREEN_W - 36, 46, &C_KEY_MINT);
  OskBorderRect (Gop, 18, 874, SCREEN_W - 36, 46, 1, &C_GREEN_SOLID);
  OskDrawText   (Gop, 32, 888, 1, TRUE, &C_TEXT_GREEN, &C_KEY_MINT, Line);
}

STATIC VOID
DrawShellFrameChrome (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop
  )
{
  UINTN i;

  // 1. Soft pearl light background outside terminal viewport
  OskFillRect (Gop, 0, 0, SCREEN_W, 158, &C_BG_PEARL);
  OskFillRect (Gop, 0, 158, 18, 570, &C_BG_PEARL);
  OskFillRect (Gop, SCREEN_W - 18, 158, 18, 570, &C_BG_PEARL);
  OskFillRect (Gop, 0, 728, SCREEN_W, NAV_TOP_Y - 728, &C_BG_PEARL);

  // 2. Notch-safe Top Status Strip (Y = 0..56)
  OskFillRect (Gop, 0, 0, SCREEN_W, 56, &C_STATUS_BG);
  OskFillRect (Gop, 0, 55, SCREEN_W, 1, &C_BORDER);
  OskDrawText (Gop, 24, 14, 2, TRUE, &C_TEXT_PINK, &C_STATUS_BG, L"SHELL");
  OskFillRect (Gop, 540, 14, 154, 28, &C_KEY_MINT);
  OskBorderRect (Gop, 540, 14, 154, 28, 1, &C_GREEN_SOLID);
  OskDrawTextCentered (Gop, 540, 14, 154, 28, 1, &C_TEXT_GREEN, &C_KEY_MINT, L"80x25 RO SAFE");

  // 3. Modern AmiaXf Shell Header Card (Y = 64..148)
  OskFillRect   (Gop, 18, 64, SCREEN_W - 36, 84, &C_KEY_WHITE);
  OskBorderRect (Gop, 18, 64, SCREEN_W - 36, 84, 2, &C_BORDER);
  OskFillRect   (Gop, 18, 64, 10, 42, &C_PINK_SOLID);
  OskFillRect   (Gop, 18, 106, 10, 42, &C_GREEN_SOLID);
  OskDrawText   (Gop, 42, 74, 2, TRUE, &C_TEXT_DARK, &C_KEY_WHITE, L"AmiaXf UEFI Shell");
  OskDrawText   (Gop, 42, 118, 1, FALSE, &C_SUBTEXT, &C_KEY_WHITE, L"Xiaomi Redmi 8 (olive)  |  Framed Terminal + Touch Keyboard");

  // 4. Framed Black Terminal Window (Y = 158..728, interior Y = 176..716)
  OskFillRect   (Gop, 18, 158, SCREEN_W - 36, 570, &C_TERM_BLACK);
  OskBorderRect (Gop, 18, 158, SCREEN_W - 36, 570, 3, &C_GREEN_SOLID);
  OskFillRect   (Gop, 18, 158, SCREEN_W - 36, 10, &C_PINK_SOLID);

  // 5. 10 One-Tap Quick Command Chips (2 rows x 5 chips at Y = 740..862)
  for (i = 0; i < 10; i++) {
    UINT32 Row = (UINT32)(i / 5);
    UINT32 Col = (UINT32)(i % 5);
    UINT32 CW  = 130;
    UINT32 Gap = 8;
    UINT32 CX  = 18 + Col * (CW + Gap);
    UINT32 CY  = 740 + Row * 64;
    CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg  = mShellChips[i].IsPink ? &C_KEY_PINK  : &C_KEY_WHITE;
    CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Fg  = mShellChips[i].IsPink ? &C_TEXT_PINK : &C_TEXT_DARK;
    CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bdr = mShellChips[i].IsPink ? &C_PINK_SOLID : &C_GREEN_SOLID;

    OskFillRect   (Gop, CX, CY, CW, 54, Bg);
    OskBorderRect (Gop, CX, CY, CW, 54, 2, Bdr);
    OskDrawTextCentered (Gop, CX, CY, CW, 54, (StrLen (mShellChips[i].Label) <= 5) ? 2 : 1, Fg, Bg, mShellChips[i].Label);
  }

  // 6. Live Shell Status Strip
  DrawShellStatusStrip (Gop);
}

STATIC VOID
DrawShellNavBar (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop
  )
{
  OskFillRect (Gop, 0, NAV_TOP_Y, SCREEN_W, NAV_HEIGHT, &C_NAV_BG);
  OskFillRect (Gop, 0, NAV_TOP_Y, SCREEN_W, 2, &C_BORDER);

  OskFillRect   (Gop, 18,  NAV_TOP_Y + 18, 214, 72, &C_KEY_PINK);
  OskBorderRect (Gop, 18,  NAV_TOP_Y + 18, 214, 72, 2, &C_PINK_SOLID);
  OskDrawTextCentered (Gop, 18,  NAV_TOP_Y + 18, 214, 72, 2, &C_TEXT_PINK, &C_KEY_PINK, L"< Back");

  OskFillRect (Gop, 253, NAV_TOP_Y + 18, 214, 72, &C_PINK_SOLID);
  OskDrawTextCentered (Gop, 253, NAV_TOP_Y + 18, 214, 72, 2, &C_TEXT_WHITE, &C_PINK_SOLID, mShellMode ? L"O Exit" : L"O Home");

  OskFillRect (Gop, 488, NAV_TOP_Y + 18, 214, 72, &C_GREEN_SOLID);
  OskDrawTextCentered (Gop, 488, NAV_TOP_Y + 18, 214, 72, 2, &C_TEXT_WHITE, &C_GREEN_SOLID, mVisible ? L"Hide KB" : L"QWERTY");
}

STATIC VOID
EFIAPI
OskDraw (
  IN OLIVE_OSK_PROTOCOL  *This
  )
{
  EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop  = NULL;
  OLIVE_FB_DIAG_PROTOCOL        *Diag = GetFbDiag ();
  UINTN                         i;

  if (EFI_ERROR (gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop)) || Gop == NULL) {
    return;
  }

  if (mRectCount == 0) {
    BuildKeyLayout ();
  }

  if (Diag != NULL) Diag->UiBypassClip = TRUE;

  if (mVisible) {
    OskFillRect (Gop, 0, OSK_TOP_Y, SCREEN_W, OSK_HEIGHT, &C_OSK_BG);
    OskFillRect (Gop, 0, OSK_TOP_Y, SCREEN_W, 3, &C_PINK_SOLID);

    for (i = 0; i < mRectCount; i++) {
      CONST OSK_KEY_RECT *R = &mRects[i];
      CONST OSK_KEY      *K = &mRows[R->Row][R->Col];
      CONST CHAR16       *Lbl = mShiftOn ? K->ShiftLabel : K->Label;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Bg = &C_KEY_WHITE;
      CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Fg = &C_TEXT_DARK;
      UINT32 Scale = (StrLen (Lbl) <= 2) ? 2 : 1;

      if ((INTN)i == mFlashIdx) {
        Bg = &C_PINK_SOLID;
        Fg = &C_TEXT_WHITE;
      } else if (K->ScanCode == 0xFF01 && mShiftOn) {
        Bg = &C_PINK_SOLID;
        Fg = &C_TEXT_WHITE;
      } else if (K->Style == 1) {
        Bg = (K->Char == CHAR_CARRIAGE_RETURN) ? &C_GREEN_SOLID : &C_KEY_MINT;
        Fg = (K->Char == CHAR_CARRIAGE_RETURN) ? &C_TEXT_WHITE  : &C_TEXT_GREEN;
      } else if (K->Style == 2) {
        Bg = &C_KEY_PINK;
        Fg = &C_TEXT_PINK;
      }

      OskFillRect (Gop, R->Left, R->Top, R->Width, R->Height, &C_BORDER);
      OskFillRect (Gop, R->Left + 1, R->Top + 1, R->Width - 2, R->Height - 2, Bg);
      OskDrawTextCentered (Gop, R->Left, R->Top, R->Width, R->Height, Scale, Fg, Bg, Lbl);
    }
  } else if (mShellMode) {
    // Clean pearl placeholder when KB is toggled hidden in Shell
    OskFillRect (Gop, 0, OSK_TOP_Y, SCREEN_W, OSK_HEIGHT, &C_BG_PEARL);
    OskFillRect   (Gop, 18, OSK_TOP_Y + 180, SCREEN_W - 36, 90, &C_KEY_WHITE);
    OskBorderRect (Gop, 18, OSK_TOP_Y + 180, SCREEN_W - 36, 90, 2, &C_BORDER);
    OskDrawTextCentered (Gop, 18, OSK_TOP_Y + 180, SCREEN_W - 36, 90, 2, &C_SUBTEXT, &C_KEY_WHITE, L"Tap QWERTY below to open Keyboard");
  }

  if (mShellMode) {
    DrawShellStatusStrip (Gop);
    DrawShellNavBar (Gop);
  }

  if (Diag != NULL) Diag->UiBypassClip = FALSE;
}

STATIC VOID
EFIAPI
OskSetVisible (
  IN OLIVE_OSK_PROTOCOL  *This,
  IN BOOLEAN             Visible
  )
{
  mVisible  = Visible;
  mFlashIdx = -1;
  if (mVisible || mShellMode) {
    OskDraw (This);
  }
}

STATIC BOOLEAN
EFIAPI
OskIsVisible (
  IN OLIVE_OSK_PROTOCOL  *This
  )
{
  return mVisible;
}

STATIC CONST CHAR16 *
EFIAPI
OskGetLastKeyLabel (
  IN OLIVE_OSK_PROTOCOL  *This
  )
{
  return mLastLabel;
}

STATIC BOOLEAN
EFIAPI
OskHandleTouch (
  IN OLIVE_OSK_PROTOCOL  *This,
  IN UINT32              X,
  IN UINT32              Y,
  IN BOOLEAN             Down
  )
{
  UINTN i;

  if (!Down) {
    if (mFlashIdx >= 0) {
      mFlashIdx = -1;
      if (mVisible) {
        OskDraw (This);
      }
    }
    return FALSE;
  }

  // 1. Handle 3-Button Nav Bar in Shell mode
  if (mShellMode && Y >= NAV_TOP_Y) {
    if (X < 240) {
      PushKeyData (SCAN_ESC, 0);
      StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"ESC");
      OskDraw (This);
    } else if (X < 480) {
      PushCommandString (L"exit");
      StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"EXIT");
      OskDraw (This);
    } else {
      mVisible = !mVisible;
      StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mVisible ? L"KB OPEN" : L"KB HIDDEN");
      OskDraw (This);
    }
    return TRUE;
  }

  // 2. Handle 10 One-Tap Quick Command Chips in Shell mode (Y = 740..862)
  if (mShellMode && Y >= 740 && Y < 862) {
    UINT32 Row = (Y < 800) ? 0 : 1;
    for (i = 0; i < 5; i++) {
      UINT32 CX = 18 + (UINT32)i * 138;
      if (X >= CX && X < CX + 130) {
        UINTN Idx = (UINTN)Row * 5 + i;
        PushCommandString (mShellChips[Idx].Cmd);
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mShellChips[Idx].Label);
        OskDraw (This);
        return TRUE;
      }
    }
    return TRUE;
  }

  if (!mVisible || Y < OSK_TOP_Y || Y >= NAV_TOP_Y) {
    return FALSE;
  }

  if (mRectCount == 0) {
    BuildKeyLayout ();
  }

  for (i = 0; i < mRectCount; i++) {
    CONST OSK_KEY_RECT *R = &mRects[i];
    if (X >= R->Left && X < R->Left + R->Width && Y >= R->Top && Y < R->Top + R->Height) {
      CONST OSK_KEY *K = &mRows[R->Row][R->Col];
      mFlashIdx = (INTN)i;
      if (K->ScanCode == 0xFF01) {
        mShiftOn = !mShiftOn;
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mShiftOn ? L"SHIFT ON" : L"SHIFT OFF");
      } else if (K->ScanCode == 0xFF02) {
        mVisible  = FALSE;
        mFlashIdx = -1;
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"HIDE KB");
        if (mShellMode) OskDraw (This);
        return TRUE;
      } else {
        CHAR16 Ch = mShiftOn ? K->ShiftChar : K->Char;
        PushKeyData (K->ScanCode, Ch);
        StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), mShiftOn ? K->ShiftLabel : K->Label);
      }
      OskDraw (This);
      return TRUE;
    }
  }
  return TRUE;
}

STATIC VOID
EFIAPI
OskShellPollTimer (
  IN EFI_EVENT  Event,
  IN VOID       *Context
  )
{
  EFI_ABSOLUTE_POINTER_PROTOCOL  *AbsPtr = NULL;
  EFI_ABSOLUTE_POINTER_STATE     State;

  if (!mShellMode) {
    return;
  }
  if (EFI_ERROR (gBS->LocateProtocol (&gEfiAbsolutePointerProtocolGuid, NULL, (VOID **)&AbsPtr)) || AbsPtr == NULL) {
    return;
  }
  if (!EFI_ERROR (AbsPtr->GetState (AbsPtr, &State))) {
    BOOLEAN Down = ((State.ActiveButtons & EFI_ABSP_TouchActive) != 0);
    if (Down && !mPrevDown) {
      OskHandleTouch (&mOskProto, (UINT32)State.CurrentX, (UINT32)State.CurrentY, TRUE);
    } else if (!Down && mPrevDown) {
      OskHandleTouch (&mOskProto, (UINT32)State.CurrentX, (UINT32)State.CurrentY, FALSE);
    }
    mPrevDown = Down;
  }
}

STATIC VOID
EFIAPI
OskSetShellMode (
  IN OLIVE_OSK_PROTOCOL  *This,
  IN BOOLEAN             ShellMode
  )
{
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop  = NULL;
  OLIVE_FB_DIAG_PROTOCOL       *Diag = GetFbDiag ();

  mShellMode = ShellMode;
  mPrevDown  = FALSE;
  if (mShellMode) {
    StrCpyS (mLastLabel, ARRAY_SIZE (mLastLabel), L"Shell Ready");
    if (!EFI_ERROR (gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop)) && Gop != NULL) {
      if (Diag != NULL) Diag->UiBypassClip = TRUE;
      DrawShellFrameChrome (Gop);
      if (Diag != NULL) Diag->UiBypassClip = FALSE;
    }
    OskDraw (This);
    if (mShellTimer == NULL) {
      if (!EFI_ERROR (gBS->CreateEvent (EVT_TIMER | EVT_NOTIFY_SIGNAL, TPL_CALLBACK, OskShellPollTimer, NULL, &mShellTimer))) {
        gBS->SetTimer (mShellTimer, TimerPeriodic, 250000ULL); // 25ms
      }
    }
  } else if (mShellTimer != NULL) {
    gBS->SetTimer (mShellTimer, TimerCancel, 0);
    gBS->CloseEvent (mShellTimer);
    mShellTimer = NULL;
  }
}

STATIC EFI_STATUS EFIAPI OskInReset (IN EFI_SIMPLE_TEXT_INPUT_PROTOCOL *This, IN BOOLEAN Ext) {
  mQHead = mQTail = 0;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInReadKey (IN EFI_SIMPLE_TEXT_INPUT_PROTOCOL *This, OUT EFI_INPUT_KEY *Key) {
  if (Key == NULL) return EFI_INVALID_PARAMETER;
  if (mQHead == mQTail) return EFI_NOT_READY;
  *Key = mQueue[mQHead].Key;
  mQHead = (mQHead + 1) % KEY_QUEUE_CAP;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExReset (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN BOOLEAN Ext) {
  mQHead = mQTail = 0;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExReadKey (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, OUT EFI_KEY_DATA *KeyData) {
  if (KeyData == NULL) return EFI_INVALID_PARAMETER;
  if (mQHead == mQTail) return EFI_NOT_READY;
  *KeyData = mQueue[mQHead];
  mQHead = (mQHead + 1) % KEY_QUEUE_CAP;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExSetState (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN EFI_KEY_TOGGLE_STATE *State) {
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExRegNotify (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN EFI_KEY_DATA *KeyData, IN EFI_KEY_NOTIFY_FUNCTION Fn, OUT VOID **Handle) {
  if (Handle) *Handle = NULL;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI OskInExUnregNotify (IN EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *This, IN VOID *Handle) {
  return EFI_SUCCESS;
}

STATIC VOID EFIAPI OskWaitForKey (IN EFI_EVENT Event, IN VOID *Context) {
  if (mQHead != mQTail) {
    gBS->SignalEvent (Event);
  }
}

EFI_STATUS
EFIAPI
OliveOskInitialize (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  BuildKeyLayout ();

  mTextIn.Reset         = OskInReset;
  mTextIn.ReadKeyStroke = OskInReadKey;
  gBS->CreateEvent (EVT_NOTIFY_WAIT, TPL_NOTIFY, OskWaitForKey, NULL, &mTextIn.WaitForKey);

  mTextInEx.Reset               = OskInExReset;
  mTextInEx.ReadKeyStrokeEx     = OskInExReadKey;
  mTextInEx.SetState            = OskInExSetState;
  mTextInEx.RegisterKeyNotify   = OskInExRegNotify;
  mTextInEx.UnregisterKeyNotify = OskInExUnregNotify;
  gBS->CreateEvent (EVT_NOTIFY_WAIT, TPL_NOTIFY, OskWaitForKey, NULL, &mTextInEx.WaitForKeyEx);

  mOskProto.SetVisible      = OskSetVisible;
  mOskProto.IsVisible       = OskIsVisible;
  mOskProto.SetShellMode    = OskSetShellMode;
  mOskProto.Draw            = OskDraw;
  mOskProto.HandleTouch     = OskHandleTouch;
  mOskProto.GetLastKeyLabel = OskGetLastKeyLabel;

  return gBS->InstallMultipleProtocolInterfaces (
                &ImageHandle,
                &gEfiDevicePathProtocolGuid,
                &mOskDevPath,
                &gEfiSimpleTextInProtocolGuid,
                &mTextIn,
                &gEfiSimpleTextInputExProtocolGuid,
                &mTextInEx,
                &gOliveOskProtocolGuid,
                &mOskProto,
                NULL
                );
}
