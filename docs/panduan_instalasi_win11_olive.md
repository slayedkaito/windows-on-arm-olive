# Panduan Lengkap Instalasi Windows 11 21H2 ARM64 Ultra-Lite di Xiaomi Redmi 8 (`olive`) — Dari Nol Sampai Jadi

Panduan teknis lengkap untuk mem-porting **AmiaXf UEFI (Based on Project Silicium)**, membangun driver native Windows ARM64 (**`OliveSdStor.sys`** & **`OliveTouch.sys`**), meracik image **Windows 11 21H2 ARM64 Ultra-Lite (`CompactOS:LZX`)**, dan menginstalnya ke **microSD (mulai 8 GB ke atas) tanpa card reader** secara **100% aman bagi Android** (tethered via `fastboot boot`, eMMC internal tidak pernah disentuh).

> [!WARNING]
> **Disclaimer — Instalasi di microSD (Akan Sangat Lambat!)**
> - Metode di repository ini menginstal dan menjalankan Windows 11 **sepenuhnya di microSD**, jadi **proses instalasi, booting, dan performa baca/tulis akan sangat lambat** (terutama pada microSD lawas).
> - Ini memang disengaja karena **aku cuma mau main aman** agar partisi eMMC internal Android tidak disentuh sama sekali (bebas risiko salah partisi / hardbrick).
> - Kalau kamu ingin performa lebih kencang dengan menginstal di **partisi internal (eMMC)**, silakan cari cara dan modifikasi sendiri dengan risiko ditanggung masing-masing ya!

---

## 0. Prasyarat & Prinsip Keamanan

### Perangkat & Tools
- **HP**: Xiaomi Redmi 8 (`olive` / Qualcomm SDM439, 8× Cortex-A53 ARMv8.0-A, RAM 3/4 GB, **Bootloader Unlocked**).
- **microSD**: Minimal **8 GB (7.32 GiB)** — sangat direkomendasikan **32 GB / 64 GB Class 10 U3 / A1 / A2** untuk kecepatan boot & instalasi yang jauh lebih kencang.
- **PC**: Windows 10/11 dengan **WSL Debian** (`clang`, `lld`, `llvm`, `wimtools`, `python3-hivex`, `osslsigncode`, `aria2`) serta **Android Platform-Tools** (`adb.exe`, `fastboot.exe`).

### Prinsip Keamanan & Isolasi eMMC
1. **Mode tethered tidak menulis partisi HP**: jalankan **`fastboot boot mu-silicium-olive.img`** (berjalan di RAM saja, reboot normal kembali ke Android).
2. **eMMC internal Android (`SDC1`) diisolasi**:
   - Di UEFI (`OliveSdhciDxe`): strictly **Read-Only** (write/erase diblokir di firmware).
   - Di Windows (`Dsdt.asl`): `Device (SDC1)` `_STA = 0x00` (disembunyikan dari Windows/DiskPart).
   - Driver storage custom `OliveSdStor3.sys` **hanya** memetakan controller **SDCC2 (`0x07864000`, slot microSD)**.
   - Selalu simpan backup dan tanggung risiko sendiri.

---

## Tahap 1 — Build AmiaXf UEFI v3.16 (Project Mu / Silicium AArch64)

UEFI khusus Redmi 8 ini menyediakan seluruh fondasi agar Windows 11 ARM64 bisa booting:
- **GOP 32bpp Linear Framebuffer** (`720×1520`, `BGRX8888`, `0x90400000`, stride `2880`) untuk `bootmgfw.efi`, `winload.efi`, dan `ntoskrnl.exe`.
- **Full RAM Map (`3658 MB`)** dengan proteksi region `no-map` TZ/modem/ADSP/WCNSS.
- **ACPI 6.3 Lengkap (`FACP`, `APIC`, `GTDT`, `PPTT`, `DBG2`, `CSRT`, `BGRT`, `DSDT`)** — dengan `SDC1`, `SDC2`, dan `USB0` dinonaktifkan (`_STA = 0x00`) di `DSDT` agar driver inbox tidak bentrok dengan `OliveSdStor.sys` maupun BSOD di `usbehci.sys`.
- **RPM-SMD MicroSD Power (`PM8953 LDO11/LDO12 @ 2.95V`)** + `OliveSdhciDxe` (microSD RW, eMMC RO).
- **UI Modern + Touch Novatek NT36525B + OSK QWERTY + Auto-Boot Windows 10 detik + Clean Power Off/Reboot** (tanpa memicu EDL).

