#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/DebugLib.h>
#include <Library/IoLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/MemoryMapHelperLib.h>
#include <Library/PcdLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/DevicePath.h>
#include <Configuration/BootDevices.h>
#include <OliveProtocols.h>
#include <OliveSplashLogo.h>

// Hardware-verified SDM439 / MSM8937 MDSS & GCC registers (from olive fdt.dts + lk2nd msm8952)
#define GCC_MDSS_AHB_CBCR      0x0184D07CULL
#define GCC_MDSS_MDP_CBCR      0x0184D088ULL
#define MDSS_BASE              0x01A00000ULL
#define MDP_CTL_0_BASE         0x01A02000ULL
#define CTL_FLUSH_OFF          0x0018ULL

#define SSPP_SRC_XY_OFF        0x0008ULL
#define SSPP_SRC0_ADDR_OFF     0x0014ULL
#define SSPP_SRC_YSTRIDE0_OFF  0x0024ULL
#define SSPP_SRC_FORMAT_OFF    0x0030ULL
#define SSPP_SRC_UNPACK_OFF    0x0034ULL

// MDP5 32bpp XRGB8888 opaque (8-8-8-8, BPP=4, UNPACK_COUNT=4, UNPACK_TIGHT=1, ALPHA_EN=0)
// Memory order [B, G, R, X] == UEFI PixelBlueGreenRedReserved8BitPerColor (Windows ARM64 native!)
#define MDP5_FMT_XRGB8888      0x000236FFU
#define MDP5_UNPACK_BGRX       0x03020001U

typedef struct {
  EFI_GRAPHICS_OUTPUT_PROTOCOL         Gop;
  EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE    Mode;
  EFI_GRAPHICS_OUTPUT_MODE_INFORMATION Info;
  UINT32                               Width;
  UINT32                               Height;
  UINTN                                Stride;
  UINTN                                Bpp;
} OLIVE_FB_INSTANCE;

STATIC OLIVE_FB_INSTANCE      mFb;
STATIC OLIVE_FB_DIAG_PROTOCOL mFbDiag;

STATIC
EFI_STATUS
EFIAPI
OliveFbQueryMode (
  IN  EFI_GRAPHICS_OUTPUT_PROTOCOL         *This,
  IN  UINT32                               ModeNumber,
  OUT UINTN                                *SizeOfInfo,
  OUT EFI_GRAPHICS_OUTPUT_MODE_INFORMATION **Info
  )
{
  if (This == NULL || Info == NULL || SizeOfInfo == NULL || ModeNumber >= This->Mode->MaxMode) {
    return EFI_INVALID_PARAMETER;
  }
  *SizeOfInfo = sizeof (EFI_GRAPHICS_OUTPUT_MODE_INFORMATION);
  *Info       = AllocateCopyPool (*SizeOfInfo, This->Mode->Info);
  return (*Info == NULL) ? EFI_OUT_OF_RESOURCES : EFI_SUCCESS;
}

STATIC
EFI_STATUS
EFIAPI
OliveFbSetMode (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL *This,
  IN UINT32                       ModeNumber
  )
{
  if (This == NULL || ModeNumber >= This->Mode->MaxMode) {
    return EFI_INVALID_PARAMETER;
  }
  return EFI_SUCCESS;
}

