# Complete Installation Guide: Windows 11 21H2 ARM64 on Xiaomi Redmi 8 (`olive`)

This step-by-step guide walks you through installing **Full Windows 11 21H2 ARM64 Ultra-Lite (`CompactOS:LZX`)** onto a **microSD card** (8 GB or larger) on your **Xiaomi Redmi 8 (`olive` / Qualcomm SDM439)** using **AmiaXf UEFI v3.16** and our custom native ARM64 drivers — **without modifying Android's internal eMMC (`SDC1`)** and even **without a PC microSD card reader**.

> [!WARNING]
> **Disclaimer — microSD Performance & Internal Partitioning**
> - Windows 11 is installed **strictly on the microSD card**, so **expect very slow installation, boot times, and general disk/UI speed** (especially on older microSD cards).
> - This is an intentional choice to **play it safe** so Android's internal eMMC stays 100% untouched. If you want to install Windows on an **internal eMMC partition** instead, you are welcome to explore and modify the UEFI/drivers yourself at your own risk.

---

## 0. Requirements & Safety Rules

### Hardware & Software Prerequisites
- **Phone**: Xiaomi Redmi 8 (`olive`, Qualcomm SDM439, 3 GB or 4 GB RAM) with **Bootloader Unlocked** and **USB Debugging** enabled.
- **microSD Card**: Hardware-tested on a **7.32 GiB (8 GB)** microSD card. Larger SDHC/SDXC cards (16–128 GB+ Class 10 U3 / A1 / A2) are supported dynamically in driver code *(experimental / untested on hardware)* and should provide better speed.
  - ⚠️ **Back up all personal data on your microSD card first!** The card will be wiped and reformatted to GPT.
- **PC**:
  - **Linux** or **Windows 10/11 with WSL2 (Debian/Ubuntu)** for building the WinPE deployer & Ultra-Lite ESD.
  - **Android Platform-Tools** (`adb`, `fastboot`).
  - *(Optional)* Root on Android (**KernelSU Next** or **Magisk**) if you want PC-free 1-tap dual-boot with **AmiaXf Helper**.

### eMMC Isolation & Safety Design
1. **Android's internal eMMC (`SDC1`) is isolated in firmware & ACPI**:
   - In **AmiaXf UEFI v3.16** (`OliveSdhciDxe`), internal eMMC is enforced **read-only** (write/erase paths are blocked in firmware).
   - In **Windows 11 ACPI (`Dsdt.asl`)**, `Device (SDC1)` has `_STA = 0x00` (hidden from Windows and DiskPart).
   - Our storage driver **`OliveSdStor3.sys`** only maps the microSD controller (**SDCC2 @ `0x07864000`**).
2. **Tethered mode writes zero phone partitions**:
   - Running `fastboot boot mu-silicium-olive.img` loads UEFI strictly in RAM; rebooting normally boots back into Android. Always proceed at your own risk and keep backups.

---

## Step 1 — Clone This Repository & Install Linux/WSL Dependencies

Open your Linux terminal or **WSL2 (Debian / Ubuntu)** and run:

```bash
git clone https://github.com/slayedkaito/windows-on-arm-olive.git
cd windows-on-arm-olive

sudo apt update && sudo apt install -y \
  git python3 python3-hivex clang lld llvm \
  wimtools osslsigncode openssl aria2 cabextract msitools
```

> **Note:** Download prebuilt **AmiaXf UEFI v3.16** (`mu-silicium-olive.img`), **AmiaXf Helper v1.4** (`AmiaXfHelper.apk`), and `SHA256SUMS.txt` from **[GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)**! You only need to rebuild UEFI or drivers if you want to customize their source code.

---

## Step 2 — Prepare the WinPE ARM64 Deployer Kit

The WinPE deployer lets you partition the microSD card and install Windows 11 directly on your phone (even without a card reader), complete with touchscreen & floating QWERTY keyboard support.

### 2.1 Obtain Official Windows PE ARM64 (`winpe.wim` & Boot Files)
Download the **Windows PE Add-on for the Windows ADK (22H2 / 10.0.22621)** from Microsoft on Windows (or extract it), then copy the ARM64 WinPE media folder (`EFI/`, `Boot/`, `bootmgr.efi`, `sources/boot.wim`) into:

```bash
mkdir -p work/winpe_22h2/sd_stage work/winpe_drv/sys
# Copy your ARM64 WinPE files into work/winpe_22h2/sd_stage/
# Copy original clean boot.wim and BCD into work/winpe_drv/:
cp work/winpe_22h2/sd_stage/sources/boot.wim work/winpe_drv/boot_22h2_clean.wim
cp work/winpe_22h2/sd_stage/EFI/Microsoft/Boot/BCD work/winpe_drv/BCD.orig
```