### Perintah Build (Linux / WSL)
```bash
# Clone repo & build AmiaXf UEFI v3.16 (menghasilkan ~1.20 MiB boot image)
chmod +x uefi/build_uefi.sh
./uefi/build_uefi.sh RELEASE
```
- Output final: `uefi/out/mu-silicium-olive.img` (`1,257,472 bytes`), atau langsung unduh file siap pakai dari **[GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)**.

---

## Tahap 2 — Build Driver Native Windows ARM64 & WinPE Auto-Deployer (Kit v18a)

Karena SDM439 tidak memiliki driver resmi Windows 11 ARM64 dari Qualcomm, kita mengompilasi 4 binary ARM64 native dari nol dengan `clang --target=aarch64-pc-windows-msvc -march=armv8-a -mno-outline-atomics` + `lld-link` + tanda tangan Authenticode (`osslsigncode`):

| Binary | Fungsi |
|---|---|
| **`OliveSdStor.sys` v2** | Driver Virtual Storport Miniport khusus microSD SDCC2 (`0x07864000`, `ROOT\OLIVESD\0000`, PIO 19.2 MHz, `BLK_COUNT` + `AUTO_CMD12`, worker thread `PASSIVE_LEVEL`, zero BSOD). |
| **`OliveTouch.sys`** | Driver kernel touchscreen Novatek NT36525B via TLMM GPIO 8..11 (`\\.\OliveTouch`). |
| **`AmiaXfWinPE.exe`** | Bridge touch 60Hz (`SendInput`), bar minimalis bawah (`Menu | Keyboard | Touch`), dan On-Screen Keyboard QWERTY mengambang (`WS_EX_NOACTIVATE`). |
| **`AmiaXfProbe.exe`** | Utilitas diagnostik status SDCC2 & layar. |

### Perintah Build WinPE Kit v18a (Linux / WSL)
```bash
python3 scripts/build_winpe_olive_kit.py
```
Yang dilakukan skrip secara otomatis:
1. Mengompilasi & menandatangani ke-4 binary ARM64 di atas (wajib lolos validasi `NtCreateSection(SEC_IMAGE) == 0x00000000`).
2. Memodifikasi hive `SYSTEM` WinPE:
   - Mendaftarkan `OliveTouch.sys`, `OliveSdStor.sys`, dan pre-seed `ROOT\OLIVESD\0000`.
   - Menonaktifkan `sdbus` (`Start = 4`).
   - Menaikkan RAM scratch disk **`FBWF\WinPECacheThreshold = 512`** (`512 MB`, wajib agar `X:\esp_bak` muat menyimpan backup WinPE ~310 MB saat partisi!).
3. Memodifikasi hive `SOFTWARE` WinPE: mengimpor sertifikat Test Root CA ke `ROOT` & `TrustedPublisher`.
4. Memodifikasi `BCD`: `testsigning = on`, `nointegritychecks = on`.
5. Menyuntikkan skrip `startnet.cmd`, `savelog.cmd`, **`step1_partition_sd.cmd`**, dan **`step2_install_win11.cmd`** ke dalam `boot.wim` (`302 MB`).
- Output: `work/winpe_22h2/sd_stage/` (berisi `EFI/`, `Boot/`, `bootmgr.efi`, `sources/boot.wim`).

---

## Tahap 3 — Download & Racik Windows 11 21H2 ARM64 Ultra-Lite (`Build 22000.318`)

Kita memilih **Windows 11 21H2 ARM64 Home (`Build 22000.318`)** karena paling ringan untuk RAM 3.6 GB & Cortex-A53 tanpa fitur AI/Copilot berat seperti 23H2/24H2.

### 1. Download ESD Resmi Microsoft (Linux / WSL)
```bash
mkdir -p work/win11_21h2
aria2c -x 16 -s 16 -d work/win11_21h2 -o 22000.318_arm64.esd \
  "http://dl.delivery.mp.microsoft.com/filestreamingservice/files/78630d4b-9cdc-44ee-9c4a-fd14e8d72936/22000.318.211104-1236.co_release_svc_refresh_CLIENTCONSUMER_RET_A64FRE_en-us.esd"
```

