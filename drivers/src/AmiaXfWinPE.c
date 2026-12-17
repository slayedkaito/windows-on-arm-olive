#include <stdint.h>

typedef int32_t   BOOL;
typedef uint8_t   BYTE;
typedef uint16_t  WORD;
typedef uint16_t  WCHAR;
typedef uint32_t  DWORD;
typedef uint32_t  UINT;
typedef int32_t   LONG;
typedef int64_t   LRESULT;
typedef uint64_t  WPARAM;
typedef int64_t   LPARAM;
typedef uint64_t  ULONG_PTR;
typedef void     *HANDLE;
typedef void     *HWND;
typedef void     *HDC;
typedef void     *HINSTANCE;
typedef void     *HBRUSH;
typedef void     *HPEN;
typedef void     *HFONT;
typedef void     *HGDIOBJ;
typedef void     *HICON;
typedef void     *HCURSOR;
typedef void     *HMENU;
typedef DWORD     COLORREF;

#define NULL              ((void *)0)
#define TRUE              1
#define FALSE             0
#define INVALID_HANDLE    ((HANDLE)(intptr_t)-1)

#define GENERIC_READ      0x80000000U
#define FILE_SHARE_RW     0x00000003U
#define OPEN_EXISTING     3U

#define WS_POPUP          0x80000000U
#define WS_VISIBLE        0x10000000U
#define WS_EX_TOPMOST     0x00000008U
#define WS_EX_TOOLWINDOW  0x00000080U
#define WS_EX_NOACTIVATE  0x08000000U
#define CS_HREDRAW        0x0002U
#define CS_VREDRAW        0x0001U

#define WM_DESTROY        0x0002U
#define WM_PAINT          0x000FU
#define WM_ERASEBKGND     0x0014U
#define WM_MOUSEACTIVATE  0x0021U
#define WM_TIMER          0x0113U
#define WM_LBUTTONDOWN    0x0201U
#define WM_LBUTTONUP      0x0202U
#define MA_NOACTIVATE     3

#define SW_SHOWNOACTIVATE 4
#define SW_HIDE           0
#define SWP_NOACTIVATE    0x0010U
#define HWND_TOPMOST      ((HWND)(intptr_t)-1)

#define SM_CXSCREEN       0
#define SM_CYSCREEN       1
#define TRANSPARENT       1
#define DT_CENTER         0x0001U
#define DT_VCENTER        0x0004U
#define DT_SINGLELINE     0x0020U
#define DT_LEFT           0x0000U
#define PS_SOLID          0

#define INPUT_MOUSE       0U
#define INPUT_KEYBOARD    1U
#define MOUSEEVENTF_MOVE      0x0001U
#define MOUSEEVENTF_LEFTDOWN  0x0002U
#define MOUSEEVENTF_LEFTUP    0x0004U
#define MOUSEEVENTF_ABSOLUTE  0x8000U
#define KEYEVENTF_KEYUP       0x0002U
#define KEYEVENTF_UNICODE     0x0004U

#define VK_BACK           0x08
#define VK_TAB            0x09
#define VK_RETURN         0x0D
#define VK_CONTROL        0x11
#define VK_ESCAPE         0x1B
#define VK_SPACE          0x20
#define VK_LEFT           0x25
#define VK_UP             0x26
#define VK_RIGHT          0x27
#define VK_DOWN           0x28

#define RGB(r,g,b) ((COLORREF)(((BYTE)(r)) | ((WORD)((BYTE)(g)) << 8) | (((DWORD)(BYTE)(b)) << 16)))

typedef struct { LONG left, top, right, bottom; } RECT;
typedef struct { LONG x, y; } POINT;

typedef struct {
  UINT      cbSize;
  UINT      style;
  LRESULT (*lpfnWndProc)(HWND, UINT, WPARAM, LPARAM);
  int       cbClsExtra;
  int       cbWndExtra;
  HINSTANCE hInstance;
  HICON     hIcon;
  HCURSOR   hCursor;
  HBRUSH    hbrBackground;
  const WCHAR *lpszMenuName;
  const WCHAR *lpszClassName;
  HICON     hIconSm;
} WNDCLASSEXW;

typedef struct {
  HDC  hdc;
  BOOL fErase;
  RECT rcPaint;
  BOOL fRestore;
  BOOL fIncUpdate;
  BYTE rgbReserved[32];
} PAINTSTRUCT;

