@echo off
title AmiaXf Windows PE 11 22H2 ARM64 - Redmi 8 (olive)
color 1F
echo ============================================================
echo   AmiaXf Windows PE 11 22H2 ARM64  ^|  Xiaomi Redmi 8 (olive)
echo   Based on Project Silicium v3.14  ^|  SDM439 8x Cortex-A53
echo ============================================================
echo [1] Checking Touch Driver (OliveTouch.sys)...
net start OliveTouch > X:\winpe_net.log 2>&1
type X:\winpe_net.log
echo [2] Launching Minimalist Bar ^& Touch immediately...
X:\Windows\System32\AmiaXfProbe.exe
start "" X:\Windows\System32\AmiaXfWinPE.exe
echo [3] Starting wpeinit in background ^& scanning SCSI microSD...
start /b wpeinit
ping -n 6 127.0.0.1 >nul
pnputil /scan-devices >nul 2>&1
ping -n 4 127.0.0.1 >nul
echo [4] OliveSdStor Native MicroSD Storport Status ^& Drives:
reg query HKLM\SYSTEM\CurrentControlSet\Services\OliveSdStor\Status 2>nul
pnputil /enum-devices /class SCSIAdapter
pnputil /enum-devices /class DiskDrive
reg query HKLM\SYSTEM\CurrentControlSet\Enum\SCSI /s /v HardwareID 2>nul
fsutil fsinfo drives
call X:\Windows\System32\savelog.cmd
echo.
echo READY! Tap [Menu] or [Keyboard] on the bottom bar.
echo.