### 2. Ultra-Debloat, Optimasi & Pre-Injeksi Driver (100% Preserves NTFS ACL!)
**Penting**: Jangan pernah ekstrak WIM Windows ke Linux ext4 lalu capture ulang (akan merusak NTFS ACL & gagal boot!). Selalu gunakan **`wimlib-imagex export`** + **`wimlib-imagex update`** seperti pada skrip kita:
```bash
python3 scripts/build_win11_21h2_ultralite.py
```
Apa saja yang dikerjakan skrip:
- Memilih `Index 4` (Windows 11 21H2 ARM64 Home, `18.63 GB` stock) dan memverifikasi export `storport.sys`.
- **Memangkas aman**: `Winre.wim`, Edge/WebView, OneDrive, Windows Defender, Speech/HelloFace, CJK IME & font CJK raksasa, bloat Appx/SystemApps, driver desktop/printer/server beserta **hardlink kembarannya di `WinSxS`**, serta legacy 32-bit ARM32 (`SysArm32` + `WinSxS\arm64.arm_*`).
- **Tetap mempertahankan**: Core OS ARM64, Start Menu, Explorer, Settings, Calculator, Paint, Notepad, Terminal, dan **emulasi aplikasi Windows x86 32-bit (`SysWOW64` + `SyChpe32`)**.
- **Patch Hive Offline (`SYSTEM` & `SOFTWARE`)**:
  - `OliveSdStor.sys` v2 (**`Start = 0` BootStart**) + `ROOT\OLIVESD\0000` + core storage (`storport/disk/partmgr/volmgr/volsnap/ntfs` `Start = 0`) + `sdbus` disabled (`Start = 4`).
  - `OliveTouch.sys` (`Start = 1`), `AmiaXfTouch.exe` (auto-start via `Run` & `Winlogon\Userinit`), dan Test CA trusted.
  - Mematikan **65+ service berat** (Defender, Windows Update, Search Indexer, SysMain, Telemetry, Print Spooler, Xbox, dll.), **Hibernation**, dan **Pagefile**.
  - Bypass `LabConfig` (TPM/SecureBoot/RAM/CPU/Storage), `BypassNRO`, dan **Zero-OOBE `unattend.xml`** (auto-create & auto-login akun Admin lokal **`AmiaXf`** + matikan animasi/transparansi).
- Export ulang `--compress=LZMS --solid` → menghasilkan **`win11_21h2_ultralite.esd`** (`2,005 MiB` / **`1.96 GiB`**; saat terpasang dengan `CompactOS:LZX` hanya memakan **`3.6 GB`**!).

---

## Tahap 4 — Instalasi ke microSD Tanpa Card Reader (2 Langkah)

### Persiapan Awal (di Android dengan USB Debugging Aktif)
1. **Backup seluruh file pribadi di microSD** ke PC karena microSD akan diformat ulang ke GPT.
2. **Salin seluruh isi WinPE `work/winpe_22h2/sd_stage/`** (`EFI/`, `Boot/`, `bootmgr.efi`, `sources/boot.wim`) ke root microSD (mis. `/storage/<UUID_SD>/`) lewat `adb push`.
3. **Reboot ke Fastboot & boot AmiaXf UEFI**:
   ```bash
   adb reboot bootloader
   fastboot boot mu-silicium-olive.img
   ```

