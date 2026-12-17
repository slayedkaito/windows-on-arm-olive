#include <stdint.h>
#include <stddef.h>

typedef int32_t   BOOL;
typedef uint8_t   BYTE;
typedef uint16_t  WORD;
typedef uint16_t  WCHAR;
typedef uint32_t  DWORD;
typedef uint32_t  UINT;
typedef int32_t   LONG;
typedef uint64_t  ULONG_PTR;
typedef void     *HANDLE;
typedef void     *HWND;

#define NULL                  ((void *)0)
#define TRUE                  1
#define FALSE                 0
#define INVALID_HANDLE        ((HANDLE)(intptr_t)-1)

#define GENERIC_READ          0x80000000U
#define GENERIC_WRITE         0x40000000U
#define FILE_SHARE_RW         0x00000003U
#define CREATE_ALWAYS         2U
#define OPEN_EXISTING         3U
#define ERROR_ALREADY_EXISTS  183U

#define SM_CXSCREEN           0
#define SM_CYSCREEN           1

// Mouse fallback constants
#define INPUT_MOUSE           0U
#define MOUSEEVENTF_MOVE      0x0001U
#define MOUSEEVENTF_LEFTDOWN  0x0002U
#define MOUSEEVENTF_LEFTUP    0x0004U
#define MOUSEEVENTF_ABSOLUTE  0x8000U

// Native Windows 10/11 Touch Injection constants (winuser.h)
#define TOUCH_FEEDBACK_DEFAULT    0x1U
#define PT_TOUCH                  2U
#define POINTER_FLAG_INRANGE      0x00000002U
#define POINTER_FLAG_INCONTACT    0x00000004U
#define POINTER_FLAG_DOWN         0x00010000U
#define POINTER_FLAG_UPDATE       0x00020000U
#define POINTER_FLAG_UP           0x00040000U
#define TOUCH_FLAG_NONE           0x00000000U
#define TOUCH_MASK_CONTACTAREA    0x00000001U
#define TOUCH_MASK_ORIENTATION    0x00000002U
#define TOUCH_MASK_PRESSURE       0x00000004U

#define OLIVE_MT_MAGIC  0x4F4D5432U
#define OLIVE_MAX_PTS   5U
#define MAX_SLOTS       10U

typedef struct { LONG x, y; } POINT;
typedef struct { LONG left, top, right, bottom; } RECT;

typedef struct {
  LONG      dx;
  LONG      dy;
  DWORD     mouseData;
  DWORD     dwFlags;
  DWORD     time;
  ULONG_PTR dwExtraInfo;
} MOUSEINPUT;

typedef struct {
  DWORD type;
  union {
    MOUSEINPUT mi;
    BYTE pad[32];
  } u;
} INPUT;
_Static_assert(sizeof(INPUT) == 40, "Win32 64-bit INPUT must be 40 bytes");

// Exact 64-bit Windows ARM64 POINTER_INFO (0x60 bytes) & POINTER_TOUCH_INFO (0x90 bytes)
typedef struct {
  uint32_t  pointerType;            // +0x00
  uint32_t  pointerId;              // +0x04
  uint32_t  frameId;                // +0x08
  uint32_t  pointerFlags;           // +0x0C
  HANDLE    sourceDevice;           // +0x10
  HWND      hwndTarget;             // +0x18
  POINT     ptPixelLocation;        // +0x20
  POINT     ptHimetricLocation;     // +0x28
  POINT     ptPixelLocationRaw;     // +0x30
  POINT     ptHimetricLocationRaw;  // +0x38
  DWORD     dwTime;                 // +0x40
  uint32_t  historyCount;           // +0x44
  int32_t   InputData;              // +0x48
  DWORD     dwKeyStates;            // +0x4C
  uint64_t  PerformanceCount;       // +0x50
  int32_t   ButtonChangeType;       // +0x58
  uint32_t  Pad5C;                  // +0x5C
} POINTER_INFO;

typedef struct {
  POINTER_INFO pointerInfo;         // +0x00 (96 bytes)
  uint32_t     touchFlags;          // +0x60
  uint32_t     touchMask;           // +0x64
  RECT         rcContact;           // +0x68 (16 bytes)
  RECT         rcContactRaw;        // +0x78 (16 bytes)
  uint32_t     orientation;         // +0x88
  uint32_t     pressure;            // +0x8C
} POINTER_TOUCH_INFO;

_Static_assert(sizeof(POINTER_INFO) == 0x60, "64-bit POINTER_INFO must be 0x60 bytes");
_Static_assert(offsetof(POINTER_INFO, ptPixelLocation) == 0x20, "ptPixelLocation must be +0x20");
_Static_assert(offsetof(POINTER_INFO, PerformanceCount) == 0x50, "PerformanceCount must be +0x50");
_Static_assert(sizeof(POINTER_TOUCH_INFO) == 0x90, "64-bit POINTER_TOUCH_INFO must be 0x90 bytes");
_Static_assert(offsetof(POINTER_TOUCH_INFO, rcContact) == 0x68, "rcContact must be +0x68");
_Static_assert(offsetof(POINTER_TOUCH_INFO, pressure) == 0x8C, "pressure must be +0x8C");

typedef struct {
  uint32_t Id;
  uint32_t X;
  uint32_t Y;
  uint32_t Down;
} OLIVE_TOUCH_POINT;

typedef struct {
  uint32_t          Magic;
  uint32_t          ActiveCount;
  uint32_t          Samples;
  uint32_t          Reserved;
  OLIVE_TOUCH_POINT Points[OLIVE_MAX_PTS];
} OLIVE_MT_REPORT;
_Static_assert(sizeof(OLIVE_MT_REPORT) == 96, "OLIVE_MT_REPORT must be 96 bytes");

