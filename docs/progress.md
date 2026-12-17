# Progres Porting UEFI (EDK2 & Project Mu / Silicium AArch64) — Xiaomi Redmi 8 (`olive` / SDM439)

**Target akhir**: Boot Windows ARM64 secara tethered melalui `fastboot boot <uefi>.img` tanpa menyentuh/memodifikasi partisi perangkat.

---

## Status Ringkas
- **Tahap 1 (Bring-up Minimal EDK2 & Framebuffer)**: ✅ **SELESAI & TERVERIFIKASI DI HARDWARE**
- **Tahap 2 (Full RAM Map, ACPI 6.3, Keypad, SDHCI eMMC Read-Only, UEFI Shell, Power Off/Reboot)**: ✅ **SELESAI & TERVERIFIKASI DI HARDWARE**
- **Tahap 3 (Bring-up ke Project Mu / Project Silicium — AmiaXf UEFI v3.1)**: ✅ **SELESAI & TERVERIFIKASI DI HARDWARE**
- **Tahap 4 (GOP 32bpp Linear Framebuffer & Boot Windows PE 11 22H2 ARM64 via microSD)**: ✅ **SELESAI & TERVERIFIKASI DI HARDWARE**
- **Tahap 5 (Driver Touchscreen `OliveTouch.sys` & Custom Native MicroSD Storport `OliveSdStor.sys` v2)**: ✅ **SELESAI & TERVERIFIKASI DI HARDWARE**
- **Tahap 6 (Full Windows 11 21H2 ARM64 Ultra-Lite Desktop + Silent Touchscreen di microSD 7.32 GiB, Zero-Card-Reader, eMMC 100% Aman)**: 🏆✅ **SELESAI & TERVERIFIKASI PENUH DI HARDWARE!**

---

## Tahap 1 — Selesai & Terverifikasi (2026-12-12)

### 1. Pengumpulan Data Hardware (Read-Only)
Diambil dari perangkat Xiaomi Redmi 8 (`product: olive`, `unlocked: yes`, `kernel: lk`, `variant: QRD eMMC`) melalui `fastboot getvar all` dan ADB root di OrangeFox Recovery:
- `device_info/fastboot_getvar.txt`
- `device_info/cpuinfo.txt` (8× Cortex-A53, `0x41` / `0xd03`, SDM439)
- `device_info/iomem.txt`
- `device_info/dmesg.txt`
- `device_info/fdt.dtb` & `device_info/fdt.dts` (~430 KB)
- `device_info/fb_info.txt` (`nvt36525b hdplus c3i video mode dsi panel`, `720×1520@60Hz`, touch SPI `novatek,NVT-ts-spi` @ `0x078B7000`)
- `device_info/boot.img` (header v1, `page_size=2048`, `kernel_addr=0x80008000`, `ramdisk_addr=0x81000000`, `tags_addr=0x80000100`, `os_version=0x200001a6`, payload `Image.gz-dtb`)
- Ringkasan memory map & MMIO ditulis di [`docs/memory_map.md`](memory_map.md).

### 2. Temuan Hardware & Bug yang Diselesaikan pada Tahap 1
1. **`CopyFdt` 32 KB overflow**: DTB `olive` (~430 KB) menimpa `FVMAIN_COMPACT`. Solusi: simpan pointer DTB `x28` tanpa `CopyFdt`.
2. **`DC ZVA` sebelum MMU aktif**: `BaseMemoryLibOptDxe` fault saat MMU OFF. Solusi: pakai `MdePkg/Library/BaseMemoryLib/BaseMemoryLib.inf`.
3. **Alamat muat runtime LK**: `lk` memuat `OLIVE_EFI.fd` ke `0x10080000` (`FVMAIN_COMPACT` di `0x10088000`) dalam **`EL=1`**.
4. **Format framebuffer fastboot (`0x90000000`)**: **24-bit** (`720×1520×3`, stride `2160` byte) urutan kanal **`R, B, G`**. `SimpleFbDxe` memakai `PixelBltOnly`.
5. **FP/SIMD trap pada `SetJump()`**: set `PcdVFPEnabled|1`.
6. **Hardware Watchdog (`qcom,wdt@b017000`)**: `bark-time = 11 detik`. Solusi: pet + disable (`0x0B017004 = 1`, `0x0B017008 = 0`) di `PrePiMain` serta periodic pet di timer 50 ms.

---

## Tahap 2 — Selesai & Terverifikasi di Hardware (2026-12-12)

### Hasil Verifikasi Hardware (`fastboot boot uefi.img`, 933.888 byte)
Semua target Tahap 2 terkonfirmasi berjalan stabil pada Redmi 8 (`olive`):
- **Full RAM Map**: **`3658 MB (Full Banks)`** usable RAM terdeteksi penuh (`0x10000000–0x849FFFFF`, `0x86700000–0x867FFFFF`, `0x8DC00000–0x8EFFFFFF`, `0x91400000–0x9FEFFFFF`, `0xA0000000–0xFFFFFFFF`), dengan proteksi region `no-map` TZ/modem/ADSP/WCNSS (`0x84A00000–0x866FFFFF`, `0x86800000–0x8DBFFFFF`), `ramoops` (`0x9FF00000–0x9FFFFFFF`), dan framebuffer uncached (`0x8F000000–0x913FFFFF`).
- **ACPI 6.3 Tables**: **`3 tables [FACP GTDT APIC]`** di XSDT + **`DSDT`** tertaut di `FACP->XDsdt` (8× Cortex-A53 PSCI, GICv2 `0x0B000000`/`0x0B002000`, ARMv8 Generic Timer 19,2 MHz PPI `18/19/20/17`, DSDT UART/SDHCI/TLMM).
- **Keypad (`OliveKeypadDxe`)**:
  - `VolUp`: TLMM GPIO 91 active-low (`0x0105B004`)
  - `Power` (`KPDPWR` bit 0) & `VolDown` (`RESIN` bit 1): PM8953 PON via SPMI PMIC Arbiter (`core 0x0200F000`, `obsrvr 0x02C00000`, stride `0x8000`, **`PON_Ch = 37`**)
  - Periodic 50 ms watchdog pet (`0x0B017004 = 1`) + tahan `VolUp` 1,5 detik mengirim `exit\r` untuk keluar dari UEFI Shell.
- **SDHCI eMMC (`OliveSdhciDxe`, ketat READ-ONLY)**:
  - **`Ready=1`, `OCR=C0FF8080`, `Wake=00021400`, `64 BlockIO [RO]`, `1 FAT FS`**.
  - Membaca header GPT (`"EFI PART"` / `0x20494645`) dan seluruh 64 partisi eMMC dalam mode **8-bit SDR @ 19,2 MHz XO** (multi-block `CMD18` + `CMD12` ABORT), dengan seluruh perintah write/erase diblokir (`IsReadOnly() = TRUE`, `EFI_WRITE_PROTECTED`).
- **UEFI Interactive Shell v2.2**:
  - Berjalan penuh (`UEFI v2.70 (EDK II)`), lengkap dengan `memmap`, `acpiview -l`, `map -r`, `drivers`, dan bisa kembali ke menu biru dengan aman.
- **Power Management (`PS_HOLD` + SPMI PON)**:
  - MMIO diperluas ke `0x00400000–0x0FFFFFFF` (mencakup `PS_HOLD @ 0x004AB000`).
  - **Clean Power Off** dan **Clean Reboot** via SPMI `chnls` (`0x02400000 + 37*0x8000`, `PON_PS_HOLD_RESET_CTL/2`) + hapus `TCSR_BOOT_MISC_DETECT` (`0x0193D100 = 0`, mencegah EDL) + `PS_HOLD = 0` — terverifikasi mematikan & me-reboot perangkat dengan bersih.