Extract the 5 ARM64 system DLLs/SYS from `boot_22h2_clean.wim` so Clang can generate exact ARM64 import libraries:

```bash
wimlib-imagex extract work/winpe_drv/boot_22h2_clean.wim 1 \
  /Windows/System32/ntoskrnl.exe \
  /Windows/System32/drivers/storport.sys \
  /Windows/System32/kernel32.dll \
  /Windows/System32/user32.dll \
  /Windows/System32/gdi32.dll \
  --dest-dir=work/winpe_drv/sys --no-acls
```

### 2.2 Build the AmiaXf WinPE Deployer Kit
```bash
python3 scripts/build_winpe_olive_kit.py
```

What this script automatically does:
- Compiles & test-signs `OliveSdStor.sys`, `OliveTouch.sys`, `AmiaXfWinPE.exe`, and `AmiaXfProbe.exe` for ARM64 (`ARMv8.0-A`, `-mno-outline-atomics`).
- Injects drivers, test-signing CA, `FBWF\WinPECacheThreshold = 512` (512 MB RAM scratch), and helper scripts (`startnet.cmd`, `step1_partition_sd.cmd`, `step2_install_win11.cmd`, `savelog.cmd`) into `work/winpe_22h2/sd_stage/sources/boot.wim`.
- Patches `BCD` with `testsigning = on` and `nointegritychecks = on`.

---

## Step 3 — Download & Build Windows 11 21H2 ARM64 Ultra-Lite ESD

We use **Windows 11 21H2 ARM64 Home (`Build 22000.318`)** because it is significantly lighter on 3–4 GB RAM and Cortex-A53 CPUs compared to 23H2/24H2.

### 3.1 Download Official Microsoft ARM64 ESD
```bash
mkdir -p work/win11_21h2
aria2c -x 16 -s 16 -d work/win11_21h2 -o 22000.318_arm64.esd \
  "http://dl.delivery.mp.microsoft.com/filestreamingservice/files/78630d4b-9cdc-44ee-9c4a-fd14e8d72936/22000.318.211104-1236.co_release_svc_refresh_CLIENTCONSUMER_RET_A64FRE_en-us.esd"
```

### 3.2 Build the Ultra-Lite ESD (~1.96 GiB, 100% Preserved NTFS ACLs)
```bash
python3 scripts/build_win11_21h2_ultralite.py
```

What this script automatically does:
- Uses `wimlib-imagex export` + `wimlib-imagex update` offline (preserving **100% of Microsoft NTFS ACLs & security descriptors** — never extract a Windows WIM to ext4!).
- Removes `Winre.wim`, Edge/WebView, OneDrive, Defender, unused desktop/server drivers, CJK IMEs/fonts, and consumer Appx bloat while keeping Start Menu, Settings, Explorer, Calculator, Notepad, Paint, Terminal, and **x86 32-bit app emulation (`SysWOW64` + `SyChpe32`)**.
- Pre-injects `OliveSdStor.sys` (`Start = 0` BootStart), `OliveTouch.sys` (`Start = 1`), `AmiaXfTouch.exe`, test-signing CA, `LabConfig` bypasses, and zero-OOBE `unattend.xml` (auto-creates local Administrator account `AmiaXf`).
- Outputs **`work/win11_21h2/win11_21h2_ultralite.esd`** (`~1.96 GiB`; expands to `~3.6 GB` on disk with `CompactOS:LZX`).

---

## Step 4 — Install Windows 11 onto microSD (No Card Reader Needed!)

### 4.1 Push WinPE Files to Your microSD Card (from Android)
Connect your Redmi 8 in Android with USB Debugging enabled and find your microSD mount path:

```bash
adb shell "df -h | grep /storage/"
# Example output: /storage/XXXX-XXXX
```

Push the WinPE files to the root of your microSD card (replace `<SD_UUID>` with your actual folder name):

```bash
adb push work/winpe_22h2/sd_stage/. /storage/<SD_UUID>/
adb shell sync
```

### 4.2 Boot into AmiaXf UEFI & WinPE
```bash
adb reboot bootloader
fastboot boot mu-silicium-olive.img
```

