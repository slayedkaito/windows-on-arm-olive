@echo off
setlocal
echo ============================================================
echo   STEP 1: Partition microSD (Disk 0) for Full Win11 21H2
echo   Layout: [384MB FAT32 ESP] + [4.75GB NTFS] + [~2.36GB STAGE]
echo   (Android internal eMMC is NOT connected and 100%% SAFE!)
echo ============================================================
set SRC=
for %%d in (C D E F G) do (
  if exist %%d:\sources\boot.wim set SRC=%%d:
)
if "%SRC%"=="" (
  echo ERROR: \sources\boot.wim not found on any microSD drive! Aborting safely.
  exit /b 1
)
echo [1/4] Backing up WinPE boot files (~310 MB) from %SRC% to RAM (X:\esp_bak)...
rmdir /s /q X:\esp_bak >nul 2>&1
mkdir X:\esp_bak\sources
xcopy /e /i /h /y %SRC%\EFI X:\esp_bak\EFI >nul || goto :err
if exist %SRC%\Boot xcopy /e /i /h /y %SRC%\Boot X:\esp_bak\Boot >nul
if exist %SRC%\bootmgr.efi copy /y %SRC%\bootmgr.efi X:\esp_bak\ >nul
copy /y %SRC%\sources\boot.wim X:\esp_bak\sources\boot.wim >nul || goto :err
echo [2/4] Partitioning Disk 0 (microSD) as GPT...
(
  echo select disk 0
  echo clean
  echo convert gpt
  echo create partition primary size=384
  echo format fs=fat32 quick label=AMIAXF_ESP
  echo assign letter=S
  echo create partition primary size=4750
  echo format fs=ntfs quick label=WIN11_ARM64
  echo assign letter=W
  echo create partition primary
  echo format fs=fat32 quick label=WIN11_STAGE
  echo assign letter=T
  echo list partition
) > X:\dp_step1.txt
diskpart /s X:\dp_step1.txt || goto :err
echo [3/4] Restoring WinPE rescue boot files to S:\ (384MB ESP)...
xcopy /e /i /h /y X:\esp_bak\EFI S:\EFI >nul || goto :err
if exist X:\esp_bak\Boot xcopy /e /i /h /y X:\esp_bak\Boot S:\Boot >nul
if exist X:\esp_bak\bootmgr.efi copy /y X:\esp_bak\bootmgr.efi S:\ >nul
mkdir S:\sources >nul 2>&1
copy /y X:\esp_bak\sources\boot.wim S:\sources\boot.wim >nul || goto :err
rmdir /s /q X:\esp_bak >nul 2>&1
echo [4/4] DONE! MicroSD partitioned cleanly:
echo   S: = 384MB FAT32 ESP (WinPE + UEFI Boot)
echo   W: = 4.75GB NTFS (Windows 11 21H2 target; expands to ~7.1GB in Step 2!)
echo   T: = ~2.36GB FAT32 Staging (reboot to Android ^& push win11_21h2_ultralite.esd here!)
exit /b 0
:err
echo FAILED! Check error above.
exit /b 1