### Langkah 1 — Partisi microSD Menjadi GPT (di CMD WinPE)
1. Tunggu AmiaXf UEFI auto-boot ke WinPE hingga muncul **`Drives: C:\ X:\`** dan **`READY!`**.
2. Ketuk **`[Keyboard]`**, ketik lalu tekan **Enter**:
   ```cmd
   step1_partition_sd.cmd
   ```
3. Skrip otomatis mem-backup WinPE (`~310 MB`) ke RAM `X:\esp_bak`, mempartisi **Disk 0 (microSD)** menjadi GPT:
   - `Partition 1 (S:)` = **384 MB FAT32** (`AMIAXF_ESP`, tempat UEFI & WinPE rescue)
   - `Partition 2 (W:)` = **4750 MB NTFS** (`WIN11_ARM64`, target Windows 11)
   - `Partition 3 (T:)` = **Sisa kapasitas (~2.36 GB+) FAT32** (`WIN11_STAGE`, tempat sementara `.esd`)
   lalu menyalin balik WinPE ke `S:`.
4. Setelah muncul **`[4/4] DONE!`**, ketuk **`[Menu]` → `Reboot`** agar HP masuk kembali ke **Android**.

### Langkah 2 — Push ESD & Install Windows 11 (Android → WinPE)
1. Di Android, cek lokasi mount partisi `WIN11_STAGE` (~2.3 GB) dan kirim `.esd`:
   ```bash
   adb shell "df -h | grep /storage/"
   # Ganti <UUID_STAGE> sesuai mount point ~2.3G+
   adb push work/win11_21h2/win11_21h2_ultralite.esd /storage/<UUID_STAGE>/win11_21h2_ultralite.esd
   adb shell sync
   ```
2. Reboot ke Fastboot & boot WinPE lagi:
   ```bash
   adb reboot bootloader
   fastboot boot mu-silicium-olive.img
   ```
3. Begitu masuk CMD WinPE, ketuk **`[Keyboard]`**, ketik lalu tekan **Enter**:
   ```cmd
   step2_install_win11.cmd
   ```
   > **PERINGATAN PENTING (QuickEdit Mode)**: Setelah menekan Enter, **JANGAN menyentuh area jendela biru CMD**! Jika tersentuh, judul bar berubah menjadi `Select ...` dan proses DISM ter-pause di CPU 0%. Jika terlanjur ter-pause, ketuk CMD biru lalu tekan **`ENT`** atau **`ESC`** untuk melanjutkan.
4. Biarkan HP tercolok charger (IC hardware PMI632 SMB5 tetap mengisi daya otomatis tanpa driver OS). Proses `dism /Apply-Image /Compact` mengekstrak 84.651 file + LZX memakan waktu ~1–2 jam pada microSD 8 GB lawas (jauh lebih cepat di microSD U3/A1/A2).
5. Begitu 100%, skrip otomatis:
   - Membuat bootloader UEFI (`bcdboot W:\Windows /s S: /f UEFI` + `testsigning on` + `nointegritychecks on`, sambil mem-backup BCD WinPE ke `S:\EFI\Microsoft\Boot\BCD.winpe`).
   - Menghapus partisi 3 (`WIN11_STAGE`) dan menjalankan **`extend`** pada `W:` sehingga memakai **100% kapasitas microSD (~7.1 GB pada kartu 8 GB, atau penuh 32/64/128 GB pada kartu lebih besar!)**.
6. **WAJIB Clean Reboot**: ketuk **`[Menu]` → `Reboot`** (atau `wpeutil reboot`) agar cache NTFS tersimpan sempurna.

---

## Tahap 5 — First Boot & Penggunaan Sehari-hari

### Cara Boot ke Full Windows 11 21H2 ARM64
Setiap kali ingin masuk Windows 11 (dari Android atau Fastboot):
```bash
adb reboot bootloader
fastboot boot mu-silicium-olive.img
```
- **First Boot**: Windows menjalankan `Getting devices ready` & `unattend.xml` (~5–15 menit), lalu **normal melakukan 1× reboot otomatis**. Karena tethered, HP akan balik ke Android/Fastboot — cukup jalankan `fastboot boot mu-silicium-olive.img` sekali lagi untuk langsung masuk **Desktop Windows 11 (`AmiaXf`)**!
- **Kembali ke Android**: cukup Shutdown/Reboot normal — HP langsung boot ke Android MIUI seperti biasa.

### Tips Pasca-Instalasi & Rescue
- **Matikan QuickEdit CMD di Windows 11** (agar tap layar sentuh tidak pernah mem-pause CMD):
  ```cmd
  reg add HKCU\Console /v QuickEdit /t REG_DWORD /d 0 /f
  ```
- **Masuk kembali ke WinPE Rescue kapan saja** (misalnya untuk perbaikan registry/BCD):
  - Dari Android ADB, cukup tukar file `BCD` di partisi `AMIAXF_ESP` (`/storage/<UUID_ESP>/EFI/Microsoft/Boot/`):
    ```bash
    mv BCD BCD.win11 && cp BCD.winpe BCD && sync
    ```
  - Untuk balik boot Full Windows 11, kembalikan `cp BCD.win11 BCD && sync`.
- **Upgrade ke microSD lebih besar (32/64/128 GB) di masa depan**:
  - Tidak perlu mengubah kode UEFI maupun driver (`OliveSdStor.sys` membaca kapasitas `SDHC`/`SDXC` secara dinamis). Ulangi Tahap 4 (atau clone partisi ESP + NTFS lalu `extend` NTFS).

---

## Lokasi File Penting di Repository & Releases
- **UEFI Image (v3.16) & AmiaXf Helper (v1.4-manga)**: tersedia di **[GitHub Releases](https://github.com/slayedkaito/windows-on-arm-olive/releases/latest)** (`mu-silicium-olive.img`, `AmiaXfHelper.apk`, `SHA256SUMS.txt`)
- **Signed ARM64 Drivers (v2/v3)**: `prebuilt/drivers/`
- **Builder UEFI**: `uefi/build_uefi.sh`
- **Builder WinPE & Driver**: `scripts/build_winpe_olive_kit.py` & `drivers/build_drivers.sh`
- **Builder Win11 Ultra-Lite**: `scripts/build_win11_21h2_ultralite.py`
- **Upgrade Pack v2 Patcher**: `scripts/apply_upgrade_pack_v2.py`
- **Panduan Bahasa Inggris**: [`docs/INSTALL_GUIDE.md`](INSTALL_GUIDE.md)