### Temuan Teknis Penting Tahap 2 (Akan Dipakai Langsung di Project Mu / Silicium)
1. **ACPI `.raw` padding**: `GenSec` dari `.aslc` menyertakan padding sehingga `Size > Hdr->Length`. `InstallAcpiTable()` wajib diberi `Hdr->Length`, dan `AcpiTableDxe` jangan dipasangi `PlatformHasAcpiLib` jika platform belum menyediakan `gEdkiiPlatformHasAcpiGuid`.
2. **Qualcomm SDHCI eMMC (`0x07824900` / `0x07824000`) setelah LK**:
   - LK meninggalkan eMMC dalam **HS400/HS200 8-bit** (`PreDllCfg=0x07F7642D`, `PreVendorSpec=0x00358B1C`) dan **Sleep state (`CMD5`) dengan `RCA = 2`**.
   - Urutan bring-up wajib: aktifkan `GCC_SDCC1_AHB/APPS_CBCR` (`0x0184201C`/`0x01842018`), set `GCC_SDCC1_APPS` ke 400 kHz (`XO`, `hid_div=12`, `M=1`, `N=4`), matikan DLL (`CORE_DLL_RST | CORE_DLL_PDN` di `HC+0x100`), kembalikan `CORE_VENDOR_SPEC` (`HC+0x10C`) ke `CORE_HC_MCLK_SEL_DFLT (2<<8)`, bersihkan `SDHCI_HOST_CTRL2` (`HC+0x3E`), kirim `CMD5 AWAKE (RCA=2)` → `RESP0=0x00021400`, lalu `CMD0 (0xF0F0F0F0)`.
   - `SDHCI_QUIRK2_SLOW_INT_CLR`: di 400 kHz, tunggu bit W1C `[7:0]` di `NORMAL_INT_STS` benar-benar clear + beri jeda 1 ms antar `CMD1` agar eMMC selesai power-up (`0x40FF8080` → `0xC0FF8080`).
   - Upstream `MmcBlockIo.c` punya bug infinite loop jika `IsMultiBlock() == FALSE` untuk read > 512 byte (seperti tabel GPT 16 KB); wajib aktifkan `IsMultiBlock() = TRUE` + `CMD18`/`CMD12` ABORT (dengan `DAT_INHIBIT` diabaikan untuk non-data command `CMD12`/`CMD13`).
3. **UEFI Shell FV DevicePath**: `Shell.c` melakukan `ASSERT_EFI_ERROR(GetDevicePathsForImageAndFile())`, sehingga `LoadImage` wajib memakai `MEDIA_FW_VOL_FILEPATH_DEVICE_PATH` dari handle FV, bukan `NULL`.

---

## Tahap 3 — Project Mu / Project Silicium: AmiaXf UEFI v3.0 (2026-12-13) ✅

### Fitur Terverifikasi & Disempurnakan hingga v3.0 (`mu-silicium-olive.img`, 1.247.232 byte)
- **Basis Firmware**: `Project-Silicium/Mu-Silicium` (`RELEASE_CLANGPDB`, Clang 19.1.7, `0065 Images Verified`, `FVMAIN_COMPACT` 20% penuh).
- **Boot Splash Tema Anime Jepang + ACPI `BGRT`**:
  - Artwork karakter custom (`540×540` RLE + `AmiaXfLogo.bmp` BGRT) dengan teks Jepang (`「 アミアXf UEFI // システム起動 」`, `ようこそ • AMIAXF UEFI v3.0 • 起動中`) + animasi loading bar Pink→Emerald dengan `SplashLock` (tanpa blackscreen flash).
- **Antarmuka Modern & Anti-Aliased Font**:
  - **4-bit alpha-blended `Segoe UI` smooth fonts** (`OliveSmoothFont.h`: `17px`, `24px`, `36px`) menggantikan bitmap font kotak-kotak.
  - Tema Light Pearl dengan aksen Pink (`#EC4899`) & Emerald Green (`#10B981`), Status Bar sekitar waterdrop notch (Jam **PM8953 RTC WIB** + Persentase & Tegangan Baterai **PMI632 QG** + badge **SMB5 CHG**), 3-Button Navigation Bar (`< Back | O Home | QWERTY`).
- **Input Lengkap**:
  - **Touchscreen Novatek NT36525B (`OliveNovatekTouchDxe`, FW v16)** via BLSP1 QUP SPI3 (`0x078B7000`, deferred init 1000 ms agar tidak bentrok dengan `MmcDxe`).
  - **On-Screen Keyboard QWERTY + `F1`–`F12` (`OliveOskDxe`)** + **AmiaXf UEFI Shell UI** (terminal 80×25 terklip rapi di `Y=176..716` + 10 chip perintah cepat + keyboard permanen).
  - **5-Minute Idle Freeze Fixed**: `SetWatchdogTimer(0, ...)` di BDS & FrontPage, KPSS WDT pet tiap 1 detik, serta `TPL_CALLBACK` guard pada baca SPMI.
- **Storage (`OliveSdhciDxe`)**:
  - **eMMC (`SDHC1`, Slot 0)**: `59640 MB`, 62 partisi GPT, **tetap ketat READ-ONLY** (`IsReadOnly() = TRUE`, `CMD24/25/35/36/38` diblokir).
  - **microSD (`SDHC2`, Slot 1)**: **TERVERIFIKASI MOUNTED & READ-WRITE (`RW`)** melalui Qualcomm **RPM-SMD** (`SMEM 0x86300000` + `RPM_MSG_RAM 0x00060000` + `APCS_IPC 0x0B011008`) yang menyalakan **PM8953 LDO11 & LDO12 @ 2.95V**, `TLMM_SDC2_HDRV_PULL_CTL = 0x1FFF`, serta fix `GPIO 67` `CD=1`.
  - **v3.0 Fix**: `Rescan Storage & microSD` tidak lagi memutus microSD yang sudah ter-mount (reset `InitAttempts = 0; Failed = FALSE` di `MmcTransferState` + non-destructive rescan) & File Browser diperpadat menampilkan **9 folder/file per halaman** (+ `..` dan indikator halaman `Page X/Y`).
- **Easter Egg Playable DOOM (`AmiaXf DOOM — E1M1: Hangar`)**:
  - Tersedia di tab **`Setup`** → **`Secret: AmiaXf DOOM (E1M1)`**: engine 3D Raycaster integer fixed-point `Q12` (`640×400` smooth GOP blit), 5 Imp Demon + AI kejar, Medkit, Ammo Crate, Exit Portal, First-Person Shotgun + muzzle flash, Mini-Map toggle, dan kontrol sentuh hold-to-move D-Pad + Strafe + tombol `FIRE!`.
- **Full Windows ARM64-Ready ACPI 6.3 & Auto-Boot ESP**:
  - **7 Tabel ACPI**: `FACP` (`HW_REDUCED_ACPI`, `LOW_POWER_S0_IDLE_CAPABLE`, `ARM_PSCI_COMPLIANT`), `APIC` (8× A53 GICv2), `GTDT`, `PPTT` (2 Cluster × 4 A53 + L1/L2), `DBG2` (Qualcomm UARTDM), `CSRT`, `BGRT` + `DSDT` lengkap (`CPU0..7`, `PEP0`, `URT0`, `SDC1`, `SDC2`, `USB0`, `SPI3`, `TLMM`, `SPMI`).
  - Tombol **`Boot Windows ARM64 / ESP`** otomatis memindai **microSD terlebih dahulu**, lalu eMMC untuk `\EFI\Microsoft\Boot\bootmgfw.efi`, `\EFI\Boot\bootaa64.efi`, dan `\EFI\Linux\grubaa64.efi`.
- **Power Control (`OliveResetSystemLib`)**:
  - Reboot ke Android, Reboot ke Fastboot (`PON_SOFT_RB_SPARE 0x8F = 0x08` + `IMEM 0x77665500`), Reboot ke Recovery (`0x04` + `0x77665502`), dan Clean Power Off (`TCSR_BOOT_MISC = 0` — tidak pernah masuk EDL).

---

## Tahap 4 — GOP 32bpp Linear Framebuffer & Boot Windows PE 11 22H2 ARM64 (2026-12-13) ✅ **TERVERIFIKASI DI HARDWARE!**
1. **AmiaXf UEFI v3.3 (`mu-silicium-olive.img`, 1.255.424 byte)**:
   - **Boot Splash & UI Modern**: kredit **`Based on Project Silicium`** pada boot splash anime & header UI; `DeviceBootManagerAfterConsole()` langsung meluncurkan **`OliveFrontPage.efi`** (bukan lagi popup biru `BootManagerMenuApp`) dengan **countdown auto-boot 10 detik** yang bisa dibatalkan lewat sentuhan atau tombol fisik.
   - **True 32bpp Linear Framebuffer GOP (`PixelBlueGreenRedReserved8BitPerColor`)**: `0x90400000`, `stride = 2880`, `SSPP_SRC_FORMAT = 0x000236FF`, `SSPP_SRC_UNPACK = 0x03020001`, `CTL_FLUSH` (`0x01A02018`) — terverifikasi penuh oleh `bootmgfw.efi`, `winload.efi`, dan `ntoskrnl.exe`!
   - **DSDT Fix (`usbehci.sys` BSOD → BOOT SUKSES!)**: menonaktifkan `USB0` (`PNP0D20` yang sebelumnya memicu `SYSTEM_THREAD_EXCEPTION_NOT_HANDLED` di `usbehci.sys`), `SDC1` (melindungi eMMC Android 100%), dan `SDC2` sementara agar WinPE RAMDISK boot mulus.
