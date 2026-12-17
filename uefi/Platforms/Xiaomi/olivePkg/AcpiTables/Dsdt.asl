DefinitionBlock ("Dsdt.aml", "DSDT", 2, "QCOM  ", "SDM439  ", 2)
{
  Scope (\_SB)
  {
    // 8x ARM Cortex-A53 CPUs (SDM439: 2 clusters x 4 cores)
    Device (CPU0) { Name (_HID, "ACPI0007") Name (_UID, 0) }
    Device (CPU1) { Name (_HID, "ACPI0007") Name (_UID, 1) }
    Device (CPU2) { Name (_HID, "ACPI0007") Name (_UID, 2) }
    Device (CPU3) { Name (_HID, "ACPI0007") Name (_UID, 3) }
    Device (CPU4) { Name (_HID, "ACPI0007") Name (_UID, 4) }
    Device (CPU5) { Name (_HID, "ACPI0007") Name (_UID, 5) }
    Device (CPU6) { Name (_HID, "ACPI0007") Name (_UID, 6) }
    Device (CPU7) { Name (_HID, "ACPI0007") Name (_UID, 7) }

    // Power Engine Plugin (PEP) stub disabled (_STA=0): prevents pdc.sys/fxppm.sys HAL_INITIALIZATION_FAILED
    Device (PEP0) {
      Name (_HID, "QCOM2425")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
    }

    // Console UART (disabled in Windows: no Qualcomm UART driver installed)
    Device (URT0) {
      Name (_HID, "QCOM2404")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x078B0000, 0x00000200)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 140 }
      })
    }

    // eMMC SDHCI1 (Disabled in ACPI for safety: prevents Windows from touching Android eMMC!)
    Device (SDC1) {
      Name (_HID, "QCOM2466")
      Name (_UID, 1)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x07824900, 0x00000500)
        Memory32Fixed (ReadWrite, 0x07824000, 0x00000800)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 155, 170 }
      })
    }

    // microSD Card SDHCI2 (sdhci@7864900, hc_irq SPI 125 -> GSIV 157)
    // Disabled in ACPI (_STA = 0x00) so inbox sdbus.sys does NOT conflict or BSOD ntoskrnl.exe;
    // microSD is owned exclusively by our native Windows ARM64 Storport Virtual Miniport (OliveSdStor.sys)!
    Device (SDC2) {
      Name (_HID, "QCOM2466")
      Name (_UID, 2)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x07864900, 0x00000500)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 157 }
      })
    }

    // USB 2.0 High-Speed OTG Controller (ChipIdea msm_hsusb - NOT generic PCI EHCI! Disabled to prevent usbehci.sys BSOD!)
    Device (USB0) {
      Name (_HID, "QCOM2494")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x078DB000, 0x00000400)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 166 }
      })
    }

    // BLSP1 QUP SPI3 (disabled in ACPI: OliveTouch.sys accesses TLMM GPIO 8..11 directly via MmMapIoSpace)
    Device (SPI3) {
      Name (_HID, "QCOM240E")
      Name (_UID, 3)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x078B7000, 0x00000600)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 129 }
      })
    }

    // TLMM GPIO Controller (disabled in ACPI: no Qualcomm TLMM driver; OliveTouch.sys maps directly)
    Device (TLMM) {
      Name (_HID, "QCOM2408")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x01000000, 0x00300000)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 240 }
      })
    }

    // SPMI PMIC Arbiter (disabled in ACPI: no Qualcomm SPMI driver)
    Device (SPMI) {
      Name (_HID, "QCOM240C")
      Name (_UID, 0)
      Method (_STA) { Return (0x00) }
      Name (_CRS, ResourceTemplate () {
        Memory32Fixed (ReadWrite, 0x0200F000, 0x00001000)
        Memory32Fixed (ReadWrite, 0x02400000, 0x00800000)
        Memory32Fixed (ReadWrite, 0x02C00000, 0x00800000)
        Interrupt (ResourceConsumer, Level, ActiveHigh, Exclusive) { 222 }
      })
    }
  }
}
