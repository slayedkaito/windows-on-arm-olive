# Redmi 8 (`olive` / SDM439) Hardware & Memory Map Summary

Sumber data: `/proc/iomem`, `/proc/cpuinfo`, `/proc/cmdline`, `/sys/firmware/fdt` (`fdt.dts`), `/sys/class/graphics/fb0/*`, `fastboot getvar all`, dan header partisi `boot` (`/dev/block/mmcblk0p52`) dari Xiaomi Redmi 8 (`olive`).

---

## 1. Platform & CPU
- **Device**: Xiaomi Redmi 8 (`product: olive`, `variant: QRD eMMC`, `kernel: lk`, `unlocked: yes`)
- **SoC**: Qualcomm SDM439 / MSM8937 (`Qualcomm Technologies, Inc SDM439`)
- **CPU**: 8x ARM Cortex-A53 (`CPU implementer: 0x41`, `CPU architecture: 8`, `CPU part: 0xd03`, `CPU revision: 4`)
- **PSCI**: `arm,psci-1.0`, method `smc`

---

## 2. System RAM & Memory Map
Dari `/sys/firmware/fdt` (`memory` node) dan `/proc/iomem` (`MemTotal: 3664244 kB` ≈ 3.49 GiB usable):

| Region (Physical) | Size | Status / Keterangan |
|---|---|---|
| `0x10000000 - 0x849FFFFF` | `0x74A00000` (1866 MB) | **System RAM** (`/proc/iomem`); FDT `memory` bank 0 `0x10000000` (`0x70000000`) |
| `0x84A00000 - 0x866FFFFF` | `0x01D00000` (29 MB) | **Reserved (`no-map`)**: `other_ext_region@0` |
| `0x86700000 - 0x867FFFFF` | `0x00100000` (1 MB) | **System RAM** |
| `0x86800000 - 0x8BCFFFFF` | `0x05500000` (85 MB) | **Reserved (`no-map`)**: `modem_region@0` |
| `0x8BD00000 - 0x8D4FFFFF` | `0x01800000` (24 MB) | **Reserved (`no-map`)**: `adsp_fw_region@0` |
| `0x8D500000 - 0x8DBFFFFF` | `0x00700000` (7 MB) | **Reserved (`no-map`)**: `wcnss_fw_region@0` |
| `0x8DC00000 - 0xFFFFFFFF` | `0x72400000` (1828 MB) | **System RAM** (dengan region reserved di bawah) |

### Region Reserved di dalam RAM (`0x8DC00000 - 0xFFFFFFFF`)
- `0x8F000000 - 0x913FFFFF` (`0x02400000`, 36 MB): `reserved` di `/proc/iomem`
  - Termasuk **`splash_region@83000000`** di **`0x90000000`** (size `0x01400000` = 20 MB) untuk continuous splash framebuffer.
- `0x9FF00000 - 0x9FFFFFFF` (`0x00100000`, 1 MB): `pstore_reserve_mem_region@0` (`ramoops`)
- `0xF1040000 - 0xFFFFFFFF`: region `reserved` dinamis di `/proc/iomem` (CMA/shared-dma-pool: `secure_region` 112 MB, `qseecom_region` 16 MB, `qseecom_ta_region` 16 MB, `venus_region` 8 MB, `gpu_region` 8 MB, `adsp_region` 4 MB, `mem_dump_region` ~1.6 MB).

> **Catatan untuk EDK2**:
> - `kernel_addr` di `boot.img` adalah `0x80008000` (berada di bank RAM pertama `0x10000000 - 0x849FFFFF`).
> - Alokasi memori UEFI harus menghindari seluruh region `no-map` (`0x84A00000 - 0x866FFFFF`, `0x86800000 - 0x8DBFFFFF`), `splash_region` (`0x90000000 - 0x913FFFFF`), serta area TZ/hyp/SMEM.

---

## 3. MMIO Peripherals Utama

### Interrupt Controller (GICv2)
- Node: `/soc/interrupt-controller@b000000` (`compatible = "qcom,msm-qgic2"`)
- **GICD (Distributor)**: `0x0B000000` (size `0x1000`)
- **GICC (CPU Interface)**: `0x0B002000` (size `0x1000`)