__declspec(dllimport) HANDLE CreateMutexW(void *, BOOL, const WCHAR *);
__declspec(dllimport) HANDLE CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
__declspec(dllimport) BOOL   ReadFile(HANDLE, void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL   WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL   CloseHandle(HANDLE);
__declspec(dllimport) DWORD  GetLastError(void);
__declspec(dllimport) void   Sleep(DWORD);
__declspec(dllimport) void   ExitProcess(UINT);

__declspec(dllimport) BOOL   SetProcessDPIAware(void);
__declspec(dllimport) BOOL   InitializeTouchInjection(uint32_t maxCount, DWORD dwMode);
__declspec(dllimport) BOOL   InjectTouchInput(uint32_t count, const POINTER_TOUCH_INFO *contacts);
__declspec(dllimport) UINT   SendInput(UINT, INPUT *, int);
__declspec(dllimport) int    GetSystemMetrics(int);

static void ZeroMemLocal(void *dst, uint32_t n) {
  uint8_t *p = (uint8_t *)dst;
  for (uint32_t i = 0; i < n; i++) p[i] = 0;
}

static void WriteSmallLog(const char *msg) {
  HANDLE h = CreateFileW(L"C:\\Windows\\Temp\\AmiaXfTouch.log", GENERIC_WRITE, FILE_SHARE_RW, NULL, CREATE_ALWAYS, 0, NULL);
  if (h == INVALID_HANDLE) return;
  DWORD len = 0, bw = 0;
  while (msg[len]) len++;
  WriteFile(h, msg, len, &bw, NULL);
  CloseHandle(h);
}

typedef struct {
  BOOL     Active;
  uint32_t X;
  uint32_t Y;
  uint32_t MissFrames;
} TRACKED_SLOT;

static void FillTouchContact(POINTER_TOUCH_INFO *ti, uint32_t id, int x, int y, int scrW, int scrH, uint32_t flags) {
  ZeroMemLocal(ti, sizeof(*ti));
  ti->pointerInfo.pointerType       = PT_TOUCH;
  ti->pointerInfo.pointerId         = id;
  ti->pointerInfo.pointerFlags      = flags;
  ti->pointerInfo.ptPixelLocation.x = x;
  ti->pointerInfo.ptPixelLocation.y = y;
  ti->touchFlags                    = TOUCH_FLAG_NONE;
  ti->touchMask                     = TOUCH_MASK_CONTACTAREA | TOUCH_MASK_ORIENTATION | TOUCH_MASK_PRESSURE;
  ti->rcContact.left                = (x > 3) ? (x - 3) : 0;
  ti->rcContact.top                 = (y > 3) ? (y - 3) : 0;
  ti->rcContact.right               = (x + 3 < scrW) ? (x + 3) : (scrW - 1);
  ti->rcContact.bottom              = (y + 3 < scrH) ? (y + 3) : (scrH - 1);
  ti->orientation                   = 90U;
  ti->pressure                      = 320U;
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

void WinMainCRTStartup(void) {
  HANDLE hMtx = CreateMutexW(NULL, FALSE, L"Local\\AmiaXfSilentTouchDaemonV2");
  if (hMtx && GetLastError() == ERROR_ALREADY_EXISTS) {
    ExitProcess(0);
  }

  // CRITICAL: Physical pixel coordinates (720x1520) regardless of Windows DPI scaling!
  SetProcessDPIAware();

  // Initialize native Windows 11 5-finger Touch Injection (retry up to 10x while desktop initializes)
  BOOL touchApiOk = FALSE;
  for (int attempt = 0; attempt < 10; attempt++) {
    if (InitializeTouchInjection(OLIVE_MAX_PTS, TOUCH_FEEDBACK_DEFAULT)) {
      touchApiOk = TRUE;
      break;
    }
    Sleep(400);
  }
  WriteSmallLog(touchApiOk
    ? "AmiaXfTouch v2: Native 5-Finger InjectTouchInput READY!\r\n"
    : "AmiaXfTouch v2: InjectTouchInput unavailable, using Mouse SendInput fallback.\r\n");

  HANDLE       hDev = INVALID_HANDLE;
  TRACKED_SLOT slots[MAX_SLOTS];
  ZeroMemLocal(slots, sizeof(slots));
  uint32_t     injectFailStreak = 0;

  // Fallback mouse state
  BOOL  mPrevDown = FALSE;
  int   mLastX = -1, mLastY = -1;
  DWORD idleTicks = 0;

  while (TRUE) {
    if (hDev == INVALID_HANDLE) {
      hDev = CreateFileW(L"\\\\.\\OliveTouch", GENERIC_READ, FILE_SHARE_RW, NULL, OPEN_EXISTING, 0, NULL);
      if (hDev == INVALID_HANDLE) {
        Sleep(400);
        continue;
      }
    }

    OLIVE_MT_REPORT rep;
    ZeroMemLocal(&rep, sizeof(rep));
    DWORD br = 0;
    if (!ReadFile(hDev, &rep, sizeof(rep), &br, NULL) || br < 16U) {
      CloseHandle(hDev);
      hDev = INVALID_HANDLE;
      Sleep(300);
      continue;
    }

    // Backwards-compatible handling if somehow paired with legacy 16-byte OliveTouch.sys
    if (br < sizeof(OLIVE_MT_REPORT) || rep.Magic != OLIVE_MT_MAGIC) {
      uint32_t *leg = (uint32_t *)&rep;
      uint32_t lx = leg[0], ly = leg[1], ldown = leg[2];
      ZeroMemLocal(&rep, sizeof(rep));
      rep.Magic = OLIVE_MT_MAGIC;
      if (ldown) {
        rep.ActiveCount = 1;
        rep.Points[0].Id = 0;
        rep.Points[0].X = lx;
        rep.Points[0].Y = ly;
        rep.Points[0].Down = 1;
      }
    }

    int scrW = GetSystemMetrics(SM_CXSCREEN);
    int scrH = GetSystemMetrics(SM_CYSCREEN);
    if (scrW <= 0) scrW = 720;
    if (scrH <= 0) scrH = 1520;

    if (touchApiOk) {
      // Build lookup table of currently reported fingers by hardware ID (0..9)
      BOOL     curPresent[MAX_SLOTS];
      uint32_t curX[MAX_SLOTS];
      uint32_t curY[MAX_SLOTS];
      ZeroMemLocal(curPresent, sizeof(curPresent));

      uint32_t cnt = rep.ActiveCount;
      if (cnt > OLIVE_MAX_PTS) cnt = OLIVE_MAX_PTS;
      for (uint32_t i = 0; i < cnt; i++) {
        uint32_t id = rep.Points[i].Id;
        if (id < MAX_SLOTS && rep.Points[i].Down) {
          uint32_t x = rep.Points[i].X;
          uint32_t y = rep.Points[i].Y;
          if ((int)x >= scrW) x = (uint32_t)(scrW - 1);
          if ((int)y >= scrH) y = (uint32_t)(scrH - 1);
          curPresent[id] = TRUE;
          curX[id] = x;
          curY[id] = y;
        }
      }

      POINTER_TOUCH_INFO contacts[OLIVE_MAX_PTS];
      uint32_t outCount = 0;

      // 1. Update active & lifting contacts first (never exceed OLIVE_MAX_PTS!)
      for (uint32_t id = 0; id < MAX_SLOTS && outCount < OLIVE_MAX_PTS; id++) {
        if (slots[id].Active) {
          if (curPresent[id]) {
            slots[id].X = curX[id];
            slots[id].Y = curY[id];
            slots[id].MissFrames = 0;
            FillTouchContact(&contacts[outCount++], id, (int)slots[id].X, (int)slots[id].Y, scrW, scrH,
                             POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT);
          } else {
            // 1-frame release debounce prevents SPI hiccups from breaking drag-scroll!
            slots[id].MissFrames++;
            if (slots[id].MissFrames < 2U) {
              FillTouchContact(&contacts[outCount++], id, (int)slots[id].X, (int)slots[id].Y, scrW, scrH,
                               POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT);
            } else {
              FillTouchContact(&contacts[outCount++], id, (int)slots[id].X, (int)slots[id].Y, scrW, scrH,
                               POINTER_FLAG_UP);
              slots[id].Active = FALSE;
              slots[id].MissFrames = 0;
            }
          }
        }
      }

      // 2. Add newly pressed contacts
      for (uint32_t id = 0; id < MAX_SLOTS && outCount < OLIVE_MAX_PTS; id++) {
        if (!slots[id].Active && curPresent[id]) {
          slots[id].Active = TRUE;
          slots[id].X = curX[id];
          slots[id].Y = curY[id];
          slots[id].MissFrames = 0;
          FillTouchContact(&contacts[outCount++], id, (int)slots[id].X, (int)slots[id].Y, scrW, scrH,
                           POINTER_FLAG_DOWN | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT);
        }
      }

      if (outCount > 0U) {
        idleTicks = 0;
        if (InjectTouchInput(outCount, contacts)) {
          injectFailStreak = 0;
        } else {
          injectFailStreak++;
          if (injectFailStreak >= 8U) {
            // Automatic failsafe: reset slots & fall back to Mouse SendInput so touch NEVER stops!
            ZeroMemLocal(slots, sizeof(slots));
            touchApiOk = FALSE;
            WriteSmallLog("AmiaXfTouch v2: InjectTouchInput failed 8x, switched cleanly to Mouse fallback.\r\n");
          }
        }
      } else {
        if (idleTicks < 100U) idleTicks++;
      }
    } else {
      // Bulletproof Mouse SendInput fallback
      if (rep.ActiveCount > 0U && rep.Points[0].Down) {
        idleTicks = 0;
        int x = (int)rep.Points[0].X;
        int y = (int)rep.Points[0].Y;
        if (x >= scrW) x = scrW - 1;
        if (y >= scrH) y = scrH - 1;
        int dx = x - mLastX; if (dx < 0) dx = -dx;
        int dy = y - mLastY; if (dy < 0) dy = -dy;
        if (!mPrevDown || dx >= 2 || dy >= 2) {
          INPUT inp;
          ZeroMemLocal(&inp, sizeof(inp));
          inp.type = INPUT_MOUSE;
          inp.u.mi.dx = (LONG)((x * 65535) / ((scrW > 1) ? (scrW - 1) : 1));
          inp.u.mi.dy = (LONG)((y * 65535) / ((scrH > 1) ? (scrH - 1) : 1));
          inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | (!mPrevDown ? MOUSEEVENTF_LEFTDOWN : 0U);
          SendInput(1, &inp, sizeof(INPUT));
          mLastX = x; mLastY = y;
        }
        mPrevDown = TRUE;
      } else {
        if (mPrevDown) {
          INPUT inp;
          ZeroMemLocal(&inp, sizeof(inp));
          inp.type = INPUT_MOUSE;
          inp.u.mi.dx = (LONG)((mLastX * 65535) / ((scrW > 1) ? (scrW - 1) : 1));
          inp.u.mi.dy = (LONG)((mLastY * 65535) / ((scrH > 1) ? (scrH - 1) : 1));
          inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTUP;
          SendInput(1, &inp, sizeof(INPUT));
          mPrevDown = FALSE;
        }
        if (idleTicks < 100U) idleTicks++;
      }
    }

    Sleep((idleTicks > 30U) ? 18U : 10U);
  }
}