STATIC
EFI_STATUS
EFIAPI
OliveFbBlt (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL      *This,
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL     *BltBuffer OPTIONAL,
  IN EFI_GRAPHICS_OUTPUT_BLT_OPERATION BltOperation,
  IN UINTN                             SourceX,
  IN UINTN                             SourceY,
  IN UINTN                             DestinationX,
  IN UINTN                             DestinationY,
  IN UINTN                             Width,
  IN UINTN                             Height,
  IN UINTN                             Delta OPTIONAL
  )
{
  UINT8 *Fb;
  UINTN Y;
  UINTN X;
  UINTN Bpp = mFb.Bpp;

  if (This == NULL) {
    return EFI_INVALID_PARAMETER;
  }

  // Protect aesthetic AmiaXf Boot Splash from BdsDxe/GraphicsConsole black ClearScreen!
  if (mFbDiag.SplashLock && !mFbDiag.UiBypassClip) {
    return EFI_SUCCESS;
  }

  // AmiaXf UEFI Shell UI Viewport Protection:
  // GraphicsConsoleDxe Mode 0 (80x25 = 640x475) draws at Y = 522..997.
  // Shift by -318 px into framed Terminal Card (Y = 176..716) and never wipe Header/OSK/Nav!
  if (mFbDiag.ShellUiActive && !mFbDiag.UiBypassClip) {
    if (BltOperation == EfiBltVideoFill && DestinationX == 0 && DestinationY == 0 && Width >= 700 && Height >= 1400) {
      DestinationX = 28;
      DestinationY = 176;
      Width        = 664;
      Height       = 540;
    } else {
      if (DestinationY >= 318) {
        DestinationY -= 318;
      } else {
        return EFI_SUCCESS;
      }
      if (BltOperation == EfiBltVideoToVideo) {
        if (SourceY >= 318) {
          SourceY -= 318;
        } else {
          return EFI_SUCCESS;
        }
      }
      if (DestinationY < 176 || DestinationY >= 716) {
        return EFI_SUCCESS;
      }
      if (DestinationY + Height > 716) {
        Height = 716 - DestinationY;
      }
      if (BltOperation == EfiBltVideoToVideo && (SourceY < 176 || SourceY >= 716)) {
        return EFI_SUCCESS;
      }
      if (BltOperation == EfiBltVideoToVideo && SourceY + Height > 716) {
        Height = 716 - SourceY;
      }
    }
  }

  if (DestinationX >= mFb.Width || DestinationY >= mFb.Height) {
    return EFI_SUCCESS;
  }
  if (DestinationX + Width > mFb.Width) {
    Width = mFb.Width - DestinationX;
  }
  if (DestinationY + Height > mFb.Height) {
    Height = mFb.Height - DestinationY;
  }

  Fb = (UINT8 *)(UINTN)This->Mode->FrameBufferBase;
  if (Delta == 0) {
    Delta = Width * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL);
  }

  switch (BltOperation) {
    case EfiBltVideoFill:
      if (BltBuffer == NULL) {
        return EFI_INVALID_PARAMETER;
      }
      if (Bpp == 4) {
        UINT32 Px32 = ((UINT32)0xFFU << 24) |
                      ((UINT32)BltBuffer->Red << 16) |
                      ((UINT32)BltBuffer->Green << 8) |
                      (UINT32)BltBuffer->Blue;
        for (Y = 0; Y < Height; Y++) {
          UINT32 *Row32 = (UINT32 *)(Fb + (DestinationY + Y) * mFb.Stride + DestinationX * 4);
          for (X = 0; X < Width; X++) {
            Row32[X] = Px32;
          }
        }
      } else {
        for (Y = 0; Y < Height; Y++) {
          UINT8 *Row = Fb + (DestinationY + Y) * mFb.Stride + DestinationX * 3;
          for (X = 0; X < Width; X++) {
            Row[X * 3 + 0] = BltBuffer->Red;
            Row[X * 3 + 1] = BltBuffer->Blue;
            Row[X * 3 + 2] = BltBuffer->Green;
          }
        }
      }
      break;

    case EfiBltVideoToBltBuffer:
      if (BltBuffer == NULL) {
        return EFI_INVALID_PARAMETER;
      }
      for (Y = 0; Y < Height; Y++) {
        UINT8 *Src = Fb + (SourceY + Y) * mFb.Stride + SourceX * Bpp;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Dst =
          (EFI_GRAPHICS_OUTPUT_BLT_PIXEL *)((UINT8 *)BltBuffer + (DestinationY + Y) * Delta) + DestinationX;
        if (Bpp == 4) {
          CopyMem (Dst, Src, Width * 4);
        } else {
          for (X = 0; X < Width; X++) {
            Dst[X].Red      = Src[X * 3 + 0];
            Dst[X].Blue     = Src[X * 3 + 1];
            Dst[X].Green    = Src[X * 3 + 2];
            Dst[X].Reserved = 0xFF;
          }
        }
      }
      break;

    case EfiBltBufferToVideo:
      if (BltBuffer == NULL) {
        return EFI_INVALID_PARAMETER;
      }
      for (Y = 0; Y < Height; Y++) {
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Src =
          (EFI_GRAPHICS_OUTPUT_BLT_PIXEL *)((UINT8 *)BltBuffer + (SourceY + Y) * Delta) + SourceX;
        UINT8 *Dst = Fb + (DestinationY + Y) * mFb.Stride + DestinationX * Bpp;
        if (Bpp == 4) {
          CopyMem (Dst, Src, Width * 4);
        } else {
          for (X = 0; X < Width; X++) {
            Dst[X * 3 + 0] = Src[X].Red;
            Dst[X * 3 + 1] = Src[X].Blue;
            Dst[X * 3 + 2] = Src[X].Green;
          }
        }
      }
      break;

    case EfiBltVideoToVideo:
      for (Y = 0; Y < Height; Y++) {
        UINTN SrcY = (DestinationY > SourceY) ? (SourceY + Height - 1 - Y) : (SourceY + Y);
        UINTN DstY = (DestinationY > SourceY) ? (DestinationY + Height - 1 - Y) : (DestinationY + Y);
        UINT8 *Src = Fb + SrcY * mFb.Stride + SourceX * Bpp;
        UINT8 *Dst = Fb + DstY * mFb.Stride + DestinationX * Bpp;
        CopyMem (Dst, Src, Width * Bpp);
      }
      break;

    default:
      return EFI_INVALID_PARAMETER;
  }

  return EFI_SUCCESS;
}

