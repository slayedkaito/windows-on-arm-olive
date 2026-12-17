# Windows on ARM (WoA) for Xiaomi Redmi 8 (`olive` / SDM439)

> **Hardware-verified Full Windows 11 21H2 ARM64 Desktop + Native Touchscreen + microSD Boot + Manga-style Dual-Boot Helper App — powered by AmiaXf UEFI v3.16 (Based on Project Mu / Project Silicium).**

[![Device](https://img.shields.io/badge/Device-Xiaomi%20Redmi%208%20(olive)-FF69B4?style=flat-square)](#hardware-support-status)
[![SoC](https://img.shields.io/badge/SoC-Qualcomm%20SDM439%20(8x%20A53)-10B981?style=flat-square)](#hardware-support-status)
[![UEFI](https://img.shields.io/badge/UEFI-AmiaXf%20UEFI%20v3.16-EC4899?style=flat-square)](#quick-start-prebuilt-via-github-releases)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](#license--legal-notice)

> [!WARNING]
> **Performance & Storage Disclaimer (microSD Only — Play It Safe!)**
> - This setup installs and runs Windows 11 **entirely from the microSD card** (via `OliveSdStor3.sys` on SDCC2 at `19.2 MHz`), so **installation, booting, and overall UI/disk performance will be very slow** — especially on older or low-class microSD cards.
> - **Why microSD instead of internal storage?** Because I intentionally want to **play it safe** and avoid modifying Android's internal eMMC (`SDC1`). In this build, eMMC is enforced read-only in UEFI (`OliveSdhciDxe`) and hidden from Windows via ACPI (`_STA = 0x00`), so Windows only sees the SDCC2 microSD slot.
> - If you want faster performance by installing Windows onto an **internal eMMC partition**, feel free to research and modify the UEFI/ACPI/storage driver yourself at your own risk — this repository stays microSD-only for safety.

---

## Highlights

- **AmiaXf UEFI v3.16** (`mu-silicium-olive.img`, `1.20 MiB`, available in [GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)):
  - Based on **Project Mu / Project Silicium AArch64**, tailored for **Xiaomi Redmi 8 (`olive`)**.
  - **Fixes `HAL_INITIALIZATION_FAILED` (`0x5C, 0x113, 0x21`)** on Full Windows 11 ARM64 via `EFI_ACPI_6_3_GTDT_TIMER_FLAG_ALWAYS_ON_CAPABILITY` (`Gtdt.aslc`) + cleaned `Fadt.aslc` / `Dsdt.asl`.
  - **720×1520 32bpp GOP Linear Framebuffer**, `3658 MB` RAM Map with TZ/Modem `no-map` regions preserved, RPM-SMD PM8953 microSD power (`LDO11/LDO12 @ 2.95V`), Novatek NT36525B UEFI touchscreen, on-screen QWERTY keyboard, custom boot splash, 10s auto-boot, and clean Shutdown/Reboot (avoids EDL trap).
  - **eMMC Isolation**: Internal Android eMMC (`SDC1`) is read-only in UEFI (`OliveSdhciDxe`) and disabled in Windows ACPI (`_STA = 0x00`).
- **Custom Native Windows 11 ARM64 Drivers** (built from scratch with Clang/LLD — no WDK required):
  - `OliveSdStor3.sys`: Virtual Storport Miniport for Qualcomm SDCC2 microSD (`0x07864000`, `19.2 MHz`, `128 KB` max transfer, `SRB_RING_SIZE=64`).
  - `OliveTouch2.sys` *(experimental)*: Novatek NT36525B SPI 5-finger multitouch kernel driver via TLMM GPIO.
  - `AmiaXfTouch_v2.exe` *(experimental)*: Native Windows 11 `InitializeTouchInjection` / `InjectTouchInput` multitouch daemon with automatic `SendInput` mouse fallback.
  - `AmiaXfWinPE.exe`: WinPE touch bridge + minimalist bottom bar + floating QWERTY OSK.
- **AmiaXf Helper (`v1.4-manga`)** Android App (available in [GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)):
  - Manga-styled WoA dual-boot companion app with custom vector logo (Windows 4-pane + `Xf` ribbon + Katakana `アミア`).
  - **Embeds `mu-silicium-olive.img` v3.16 offline** inside the APK.
  - Enforces **`ro.product.device == olive`** and **`/recovery` size `>= 64 MB`** before flashing, auto-backups current recovery to `/sdcard/AmiaXfHelper/orangefox_backup.img`, and verifies full SHA-256 readback.
  - Read-only startup check + explicit confirmation dialogs on every action; tested on Android 16 (API 36) + KernelSU Next.

---

## Hardware Support Status

| Component | Status | Notes |
|---|---|---|
| **Display (720×1520 GOP)** | ✅ Working | Linear `BGRX8888` framebuffer (`Microsoft Basic Display`) |
| **CPU (8× Cortex-A53)** | ✅ Working | SMP via PSCI + ACPI `MADT`/`PPTT`/`GTDT` (`ALWAYS_ON`) |
| **RAM (3 / 4 GB)** | ✅ Working | `3658 MB` usable; TZ/Modem/ADSP regions excluded |
| **microSD Storage (SDCC2)** | ✅ Working | Tested on a **7.32 GiB (8 GB)** microSD card. Larger SDHC/SDXC cards (16–128 GB+) are supported dynamically in code *(experimental / untested on hardware)* |
| **Touchscreen (NT36525B)** | ✅ Working (1-finger) / 🧪 Experimental (5-finger) | Single-touch is hardware-verified on Full Windows 11 Desktop; 5-finger multitouch (`OliveTouch2.sys` + `AmiaXfTouch_v2.exe`) is **experimental** (pending hardware test) |
| **Charging** | ✅ Hardware Auto | PMI632 SMB5 charges automatically when plugged in (no OS status UI) |
| **Android Dual-Boot** | ✅ Working | Tethered `fastboot boot` or PC-free via `/recovery` slot (`AmiaXf Helper`) |
| **Internal eMMC (`SDC1`)** | 🔒 Isolated | Enforced read-only in UEFI and hidden (`_STA=0`) from Windows ACPI |
| **USB / Wi-Fi / Audio / GPU** | ❌ Not working | Disabled in ACPI (`_STA=0`) to avoid inbox driver BSODs |

---

## Known Issues

- **Slow boot & disk I/O**: On the tested **7.32 GiB microSD card**, real-world boot time to the Windows 11 Desktop is **~6–7 minutes**, and initial DISM image apply takes **~1–2 hours**.
- **Incorrect date & time (RTC)**: Windows does not currently sync with the Qualcomm PMIC RTC, so clock/date resets across boots.
- **No battery percentage or thermal sensors in Windows**: Battery level and SoC temperature are not exposed to Windows (charging still works via hardware PMIC).
- **No GPU acceleration / Wi-Fi / Audio / USB**: Graphics run on software `Microsoft Basic Display` (disabling transparency & animations via Upgrade Pack v2 is strongly recommended).

---

## Repository Structure

> Prebuilt binaries (`mu-silicium-olive.img`, `AmiaXfHelper.apk`, and `SHA256SUMS.txt`) are published in **[GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)** to keep the git repository lightweight.

```text
windows-on-arm-olive/
├── LICENSE                            # MIT License
├── uefi/
│   ├── Platforms/Xiaomi/olivePkg/     # Complete AmiaXf UEFI v3.16 platform source
│   ├── Silicon/Qualcomm/SDM439Pkg/    # SDM439 SDHCI + ResetSystem silicon package
│   ├── Resources/Configs/olive.toml   # Project Silicium device config
│   ├── bootshim/                      # 4 KB OliveBootShim.S, mkbootimg_olive.py, sanitized fdt.dtb
│   └── build_uefi.sh                  # 1-command reproducible UEFI builder (Linux / WSL)
├── drivers/
│   ├── src/                           # C sources: OliveSdStor3, OliveTouch2, AmiaXfTouch2, AmiaXfWinPE, AmiaXfProbe
│   ├── defs/                          # ARM64 import .def files (ntoskrnl, storport, kernel32, user32, gdi32)
│   └── build_drivers.sh               # Clang + LLD ARM64 builder (no WDK required)
├── prebuilt/
│   └── drivers/                       # Signed ARM64 .sys drivers, .exe helpers & public test .cer
├── amiaxf-helper-app/                 # Complete Android app source + amiaxf_logo.svg + build_apk.ps1
├── scripts/                           # WinPE deployer kit, Win11 21H2 Ultra-Lite & Upgrade Pack v2 scripts
└── docs/
    ├── INSTALL_GUIDE.md               # Complete English step-by-step installation guide
    ├── panduan_instalasi_win11_olive.md  # Full Indonesian step-by-step installation guide
    ├── memory_map.md                  # Redmi 8 (olive) hardware memory map
    └── progress.md                    # Complete engineering & debugging journal
```

---

## Quick Start (Prebuilt via GitHub Releases)

> 📖 **Full Step-by-Step Guide:**
> - **English (Primary):** [`docs/INSTALL_GUIDE.md`](docs/INSTALL_GUIDE.md)
> - **Bahasa Indonesia:** [`docs/panduan_instalasi_win11_olive.md`](docs/panduan_instalasi_win11_olive.md)

Download `mu-silicium-olive.img`, `AmiaXfHelper.apk`, and `SHA256SUMS.txt` from **[GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)** and verify checksums before use.

### Installation Flow Overview
1. **Prepare microSD** (tested on **7.32 GiB / 8 GB**; faster U3/A1 cards recommended — back up personal files first).
2. **Build WinPE Deployer + Win11 21H2 Ultra-Lite ESD** in Linux/WSL using `./scripts/build_winpe_olive_kit.py` and `./scripts/build_win11_21h2_ultralite.py` (see [`docs/INSTALL_GUIDE.md`](docs/INSTALL_GUIDE.md)).
3. **Install onto microSD directly on the phone** (no card reader required): boot `mu-silicium-olive.img` via Fastboot, run `step1_partition_sd.cmd`, push the ESD from Android, and run `step2_install_win11.cmd`.
4. **Apply Upgrade Pack v2** (`OliveSdStor3.sys`, `OliveTouch2.sys`, `AmiaXfTouch_v2.exe`, UI Turbo tweaks) via `./scripts/apply_upgrade_pack_v2.py`.
5. **Choose your daily boot method** (Option A tethered or Option B PC-free below).

### Option A — Tethered PC Boot (No Root, No Partition Flashing)
1. Unlock bootloader on Xiaomi Redmi 8 (`olive`).
2. Prepare your microSD with Windows 11 ARM64 following [`docs/INSTALL_GUIDE.md`](docs/INSTALL_GUIDE.md).
3. Boot **AmiaXf UEFI v3.16** temporarily in RAM:
   ```bash
   adb reboot bootloader
   fastboot boot mu-silicium-olive.img
   ```
4. Normal reboot/shutdown inside Windows 11 boots back into Android.

### Option B — PC-Free 1-Tap Dual-Boot (`AmiaXf Helper` via `/recovery` Slot)
1. Install `AmiaXfHelper.apk` (from [GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)) on your rooted Redmi 8 (`olive`) with KernelSU Next or Magisk.
2. Grant Superuser permission to **AmiaXf Helper** (startup is read-only; nothing is flashed without confirmation).
3. Tap **Backup Current Recovery** to save a verified `64 MB` backup to `/sdcard/AmiaXfHelper/orangefox_backup.img` *(also copy it to your PC!)*.
4. Tap **Install AmiaXf UEFI v3.16 to Recovery**:
   - The app checks **`ro.product.device == olive`** and **`/recovery` size `>= 64 MB`** before writing (blocking Redmi 8A `olivelite` or other phones), auto-backups recovery if missing, writes only to `/dev/block/by-name/recovery`, and verifies SHA-256 readback.
5. Tap **BOOT TO WINDOWS 11** anytime — or hold **Power + Volume Up** from powered off.

> [!IMPORTANT]
> **Recovery Slot Trade-offs:**
> - While AmiaXf UEFI is installed in `/recovery`, you **lose direct boot access to your normal custom recovery** (OrangeFox/TWRP). You can restore it anytime via **Restore OrangeFox Recovery** inside AmiaXf Helper, or boot it temporarily from PC via `fastboot boot orangefox_backup.img`.
> - **Stock MIUI ROMs** sometimes automatically overwrite `/recovery` back to stock recovery on Android boot (via `/system/recovery-from-boot.p` or `install-recovery.sh`).

---

## Building from Source

### 1. Build AmiaXf UEFI v3.16 (`mu-silicium-olive.img`)
On **Debian / Ubuntu / WSL2**:
```bash
sudo apt update && sudo apt install -y \
  git python3 python3-venv python3-pip clang lld llvm \
  gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu \
  acpica-tools nasm build-essential uuid-dev mono-complete

chmod +x uefi/build_uefi.sh
./uefi/build_uefi.sh RELEASE
```
Output: `uefi/out/mu-silicium-olive.img` (`1,257,472 bytes`).

### 2. Build Native Windows 11 ARM64 Drivers (`OliveSdStor3.sys`, `OliveTouch2.sys`, Helpers)
On **Debian / Ubuntu / WSL2** (no Microsoft WDK required; generates your own local Test-Signing CA):
```bash
sudo apt install -y clang lld llvm openssl osslsigncode
chmod +x drivers/build_drivers.sh
./drivers/build_drivers.sh
```
Outputs are placed in `drivers/out/` alongside your local Test-Signing CA (`olive_test.cer`).

### 3. Build Windows 11 21H2 ARM64 Ultra-Lite & WinPE Kit
Follow **[`docs/INSTALL_GUIDE.md`](docs/INSTALL_GUIDE.md)** (English) or **[`docs/panduan_instalasi_win11_olive.md`](docs/panduan_instalasi_win11_olive.md)** (Bahasa Indonesia) using the scripts in [`scripts/`](scripts/).

### 4. Build `AmiaXf Helper` Android APK
Download `mu-silicium-olive.img` from Releases (or build it via `uefi/build_uefi.sh`), place it at `amiaxf-helper-app/assets/mu-silicium-olive.img`, and run on **Windows PowerShell** (Android SDK API 34 + `build-tools 34.0.0` + JDK 11+):
```powershell
cd amiaxf-helper-app
.\build_apk.ps1
```

---

## Safety Notes

1. **Shut down Windows 11 cleanly** (`Start -> Power -> Shut down`) so microSD NTFS stays clean for Android mounting.
2. **Do not disable `rdyboost`** (`Start = 0` must remain intact — it is a Storage Volume lower filter; disabling it causes `INACCESSIBLE_BOOT_DEVICE`).
3. **Keep `EnableLUA = 1`** in Windows 11 (`SOFTWARE\...\Policies\System`) so UWP Start Menu & Settings work properly.
4. Always keep a copy of your `orangefox_backup.img` on PC before touching `/recovery`.

---

## License & Legal Notice

- Original code, scripts, drivers, and `AmiaXf Helper` in this repository are licensed under the **[MIT License](LICENSE)**.
- Platform overlays under `uefi/` build upon **[Project Silicium / Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)** and **Microsoft Project Mu** (BSD-2-Clause-Patent / respective upstream licenses).
- **No proprietary OS distribution**: This repository does **not** distribute Microsoft Windows images/ISOs/ESDs or Xiaomi MIUI ROM files. Users must obtain official Windows 11 ARM64 media directly from Microsoft.
- **No affiliation**: This is an independent community project and is **not affiliated with, endorsed by, or sponsored by Microsoft, Xiaomi, or Qualcomm**.