Wait for **AmiaXf UEFI v3.16** to auto-boot WinPE until the blue CMD window shows:
`Drives: C:\ X:\` and `READY! Tap [Menu] or [Keyboard] on the bottom bar.`

### 4.3 Step 1 Inside WinPE — Partition the microSD Card to GPT
1. Tap **`[Keyboard]`** on the bottom bar, type the following command, and press **ENT**:
   ```cmd
   step1_partition_sd.cmd
   ```
2. The script safely backs up WinPE (`~310 MB`) to RAM (`X:\esp_bak`), partitions **Disk 0 (microSD)** into GPT:
   - **Partition 1 (`S:`)**: `384 MB` FAT32 — `AMIAXF_ESP` (UEFI boot + WinPE rescue)
   - **Partition 2 (`W:`)**: `4750 MB` NTFS — `WIN11_ARM64` (Windows 11 target)
   - **Partition 3 (`T:`)**: Remaining space (`~2.36 GB+`) FAT32 — `WIN11_STAGE` (temporary `.esd` staging)
   and restores WinPE onto `S:`.
3. When it prints **`[4/4] DONE!`**, tap **`[Menu]` → `Reboot`** to boot back into **Android**.

### 4.4 Push the Windows 11 Ultra-Lite ESD (from Android)
In Android, locate the `WIN11_STAGE` partition (`~2.3 GB+` FAT32) and push the ESD:

```bash
adb shell "df -h | grep /storage/"
# Replace <STAGE_UUID> with the ~2.3G+ staging partition
adb push work/win11_21h2/win11_21h2_ultralite.esd /storage/<STAGE_UUID>/win11_21h2_ultralite.esd
adb shell sync
```

### 4.5 Step 2 Inside WinPE — Apply Windows 11 Image & Set Real GPT ESP
Boot back into WinPE:

```bash
adb reboot bootloader
fastboot boot mu-silicium-olive.img
```

In the blue CMD window, tap **`[Keyboard]`**, type, and press **ENT**:

```cmd
step2_install_win11.cmd
```

> ⚠️ **IMPORTANT (CMD QuickEdit Pause):** After pressing Enter, **do NOT tap the blue CMD window** while DISM is running! Tapping selects text (`Select ...` in the title bar) and pauses DISM at 0% CPU. If you accidentally tap it, press **`ENT`** or **`ESC`** to resume.

- Keep the phone plugged into a USB charger (PMI632 hardware charging works automatically).
- On a slow 8 GB microSD, `dism /Apply-Image /Compact` takes ~1–2 hours; on a fast U3/A1/A2 card it is much faster.
- Once 100%, the script configures UEFI BCD (`testsigning on`, `nointegritychecks on`), deletes the temporary Partition 3, and **extends Partition 2 (`W:`) to fill 100% of your microSD card**!

### 4.6 Convert Partition 1 to Official GPT EFI System Partition (Important!)
Windows Setup's `spbcd.dll` requires Partition 1 to have the official GPT EFI System Partition Type GUID (`c12a7328-f81f-11d2-ba4b-00a0c93ec93b`). Before rebooting out of WinPE, run:

```cmd
diskpart
select disk 0
select partition 1
set id=c12a7328-f81f-11d2-ba4b-00a0c93ec93b override
exit
```

Now tap **`[Menu]` → `Reboot`** (always perform a clean reboot so NTFS caches flush cleanly).

---

## Step 5 — First Boot into Full Windows 11 Desktop!

Boot **AmiaXf UEFI v3.16**:

```bash
adb reboot bootloader
fastboot boot mu-silicium-olive.img
```

1. **First Boot (`Getting ready`)**: Windows 11 configures devices and runs `unattend.xml` (~5–15 minutes), then performs **1 normal automatic reboot**.
2. Because the UEFI boot is tethered, your phone reboots into Android — run `fastboot boot mu-silicium-olive.img` **one more time**.
3. Windows 11 automatically signs into the **`AmiaXf`** local Administrator account and opens the **Full Windows 11 Desktop**!

---

## Step 6 — Apply Upgrade Pack v2 (5-Finger Multitouch + UI Turbo + Fast microSD)

Once you have verified your first boot and shut down Windows 11 cleanly (`Start → Power → Shut down`), boot into Android to install **Upgrade Pack v2** (`OliveSdStor3.sys`, `OliveTouch2.sys`, `AmiaXfTouch_v2.exe`, zero-blur UI performance tweaks, and native Windows 11 Touch Keyboard auto-invoke):

1. Find your Windows 11 NTFS mount in Android:
   ```bash
   adb shell "df -h | grep /storage/"
   # Replace <WIN_UUID> with the ~7 GB+ (or 32/64 GB) NTFS partition
   ```
2. Back up your working v1 hives from microSD to your PC:
   ```bash
   mkdir -p work/win11_hives/backup_working_v1
   adb pull /storage/<WIN_UUID>/Windows/System32/config/SYSTEM   work/win11_hives/backup_working_v1/SYSTEM
   adb pull /storage/<WIN_UUID>/Windows/System32/config/SOFTWARE work/win11_hives/backup_working_v1/SOFTWARE
   adb pull /storage/<WIN_UUID>/Users/AmiaXf/NTUSER.DAT          work/win11_hives/backup_working_v1/NTUSER.DAT
   ```
3. Run the offline hive patcher in Linux/WSL:
   ```bash
   python3 scripts/apply_upgrade_pack_v2.py
   ```
4. Push the v2 drivers, multitouch daemon, and patched hives back to microSD:
   ```bash
   adb push prebuilt/drivers/OliveSdStor3.sys                 /storage/<WIN_UUID>/Windows/System32/drivers/OliveSdStor3.sys
   adb push prebuilt/drivers/OliveTouch2.sys                  /storage/<WIN_UUID>/Windows/System32/drivers/OliveTouch2.sys
   adb push prebuilt/drivers/AmiaXfTouch_v2.exe               /storage/<WIN_UUID>/Windows/System32/AmiaXfTouch.exe
   adb push work/win11_hives/upgrade_v2_out/SYSTEM            /storage/<WIN_UUID>/Windows/System32/config/SYSTEM
   adb push work/win11_hives/upgrade_v2_out/SOFTWARE          /storage/<WIN_UUID>/Windows/System32/config/SOFTWARE
   adb push work/win11_hives/upgrade_v2_out/NTUSER.DAT        /storage/<WIN_UUID>/Users/AmiaXf/NTUSER.DAT
   adb shell sync
   ```
   > **Note:** We deploy `OliveSdStor3.sys` and `OliveTouch2.sys` side-by-side instead of overwriting WOF-compressed v1 `.sys` files so Android FUSE never hits `Permission denied` and your v1 drivers remain untouched as instant rollback!

---

## Step 7 — Set Up PC-Free 1-Tap Dual-Boot (`AmiaXf Helper`)

Don't want to plug into a PC every time you boot Windows 11? Download `AmiaXfHelper.apk` (v1.4-manga) from **[GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)** and install it:

```bash
adb install -r AmiaXfHelper.apk
```

1. Open your Root Manager (**KernelSU Next** or **Magisk**) → grant Superuser access to **AmiaXf Helper**.
   - Startup is **read-only** — it never flashes or reboots automatically.
2. Open **AmiaXf Helper**:
   - Tap **`Backup Current Recovery`** → saves a verified `64 MB` backup of your OrangeFox/TWRP recovery to `/sdcard/AmiaXfHelper/orangefox_backup.img` *(strongly recommended: also copy this file to your PC!)*.
   - Tap **`Install AmiaXf UEFI v3.16 to Recovery`** → checks **`ro.product.device == olive`** and **`/recovery` size `>= 64 MB`** (blocking Redmi 8A `olivelite` or other phones), writes the embedded `mu-silicium-olive.img` only to `/dev/block/by-name/recovery`, and verifies its full SHA-256 readback.
3. Done! Now:
   - Tap **`BOOT TO WINDOWS 11`** inside the app (or hold **Power + Volume Up** from powered off) to boot **Windows 11**.
   - Normal power-on or **Shut down / Restart** inside Windows 11 boots back into **Android**.
   - **Important Trade-offs:** While UEFI is installed in `/recovery`, you lose direct boot access to your normal custom recovery (restore it anytime via **`Restore OrangeFox Recovery`** in the app or boot it temporarily via `fastboot boot orangefox_backup.img`). Also note that **stock MIUI ROMs** may automatically overwrite `/recovery` back to stock recovery on Android boot.

---

## Troubleshooting & Rescue Tips

- **Always shut down Windows 11 cleanly** (`Start → Power → Shut down`). Force-rebooting leaves the NTFS volume dirty so Android may mount it Read-Only until repaired with `chkdsk /f` in WinPE.
- **Never disable `rdyboost`** (`Start = 0`): it is a Storage Volume lower filter — disabling it causes `INACCESSIBLE_BOOT_DEVICE`.
- **Keep `EnableLUA = 1`**: disabling UAC breaks UWP apps (Windows 11 Start Menu & Settings).
- **Booting back into WinPE Rescue anytime**: Swap `BCD` with `BCD.winpe` inside `EFI/Microsoft/Boot/` on Partition 1 (`AMIAXF_ESP`).
- **Upgrading to a larger microSD card (32/64/128 GB)**: `OliveSdStor3.sys` detects SDHC/SDXC capacity dynamically — simply clone Partition 1 + Partition 2 to the bigger card and extend Partition 2!