2. **Hasil Verifikasi Hardware Windows PE 11 22H2 ARM64 (`Build 10.1.22621`)**:
   - **BERHASIL MASUK KE WINDOWS PE 11 22H2 ARM64 (`X:\Windows\System32\cmd.exe` + background biru Windows PE tampil utuh tanpa BSOD!)** pada Xiaomi Redmi 8 (`olive` / SDM439)!

---

## Tahap 5 — Driver Touchscreen SDM439, Accessibility OSK, & Verifikasi Interaktif WinPE 11 22H2 ARM64 (2026-12-14) ✅ **TERVERIFIKASI PENUH DI HARDWARE!**
1. **Custom Windows 11 ARM64 Kernel Driver (`OliveTouch.sys`, 6.312 byte)**:
   - Dikompilasi murni untuk `ARMv8.0-A` (`-march=armv8-a -mno-outline-atomics`, `clang` + `lld-link /SUBSYSTEM:NATIVE /DRIVER /INTEGRITYCHECK`) menggunakan import library `ntoskrnl.lib` yang diekstrak langsung dari `boot.wim` 22H2 ARM64.
   - Memetakan TLMM GPIO 8..11 (`0x01008000`, 16 KB, selalu aktif tanpa clock gating) untuk membaca koordinat **Novatek NT36525B** (`0x21C00`) melalui `\\.\OliveTouch`, ditandatangani Authenticode dengan `osslsigncode` + Test Root CA diimpor ke hive `SOFTWARE` + `BCD` (`testsigning=1`, `nointegritychecks=1`), dan didaftarkan sebagai layanan kernel `Auto-Start` di hive `SYSTEM`.
2. **Native Win32 ARM64 Touch Bridge, Accessibility Menu & Floating QWERTY OSK (`AmiaXfWinPE.exe`, 13.824 byte)**:
   - Thread 60Hz membaca `\\.\OliveTouch` dan menyuntikkan input sentuh ke seluruh Windows PE lewat `SendInput(INPUT_MOUSE | MOUSEEVENTF_ABSOLUTE)`.
   - Menyediakan **Bottom Accessibility Dock** (`Access Menu`, `QWERTY KB`, `Touch: LIVE`), **Popup Accessibility & Tools Menu** (Toggle OSK, High Contrast Mode, Large Keys Mode, `cmd.exe`, `notepad.exe`, `taskmgr.exe`, `diskpart`, `regedit`, Reboot, Power Off), dan **Floating 5-Baris QWERTY On-Screen Keyboard** (`WS_EX_NOACTIVATE` agar tidak mencuri fokus dari `cmd.exe`).
3. **microSD sebagai Drive Windows (`SDC2` di `Dsdt.asl` pada AmiaXf UEFI v3.4)**:
   - Mengaktifkan kembali `SDC2` (`QCOM2466` / `_CID PNP0D40`, `0x07864900`, single IRQ `157`) agar inbox driver `sdbus.sys` + `sdstor.sys` + `fastfat.sys` me-mount microSD sebagai drive letter Windows (`C:`/`D:`), sementara `SDC1` (eMMC Android) & `USB0` tetap dinonaktifkan (`_STA = 0x00`) demi keamanan penuh.
4. **Bounded Auto-Log & Optimalisasi Sistem (`AmiaXf UEFI v3.5` + `WinPE Kit v2`)**:
   - **Auto-Log Anti-Bengkak (`savelog.cmd`)**: selalu memakai mode **overwrite (`>`)**, bukan append (`>>`), dijalankan maksimal 2× per boot (awal + 15 detik pasca `start /b wpeinit`), lalu berhenti total — ukuran file `\winpe_log.txt` di microSD tetap stabil **~6–12 KB** (mencatat `sc start OliveTouch`, `sc query OliveTouch`, `X:\winpe_touch.log`, `fsutil fsinfo drives`, `driverquery`, dan enumerasi `ACPI` Windows).
   - **Optimalisasi WinPE (`startnet.cmd` + `AmiaXfWinPE.exe`, 14.336 byte)**: `OliveTouch.sys` & `AmiaXfWinPE.exe` dijalankan paling awal sebelum `start /b wpeinit` (non-blocking), polling touch adaptif (`60Hz` saat aktif → `40Hz` saat idle), dan redraw Dock hanya saat status berubah (`on-change`).
5. **AmiaXf UEFI v3.6 + WinPE Kit v3 — Root-Cause Fixes dari Foto Verifikasi**:
   - **Perbaikan Bottleneck Boot 5 Menit (`OliveSdhciDxe.c`)**: menemukan bug utama bahwa setiap multi-block read `CMD18` mengirim `CMD12` dengan flag `SDHCI_RESP_48_BUSY`, memicu **timeout 50ms per chunk** (`~4.720 chunk × 50ms ≈ 4 menit terbuang`!). Diperbaiki memakai `SDHCI_RESP_48` untuk read-stop `CMD12` + polling `DAT0 (BIT20)` untuk write-stop, ditambah upgrade clock microSD `SDCC2` ke **50 MHz High-Speed SDR** (`GPLL0 800 MHz / 16`, `CFG_RCGR = 0x011F` + `SDHCI_HOST_CTRL1 BIT2`).
   - **Perbaikan `AmiaXfWinPE.exe` (14.848 byte)**: menambahkan `/STACK:1048576,262144 /HEAP:1048576,65536 /RELEASE` pada `lld-link` (mencegah crash stack commit 4 KB di `user32.dll` ARM64 saat `/NODEFAULTLIB`), `ShowWindow`/`UpdateWindow` eksplisit, serta log mini `X:\winpe_ui.log`.
   - **Perbaikan `OliveTouch.sys` & `startnet.cmd`**: mengubah `Start=1` (`SERVICE_SYSTEM_START`) di hive `SYSTEM` agar kernel Windows memuat driver secara otomatis saat boot, mengganti `sc` (tidak ada di WinPE) dengan `net start OliveTouch` & `driverquery`, serta memperbaiki sintaks `reg query ... 2>nul` di `savelog.cmd`.
   - **Perbaikan microSD Windows (`Dsdt.asl`)**: mengubah `_HID` `SDC2` menjadi `"PNP0D40"` murni agar langsung cocok dengan profil standar `[SDHost]` di `sdbus.inf` tanpa quirk `QCOM2466` 8974/PEP.
6. **AmiaXf UEFI v3.7 + WinPE Kit v4 — Fix Error 487 (`OliveTouch.sys`) & 14-Menit Regression**:
   - **Fix Error 487 (`Attempt to access invalid address`) pada `OliveTouch.sys` (7.848 byte)**: ditemukan bahwa `lld-link` sebelumnya menghilangkan tabel `.reloc` (`BaseRelocationTableSize = 0`) sehingga `MmLoadSystemImage` gagal merelokasi driver dari `0x140000000` ke ruang kernel! Ditambahkan `gRelocAnchor` + `/FIXED:NO /BASE:0x1C0000000` (terverifikasi `.reloc RVA=0x4000 Size=0xc`) dan ditandatangani Authenticode.
   - **Fix Boot 14 Menit → Cepat (`AmiaXf UEFI v3.7`)**: menonaktifkan `SDC2` (`_STA = 0x00`) di `Dsdt.asl` (karena generic `PNP0D40` `sdbus.sys` tidak meng-ACK `CORE_PWRCTL` Qualcomm sehingga menggantung PnP ~10 menit), mengembalikan clock `SDCC2` ke `19.2 MHz` stabil sambil tetap mempertahankan fix `CMD12` zero-timeout + burst FIFO!
   - **Signed `AmiaXfWinPE.exe` (16.552 byte) + `AmiaXfProbe.exe` (3.072 byte, `/SUBSYSTEM:CONSOLE`)**: `startnet.cmd` kini hanya memakai perintah yang pasti ada di WinPE (`net`, `driverquery`, `find`, `fsutil`, `PING`) dan menampilkan hasil probe user-mode + `OliveTouch` + exit code langsung di layar.