STATIC BOOLEAN
ProbeActiveMdssPipe (
  OUT UINT64  *OutPipeBase,
  OUT UINT32  *OutFlushBit,
  OUT UINT32  *OutOrigSrc0,
  OUT UINT32  *OutOrigFmt
  )
{
  STATIC CONST UINT32 PipeOffs[4]  = { 0x15000U, 0x05000U, 0x25000U, 0x17000U }; // RGB0, VIG0, DMA0, RGB1
  STATIC CONST UINT32 FlushBits[4] = { (1U << 3), (1U << 0), (1U << 11), (1U << 4) };
  UINT32              Timeout;
  UINTN               i;

  // Ensure GCC_MDSS_AHB_CBCR is ON before touching any 0x01A00000 MDSS register
  if ((MmioRead32 ((UINTN)GCC_MDSS_AHB_CBCR) & (1U << 31)) != 0) {
    MmioOr32 ((UINTN)GCC_MDSS_AHB_CBCR, 1U);
    for (Timeout = 500; Timeout > 0; Timeout--) {
      if ((MmioRead32 ((UINTN)GCC_MDSS_AHB_CBCR) & (1U << 31)) == 0) break;
      gBS->Stall (10);
    }
  }
  if (((MmioRead32 ((UINTN)GCC_MDSS_AHB_CBCR) | MmioRead32 ((UINTN)GCC_MDSS_MDP_CBCR)) & (1U << 31)) != 0) {
    return FALSE;
  }

  for (i = 0; i < 4; i++) {
    UINT64 PipeBase = MDSS_BASE + (UINT64)PipeOffs[i];
    UINT32 Src0     = MmioRead32 ((UINTN)(PipeBase + SSPP_SRC0_ADDR_OFF));
    UINT32 Fmt      = MmioRead32 ((UINTN)(PipeBase + SSPP_SRC_FORMAT_OFF));
    if (Src0 >= 0x8F000000U && Src0 < 0x91400000U) {
      *OutPipeBase = PipeBase;
      *OutFlushBit = FlushBits[i];
      *OutOrigSrc0 = Src0;
      *OutOrigFmt  = Fmt;
      return TRUE;
    }
  }
  return FALSE;
}

