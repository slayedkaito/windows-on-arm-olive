#include <stdint.h>
typedef void *HANDLE;
typedef uint32_t DWORD;
typedef uint16_t WCHAR;
typedef int32_t BOOL;
#define INVALID_HANDLE_VALUE ((HANDLE)(intptr_t)-1)
__declspec(dllimport) HANDLE GetStdHandle(DWORD);
__declspec(dllimport) BOOL   WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL   ReadFile(HANDLE, void *, DWORD, DWORD *, void *);
__declspec(dllimport) HANDLE CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
__declspec(dllimport) BOOL   CloseHandle(HANDLE);
__declspec(dllimport) DWORD  GetLastError(void);
__declspec(dllimport) void   ExitProcess(uint32_t);
__declspec(dllimport) int    GetSystemMetrics(int);

static void Puts(HANDLE h, const char *s) {
  DWORD n = 0, bw = 0; while (s[n]) n++; WriteFile(h, s, n, &bw, 0);
}
static void PutU32(HANDLE h, uint32_t v) {
  char buf[16]; int i = 0;
  if (v == 0) { Puts(h, "0"); return; }
  while (v > 0 && i < 15) { buf[i++] = (char)('0' + (v % 10)); v /= 10; }
  for (int j = 0; j < i / 2; j++) { char t = buf[j]; buf[j] = buf[i-1-j]; buf[i-1-j] = t; }
  buf[i] = 0; Puts(h, buf);
}
static void PutHex32(HANDLE h, uint32_t v) {
  static const char hx[] = "0123456789ABCDEF";
  char buf[9];
  for (int i = 7; i >= 0; i--) { buf[i] = hx[v & 0xFU]; v >>= 4; }
  buf[8] = 0;
  Puts(h, buf);
}
void mainCRTStartup(void) {
  HANDLE hOut = GetStdHandle((DWORD)-11);
  Puts(hOut, "[PROBE] Screen=");
  PutU32(hOut, (uint32_t)GetSystemMetrics(0)); Puts(hOut, "x"); PutU32(hOut, (uint32_t)GetSystemMetrics(1));
  HANDLE hDev = CreateFileW(L"\\\\.\\OliveTouch", 0x80000000U, 3U, 0, 3U, 0, 0);
  if (hDev != INVALID_HANDLE_VALUE) {
    uint32_t d[16]; DWORD br = 0;
    for (int i = 0; i < 16; i++) d[i] = 0;
    Puts(hOut, " | OliveTouch=OPEN_OK!\r\n");
    if (ReadFile(hDev, d, 64, &br, 0) && br >= 48) {
      Puts(hOut, "[SDCC2] PSt="); PutHex32(hOut, d[4]);
      Puts(hOut, " Ctl="); PutHex32(hOut, d[5]);
      Puts(hOut, " Clk="); PutHex32(hOut, d[6]);
      Puts(hOut, " Int="); PutHex32(hOut, d[7]);
      Puts(hOut, "\r\n[SDCC2] En ="); PutHex32(hOut, d[8]);
      Puts(hOut, " Sig="); PutHex32(hOut, d[9]);
      Puts(hOut, " Gcc="); PutHex32(hOut, d[10]);
      Puts(hOut, " Vnd="); PutHex32(hOut, d[11]);
      if (br >= 64) {
        Puts(hOut, "\r\n[SDCC2] Arg="); PutHex32(hOut, d[12]);
        Puts(hOut, " Cmd="); PutHex32(hOut, d[13]);
        Puts(hOut, " Rsp="); PutHex32(hOut, d[14]);
        Puts(hOut, " Cap="); PutHex32(hOut, d[15]);
      }
      Puts(hOut, "\r\n");
    }
    CloseHandle(hDev);
  } else {
    Puts(hOut, " | OliveTouch=FAIL err=");
    PutU32(hOut, GetLastError());
    Puts(hOut, "\r\n");
  }
  ExitProcess(0);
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