typedef struct {
  HWND   hwnd;
  UINT   message;
  WPARAM wParam;
  LPARAM lParam;
  DWORD  time;
  POINT  pt;
  DWORD  lPrivate;
} MSG;

typedef struct {
  LONG      dx;
  LONG      dy;
  DWORD     mouseData;
  DWORD     dwFlags;
  DWORD     time;
  ULONG_PTR dwExtraInfo;
} MOUSEINPUT;

typedef struct {
  WORD      wVk;
  WORD      wScan;
  DWORD     dwFlags;
  DWORD     time;
  ULONG_PTR dwExtraInfo;
} KEYBDINPUT;

typedef struct {
  DWORD type;
  union {
    MOUSEINPUT mi;
    KEYBDINPUT ki;
  } u;
} INPUT;

_Static_assert(sizeof(INPUT) == 40, "64-bit Win32 INPUT must be 40 bytes");

typedef struct {
  DWORD cb;
  WCHAR *lpReserved, *lpDesktop, *lpTitle;
  DWORD dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
  WORD  wShowWindow, cbReserved2;
  BYTE  *lpReserved2;
  HANDLE hStdInput, hStdOutput, hStdError;
} STARTUPINFOW;

typedef struct {
  HANDLE hProcess;
  HANDLE hThread;
  DWORD  dwProcessId;
  DWORD  dwThreadId;
} PROCESS_INFORMATION;

typedef struct {
  uint32_t X;
  uint32_t Y;
  uint32_t Down;
  uint32_t Samples;
} OLIVE_TOUCH_REPORT;

