// ARM64 Linux Image BootShim for Xiaomi Redmi 8 (olive / SDM439) -> Project Mu / Silicium
// Loaded by Qualcomm LK at 0x10080000 (text_offset = 0x8000); copies FD to 0x20000000 and jumps.

.text
.align 4
_Head:
  adr   x1, _Payload
  b     _Start

  .quad 0x0000000000008000  // text_offset = 32 KB (matches stock Redmi 8 LK!)
  .quad 0x0000000000401000  // image_size  = 4 MB + 4 KB
  .quad 0x000000000000000A  // flags: LE, 4K pages
  .quad 0                   // res2
  .quad 0                   // res3
  .quad 0                   // res4
  .ascii "ARM\x64"          // magic
  .long 0                   // res5

_Start:
  // 1. Immediately pet & disable Qualcomm KPSS watchdog (0x0B017000)
  ldr   x9, =0x0B017000
  mov   w10, #1
  str   w10, [x9, #0x04]
  str   wzr, [x9, #0x08]
  dsb   sy

  // 2. Copy SILICIUM_UEFI.fd (4 MB) from _Payload to FD_BASE (0x20000000)
  mov   x4, x1
  ldr   x5, =0x20000000
  cmp   x4, x5
  beq   _Jump
  ldr   x6, =0x00400000

_CopyLoop:
  ldp   x2, x3, [x4], #16
  stp   x2, x3, [x5], #16
  subs  x6, x6, #16
  b.ne  _CopyLoop

  dsb   sy
  isb

_Jump:
  ldr   x5, =0x20000000
  br    x5

_Dead:
  b     _Dead

  .ltorg

.align 12
_Payload:
