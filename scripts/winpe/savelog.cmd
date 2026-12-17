@echo off
setlocal
set OUT=X:\winpe_log.txt
(
  echo === AmiaXf WinPE 11 22H2 ARM64 Snapshot ^(Redmi 8 olive^) ===
  ver
  echo Arch=%PROCESSOR_ARCHITECTURE% Cores=%NUMBER_OF_PROCESSORS%
  echo --- [1] net start OliveTouch ---
  if exist X:\winpe_net.log type X:\winpe_net.log
  echo --- [2] AmiaXfWinPE UI ^& Touch Status ---
  if exist X:\winpe_ui.log type X:\winpe_ui.log
  if exist X:\winpe_touch.log type X:\winpe_touch.log
  echo --- [3] OliveSdStor Telemetry ^& Mounted Drives ---
  X:\Windows\System32\AmiaXfProbe.exe
  reg query HKLM\SYSTEM\CurrentControlSet\Services\OliveSdStor\Status 2>nul
  fsutil fsinfo drives
  pnputil /enum-devices /class SCSIAdapter
  pnputil /enum-devices /class DiskDrive
  echo --- [4] ACPI Enumerated Devices ---
  reg query HKLM\SYSTEM\CurrentControlSet\Enum\ACPI /s /v HardwareID 2>nul
  echo === END SNAPSHOT ===
) > "%OUT%"
for %%d in (C D E F G H) do (
  if exist %%d:\EFI\Microsoft\Boot\BCD (
    copy /y "%OUT%" %%d:\winpe_log.txt >nul
  )
)
endlocal