7. **AmiaXf UEFI v3.8 + WinPE Kit v5 — Investigasi Forensik `0xC000007B` & Error `487` (`NtCreateSection = 0x00000000`)**:
   - **Root Cause `Probe ExitCode = -1073741701` (`0xC000007B`) & `OliveTouch.sys` Error `487`**: perbandingan forensik terhadap 12 binary ARM64 bawaan WinPE (`null.sys`, `sdbus.sys`, `sdstor.sys`, `driverquery.exe`, `notepad.exe`, `fsutil.exe`, dll.) membuktikan 100% semuanya memiliki **`LoadConfig (0x140 byte)`** + **`.reloc > 0`** + **`ExportTable = 0`**, dan seluruh driver kernel memakai **`/TSAWARE:NO`**, **`IMAGE_SCN_MEM_NOT_PAGED (0x08000000)`**, tanpa `FORCE_INTEGRITY (0x80)`.
   - **Fix**: ditambahkan `_load_config_used` (`0x140` byte + `__security_cookie`) ke `OliveTouch.sys`, `AmiaXfWinPE.exe`, dan `AmiaXfProbe.exe`; `OliveTouch.sys` di-patch `NOT_PAGED` + `/TSAWARE:NO` + tanpa ExportTable; ketiga binary lolos uji **`NtCreateSection(SEC_IMAGE) = 0x00000000`** langsung di kernel Windows 11!
   - **Fix UEFI microSD Cold-Boot Mount & Speed (`AmiaXf UEFI v3.8`)**: menaikkan jeda stabilisasi POR `LDO11/LDO12` dari `15ms` → **`60ms`** + `50ms` settle antar `ConnectAll()` + `InitAttempts <= 5` (microSD langsung terdeteksi tanpa perlu Rescan), serta `RaiseTPL(TPL_NOTIFY)` + 4×-unrolled FIFO burst di `SdhciReadBlockData()` agar timer SPI Touch tidak menginterupsi pembacaan `boot.wim`.
   - **Hasil Verifikasi Hardware (2026-12-14, Redmi 8 `olive`)**:
     - `OliveTouch.sys` **RUNNING** (`The AmiaXf Redmi 8 NT36525B Touch Driver service was started successfully`).
     - `AmiaXfProbe.exe`: `ARM64 User-Mode EXE RUNNING! Screen=720x1520 | OliveTouch=OPEN_OK! | Probe ExitCode = 0`.
     - `AmiaXfWinPE.exe`: Dock (`Access Menu`, `Hide KB`, `Touch: LIVE`) + Floating QWERTY OSK + **Touchscreen 100% responsif** (berhasil mengetik `"hello, I am AmiaXf"` di `cmd.exe` & membuka **Windows Task Manager** menampilkan **8 core CPU, 1% CPU, 614 / 3649 MB RAM, 29 proses**!).
     - Catatan minor: `wpeutil shutdown` memicu `DRIVER_IRQL_NOT_LESS_OR_EQUAL` karena `OliveResetSystemLib` menyentuh MMIO fisik saat `EfiAtRuntime()` (mudah diperbaiki di tahap berikutnya dengan guard `!EfiAtRuntime()` → pure PSCI).
8. **AmiaXf UEFI v3.9 + WinPE Kit v6 — Tahap 6A, 6B, 6C & Minimalist WinPE UI (2026-12-14)**:
   - **6A — Fix Shutdown/Reboot BSOD (`OliveResetSystemLib.c`)**: menambahkan `UefiRuntimeLib` dan memeriksa `if (EfiAtRuntime ())` di `DoQcomPowerAction()` agar saat dipanggil oleh Windows (`wpeutil shutdown` / `wpeutil reboot` pada `HIGH_LEVEL` IRQL), UEFI langsung mengeksekusi **ARM PSCI SMC murni** (`SYSTEM_OFF`/`SYSTEM_RESET`) tanpa menyentuh MMIO fisik yang tidak di-map oleh Windows; `TCSR_BOOT_MISC (0x0193D100)` dibersihkan ke `0` sejak `DeviceBootManagerBeforeConsole()` agar shutdown tidak pernah masuk EDL.
   - **6A — Minimalist Accessibility UI (`AmiaXfWinPE.exe`, 14.848 byte)**:
     - Bottom bar dirampingkan menjadi **`52px`** dengan hairline aksen pink/emerald `2px` dan 3 tombol ringkas (`Menu`, `Keyboard`, `Touch: ON`).
     - Keyboard QWERTY sekarang **tersembunyi saat awal** (`gKbVisible = FALSE`) dan dirampingkan menjadi `296px` (`360px` pada mode `Large Keys`), muncul instan dalam 1 ketukan `Keyboard`.
     - Menu tools melayang diperkecil menjadi **`308×396px`** dengan item `Save Log to microSD` (`savelog.cmd`) menggantikan `regedit.exe`.
   - **6B — microSD sebagai Drive Windows (`Dsdt.asl` + `OliveTouch.sys` v6)**:
     - Mengaktifkan kembali `SDC2` (`_HID "PNP0D40"`, `_STA = 0x0F`, `0x07864900`, IRQ `157`) di `Dsdt.asl` (sementara `SDC1` eMMC Android & `USB0` tetap `_STA = 0x00` aman).
     - Menambahkan **10ms `SDCC2 CORE_PWRCTL` Auto-ACK DPC** (`0x078640DC/0E4/0E8`) di dalam `OliveTouch.sys` (7.848 byte) dan mengubah service ke **`Start = 1` (`SERVICE_SYSTEM_START`)** agar aktif sebelum PnP `sdbus.sys` menginisialisasi microSD sehingga handshake power-control Qualcomm langsung di-ACK tanpa stall!
   - **6C — Hardware SDMA DMA di UEFI (`OliveSdhciDxe.c`)**:
     - Menambahkan bounce buffer **512 KB** `< 4 GB` (`AllocateMaxAddress = 0xFFFFFFFF`), deferred `CMD18` di `SdhciReadBlockData()`, dan jalur baca **hardware SDMA DMA** (`SDHCI_XFER_DMA_EN`, `512 KB` boundary, `WriteBackInvalidateDataCacheRange`/`InvalidateDataCacheRange`) dengan **auto-fallback zero-risk ke PIO** jika terjadi error DMA.
   - **Verifikasi Build**: UEFI v3.9 (`0065 Images Verified`, `1.257.472 byte`, output `mu-silicium-olive.img`), ketiga binary WinPE v6 lulus `NtCreateSection(SEC_IMAGE) = 0x00000000`, dan `boot.wim` v6 (`302.091.503 byte`) siap diuji di hardware!
9. **AmiaXf UEFI v3.10 + WinPE Kit v7 — Audit & Perbaikan Shutdown Freeze, microSD `sdbus` PIO/CD & 50 MHz Auto-Fallback (2026-12-14)**:
   - **Audit Hardware v3.9a + Kit v6 (terverifikasi foto)**:
     - UI minimalis `52px` (`Menu` | `Keyboard` | `Touch: ON`), keyboard tersembunyi di awal, menu kompak `308×396px`, dan `OliveTouch.sys` auto-start (`Start = 1`) **100% berhasil**.
     - `wpeutil shutdown` tidak lagi BSOD (fix 6A berhasil!), tetapi freeze karena TZ SDM439 tidak mengimplementasikan `PSCI_SYSTEM_OFF`/`RESET`.
     - microSD belum ter-mount sebagai drive Windows karena 2 akar masalah yang ditemukan saat audit `sdbus.inf`/`sdbus.sys`: (a) pin Card-Detect Redmi 8 terhubung ke TLMM GPIO 67 bukan SDHCI `SDCD#` (`PRESENT_STATE.CARD_INSERTED = 0`), dan (b) `sdbus.sys` default ke ADMA2/SDMA (terblokir SMMU SDM439 tanpa bypass).
     - SDMA bus-master mentah di UEFI v3.9 memicu reset XPU/SMMU sebelum menu; v3.9a kembali ke PIO stabil.
   - **Perbaikan di UEFI v3.10 + WinPE Kit v7**:
     - **Runtime Shutdown/Reboot Native (`OliveResetSystemLib.c`)**: `OliveResetSystemLibConstructor` kini menandai 4 halaman 4KB MMIO (`PS_HOLD 0x004AB000`, `SPMI_CHNLS` PON ch37, `SPMI_OBSRVR` PON ch37, `IMEM 0x0860065C`) sebagai **`EFI_MEMORY_UC | EFI_MEMORY_RUNTIME`** dan mendaftarkan **`EVT_SIGNAL_VIRTUAL_ADDRESS_CHANGE` (`EfiConvertPointer`)** sehingga Windows `SetVirtualAddressMap()` memetakan keempat alamat tersebut dan `wpeutil shutdown`/`reboot` langsung mengeksekusi PM8953 PON + `PS_HOLD = 0` tanpa BSOD maupun freeze!
     - **microSD di Windows (`OliveTouch.sys` v7 + `SYSTEM\Services\sdbus\Parameters`)**: `OliveTouch.sys` kini menjaga **`HOST_CTRL1 (0x07864928) |= 0xC0` (`CD_SIG_SEL | CD_TEST_LEVEL`)** bersama Auto-ACK `CORE_PWRCTL` tiap 10ms, dan `sdbus\Parameters` di-patch **`DmaMethod = 1` (PIO ONLY, terverifikasi dari `sdbus.inf`)**, `NonremovableDevice = 1`, `DisableUhsSupport = 1`, `DisableHS200/400Support = 1`, `DisableRuntimePower = 1`; `startnet.cmd` menjalankan `wpeinit` lalu langsung mencetak `pnputil /enum-devices /class SDHost`, `driverquery | find /i "sd"`, dan `fsutil fsinfo drives`.
     - **Kecepatan Boot UEFI (`OliveSdhciDxe.c`)**: `SDCC2` memakai **`50 MHz` High-Speed SDR (`GPLL0 / 16`) + `HOST_CTRL1 |= 0xC0 | BIT2`** dengan **auto-downgrade otomatis ke `19.2 MHz`** jika `SdErrCount >= 2` (nol risiko gagal boot).