EFI_STATUS
EFIAPI
OliveSimpleFbDxeInitialize (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS                   Status;
  EFI_MEMORY_REGION_DESCRIPTOR FbRegion;
  EFI_PHYSICAL_ADDRESS         DispBase      = 0x90000000ULL;
  EFI_PHYSICAL_ADDRESS         FbBase;
  UINT64                       FbSize;
  UINTN                        Stride;
  UINTN                        Bpp;
  BOOLEAN                      Use32Bpp      = FALSE;
  UINT64                       ActivePipe    = 0;
  UINT32                       ActiveFlush   = 0;
  UINT32                       OrigSrc0      = 0;
  UINT32                       OrigFmt       = 0;
  UINT32                       Width         = FixedPcdGet32 (PcdFrameBufferWidth);
  UINT32                       Height        = FixedPcdGet32 (PcdFrameBufferHeight);

  ZeroMem (&FbRegion, sizeof (FbRegion));
  if (!EFI_ERROR (LocateMemoryRegionByName ("Display Reserved", &FbRegion)) && FbRegion.Address != 0) {
    DispBase = FbRegion.Address;
  }

  if (ProbeActiveMdssPipe (&ActivePipe, &ActiveFlush, &OrigSrc0, &OrigFmt)) {
    // True 32bpp Linear Framebuffer (BGRA8888 / PixelBlueGreenRedReserved8BitPerColor)!
    // Place at DispBase + 4 MB (0x90400000) so rendering finishes BEFORE atomic VSYNC switch!
    Use32Bpp = TRUE;
    FbBase   = DispBase + 0x00400000ULL;
    FbSize   = ((UINT64)Width * (UINT64)Height * 4ULL + 0xFFFULL) & ~0xFFFULL;
    Stride   = (UINTN)Width * 4U;
    Bpp      = 4;
  } else {
    // Safe fallback to verified 24bpp RBG mode if MDSS clocks are gated
    Use32Bpp = FALSE;
    FbBase   = DispBase + (720ULL - 72ULL) * 3ULL;
    FbSize   = 0x01400000ULL - (720ULL - 72ULL) * 3ULL;
    Stride   = (UINTN)Width * 3U;
    Bpp      = 3;
  }

  ZeroMem (&mFbDiag, sizeof (mFbDiag));
  mFbDiag.FbBase  = (UINT64)FbBase;
  mFbDiag.Stride  = (UINT32)Stride;
  mFbDiag.Bpp     = (UINT32)Bpp;
  mFbDiag.PipeOff = Use32Bpp ? (UINT32)(ActivePipe - MDSS_BASE) : 0x798U;
  mFbDiag.SrcXy   = OrigSrc0;
  mFbDiag.SrcFmt  = Use32Bpp ? 32U : 24U;

  ZeroMem (&mFb, sizeof (mFb));
  mFb.Width  = Width;
  mFb.Height = Height;
  mFb.Stride = Stride;
  mFb.Bpp    = Bpp;

  mFb.Info.Version              = 0;
  mFb.Info.HorizontalResolution = mFb.Width;
  mFb.Info.VerticalResolution   = mFb.Height;
  mFb.Info.PixelFormat          = Use32Bpp ? PixelBlueGreenRedReserved8BitPerColor : PixelBltOnly;
  mFb.Info.PixelsPerScanLine    = mFb.Width;

  mFb.Mode.MaxMode         = 1;
  mFb.Mode.Mode            = 0;
  mFb.Mode.Info            = &mFb.Info;
  mFb.Mode.SizeOfInfo      = sizeof (mFb.Info);
  mFb.Mode.FrameBufferBase = FbBase;
  mFb.Mode.FrameBufferSize = FbSize;

  mFb.Gop.QueryMode = OliveFbQueryMode;
  mFb.Gop.SetMode   = OliveFbSetMode;
  mFb.Gop.Blt       = OliveFbBlt;
  mFb.Gop.Mode      = &mFb.Mode;

  // Draw Aesthetic Anime AmiaXf UEFI Boot Splash into the framebuffer BEFORE switching MDSS!
  {
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL Bg    = { 0xFB, 0xF8, 0xF6, 0xFF };
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL Track = { 0xEC, 0xE2, 0xE8, 0xFF };
    UINT8  *FbBasePtr = (UINT8 *)(UINTN)mFb.Mode.FrameBufferBase;
    UINT32 X0 = (mFb.Width  > OLIVE_LOGO_W) ? ((mFb.Width  - OLIVE_LOGO_W) / 2) : 0;
    UINT32 Y0 = 380;
    UINT32 Pos = 0, PxIdx = 0, TotalPx = OLIVE_LOGO_W * OLIVE_LOGO_H;
    UINT32 BarX = 160, BarY = Y0 + OLIVE_LOGO_H + 36, BarW = 400, BarH = 10;
    UINT32 x;

    OliveFbBlt (&mFb.Gop, &Bg, EfiBltVideoFill, 0, 0, 0, 0, mFb.Width, mFb.Height, 0);

    // Top & bottom subtle Pink -> Emerald gradient accent strips
    for (x = 0; x < mFb.Width; x++) {
      EFI_GRAPHICS_OUTPUT_BLT_PIXEL Grad;
      Grad.Red      = (UINT8)(236 - (220 * x) / mFb.Width);
      Grad.Green    = (UINT8)(72  + (113 * x) / mFb.Width);
      Grad.Blue     = (UINT8)(153 - (24  * x) / mFb.Width);
      Grad.Reserved = 0xFF;
      OliveFbBlt (&mFb.Gop, &Grad, EfiBltVideoFill, 0, 0, x, 0, 1, 6, 0);
      OliveFbBlt (&mFb.Gop, &Grad, EfiBltVideoFill, 0, 0, x, mFb.Height - 6, 1, 6, 0);
    }

    // Decode RLE Anime Splash Logo (32bpp linear BGRX or 24bpp RBG fallback)
    while (Pos + 3 < OLIVE_LOGO_RLE_SIZE && PxIdx < TotalPx) {
      UINT32 Cnt = mOliveLogoRle[Pos];
      UINT8  R   = mOliveLogoRle[Pos + 1];
      UINT8  G   = mOliveLogoRle[Pos + 2];
      UINT8  B   = mOliveLogoRle[Pos + 3];
      UINT32 k;
      Pos += 4;
      if (mFb.Bpp == 4) {
        UINT32 Px32 = ((UINT32)0xFFU << 24) | ((UINT32)R << 16) | ((UINT32)G << 8) | (UINT32)B;
        for (k = 0; k < Cnt && PxIdx < TotalPx; k++, PxIdx++) {
          UINT32 lx = X0 + (PxIdx % OLIVE_LOGO_W);
          UINT32 ly = Y0 + (PxIdx / OLIVE_LOGO_W);
          *(UINT32 *)(FbBasePtr + ly * mFb.Stride + lx * 4) = Px32;
        }
      } else {
        for (k = 0; k < Cnt && PxIdx < TotalPx; k++, PxIdx++) {
          UINT32 lx = X0 + (PxIdx % OLIVE_LOGO_W);
          UINT32 ly = Y0 + (PxIdx / OLIVE_LOGO_W);
          UINT8  *P = FbBasePtr + ly * mFb.Stride + lx * 3;
          P[0] = R; P[1] = B; P[2] = G;
        }
      }
    }

    // Sleek Pink -> Emerald gradient loading progress bar (initial 65%)
    OliveFbBlt (&mFb.Gop, &Track, EfiBltVideoFill, 0, 0, BarX, BarY, BarW, BarH, 0);
    for (x = 0; x < 260; x++) {
      EFI_GRAPHICS_OUTPUT_BLT_PIXEL Grad;
      Grad.Red      = (UINT8)(236 - (220 * x) / BarW);
      Grad.Green    = (UINT8)(72  + (113 * x) / BarW);
      Grad.Blue     = (UINT8)(153 - (24  * x) / BarW);
      Grad.Reserved = 0xFF;
      OliveFbBlt (&mFb.Gop, &Grad, EfiBltVideoFill, 0, 0, BarX + x, BarY, 1, BarH, 0);
    }

    // Commit atomic 32bpp XRGB8888 Linear Framebuffer switch on next VSYNC!
    if (Use32Bpp) {
      UINT32 Timeout;
      MemoryFence ();
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC0_ADDR_OFF),    (UINT32)FbBase);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_XY_OFF),       0x00000000U);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_YSTRIDE0_OFF), (UINT32)Stride);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_FORMAT_OFF),   MDP5_FMT_XRGB8888);
      MmioWrite32 ((UINTN)(ActivePipe + SSPP_SRC_UNPACK_OFF),   MDP5_UNPACK_BGRX);
      MemoryFence ();
      MmioWrite32 ((UINTN)(MDP_CTL_0_BASE + CTL_FLUSH_OFF),     ActiveFlush);
      for (Timeout = 400; Timeout > 0; Timeout--) {
        if ((MmioRead32 ((UINTN)(MDP_CTL_0_BASE + CTL_FLUSH_OFF)) & ActiveFlush) == 0) {
          break;
        }
        gBS->Stall (100);
      }
    }

    // Lock splash until DeviceBootManager finishes boot animation -> ZERO blackscreen flash!
    mFbDiag.SplashLock = TRUE;
  }

  Status = gBS->InstallMultipleProtocolInterfaces (
                  &ImageHandle,
                  &gEfiDevicePathProtocolGuid,
                  &DisplayDevicePath,
                  &gEfiGraphicsOutputProtocolGuid,
                  &mFb.Gop,
                  &gOliveFbDiagProtocolGuid,
                  &mFbDiag,
                  NULL
                  );
  return Status;
}
