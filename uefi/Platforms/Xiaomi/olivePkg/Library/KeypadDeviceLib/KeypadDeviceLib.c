#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/IoLib.h>
#include <Library/KeypadDeviceLib.h>

// Hardware-verified Xiaomi Redmi 8 (olive) buttons:
// - VolUp   : TLMM GPIO 91 active-low (0x0105B004)
// - Power   : PM8953 PON INT_RT_STS bit 0 (SPMI sid=0, ppid=0x08 -> Ch=37)
// - VolDown : PM8953 PON INT_RT_STS bit 1
// - KPSS WDT: 0x0B017004 (pet on every poll tick)
#define TLMM_GPIO91_IN_OUT    (0x01000000ULL + (91ULL * 0x1000ULL) + 0x04ULL)
#define SPMI_CORE_BASE        0x0200F000ULL
#define SPMI_OBSRVR_BASE      0x02C00000ULL
#define SPMI_CHNLn_ADDR(n)    (SPMI_CORE_BASE + 0x800ULL + ((UINT64)(n) * 4ULL))
#define SPMI_OBSRVR_CH(ch)    (SPMI_OBSRVR_BASE + ((UINT64)(ch) * 0x8000ULL))
#define SPMI_CMD_OFF          0x00ULL
#define SPMI_STATUS_OFF       0x08ULL
#define SPMI_RDATA0_OFF       0x18ULL
#define PON_PPID              0x008U
#define PON_INT_RT_STS_REG    0x10U
#define PON_BIT_KPDPWR        (1U << 0)
#define PON_BIT_RESIN         (1U << 1)
#define QCOM_WDT0_RST         0x0B017004ULL

STATIC INT32   mPonChannel    = -1;
STATIC BOOLEAN mPrevVolUp     = FALSE;
STATIC BOOLEAN mPrevVolDown   = FALSE;
STATIC BOOLEAN mPrevPower     = FALSE;
STATIC UINT64  mVolUpHoldNs   = 0;
STATIC BOOLEAN mVolUpLongSent = FALSE;
STATIC UINT64  mPowerHoldNs   = 0;
STATIC BOOLEAN mPowerLongSent = FALSE;

STATIC INT32
SpmiFindChannel (
  IN UINT32 TargetPpid
  )
{
  UINT32 Ch;
  for (Ch = 0; Ch < 256; Ch++) {
    UINT32 Val = MmioRead32 ((UINTN)SPMI_CHNLn_ADDR (Ch));
    if (((Val >> 8) & 0xFFFU) == TargetPpid) {
      return (INT32)Ch;
    }
  }
  return 37;
}

STATIC BOOLEAN
SpmiReadByte (
  IN  INT32 Channel,
  IN  UINT8 RegOffset,
  OUT UINT8 *OutVal
  )
{
  UINTN  Base;
  UINT32 Cmd;
  UINT32 Timeout;

  if (Channel < 0 || OutVal == NULL) {
    return FALSE;
  }
  Base = (UINTN)SPMI_OBSRVR_CH (Channel);
  Cmd  = (1U << 27) | ((UINT32)RegOffset << 4) | 0U;
  MmioWrite32 (Base + SPMI_CMD_OFF, Cmd);

  for (Timeout = 10000; Timeout > 0; Timeout--) {
    UINT32 Sts = MmioRead32 (Base + SPMI_STATUS_OFF);
    if ((Sts & 1U) != 0) {
      if ((Sts & 0x0EU) != 0) {
        return FALSE;
      }
      *OutVal = (UINT8)(MmioRead32 (Base + SPMI_RDATA0_OFF) & 0xFFU);
      return TRUE;
    }
  }
  return FALSE;
}

STATIC VOID
PushKey (
  IN KEYPAD_RETURN_API *KeypadReturnApi,
  IN UINT16            ScanCode,
  IN CHAR16            UnicodeChar
  )
{
  EFI_KEY_DATA KeyData;
  ZeroMem (&KeyData, sizeof (KeyData));
  KeyData.Key.ScanCode    = ScanCode;
  KeyData.Key.UnicodeChar = UnicodeChar;
  KeypadReturnApi->PushEfikeyBufTail (KeypadReturnApi, &KeyData);
}

EFI_STATUS
EFIAPI
KeypadDeviceReset (
  IN KEYPAD_DEVICE_PROTOCOL *This
  )
{
  mPonChannel    = SpmiFindChannel (PON_PPID);
  mPrevVolUp     = FALSE;
  mPrevVolDown   = FALSE;
  mPrevPower     = FALSE;
  mVolUpHoldNs   = 0;
  mVolUpLongSent = FALSE;
  mPowerHoldNs   = 0;
  mPowerLongSent = FALSE;
  return EFI_SUCCESS;
}

EFI_STATUS
KeypadDeviceGetKeys (
  IN KEYPAD_DEVICE_PROTOCOL *This,
  IN KEYPAD_RETURN_API      *KeypadReturnApi,
  IN UINT64                 Delta
  )
{
  BOOLEAN VolUp;
  BOOLEAN VolDown = FALSE;
  BOOLEAN Power   = FALSE;
  UINT8   PonSts  = 0;

  // Pet Qualcomm KPSS watchdog on every keypad poll
  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);

  if (mPonChannel < 0) {
    mPonChannel = SpmiFindChannel (PON_PPID);
  }

  VolUp = ((MmioRead32 ((UINTN)TLMM_GPIO91_IN_OUT) & 1U) == 0);
  if (SpmiReadByte (mPonChannel, PON_INT_RT_STS_REG, &PonSts)) {
    Power   = ((PonSts & PON_BIT_KPDPWR) != 0);
    VolDown = ((PonSts & PON_BIT_RESIN) != 0);
  }

  // VolUp: tap (on release < 1.2s) = SCAN_UP; hold >= 1.2s = exit + Enter (never sends stray SCAN_UP)
  if (VolUp) {
    if (!mPrevVolUp) {
      mVolUpHoldNs   = 0;
      mVolUpLongSent = FALSE;
    } else {
      mVolUpHoldNs += Delta;
      if (!mVolUpLongSent && mVolUpHoldNs >= 1200000000ULL) {
        mVolUpLongSent = TRUE;
        PushKey (KeypadReturnApi, SCAN_NULL, L'e');
        PushKey (KeypadReturnApi, SCAN_NULL, L'x');
        PushKey (KeypadReturnApi, SCAN_NULL, L'i');
        PushKey (KeypadReturnApi, SCAN_NULL, L't');
        PushKey (KeypadReturnApi, SCAN_NULL, CHAR_CARRIAGE_RETURN);
      }
    }
  } else {
    if (mPrevVolUp && !mVolUpLongSent) {
      PushKey (KeypadReturnApi, SCAN_UP, 0);
    }
    mVolUpHoldNs   = 0;
    mVolUpLongSent = FALSE;
  }

  // VolDown: tap = SCAN_DOWN (immediate)
  if (VolDown && !mPrevVolDown) {
    PushKey (KeypadReturnApi, SCAN_DOWN, 0);
  }

  // Power: tap (on release < 0.65s) = Enter; hold >= 0.65s = ESC/Back (NEVER sends Enter first!)
  if (Power) {
    if (!mPrevPower) {
      mPowerHoldNs   = 0;
      mPowerLongSent = FALSE;
    } else {
      mPowerHoldNs += Delta;
      if (!mPowerLongSent && mPowerHoldNs >= 650000000ULL) {
        mPowerLongSent = TRUE;
        PushKey (KeypadReturnApi, SCAN_ESC, 0);
      }
    }
  } else {
    if (mPrevPower && !mPowerLongSent) {
      PushKey (KeypadReturnApi, SCAN_NULL, CHAR_CARRIAGE_RETURN);
    }
    mPowerHoldNs   = 0;
    mPowerLongSent = FALSE;
  }

  mPrevVolUp   = VolUp;
  mPrevVolDown = VolDown;
  mPrevPower   = Power;
  return EFI_SUCCESS;
}