### Timers
- **ARMv8 Generic Timer** (`arm,armv8-timer`):
  - Clock frequency: `0x124F800` (**19.2 MHz**)
  - PPIs (from FDT): `<1 2 0xff08>`, `<1 3 0xff08>`, `<1 4 0xff08>`, `<1 1 0xff08>` (Sec Phys, Non-Sec Phys, Virt, Hyp)
- **Memory-Mapped Timer** (`arm,armv7-timer-mem`, `/soc/timer@b120000`):
  - Control base: `0x0B120000` (size `0x1000`), `clock-frequency = 19.2 MHz`
  - Frame 0 (`arch_mem_timer`): `0x0B121000` (size `0x1000`), `0x0B122000` (size `0x1000`), SPI `8` & `7`

### SDHCI (Storage)
- **eMMC (`sdhc1`, `/soc/sdhci@7824900`, 8-bit)**:
  - `hc_mem`: `0x07824900` (size `0x500`)
  - `core_mem`: `0x07824000` (size `0x800`)
  - `cqhci_mem`: `0x07824E00` (size `0x200`)
  - `cqhci_ice`: `0x07803000` (size `0x8000`)
  - IRQs: `hc_irq` = SPI `123` (`0x7B`), `pwr_irq` = SPI `138` (`0x8A`)
- **SD Card (`sdhc2`, `/soc/sdhci@7864900`, 4-bit)**:
  - `hc_mem`: `0x07864900` (size `0x500`)
  - `core_mem`: `0x07864000` (size `0x800`)
  - IRQs: `hc_irq` = SPI `125` (`0x7D`), `pwr_irq` = SPI `221` (`0xDD`)

### UART / Serial Console
- **Console UART (`serial@78b0000`, `ttyMSM0`, `earlycon=msm_hsl_uart,0x78b0000`)**:
  - Base: `0x078B0000` (size `0x200`), `compatible = "qcom,msm-uartdm-v1.4"`
  - IRQ: SPI `108` (`0x6C`), baud `115200,n8`
- **BLSP2 UARTs**:
  - `uart@7aef000` (`blsp2_uart1`, `0x07AEF000` size `0x200`, BAM `0x07AC4000`)
  - `uart@7af0000` (`blsp2_uart2`, `0x07AF0000` size `0x200`, BAM `0x07AC4000`)

### Display / Framebuffer
- **MDSS MDP**: `0x01A00000` (`mdp_phys`, size `0x90000`), `0x01AB0000` (`vbif_phys`, size `0x1040`)
- **DSI Controller 0**: `0x01A94000` (`qcom,mdss_dsi_ctrl0@1a94000`)
- **Panel**: `nvt36525b hdplus c3i video mode dsi panel`, `720x1520` @ 60 Hz
- **Continuous Splash Framebuffer**:
  - Physical Base: **`0x90000000`** (size `0x01400000` = 20 MB, dari `qcom,cont-splash-memory` -> `splash_region@83000000`)
  - Linux `fb0` (`mdssfb_80000`): `720x1520` (virtual `720x3040`), `32 bpp`, `stride = 2944` bytes (`736 * 4`). *(Catatan: LK `cont_splash` umumnya memakai format 24-bit RGB888 atau 32-bit BGRA8888; akan diverifikasi pada uji `fastboot boot`.)*

---

## 4. Header `boot.img` Stock/Terpasang
Dari `/dev/block/mmcblk0p52`:
- **Magic**: `ANDROID!`
- **Header version**: `1` (`header_size = 1648`)
- **Page size**: `2048`
- **Kernel addr**: `0x80008000` (payload diawali `1f 8b 08`, gzipped ARM64 `Image.gz-dtb`)
- **Ramdisk addr**: `0x81000000`
- **Tags addr**: `0x80000100`
- **OS version**: `0x200001a6`
- **Cmdline**: `androidboot.hardware=qcom msm_rtb.filter=0x237 ehci-hcd.park=3 lpm_levels.sleep_disabled=1 androidboot.bootdevice=7824900.sdhci loop.max_part=7 androidboot.init_fatal_reboot_target=recovery printk.devkmsg=on console=ttyMSM0,115200,n8 androidboot.console=ttyMSM0 earlycon=msm_hsl_uart,0x78b0000 androidboot.android_dt_dir=/non-existent androidboot.boot_devices=soc/7824900.sdhci androidboot.super_partition=system`
