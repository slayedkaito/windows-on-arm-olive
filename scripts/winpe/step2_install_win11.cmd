@echo off
setlocal enabledelayedexpansion
echo ============================================================
echo   STEP 2: Deploy Windows 11 21H2 ARM64 Ultra-Lite (CompactOS)
echo ============================================================
set ESD=
for %%d in (T D E F G C) do (
  if exist %%d:\win11_21h2_ultralite.esd set ESD=%%d:\win11_21h2_ultralite.esd
)
if "%ESD%"=="" (
  echo ERROR: win11_21h2_ultralite.esd not found on any drive!
  exit /b 1
)
echo Found ESD: %ESD%
(
  echo select disk 0
  echo select partition 1
  echo assign letter=S
  echo select partition 2
  echo format fs=ntfs quick label=WIN11_ARM64
  echo assign letter=W
) > X:\dp_letters.txt
diskpart /s X:\dp_letters.txt >nul
echo [1/3] Applying Windows 11 21H2 ARM64 Ultra-Lite with CompactOS LZX to W:\ ...
dism /Apply-Image /ImageFile:"%ESD%" /Index:1 /ApplyDir:W:\ /Compact || goto :err
echo [2/3] Configuring UEFI Bootloader (S:\EFI) with testsigning + nointegritychecks...
if exist S:\EFI\Microsoft\Boot\BCD copy /y S:\EFI\Microsoft\Boot\BCD S:\EFI\Microsoft\Boot\BCD.winpe >nul
bcdboot W:\Windows /s S: /f UEFI || goto :err
bcdedit /store S:\EFI\Microsoft\Boot\BCD /set {default} testsigning on
bcdedit /store S:\EFI\Microsoft\Boot\BCD /set {default} nointegritychecks on
bcdedit /store S:\EFI\Microsoft\Boot\BCD /set {default} bootmenupolicy legacy
bcdedit /store S:\EFI\Microsoft\Boot\BCD /set {bootmgr} timeout 5
echo [3/3] Deleting temp staging partition 3 ^& expanding W:\ to FULL 6.8 GB NTFS...
(
  echo select disk 0
  echo select partition 3
  echo delete partition override
  echo select partition 2
  echo extend
  echo list volume
) > X:\dp_extend.txt
diskpart /s X:\dp_extend.txt
echo.
echo ============================================================
echo   SUCCESS! Full Windows 11 21H2 ARM64 Ultra-Lite installed!
echo   Reboot to fastboot & boot mu-silicium-olive.img to enter Win11!
echo ============================================================
exit /b 0
:err
echo INSTALL FAILED! Check output above.
exit /b 1
