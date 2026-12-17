#include <stdint.h>

typedef int32_t   BOOL;
typedef uint8_t   BYTE;
typedef uint16_t  WORD;
typedef uint16_t  WCHAR;
typedef uint32_t  DWORD;
typedef uint32_t  UINT;
typedef int32_t   LONG;
typedef uint64_t  ULONG_PTR;
typedef void     *HANDLE;

#define NULL                  ((void *)0)
#define TRUE                  1
#define FALSE                 0
#define INVALID_HANDLE        ((HANDLE)(intptr_t)-1)
#define GENERIC_READ          0x80000000U
#define FILE_SHARE_RW         0x00000003U
#define OPEN_EXISTING         3U
#define ERROR_ALREADY_EXISTS  183U
#define SM_CXSCREEN           0
#define SM_CYSCREEN           1
#define INPUT_MOUSE           0U
#define MOUSEEVENTF_MOVE      0x0001U
#define MOUSEEVENTF_LEFTDOWN  0x0002U
#define MOUSEEVENTF_LEFTUP    0x0004U
#define MOUSEEVENTF_ABSOLUTE  0x8000U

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

_Static_assert(sizeof(INPUT) == 40, "64-bit Win32 INPUT must be 40 bytes");

typedef struct {
  uint32_t X;
  uint32_t Y;
  uint32_t Down;
  uint32_t Samples;
} OLIVE_TOUCH_REPORT;

__declspec(dllimport) HANDLE CreateMutexW(void *, BOOL, const WCHAR *);
__declspec(dllimport) HANDLE CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
__declspec(dllimport) BOOL   ReadFile(HANDLE, void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL   CloseHandle(HANDLE);
__declspec(dllimport) DWORD  GetLastError(void);
__declspec(dllimport) void   Sleep(DWORD);
__declspec(dllimport) void   ExitProcess(UINT);
__declspec(dllimport) UINT   SendInput(UINT, INPUT *, int);
__declspec(dllimport) int    GetSystemMetrics(int);

static void ZeroMemLocal(void *dst, uint32_t n) {
  uint8_t *p = (uint8_t *)dst;
  for (uint32_t i = 0; i < n; i++) p[i] = 0;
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
  HANDLE hMtx = CreateMutexW(NULL, FALSE, L"Local\\AmiaXfSilentTouchDaemon");
  if (hMtx && GetLastError() == ERROR_ALREADY_EXISTS) {
    ExitProcess(0);
  }

  HANDLE hDev = INVALID_HANDLE;
  BOOL   prevDown = FALSE;
  int    lastX = -1, lastY = -1;
  DWORD  idleTicks = 0;

  while (TRUE) {
    if (hDev == INVALID_HANDLE) {
      hDev = CreateFileW(L"\\\\.\\OliveTouch", GENERIC_READ, FILE_SHARE_RW, NULL, OPEN_EXISTING, 0, NULL);
      if (hDev == INVALID_HANDLE) {
        Sleep(400);
        continue;
      }
    }

    OLIVE_TOUCH_REPORT rep;
    DWORD br = 0;
    if (!ReadFile(hDev, &rep, sizeof(rep), &br, NULL) || br < sizeof(rep)) {
      CloseHandle(hDev);
      hDev = INVALID_HANDLE;
      Sleep(300);
      continue;
    }

    int scrW = GetSystemMetrics(SM_CXSCREEN);
    int scrH = GetSystemMetrics(SM_CYSCREEN);
    if (scrW <= 0) scrW = 720;
    if (scrH <= 0) scrH = 1520;

    if (rep.Down) {
      idleTicks = 0;
      int x = (int)rep.X;
      int y = (int)rep.Y;
      if (x >= scrW) x = scrW - 1;
      if (y >= scrH) y = scrH - 1;
      int dx = x - lastX; if (dx < 0) dx = -dx;
      int dy = y - lastY; if (dy < 0) dy = -dy;
      if (!prevDown || dx >= 2 || dy >= 2) {
        INPUT inp;
        ZeroMemLocal(&inp, sizeof(inp));
        inp.type = INPUT_MOUSE;
        inp.u.mi.dx = (LONG)((x * 65535) / ((scrW > 1) ? (scrW - 1) : 1));
        inp.u.mi.dy = (LONG)((y * 65535) / ((scrH > 1) ? (scrH - 1) : 1));
        inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | (!prevDown ? MOUSEEVENTF_LEFTDOWN : 0U);
        SendInput(1, &inp, sizeof(INPUT));
        lastX = x; lastY = y;
      }
      prevDown = TRUE;
    } else {
      if (prevDown) {
        INPUT inp;
        ZeroMemLocal(&inp, sizeof(inp));
        inp.type = INPUT_MOUSE;
        inp.u.mi.dx = (LONG)((lastX * 65535) / ((scrW > 1) ? (scrW - 1) : 1));
        inp.u.mi.dy = (LONG)((lastY * 65535) / ((scrH > 1) ? (scrH - 1) : 1));
        inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTUP;
        SendInput(1, &inp, sizeof(INPUT));
        prevDown = FALSE;
      }
      if (idleTicks < 100) idleTicks++;
    }
    Sleep((idleTicks > 30) ? 20 : 12);
  }
}
