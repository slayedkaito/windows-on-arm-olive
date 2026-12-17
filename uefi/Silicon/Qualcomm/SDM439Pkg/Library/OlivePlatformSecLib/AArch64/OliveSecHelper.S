#include <AsmMacroLib.h>

// Qualcomm KPSS Watchdog @ 0x0B017000 (bark-time = 11s from LK)
ASM_FUNC (PlatformAssemblyInitialize)
  ldr   x9, =0x0B017000
  mov   w10, #1
  str   w10, [x9, #0x04]    // WDT0_RST = 1 (pet)
  str   wzr, [x9, #0x08]    // WDT0_EN  = 0 (disable)
  dsb   sy
  ret
