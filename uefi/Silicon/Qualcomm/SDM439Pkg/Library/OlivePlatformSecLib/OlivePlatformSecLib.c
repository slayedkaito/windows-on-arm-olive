#include <Library/IoLib.h>
#include <Library/PlatformSecLib.h>

#define QCOM_WDT0_RST  0x0B017004ULL
#define QCOM_WDT0_EN   0x0B017008ULL

VOID
PlatformInitialize (
  VOID
  )
{
  // Pet & disable Qualcomm KPSS watchdog before MMU/DXE
  MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);
  MmioWrite32 ((UINTN)QCOM_WDT0_EN, 0);
}