10. **AmiaXf UEFI v3.11 + WinPE Kit v8 — Shutdown Terverifikasi Aman + Fix `wpeinit` Hang & Live SDCC2 Hardware Probe (2026-12-14)**:
    - **Verifikasi Hardware v3.10 + Kit v7**: **`Menu → Shut Down` (`wpeutil shutdown`) 100% AMAN** (mati bersih tanpa BSOD, tanpa freeze, tanpa EDL!).
    - **Audit & Perbaikan di v3.11 + Kit v8**:
      - **Fix Boot Lebih Lambat**: mengembalikan `SDCC2` ke **`19.2 MHz` XO bypass** (nol CRC retry, ~6 menit stabil) karena `50 MHz` tanpa DLL tuning memperlambat boot dan menyebabkan `sdbus.sys` gagal inisialisasi kartu di `50 MHz`.
      - **Fix `wpeinit` Hang pada `sdbus.sys` (`OliveTouch.sys` v8)**: selain Auto-ACK `CORE_PWRCTL` & menjaga `HOST_CTRL1 |= 0xC0`, `OliveTouch.sys` kini membersihkan **`CORE_VENDOR_SPEC (0x07864A0C)` bit `[9:8]` (`HC_MCLK_SEL = 0`)** agar divider internal `SDHCI_CLK_CTRL` milik `sdbus.sys` benar-benar menurunkan clock `19.2 MHz → 400 kHz` saat `CMD0`/`CMD8`/`ACMD41`!
      - **Non-Blocking `startnet.cmd` + Live SDCC2 Register Probe (`AmiaXfProbe.exe` v8)**: `start /b wpeinit` berjalan di background agar layar tidak pernah stuck, dan `AmiaXfProbe.exe` membaca 8 register hardware `SDCC2` secara live (`PSt`, `Ctl`, `Clk`, `Int`, `En`, `Sig`, `Pwr`, `Vnd`) dari `\\.\OliveTouch` serta menyimpannya ke `winpe_log.txt`.
11. **AmiaXf UEFI v3.12 + WinPE Kit v9 — Disassembly `sdbus.sys` `0xC00000A3` & Switch ke Native `ACPI\QCOM2466` (`CompatType=10`) (2026-12-14)**:
    - **Temuan Forensik Foto v3.11 + Disassembly ARM64 `sdbus.sys`**:
      - Foto `pnputil` & `[SDCC2]` live probe membuktikan `ACPI\PNP0D40\2` gagal `StartDevice` dengan **`Problem Code 10` / `0xC00000A3` (`STATUS_DEVICE_NOT_READY`)**, `PSt=01F90000`, `Ctl=000000C0` (`SDHCI_PWR_CTRL = 0x00`!), `Clk=00000003`.
      - Disassembly `sdbus.sys` (`1c001ac88..1c001ad24` `SdhcSetPower` & `1c00195f0..1c001962c` `SdhcResetHost`) membuktikan `sdbus.sys` pada **`CompatType = 10` (`ACPI\QCOM2466`)** secara **native** mengakses `HC_BASE - 0x894` (`0x0786406C MCI_STATUS2`), `HC_BASE - 0x820` (`0x078640E0 PWRCTL_MASK`), `HC_BASE - 0x818` (`0x078640E8 PWRCTL_CTL |= 0x05`), dan `HC_BASE + 0x10C` (`0x07864A0C CORE_VENDOR_SPEC = 0xA1C`) di dalam halaman 4KB yang sama (`0x07864900, 0x500`)!
      - Pada `PNP0D40`, cabang `CompatType == 10` dilewati, dan `OliveTouch.sys` (tanpa `Group`) belum sempat jalan saat `sdbus.sys` mengeksekusi `SdhcSetPower` di awal boot, sehingga `SDHCI_PWR_CTRL` gagal naik ke `0x0F` dan memicu `0xC00000A3`.
    - **Perbaikan di UEFI v3.12 + WinPE Kit v9**:
      - Mengubah `SDC2` di `Dsdt.asl` menjadi **`_HID "QCOM2466"`** dengan `_CRS` persis `Memory32Fixed(0x07864900, 0x500)` + `Interrupt { 157 }`.
      - Memasukkan `OliveTouch.sys` ke `Group = "System Bus Extender"` (`Tag = 1`, lebih awal dari `sdbus` `Tag = 7`), mempercepat DPC helper ke **2ms** (`CORE_PWRCTL` clear + `HOST_CTRL1 |= 0xC0` tanpa menimpa `CORE_VENDOR_SPEC`), menjaga `sdbus\Parameters` (`DmaMethod = 1` PIO), dan menambahkan auto-recovery `pnputil /restart-device "ACPI\QCOM2466\2"` di `startnet.cmd` bila diperlukan.
