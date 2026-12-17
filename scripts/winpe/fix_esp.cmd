@echo off
setlocal enabledelayedexpansion
echo ============================================================
echo   AmiaXf Win11 Final Fix: Set Real GPT EFI System Partition
echo   (Fixes spbcd.dll 0xC0000452 -> Enter Full Win11 Desktop!)
echo ============================================================
set ESP=
set WIN=
for %%d in (C D E F G S W) do (
  if exist %%d:\EFI\Microsoft\Boot\BCD.win11 set ESP=%%d:
  if exist %%d:\Windows\System32\config\SYSTEM set WIN=%%d:
)
echo Detected ESP=%ESP%  WIN=%WIN%
if "%WIN%"=="" (
  echo ERROR: Windows 11 NTFS partition not found!
  exit /b 1
)
echo [1/5] Repairing NTFS volume %WIN% with chkdsk /f ...
chkdsk %WIN% /f
echo [2/5] Updating SYSTEM, SOFTWARE ^& Default User hives (QuickEdit=0, ImageState)...
reg load HKLM\OFF_SYS %WIN%\Windows\System32\config\SYSTEM || goto :err
reg add HKLM\OFF_SYS\ControlSet001\Services\fxppm /v Start /t REG_DWORD /d 3 /f
reg add HKLM\OFF_SYS\Setup\Status\ChildCompletion /v setup.exe /t REG_DWORD /d 1 /f
reg add HKLM\OFF_SYS\Setup\Status\SysprepStatus /v GeneralizationState /t REG_DWORD /d 4 /f
reg unload HKLM\OFF_SYS || goto :err

reg load HKLM\OFF_SW %WIN%\Windows\System32\config\SOFTWARE || goto :err
reg add HKLM\OFF_SW\Microsoft\Windows\CurrentVersion\Setup\State /v ImageState /t REG_SZ /d IMAGE_STATE_SPECIALIZE_RESEAL_TO_OOBE /f
reg unload HKLM\OFF_SW || goto :err

if exist %WIN%\Users\Default\NTUSER.DAT (
  reg load HKU\OFF_DEF %WIN%\Users\Default\NTUSER.DAT
  reg add HKU\OFF_DEF\Console /v QuickEdit /t REG_DWORD /d 0 /f
  reg unload HKU\OFF_DEF
)

echo [3/5] Restoring Windows 11 BCD on %ESP% (BEFORE setting ESP GUID)...
if not "%ESP%"=="" (
  copy /y %ESP%\EFI\Microsoft\Boot\BCD.win11 %ESP%\EFI\Microsoft\Boot\BCD >nul || goto :err
  echo Restored %ESP%\EFI\Microsoft\Boot\BCD from BCD.win11!
)

echo [4/5] Converting Disk 0 Partition 1 to official GPT EFI System Partition...
(
  echo select disk 0
  echo select partition 1
  echo set id=c12a7328-f81f-11d2-ba4b-00a0c93ec93b override
  echo detail partition
) > X:\dp_esp.txt
diskpart /s X:\dp_esp.txt || goto :err

echo [5/5] ALL DONE!!
echo ============================================================
echo   SUCCESS! Partition 1 is now an official GPT EFI System
echo   Partition (c12a7328-f81f-11d2-ba4b-00a0c93ec93b)!
echo   Tap [Menu] -^> Reboot (hold VolDown for Fastboot)
echo   and boot mu-silicium-olive.img to enter Win11 Desktop!
echo ============================================================
exit /b 0
:err
echo FAILED! Check output above.
reg unload HKLM\OFF_SYS >nul 2>&1
reg unload HKLM\OFF_SW >nul 2>&1
reg unload HKU\OFF_DEF >nul 2>&1
exit /b 1