// Kernel32 imports
__declspec(dllimport) HANDLE    CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
__declspec(dllimport) BOOL      ReadFile(HANDLE, void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL      WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
__declspec(dllimport) BOOL      CloseHandle(HANDLE);
__declspec(dllimport) DWORD     GetLastError(void);
__declspec(dllimport) HANDLE    CreateThread(void *, uint64_t, DWORD (*)(void *), void *, DWORD, DWORD *);
__declspec(dllimport) void      Sleep(DWORD);
__declspec(dllimport) HINSTANCE GetModuleHandleW(const WCHAR *);
__declspec(dllimport) void      ExitProcess(UINT);
__declspec(dllimport) BOOL      CreateProcessW(const WCHAR *, WCHAR *, void *, void *, BOOL, DWORD, void *, const WCHAR *, STARTUPINFOW *, PROCESS_INFORMATION *);

// User32 imports
__declspec(dllimport) WORD      RegisterClassExW(const WNDCLASSEXW *);
__declspec(dllimport) HWND      CreateWindowExW(DWORD, const WCHAR *, const WCHAR *, DWORD, int, int, int, int, HWND, HMENU, HINSTANCE, void *);
__declspec(dllimport) BOOL      ShowWindow(HWND, int);
__declspec(dllimport) BOOL      UpdateWindow(HWND);
__declspec(dllimport) BOOL      SetWindowPos(HWND, HWND, int, int, int, int, UINT);
__declspec(dllimport) BOOL      InvalidateRect(HWND, const RECT *, BOOL);
__declspec(dllimport) BOOL      GetMessageW(MSG *, HWND, UINT, UINT);
__declspec(dllimport) BOOL      TranslateMessage(const MSG *);
__declspec(dllimport) LRESULT   DispatchMessageW(const MSG *);
__declspec(dllimport) LRESULT   DefWindowProcW(HWND, UINT, WPARAM, LPARAM);
__declspec(dllimport) void      PostQuitMessage(int);
__declspec(dllimport) HDC       BeginPaint(HWND, PAINTSTRUCT *);
__declspec(dllimport) BOOL      EndPaint(HWND, const PAINTSTRUCT *);
__declspec(dllimport) int       FillRect(HDC, const RECT *, HBRUSH);
__declspec(dllimport) int       DrawTextW(HDC, const WCHAR *, int, RECT *, UINT);
__declspec(dllimport) UINT      SendInput(UINT, INPUT *, int);
__declspec(dllimport) int       GetSystemMetrics(int);
__declspec(dllimport) UINT      SetTimer(HWND, ULONG_PTR, UINT, void *);
__declspec(dllimport) HWND      FindWindowW(const WCHAR *, const WCHAR *);
__declspec(dllimport) BOOL      MoveWindow(HWND, int, int, int, int, BOOL);
__declspec(dllimport) BOOL      SetForegroundWindow(HWND);
__declspec(dllimport) BOOL      GetClientRect(HWND, RECT *);

// Gdi32 imports
__declspec(dllimport) HBRUSH    CreateSolidBrush(COLORREF);
__declspec(dllimport) HPEN      CreatePen(int, int, COLORREF);
__declspec(dllimport) HFONT     CreateFontW(int, int, int, int, int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, const WCHAR *);
__declspec(dllimport) HGDIOBJ   SelectObject(HDC, HGDIOBJ);
__declspec(dllimport) BOOL      DeleteObject(HGDIOBJ);
__declspec(dllimport) BOOL      Rectangle(HDC, int, int, int, int);
__declspec(dllimport) COLORREF  SetTextColor(HDC, COLORREF);
__declspec(dllimport) int       SetBkMode(HDC, int);

// Global UI & Touch State
static int      gScrW        = 720;
static int      gScrH        = 1520;
static HWND     gHwndDock    = NULL;
static HWND     gHwndKb      = NULL;
static HWND     gHwndMenu    = NULL;
static BOOL     gKbVisible   = FALSE;
static BOOL     gMenuVisible = FALSE;
static BOOL     gHighContrast = FALSE;
static BOOL     gLargeKeys   = FALSE;
static BOOL     gShiftOn     = FALSE;
static volatile DWORD gTouchOnline = 0;
static volatile DWORD gTouchEvents = 0;
static volatile DWORD gTouchLastErr = 0;
static DWORD          gDockLastOnline = 0xFFFFFFFFU;

static void WriteSmallLog(const WCHAR *Path, const char *Msg) {
  HANDLE hf = CreateFileW(Path, 0x40000000U, FILE_SHARE_RW, NULL, 2U, 0, NULL); // CREATE_ALWAYS (always tiny, never bloats!)
  if (hf != INVALID_HANDLE) {
    DWORD len = 0, bw = 0;
    while (Msg[len]) len++;
    WriteFile(hf, Msg, len, &bw, NULL);
    CloseHandle(hf);
  }
}

static void WriteTouchStatusLog(const char *Msg) {
  WriteSmallLog(L"X:\\winpe_touch.log", Msg);
}

static void ZeroMemLocal(void *p, uint64_t n) {
  BYTE *b = (BYTE *)p;
  for (uint64_t i = 0; i < n; i++) b[i] = 0;
}

static void LaunchCmdLine(const WCHAR *Cmd) {
  WCHAR Buf[128];
  int i = 0;
  while (Cmd[i] && i < 126) { Buf[i] = Cmd[i]; i++; }
  Buf[i] = 0;
  STARTUPINFOW si;
  PROCESS_INFORMATION pi;
  ZeroMemLocal(&si, sizeof(si));
  ZeroMemLocal(&pi, sizeof(pi));
  si.cb = sizeof(si);
  if (CreateProcessW(NULL, Buf, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
  }
}

static void SendVk(WORD vk, BOOL ctrl) {
  INPUT inp[4];
  int n = 0;
  ZeroMemLocal(inp, sizeof(inp));
  if (ctrl) {
    inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = VK_CONTROL; n++;
  }
  inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = vk; n++;
  inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = vk; inp[n].u.ki.dwFlags = KEYEVENTF_KEYUP; n++;
  if (ctrl) {
    inp[n].type = INPUT_KEYBOARD; inp[n].u.ki.wVk = VK_CONTROL; inp[n].u.ki.dwFlags = KEYEVENTF_KEYUP; n++;
  }
  SendInput((UINT)n, inp, sizeof(INPUT));
}

static void SendUnicodeChar(WCHAR ch) {
  INPUT inp[2];
  ZeroMemLocal(inp, sizeof(inp));
  inp[0].type = INPUT_KEYBOARD; inp[0].u.ki.wScan = ch; inp[0].u.ki.dwFlags = KEYEVENTF_UNICODE;
  inp[1].type = INPUT_KEYBOARD; inp[1].u.ki.wScan = ch; inp[1].u.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;
  SendInput(2, inp, sizeof(INPUT));
}

// ---------------------------------------------------------------------------
// 60Hz Touch Input Thread: Reads \\.\OliveTouch -> Windows SendInput Mouse!
// ---------------------------------------------------------------------------
static DWORD TouchThreadProc(void *Param) {
  (void)Param;
  HANDLE hDev = INVALID_HANDLE;
  BOOL   prevDown = FALSE;
  int    lastX = -1, lastY = -1;
  DWORD  idleTicks = 0;

  WriteTouchStatusLog("AmiaXfWinPE TouchThread started\r\n");

  while (TRUE) {
    if (hDev == INVALID_HANDLE) {
      hDev = CreateFileW(L"\\\\.\\OliveTouch", GENERIC_READ, FILE_SHARE_RW, NULL, OPEN_EXISTING, 0, NULL);
      if (hDev == INVALID_HANDLE) {
        gTouchLastErr = GetLastError();
        gTouchOnline = 0;
        WriteTouchStatusLog("OliveTouch open FAILED (waiting for driver)\r\n");
        Sleep(500);
        continue;
      }
      gTouchLastErr = 0;
      gTouchOnline = 1;
      WriteTouchStatusLog("OliveTouch open OK - 60Hz active\r\n");
    }

    OLIVE_TOUCH_REPORT rep;
    DWORD br = 0;
    if (!ReadFile(hDev, &rep, sizeof(rep), &br, NULL) || br < sizeof(rep)) {
      gTouchLastErr = GetLastError();
      CloseHandle(hDev);
      hDev = INVALID_HANDLE;
      gTouchOnline = 0;
      Sleep(300);
      continue;
    }

    if (rep.Down) {
      idleTicks = 0;
      int x = (int)rep.X;
      int y = (int)rep.Y;
      if (x >= gScrW) x = gScrW - 1;
      if (y >= gScrH) y = gScrH - 1;
      int dx = x - lastX; if (dx < 0) dx = -dx;
      int dy = y - lastY; if (dy < 0) dy = -dy;

      if (!prevDown || dx >= 2 || dy >= 2) {
        INPUT inp;
        ZeroMemLocal(&inp, sizeof(inp));
        inp.type = INPUT_MOUSE;
        inp.u.mi.dx = (LONG)((x * 65535) / ((gScrW > 1) ? (gScrW - 1) : 1));
        inp.u.mi.dy = (LONG)((y * 65535) / ((gScrH > 1) ? (gScrH - 1) : 1));
        inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | (!prevDown ? MOUSEEVENTF_LEFTDOWN : 0U);
        SendInput(1, &inp, sizeof(INPUT));
        lastX = x; lastY = y;
        if (!prevDown) gTouchEvents++;
      }
      prevDown = TRUE;
    } else {
      if (prevDown) {
        INPUT inp;
        ZeroMemLocal(&inp, sizeof(inp));
        inp.type = INPUT_MOUSE;
        inp.u.mi.dx = (LONG)((lastX * 65535) / ((gScrW > 1) ? (gScrW - 1) : 1));
        inp.u.mi.dy = (LONG)((lastY * 65535) / ((gScrH > 1) ? (gScrH - 1) : 1));
        inp.u.mi.dwFlags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTUP;
        SendInput(1, &inp, sizeof(INPUT));
        prevDown = FALSE;
      }
      if (idleTicks < 100) idleTicks++;
    }

    // Adaptive polling: 60Hz (16ms) when active, 40Hz (25ms) when idle to save Cortex-A53 CPU
    Sleep((idleTicks > 30) ? 25 : 16);
  }
  return 0;
}

// ---------------------------------------------------------------------------
// Drawing Helpers (Light Pearl Pink/Emerald + High-Contrast Accessibility Mode)
// ---------------------------------------------------------------------------
static COLORREF ColBg(void)      { return gHighContrast ? RGB(10, 10, 14)   : RGB(246, 248, 251); }
static COLORREF ColCard(void)    { return gHighContrast ? RGB(26, 26, 32)   : RGB(255, 255, 255); }
static COLORREF ColBorder(void)  { return gHighContrast ? RGB(255, 230, 0)  : RGB(226, 232, 240); }
static COLORREF ColText(void)    { return gHighContrast ? RGB(255, 255, 255): RGB(30, 41, 59); }
static COLORREF ColPink(void)    { return gHighContrast ? RGB(255, 220, 0)  : RGB(236, 72, 153); }
static COLORREF ColPinkFg(void)  { return gHighContrast ? RGB(0, 0, 0)      : RGB(255, 255, 255); }
static COLORREF ColGreen(void)   { return gHighContrast ? RGB(0, 235, 140)  : RGB(16, 185, 129); }
static COLORREF ColGreenFg(void) { return gHighContrast ? RGB(0, 0, 0)      : RGB(255, 255, 255); }

static void DrawBoxText(HDC hdc, int x, int y, int w, int h, COLORREF bg, COLORREF bdr, COLORREF fg, const WCHAR *txt, int fontPx, BOOL leftAlign) {
  HBRUSH br = CreateSolidBrush(bg);
  HPEN   pn = CreatePen(PS_SOLID, 1, bdr);
  HFONT  fn = CreateFontW(-fontPx, 0, 0, 0, 600, 0, 0, 0, 0, 0, 0, 0, 0, L"Segoe UI");
  HGDIOBJ ob = SelectObject(hdc, br);
  HGDIOBJ op = SelectObject(hdc, pn);
  HGDIOBJ of = SelectObject(hdc, fn);
  Rectangle(hdc, x, y, x + w, y + h);
  SetBkMode(hdc, TRANSPARENT);
  SetTextColor(hdc, fg);
  RECT rc = { x + (leftAlign ? 14 : 2), y, x + w - 4, y + h };
  DrawTextW(hdc, txt, -1, &rc, (leftAlign ? DT_LEFT : DT_CENTER) | DT_VCENTER | DT_SINGLELINE);
  SelectObject(hdc, of); SelectObject(hdc, op); SelectObject(hdc, ob);
  DeleteObject(fn); DeleteObject(pn); DeleteObject(br);
}

// ---------------------------------------------------------------------------
// Keyboard Layout (5 Rows, 12 Columns, Full QWERTY + Symbols + Control Keys)
// ---------------------------------------------------------------------------
typedef struct { const WCHAR *Lbl; const WCHAR *Shf; WORD Vk; WCHAR Ch; WCHAR ShfCh; int Span; int Style; } KB_KEY;
// Style: 0=Normal, 1=Pink(Special), 2=Green(Enter/Space)
static const KB_KEY gRows[5][12] = {
  {
    {L"1",L"!",0,'1','!',1,0}, {L"2",L"@",0,'2','@',1,0}, {L"3",L"#",0,'3','#',1,0}, {L"4",L"$",0,'4','$',1,0},
    {L"5",L"%",0,'5','%',1,0}, {L"6",L"^",0,'6','^',1,0}, {L"7",L"&",0,'7','&',1,0}, {L"8",L"*",0,'8','*',1,0},
    {L"9",L"(",0,'9','(',1,0}, {L"0",L")",0,'0',')',1,0}, {L"-",L"=",0,'-','=',1,0}, {L"BS",L"BS",VK_BACK,0,0,1,1}
  },
  {
    {L"q",L"Q",0,'q','Q',1,0}, {L"w",L"W",0,'w','W',1,0}, {L"e",L"E",0,'e','E',1,0}, {L"r",L"R",0,'r','R',1,0},
    {L"t",L"T",0,'t','T',1,0}, {L"y",L"Y",0,'y','Y',1,0}, {L"u",L"U",0,'u','U',1,0}, {L"i",L"I",0,'i','I',1,0},
    {L"o",L"O",0,'o','O',1,0}, {L"p",L"P",0,'p','P',1,0}, {L"\\",L"|",0,'\\','|',1,0}, {L"/",L"?",0,'/','?',1,0}
  },
  {
    {L"SHF",L"SHF",0xFF01,0,0,1,1}, {L"a",L"A",0,'a','A',1,0}, {L"s",L"S",0,'s','S',1,0}, {L"d",L"D",0,'d','D',1,0},
    {L"f",L"F",0,'f','F',1,0}, {L"g",L"G",0,'g','G',1,0}, {L"h",L"H",0,'h','H',1,0}, {L"j",L"J",0,'j','J',1,0},
    {L"k",L"K",0,'k','K',1,0}, {L"l",L"L",0,'l','L',1,0}, {L":",L";",0,':',';',1,0}, {L"ENT",L"ENT",VK_RETURN,0,0,1,2}
  },
  {
    {L"ESC",L"ESC",VK_ESCAPE,0,0,1,1}, {L"z",L"Z",0,'z','Z',1,0}, {L"x",L"X",0,'x','X',1,0}, {L"c",L"C",0,'c','C',1,0},
    {L"v",L"V",0,'v','V',1,0}, {L"b",L"B",0,'b','B',1,0}, {L"n",L"N",0,'n','N',1,0}, {L"m",L"M",0,'m','M',1,0},
    {L".",L">",0,'.','>',1,0}, {L"_",L"\"",0,'_','\"',1,0}, {L"UP",L"UP",VK_UP,0,0,1,1}, {L"~",L"`",0,'~','`',1,0}
  },
  {
    {L"TAB",L"TAB",VK_TAB,0,0,2,1}, {L"^C",L"^C",0xFF02,0,0,1,1}, {L"SPACE",L"SPACE",VK_SPACE,0,0,6,2},
    {L"LT",L"LT",VK_LEFT,0,0,1,1}, {L"DN",L"DN",VK_DOWN,0,0,1,1}, {L"RT",L"RT",VK_RIGHT,0,0,1,1}
  }
};
static const int gRowCounts[5] = { 12, 12, 12, 12, 6 };

static void RepositionWindows(void) {
  int dockH = 52;
  int kbH   = gLargeKeys ? 360 : 296;
  int menuW = 308;
  int menuH = 396;
  SetWindowPos(gHwndDock, HWND_TOPMOST, 0, gScrH - dockH, gScrW, dockH, SWP_NOACTIVATE);
  SetWindowPos(gHwndKb, HWND_TOPMOST, 0, gScrH - dockH - kbH, gScrW, kbH, SWP_NOACTIVATE);
  ShowWindow(gHwndKb, gKbVisible ? SW_SHOWNOACTIVATE : SW_HIDE);
  SetWindowPos(gHwndMenu, HWND_TOPMOST, 12, gScrH - dockH - menuH - 8, menuW, menuH, SWP_NOACTIVATE);
  ShowWindow(gHwndMenu, gMenuVisible ? SW_SHOWNOACTIVATE : SW_HIDE);
  InvalidateRect(gHwndDock, NULL, TRUE);
  InvalidateRect(gHwndKb, NULL, TRUE);
  InvalidateRect(gHwndMenu, NULL, TRUE);
}

// ---------------------------------------------------------------------------
// Window 1: Minimalist Bottom Accessibility Bar (52px)
// ---------------------------------------------------------------------------
static LRESULT DockWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
  if (msg == WM_TIMER) {
    if (gDockLastOnline != gTouchOnline) {
      gDockLastOnline = gTouchOnline;
      InvalidateRect(hwnd, NULL, FALSE);
    }
    return 0;
  }
  if (msg == WM_PAINT) {
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hwnd, &ps);
    RECT rc; GetClientRect(hwnd, &rc);
    HBRUSH bg = CreateSolidBrush(ColBg());
    FillRect(hdc, &rc, bg);
    DeleteObject(bg);

    // Subtle 2px pink/emerald top hairline
    RECT hl1 = { 0, 0, rc.right / 2, 2 };
    RECT hl2 = { rc.right / 2, 0, rc.right, 2 };
    HBRUSH bp = CreateSolidBrush(ColPink());
    HBRUSH bg2 = CreateSolidBrush(ColGreen());
    FillRect(hdc, &hl1, bp);
    FillRect(hdc, &hl2, bg2);
    DeleteObject(bp);
    DeleteObject(bg2);

    int pad = 12, gap = 10;
    int bw = (rc.right - pad * 2 - gap * 2) / 3;
    int by = 8, bh = rc.bottom - 14;
    DrawBoxText(hdc, pad,                by, bw, bh,
      gMenuVisible ? ColPink() : ColCard(), ColPink(),
      gMenuVisible ? ColPinkFg() : ColText(),
      gMenuVisible ? L"Close" : L"Menu", 16, FALSE);
    DrawBoxText(hdc, pad + bw + gap,     by, bw, bh,
      gKbVisible ? ColGreen() : ColCard(), ColGreen(),
      gKbVisible ? ColGreenFg() : ColText(),
      gKbVisible ? L"Hide KB" : L"Keyboard", 16, FALSE);
    DrawBoxText(hdc, pad + (bw + gap)*2, by, bw, bh,
      ColCard(), gTouchOnline ? ColGreen() : ColBorder(), ColText(),
      gTouchOnline ? L"Touch: ON" : L"Touch: ...", 15, FALSE);
    EndPaint(hwnd, &ps);
    return 0;
  }
  if (msg == WM_LBUTTONDOWN) {
    RECT rc; GetClientRect(hwnd, &rc);
    int x = (int)(lp & 0xFFFF);
    int third = rc.right / 3;
    if (x < third) {
      gMenuVisible = !gMenuVisible;
      RepositionWindows();
    } else if (x < third * 2) {
      gKbVisible = !gKbVisible;
      RepositionWindows();
    } else {
      HWND hc = FindWindowW(L"ConsoleWindowClass", NULL);
      if (hc) SetForegroundWindow(hc);
      else LaunchCmdLine(L"cmd.exe");
    }
    return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

// ---------------------------------------------------------------------------
// Window 2: Minimalist Floating QWERTY On-Screen Keyboard (Hidden by default)
// ---------------------------------------------------------------------------
static LRESULT KbWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
  if (msg == WM_PAINT) {
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hwnd, &ps);
    RECT rc; GetClientRect(hwnd, &rc);
    int W = rc.right, H = rc.bottom;
    HBRUSH bg = CreateSolidBrush(ColBg());
    FillRect(hdc, &rc, bg);
    DeleteObject(bg);

    RECT hl = { 0, 0, W, 1 };
    HBRUSH bh = CreateSolidBrush(ColBorder());
    FillRect(hdc, &hl, bh);
    DeleteObject(bh);

    int rowH = (H - 8) / 5;
    int colW = (W - 8) / 12;
    int fontPx = gLargeKeys ? 22 : 17;

    for (int r = 0; r < 5; r++) {
      int cx = 4;
      int cy = 4 + r * rowH;
      for (int k = 0; k < gRowCounts[r]; k++) {
        const KB_KEY *K = &gRows[r][k];
        int kw = K->Span * colW;
        COLORREF kbg = ColCard(), kfg = ColText(), kbdr = ColBorder();
        if (K->Style == 1) { kbg = ColPink(); kfg = ColPinkFg(); kbdr = ColPink(); }
        else if (K->Style == 2) { kbg = ColGreen(); kfg = ColGreenFg(); kbdr = ColGreen(); }
        if (K->Vk == 0xFF01 && gShiftOn) { kbg = ColGreen(); kfg = ColGreenFg(); kbdr = ColGreen(); }
        DrawBoxText(hdc, cx + 2, cy + 2, kw - 4, rowH - 4, kbg, kbdr, kfg, gShiftOn ? K->Shf : K->Lbl, fontPx, FALSE);
        cx += kw;
      }
    }
    EndPaint(hwnd, &ps);
    return 0;
  }
  if (msg == WM_LBUTTONDOWN) {
    RECT rc; GetClientRect(hwnd, &rc);
    int x = (int)(lp & 0xFFFF);
    int y = (int)((lp >> 16) & 0xFFFF);
    int rowH = (rc.bottom - 8) / 5;
    int colW = (rc.right - 8) / 12;
    int r = (y - 4) / rowH;
    if (r >= 0 && r < 5) {
      int cx = 4;
      for (int k = 0; k < gRowCounts[r]; k++) {
        const KB_KEY *K = &gRows[r][k];
        int kw = K->Span * colW;
        if (x >= cx && x < cx + kw) {
          if (K->Vk == 0xFF01) {
            gShiftOn = !gShiftOn;
            InvalidateRect(hwnd, NULL, FALSE);
          } else if (K->Vk == 0xFF02) {
            SendVk('C', TRUE);
          } else if (K->Vk != 0) {
            SendVk(K->Vk, FALSE);
          } else {
            SendUnicodeChar(gShiftOn ? K->ShfCh : K->Ch);
            if (gShiftOn) { gShiftOn = FALSE; InvalidateRect(hwnd, NULL, FALSE); }
          }
          break;
        }
        cx += kw;
      }
    }
    return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

// ---------------------------------------------------------------------------
// Window 3: Compact Floating Accessibility & Quick Tools Menu (308x396)
// ---------------------------------------------------------------------------
static const WCHAR *gMenuItems[10] = {
  L"Toggle Keyboard",
  L"High Contrast",
  L"Large Keys",
  L"Command Prompt",
  L"Notepad",
  L"Task Manager",
  L"DiskPart",
  L"Save Log to microSD",
  L"Reboot",
  L"Shut Down"
};

static LRESULT MenuWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
  if (msg == WM_PAINT) {
    PAINTSTRUCT ps;
    HDC hdc = BeginPaint(hwnd, &ps);
    RECT rc; GetClientRect(hwnd, &rc);
    HBRUSH bg = CreateSolidBrush(ColBg());
    FillRect(hdc, &rc, bg);
    DeleteObject(bg);
    DrawBoxText(hdc, 0, 0, rc.right, 34, ColPink(), ColPink(), ColPinkFg(), L"AmiaXf Tools", 16, FALSE);
    for (int i = 0; i < 10; i++) {
      int y = 40 + i * 35;
      COLORREF bdr = (i >= 8) ? ColPink() : ((i <= 2) ? ColGreen() : ColBorder());
      DrawBoxText(hdc, 6, y, rc.right - 12, 31, ColCard(), bdr, ColText(), gMenuItems[i], 15, TRUE);
    }
    EndPaint(hwnd, &ps);
    return 0;
  }
  if (msg == WM_LBUTTONDOWN) {
    int y = (int)((lp >> 16) & 0xFFFF);
    int idx = (y - 40) / 35;
    if (idx >= 0 && idx < 10) {
      gMenuVisible = FALSE;
      switch (idx) {
        case 0: gKbVisible = !gKbVisible; break;
        case 1: gHighContrast = !gHighContrast; break;
        case 2: gLargeKeys = !gLargeKeys; break;
        case 3: LaunchCmdLine(L"cmd.exe"); break;
        case 4: LaunchCmdLine(L"notepad.exe"); break;
        case 5: LaunchCmdLine(L"taskmgr.exe"); break;
        case 6: LaunchCmdLine(L"cmd.exe /k diskpart"); break;
        case 7: LaunchCmdLine(L"cmd.exe /c X:\\Windows\\System32\\savelog.cmd"); break;
        case 8: LaunchCmdLine(L"wpeutil reboot"); break;
        case 9: LaunchCmdLine(L"wpeutil shutdown"); break;
      }
      RepositionWindows();
    }
    return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

void WinMainCRTStartup(void) {
  WriteSmallLog(L"X:\\winpe_ui.log", "AmiaXfWinPE v6: ENTRY OK\r\n");
  HINSTANCE hInst = GetModuleHandleW(NULL);
  gScrW = GetSystemMetrics(SM_CXSCREEN);
  gScrH = GetSystemMetrics(SM_CYSCREEN);
  if (gScrW <= 0) gScrW = 720;
  if (gScrH <= 0) gScrH = 1520;

  // Position initial cmd.exe cleanly between notch (52px) and minimalist 52px bottom bar
  HWND hCmd = FindWindowW(L"ConsoleWindowClass", NULL);
  if (hCmd) {
    MoveWindow(hCmd, 0, 52, gScrW, gScrH - 52 - 54, TRUE);
  }

  WNDCLASSEXW wc;
  ZeroMemLocal(&wc, sizeof(wc));
  wc.cbSize = sizeof(wc);
  wc.style = CS_HREDRAW | CS_VREDRAW;
  wc.hInstance = hInst;

  wc.lpfnWndProc = DockWndProc; wc.lpszClassName = L"AmiaXfDock"; RegisterClassExW(&wc);
  wc.lpfnWndProc = KbWndProc;   wc.lpszClassName = L"AmiaXfKb";   RegisterClassExW(&wc);
  wc.lpfnWndProc = MenuWndProc; wc.lpszClassName = L"AmiaXfMenu"; RegisterClassExW(&wc);

  DWORD exStyle = WS_EX_TOPMOST | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW;
  gHwndDock = CreateWindowExW(exStyle, L"AmiaXfDock", L"Dock", WS_POPUP | WS_VISIBLE, 0, gScrH - 52, gScrW, 52, NULL, NULL, hInst, NULL);
  gHwndKb   = CreateWindowExW(exStyle, L"AmiaXfKb",   L"KB",   WS_POPUP,              0, gScrH - 348, gScrW, 296, NULL, NULL, hInst, NULL);
  gHwndMenu = CreateWindowExW(exStyle, L"AmiaXfMenu", L"Menu", WS_POPUP,              12, gScrH - 456, 308, 396, NULL, NULL, hInst, NULL);

  ShowWindow(gHwndDock, SW_SHOWNOACTIVATE);
  UpdateWindow(gHwndDock);

  SetTimer(gHwndDock, 1, 1000, NULL);
  RepositionWindows();
  WriteSmallLog(L"X:\\winpe_ui.log", (gHwndDock && gHwndKb) ? "AmiaXfWinPE v6: MINIMAL BAR READY (KB HIDDEN)\r\n" : "AmiaXfWinPE v6: CreateWindowExW FAILED\r\n");

  HANDLE hTh = CreateThread(NULL, 0, TouchThreadProc, NULL, 0, NULL);
  if (hTh) CloseHandle(hTh);

  MSG msg;
  while (GetMessageW(&msg, NULL, 0, 0) > 0) {
    TranslateMessage(&msg);
    DispatchMessageW(&msg);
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