12. **WinPE Kit v10 (dengan UEFI v3.12) — `ACPI\QCOM2466\2` Resmi `Started` + Mini-PEP `GCC_SDCC2` Clock Auto-Scaler (2026-12-14)**:
    - **MILESTONE VERIFIKASI HARDWARE (UEFI v3.12 + Kit v9)**:
      - **`ACPI\QCOM2466\2` (`Qualcomm SoC Secure Digital host controller`, `sdbus.inf`) RESMI `Status: Started` (NO MORE CODE 10 / 0xC00000A3!)**.
      - Register live `[SDCC2]`: `PSt=01F90000` (`CARD_INSERTED=1`), `Ctl=00000DC0` (3.0V power ON!), `En=FFFFFEFF`, `Sig=FFFF00FB`, `Vnd=00000A1C` (`HC_MCLK_SEL_DFLT`), `Clk=000FFA07` (400 kHz init divider).
    - **Akar Masalah Terakhir Sebelum Drive `C:\` Muncul**:
      - Karena `Vnd=0x0A1C` (`HC_MCLK_SEL=2`) meng-bypass divider internal `SDHCI_CLK_CTRL (0xFA07)` dan WinPE tidak memiliki driver `qcpep.sys`, `GCC_SDCC2_APPS_CLK` masih tertahan di `19.2 MHz` saat `sdbus.sys` mencoba mengidentifikasi kartu di `400 kHz` (`CMD0/CMD8/ACMD41`).
    - **Perbaikan di WinPE Kit v10**:
      - Menambahkan **Mini-PEP `GCC_SDCC2` Auto-Scaler** (`0x01843000`) langsung di dalam DPC 2ms `OliveTouch.sys`: memantau divider `SDHCI_CLK_CTRL (0x0786492C)` yang diminta `sdbus.sys` dan otomatis mengganti clock hardware `GCC_SDCC2_APPS_CLK` antara **`400 kHz`** (`div >= 0x40`, `CFG_RCGR=0x2017`) untuk identifikasi kartu dan **`19.2 MHz`** (`div < 0x40`, `CFG_RCGR=0x0000`) untuk transfer data!
      - `startnet.cmd` otomatis menjalankan `pnputil /restart-device "ACPI\QCOM2466\2"` jika drive microSD belum ter-mount, lalu menampilkan register `Gcc=...`, `pnputil /enum-devices /class DiskDrive`, dan `fsutil fsinfo drives`.
13. **WinPE Kit v11 (dengan UEFI v3.12) — Fix Lokasi Registry Table-1 vs Table-2 `sdbus.sys` (`PIO + Poll`) & Extended SDCC2 Command Probe (2026-12-14)**:
    - **Verifikasi Foto Kit v10**: Mini-PEP `GCC_SDCC2` berhasil 100% (`Gcc=00002017` = 400 kHz, `ACPI\QCOM2466\2 Status: Started`, `Ctl=00000DC0`, `Clk=000FFA07`, `En=FFFFFEFF`, `Sig=FFFF00FB`), namun `DiskDrive` masih kosong.
    - **Temuan Audit Tabel Registry di Binary `sdbus.sys`**:
      - **Table 1 (`Services\sdbus\Parameters`)** membaca `DisableRuntimePower`, `DisableUhsSupport`, `ForceF0State`, `EnablePollCmdResponse`, `PioTransferThreshold`, `PollTransferThreshold`, `SynchronousStartDevice`.
      - **Table 2 (`Enum\ACPI\QCOM2466\2\Device Parameters`)** membaca **`DmaMethod`**, **`NonremovableDevice`**, **`DisablePolling`** — sebelumnya `DmaMethod=1` ditaruh di Table 1 sehingga `sdbus.sys` masih mencoba ADMA2/SDMA (yang gagal di SMMU SDM439)!
    - **Perbaikan di WinPE Kit v11**:
      - Mem-patch Table 1 (`Services\sdbus\Parameters`) dengan `PioTransferThreshold = 1MB`, `PollTransferThreshold = 1MB`, `EnablePollCmdResponse = 1`, `ForceF0State = 1`, `SynchronousStartDevice = 1`.
      - Di `startnet.cmd`, menulis langsung Table 2 (`Device Parameters`: `DmaMethod=1`, `NonremovableDevice=1`, `DisablePolling=0`) sebelum `pnputil /restart-device "ACPI\QCOM2466\2"`, serta menambah probe register `Arg/Cmd/Rsp/Cap` (64 byte) dan `pnputil /enum-devices /class SCSIAdapter`!
14. **AmiaXf UEFI v3.13 + WinPE Kit v12 — Temuan Kritis `Cap=302DC8B2` (Voltage Bits = 0) & Fix `CORE_VENDOR_SPEC_CAPABILITIES0 (0x11C)` (2026-12-14)**:
    - **Smoking Gun dari Probe 64-byte Kit v11**:
      - Foto menunjukkan `Arg=00000000 Cmd=00000000 Rsp=00000000 Cap=302DC8B2` — `sdbus.sys` **tidak pernah mengirim satu pun SD command**!
      - Dekode `Cap = 0x302DC8B2`: bit tegangan SDHCI `[26:24]` (`3.3V`, `3.0V`, `1.8V`) bernilai **`000`**! Di Qualcomm SDCCv4 (terverifikasi dari Linux `drivers/mmc/host/sdhci-msm.c`), hardware boot dengan bit tegangan `SDHCI_CAPABILITIES (0x40)` bernilai `0` sampai software menulis **`CORE_VENDOR_SPEC_CAPABILITIES0 (HC_BASE + 0x11C = 0x07864A1C)`** dengan `BIT24 (3.3V) | BIT25 (3.0V)`!
    - **Perbaikan di UEFI v3.13 + WinPE Kit v12**:
      - Baik `OliveSdhciDxe.c` (`UEFI v3.13`) maupun `OliveTouch.sys` DPC 2ms (`Kit v12`) kini menulis `CORE_VENDOR_SPEC_CAPABILITIES0 (0x07864A1C)` = `(Cap0 | 0x03000000) & ~0x00480000` (`0x3325C8B2`: mengiklankan **3.3V + 3.0V** dan **PIO-only** langsung dari level hardware SDHCI!).
    - **Fix `DRIVER_PNP_WATCHDOG` (`UEFI v3.13a` + `WinPE Kit v13`)**:
      - `DRIVER_PNP_WATCHDOG` membuktikan `Cap = 3325C8B2` **berhasil membuka scan kartu `sdbus.sys`**, namun karena `UEFI v3.13` sudah menyalakan `Cap` sebelum `OliveTouch.sys` sempat menurunkan `GCC_SDCC2` ke `400 kHz` + adanya `SynchronousStartDevice = 1`, `sdbus.sys` memblokir PnP 5 menit hingga BSOD.
      - Di **UEFI v3.13a + Kit v13**: `SynchronousStartDevice` & `PollTransferThreshold` dihapus, `Cap0` (`0x07864A1C`) hanya ditulis oleh `OliveTouch.sys` **setelah** Mini-PEP `400 kHz` aktif, dan `pnputil /restart-device` dijalankan non-blocking (`start /b`) — menjamin boot WinPE tanpa BSOD sambil melihat `Arg/Cmd/Rsp/Cap` secara live!

15. **2026-12-14 — Audit BSOD `IRQL_NOT_LESS_OR_EQUAL` (`ntoskrnl.exe`) & Lompatan Arsitektur: Native Windows 11 ARM64 Storport Virtual Miniport `OliveSdStor.sys` (UEFI v3.14 + WinPE Kit v14)** ✅
    - **Hasil Uji v3.13a + Kit v13**: Berhasil masuk WinPE (`Drives: X:\`), lalu langsung BSOD **`IRQL_NOT_LESS_OR_EQUAL` (`What failed: ntoskrnl.exe`)** begitu `start /b pnputil /restart-device "ACPI\QCOM2466\2"` me-restart inbox `sdbus.sys` dengan `Cap0 = 0x3325C8B2` (tanpa Qualcomm `qcpep8937.sys` / SMMU DMA).
    - **Audit & Keputusan Arsitektur**:
      - Inbox `sdbus.sys` untuk `QCOM2466` bergantung pada stack proprietary Qualcomm (PEP/RPM/SMMU/DMA) sehingga rentan `DRIVER_PNP_WATCHDOG` / `IRQL_NOT_LESS_OR_EQUAL`.
      - Kita sudah punya engine PIO SDCC2 (`0x07864000` + `GCC_SDCC2 0x01843000`) di `OliveSdhciDxe.c` yang terbukti 100% stabil membaca **302 MB `boot.wim`** berkali-kali tanpa error.
      - Memverifikasi langsung binary layout Windows 11 22H2 ARM64 `storport.sys` & `vhdmp.sys` di `boot_22h2_clean.wim` (`VIRTUAL_HW_INITIALIZATION_DATA = 0xD0`, 7-arg `VIRTUAL_HW_FIND_ADAPTER`, `PORT_CONFIGURATION_INFORMATION`, `SCSI_REQUEST_BLOCK = 0x58`, `ExtFunctionGetSystemAddress = 5`).
    - **Implementasi UEFI v3.14 + WinPE Kit v14**:
      - **UEFI v3.14** (`1,257,472 bytes`, `0065 Images Verified`): `Device (SDC2)` `_STA = 0x00` di `Dsdt.asl` agar inbox `sdbus.sys` tidak menyentuh `0x07864900`; eMMC (`SDC1`) tetap 100% protected (`_STA = 0x00`).
      - **Native Driver Baru `OliveSdStor.sys`** (`15,536 bytes`, Authenticode signed, `NtCreateSection(SEC_IMAGE) = 0x00000000`):
        - Virtual Storport Miniport (`ROOT\OLIVESD\0000`, `Services\OliveSdStor`, `Start = 1`, `Group = SCSI miniport`, `sdbus` di-disable `Start = 4`).
        - Pure PIO `19.2 MHz` Read (`CMD17`/`CMD18`) & Write (`CMD24`/`CMD25`) khusus microSD SDCC2 (`0x07864000`), **NEVER touches eMMC (`0x07824000`)**.
        - Worker thread `PASSIVE_LEVEL` (`PsCreateSystemThread` + `KSEMAPHORE` + ring buffer) untuk semua SRB `READ/WRITE` → bebas `IRQL_NOT_LESS_OR_EQUAL`, bebas `DPC_WATCHDOG_VIOLATION`, bebas `DRIVER_PNP_WATCHDOG`, dan langsung kompatibel untuk boot **Full Windows 11 22H2 ARM64** (`Start = 0`)!
        - Mempublikasikan telemetri live (`InitStage`, `CardReady`, `IsSdhc`, `Rca`, `Ocr`, `TotalSectors`, `MbrSig`, `LastErr`, `ReadSectors`, `WriteSectors`, `ErrCount`) ke `HKLM\SYSTEM\CurrentControlSet\Services\OliveSdStor\Status`.
      - **`OliveTouch.sys`** (`7,848 bytes`, `SEC_IMAGE = 0x00000000`): dibersihkan kembali menjadi driver touch NT36525B murni tanpa timer DPC SDCC2 agar zero-contention.
      - **`boot.wim` v14** (`302,099,501 bytes`) + `BCD` di-deploy ke `/storage/39C2-1916/`.

16. **2026-12-14 — Fix `KERNEL_SECURITY_CHECK_FAILURE` di `OliveSdStor.sys` (`STOR_FEATURE_VIRTUAL_MINIPORT = 1`, WinPE Kit v15)** ✅
    - **Akar Masalah (Terverifikasi di Disassembly `storport.sys` `0x1c009c328..0x1c009c340` & `0x1c0034d14`)**:
      - Windows **sudah berhasil** meload `OliveSdStor.sys`, menjalankan `StorPortInitialize`, dan mem-bind `ROOT\OLIVESD\0000`!
      - Namun untuk `HwInitializationDataSize == 0xD0`, `storport.sys` memeriksa `HwInit->FeatureSupport & 0x01` (`STOR_FEATURE_VIRTUAL_MINIPORT`) di `0x1c009c334` sebelum menyalakan flag Virtual Miniport (bit 2 di `[x10+0xF8]`). Karena `FeatureSupport` sebelumnya `0`, `storport.sys` memanggil `OliveSdHwFindAdapter` dengan **6 argumen** (`x5 = &Again` pada stack `storport.sys`) alih-alih **7 argumen** (`x5 = ConfigInfo`), menimpa stack cookie `storport.sys` → `KERNEL_SECURITY_CHECK_FAILURE`!
    - **Perbaikan di WinPE Kit v15** (UEFI v3.14 tetap tanpa perubahan):
      - Set `init.FeatureSupport = 1U` (`STOR_FEATURE_VIRTUAL_MINIPORT`) di `OliveSdStor.c` → `storport.sys` kini 100% masuk jalur 7-arg `VIRTUAL_HW_FIND_ADAPTER` (`x5 = ConfigInfo`, `x6 = &Again`).
      - Pre-create subkey `Services\OliveSdStor\Status` di hive `SYSTEM` agar `RtlWriteRegistryValue` selalu sukses menulis telemetri live (`InitStage`, `CardReady`, `TotalSectors`, `MbrSig`, `ReadSectors`, `WriteSectors`, `ErrCount`, `LastErr`).

17. **2026-12-14 — TEROBOSAN HARDWARE: `OliveSdStor.sys` Berhasil Init microSD & Baca Sektor 0 MBR (`0xAA55`) di Windows 11 ARM64 + Fix `0xC0000182` (WinPE Kit v16)** ✅
    - **Hasil Uji Kit v15 (Foto Hardware Redmi 8)**:
      - **NOL BSOD!** Masuk WinPE lengkap dengan Touch, Minimalist Bar, & Task Manager!
      - Telemetri live `OliveSdStor\Status` di layar CMD:
        - `InitStage = 0xB` (11/11 lengkap!), `CardReady = 1`, `IsSdhc = 1`
        - `Rca = 0x13880000`, `Ocr = 0xC0FF8000`
        - `TotalSectors = 0xEA6000` (`15,360,000` sektor = **7.324 GiB** tepat!)
        - **`MbrSig = 0xAA55`**, `ReadSectors = 1`, `LastErr = 0`, `ErrCount = 0` — driver native kita **sudah 100% berhasil membaca sektor 0 MBR microSD di 19.2 MHz 4-bit PIO di dalam Windows 11 22H2 ARM64!**
      - Satu-satunya penghalang terakhir: `ROOT\OLIVESD\0000` terkena `Code 10 / 0xC0000182 (STATUS_DEVICE_CONFIGURATION_ERROR)` di `storport.sys`.
    - **Akar Masalah `0xC0000182` (Terverifikasi di Disassembly `storport.sys` `0x1c0034d98..0x1c0034db4`)**:
      - Tepat setelah `HwFindAdapter` mengembalikan `SP_RETURN_FOUND (1)`, `storport.sys` mewajibkan **4 byte wajib `!= 0`** pada `PORT_CONFIGURATION_INFORMATION`: `+0x51`, `+0x52`, `+0x5A` (`NeedPhysicalAddresses`), dan `+0x5B` (`TaggedQueuing`). Sebelumnya `+0x52`, `+0x5A`, `+0x5B` bernilai `0` sehingga `storport.sys` menolak dengan `0xC0000182`.
    - **Perbaikan di WinPE Kit v16**:
      - Set `+0x51=1, +0x52=1, +0x5A=1, +0x5B=1, +0x5D=1` di `OliveSdHwFindAdapter` + `init.NeedPhysicalAddresses=1, TaggedQueuing=1, MultipleRequestPerLu=1` di `DriverEntry` (`OliveSdStor.sys` tetap pakai `VirtualDevice = 1`, pure PIO, `PASSIVE_LEVEL` worker thread!).
      - Semua 4 binary lolos `NtCreateSection(SEC_IMAGE) == 0x00000000`. Siap uji mount drive `C:\` / `D:\`!

18. **2026-12-14 — MILESTONE BESAR: `ROOT\OLIVESD\0000` `Status: Started` + Fix `InitiatorBusId[0]=0xFF` & `BusChangeDetected` (WinPE Kit v17)** ✅
    - **Hasil Uji Kit v16 (Foto Hardware Redmi 8)**:
      - **`ROOT\OLIVESD\0000` (`AmiaXf Redmi 8 SDCC2 MicroSD Storport Controller`) = `Status: Started`**! Nol Code 10, nol BSOD, microSD ter-init penuh (`InitStage=0xB`, `TotalSectors=0xEA6000` = 7.324 GiB, `MbrSig=0xAA55`, `ErrCount=0`)!
    - **Akar Masalah `DiskDrive` Kosong (Terverifikasi di `storport.sys` `0x1c009c53c..0x1c009c594` & `vhdmp.sys` `0x1c0024478`)**:
      - `storport.sys` me-zero `PORT_CONFIGURATION_INFORMATION` (`+0x00..+0xDF`) sehingga `InitiatorBusId[0..7]` (`+0x49..+0x50`) bernilai **`0x00`**. Karena sebelumnya `MaximumNumberOfTargets` (`+0x61`) hanya `1` (`TargetId = 0`), `storport.sys` melewati `TargetId == InitiatorBusId[0]` (`0 == 0`) sebagai host adapter sendiri → **0 target di-scan**!
    - **Perbaikan di WinPE Kit v17**:
      - Set `InitiatorBusId[0..7]` (`+0x49..+0x50`) = **`0xFF`** (`-1`) & `MaximumNumberOfTargets` (`+0x61`) = **`2`** & `AlignmentMask` (`+0x30`) = **`3`**.
      - Panggil `StorPortNotification(BusChangeDetected /* 7 */, d, 0)` di `OliveSdHwInitialize` dan di `OliveSdWorkerThread` (+400ms) seperti `vhdmp.sys`.
      - Tambahkan counter live `StartIoCount`, `InqCount`, `RepLunCount`, `CapCount`, `LastSrbInfo` di `OliveSdStor\Status` serta `pnputil /scan-devices` + `Enum\SCSI` di `startnet.cmd`.

19. **2026-12-14 — HISTORIC MILESTONE: microSD `C:\` TER-MOUNT PENUH DI WINDOWS 11 22H2 ARM64 VIA `OliveSdStor.sys` (UEFI v3.14 + WinPE Kit v17)** 🎉✅
    - **Bukti Foto Hardware Redmi 8 (`olive`)**:
      - **`Drives: C:\ X:\`** — microSD 7.32 GiB resmi ter-mount sebagai **`C:\`** di Windows!
      - **`SCSI\Disk&Ven_AmiaXf&Prod_Redmi8_microSD\1&21e5469b&0&000000`**: `AmiaXf Redmi8 microSD SCSI Disk Device`, `Class: DiskDrive`, **`Status: Started`**, `Driver: disk.inf`!
      - **`OliveSdStor\Status`**: `InitStage=0xb`, `CardReady=1`, `TotalSectors=0xea6000`, `MbrSig=0xaa55`, `ReadSectors=0x445` (1,093 sektor terbaca), `WriteSectors=0x1` (1 sektor tertulis), `StartIoCount=0x6d`, `InqCount=5`, `RepLunCount=1`, `CapCount=5`!
      - **Nol BSOD**, Touchscreen + Minimalist Bar + Keyboard QWERTY + Clean Hardware Shutdown semuanya 100% aktif!
    - **Gerbang ke Tahap 7 (Full Windows 11 21H2 ARM64 Ultra-Lite) Resmi Terbuka!**

20. **2026-12-14 — Paket Windows 11 21H2 ARM64 Ultra-Lite (`Build 22000.318`) + Zero-Card-Reader WinPE Deployer Kit v18a Selesai Dibangun** ✅
    - **Backup MicroSD Pribadi**: 47 file pribadi (`169.42 MB`, 0 gagal) dibackup utuh ke PC.
    - **Image Resmi Windows 11 21H2 ARM64 Ultra-Lite (`win11_21h2_ultralite.esd`, `2,005.0 MiB` / `1.96 GiB`)**:
      - Dibangun offline 100% mempertahankan **NTFS ACL / Security Descriptor** (`wimlib-imagex export` + `update` + `python3-hivex`) dari ESD resmi Microsoft `22000.318_arm64.esd` (`Index 4`, Windows 11 Home ARM64).
      - **Pengurangan Ukuran**: dari `18.63 GB` stock → **`12.26 GB` logical** (`6,475 MiB` unique streams → **~3.1–3.4 GiB `CompactOS:LZX`** di NTFS, menyisakan **~3.6+ GiB kosong** di microSD 7.32 GiB!).
      - **Komponen yang Dipangkas Aman**: `Winre.wim`, Edge/WebView, OneDrive, Defender, Speech/HelloFace, CJK IME & font CJK raksasa, Bloat Appx/SystemApps, DriverStore desktop/printer/server + hardlink kembarannya di `WinSxS`, serta legacy 32-bit ARM32 (`SysArm32` + `WinSxS\arm64.arm_*`).
      - **Komponen Penting yang Tetap Utuh**: Core OS ARM64, Start Menu, Explorer, Settings, Shell, Calculator, Paint, Notepad, Terminal, serta **emulasi x86 32-bit (`SysWOW64` + `SyChpe32`)**!
      - **Optimalisasi & Injeksi Offline**: `OliveSdStor.sys` v2 (**`Start=0` BootStart** + `ROOT\OLIVESD\0000` + hardware `BLK_COUNT` & `AUTO_CMD12`), `OliveTouch.sys` (`Start=1`), `AmiaXfTouch.exe` auto-start, Test CA di `SOFTWARE`, `65+` service berat + Defender + Telemetry + Hibernation + Pagefile dinonaktifkan, `LabConfig` bypass, dan **Zero-OOBE `unattend.xml`** (auto-login local Admin **`AmiaXf`**).
    - **WinPE Auto-Deployer Kit v18a (`boot.wim`, `302,102,193 bytes`)**:
      - `OliveSdStor.sys` v2 (`16,560 bytes`, zero-retry hardware `AUTO_CMD12` + `BLK_COUNT`).
      - `FBWF\WinPECacheThreshold` dinaikkan dari default `32 MB` → **`512 MB`** agar `X:\esp_bak` muat penuh mem-backup WinPE (`~310 MB`).
      - Dilengkapi **`step1_partition_sd.cmd`** (`384 MB FAT32 ESP S:` + `4750 MB NTFS W:` + `~2360 MB FAT32 STAGE T:`) dan **`step2_install_win11.cmd`** (`dism /Apply-Image /Compact`, `bcdboot`, lalu hapus `STAGE` & perluas `W:` ke **penuh ~7.0 GiB NTFS**) untuk instalasi penuh **tanpa card reader**!

21. **2026-12-14 — WAR IS OVER: FULL WINDOWS 11 21H2 ARM64 ULTRA-LITE DESKTOP + SILENT TOUCHSCREEN BERJALAN PENUH DI XIAOMI REDMI 8 (`olive` / SDM439)!!** 🏆🎉✅
    - **Instalasi Tanpa Card Reader (`step1_partition_sd.cmd` + `step2_install_win11.cmd`)**:
      - `OliveSdStor.sys` v2 (`AUTO_CMD12` + `BLK_COUNT`) bertahan penuh 2+ jam baca-tulis `dism /Apply-Image /Compact` (84.651 file) tanpa satu pun error atau BSOD (`Volume 1: 7,114 MB NTFS Healthy`, hanya terpakai **`3.6 GB`**, sisa **`3.3 GB` kosong**!).
    - **Fix Biner `HAL_INITIALIZATION_FAILED` (`0x5C, 0x113, 0x21`) — AmiaXf UEFI v3.16**:
      - Hasil bongkar `ntoskrnl.exe` (`0x1402643b0` → `0x140412290`) membuktikan kernel memeriksa bit `ALWAYS_ON` pada ARM Generic Timer saat service `Power` mengaktifkan CPU Idle.
      - Menambahkan 1 bit **`EFI_ACPI_6_3_GTDT_TIMER_FLAG_ALWAYS_ON_CAPABILITY` (`BIT2`)** di `Gtdt.aslc` + membersihkan `Fadt.aslc` (hapus `LOW_POWER_S0_IDLE_CAPABLE`), `Csrt`/`Dbg2` stub, dan stub `PEP0/QCOM24xx` di `Dsdt.asl` → **`HAL_INITIALIZATION_FAILED` 100% teratasi!**
    - **Fix `spbcd.dll` (`0xC0000452`) & Silent Headless Touch (`AmiaXfTouch.exe`, `4,608 byte`)**:
      - Mengubah Partisi 1 ke GPT Type GUID resmi **EFI System Partition (`c12a7328-f81f-11d2-ba4b-00a0c93ec93b`)**, menyetel `ChildCompletion\setup.exe = 3`, `GeneralizationState = 7`, `ImageState = IMAGE_STATE_COMPLETE`, `Console\QuickEdit = 0`, dan `TabletInputService = 2` (Touch Keyboard bawaan Windows 11).
      - Mengompilasi **`AmiaXfTouch.exe` versi silent (`4,608 byte`, `SEC_IMAGE = 0x00000000`)** tanpa bar aksesibilitas custom.
    - **Bukti Foto Hardware Redmi 8 (`olive`)**:
      - **Full Desktop Windows 11 21H2 ARM64** tampil utuh (Wallpaper Bloom, Taskbar penuh, Start Menu ultra-bersih `Settings / Notepad / Paint / File Explorer`, akun **`AmiaXf`**, Settings → System menampilkan **`Redmi 8 (AmiaXf UEFI)`**)!
      - **Touchscreen Novatek NT36525B 100% responsif** di seluruh antarmuka Windows 11!
      - **Android internal eMMC (`SDC1`) tetap 100% utuh & tidak pernah tersentuh!**

22. **2026-12-14 — Upgrade Pack v2 (5-Finger Native Multi-Touch & Scroll + `OliveSdStor3.sys` PIO Boost + UI Turbo Tweaks) Terpasang & Terverifikasi** ✅
    - **Backup Lengkap v1**: Seluruh file kerja v1 (`SYSTEM`, `SOFTWARE`, `NTUSER.DAT`, `AmiaXfTouch.exe`) dibackup di `win11_21h2/backup_working_v1/`, dan `OliveSdStor.sys` / `OliveTouch.sys` asli di microSD tetap dibiarkan utuh (driver baru dipasang berdampingan sebagai `OliveSdStor3.sys` & `OliveTouch2.sys`).
    - **`OliveTouch2.sys` (`7,856 byte`, Authenticode `ok`, `SEC_IMAGE = 0x00000000`)**: Membaca hingga **5 jari simultan** dari paket SPI Novatek NT36525B (`0x21C00`, 30 byte / 5 slot × 6 byte) lengkap dengan ID tracking hardware & tetap kompatibel dengan pembacaan 16-byte legacy.
    - **`AmiaXfTouch.exe` v2 (`7,168 byte`, `SEC_IMAGE = 0x00000000`)**: Menggunakan API layar sentuh native Windows 11 **`InitializeTouchInjection` + `InjectTouchInput`** (`POINTER_TOUCH_INFO` `0x90` B terverifikasi `_Static_assert`, `SetProcessDPIAware()`, 1-frame release debounce untuk scroll mulus, pinch-to-zoom, tekan-tahan klik kanan, serta fallback otomatis ke `SendInput(INPUT_MOUSE)` jika gagal).
    - **`OliveSdStor3.sys` (`16,560 byte`, Authenticode `ok`, `SEC_IMAGE = 0x00000000`)**: Mempertahankan clock `19.2 MHz` XO yang 100% bebas CRC retry (zero boot risk), sambil menggandakan `SRB_RING_SIZE` (`32 → 64`), `MaximumTransferLength` (`64 KB → 128 KB`), chunk `CMD18` (`64 → 128` sektor) & `CMD25` (`32 → 64` sektor), serta unrolled 4× PIO write loop.
    - **UI Turbo & Native Touch Keyboard**: Mematikan transparansi Mica/Acrylic (`EnableTransparency = 0`), animasi jendela/DWM/Taskbar (`DisallowAnimations = 1`, `MinAnimate = 0`, `TaskbarAnimations = 0`), bayangan & smooth-scroll (`VisualFXSetting = 2`, `UserPreferencesMask` Best Performance), `Win32PrioritySeparation = 0x26`, High Performance power scheme, `PromptOnSecureDesktop = 0` (`EnableLUA = 1` tetap dijaga untuk Start Menu & Settings), serta mengaktifkan **`EnableDesktopModeAutoInvoke = 1` & `TipbandDesiredVisibility = 1`** (Touch Keyboard Windows 11 otomatis muncul + tombol di taskbar) dan `Console\QuickEdit = 0`.
