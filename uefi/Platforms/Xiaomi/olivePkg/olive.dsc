[Defines]
  PLATFORM_NAME                  = olive
  PLATFORM_GUID                  = 99112233-4455-4667-8899-aabbccdd0011
  PLATFORM_VERSION               = 0.2
  DSC_SPECIFICATION              = 0x0001001A
  OUTPUT_DIRECTORY               = Build/olivePkg
  SUPPORTED_ARCHITECTURES        = AARCH64
  BUILD_TARGETS                  = RELEASE|DEBUG
  SKUID_IDENTIFIER               = DEFAULT
  FLASH_DEFINITION               = olivePkg/olive.fdf
  USE_CUSTOM_DISPLAY_DRIVER      = 1

!include SDM439Pkg/SDM439Pkg.dsc.inc

[PcdsFixedAtBuild]
  # DDR Memory Base (Bank 0a starts at 0x10000000)
  gArmTokenSpaceGuid.PcdSystemMemoryBase|0x10000000

  # UEFI Stack (directly above 4 MB UEFI FD @ 0x20000000)
  gArmPlatformTokenSpaceGuid.PcdCPUCoresStackBase|0x20400000
  gArmPlatformTokenSpaceGuid.PcdCPUCorePrimaryStackSize|0x40000

  # SMBIOS Identity (AmiaXf UEFI / Xiaomi Redmi 8)
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemManufacturer|"Xiaomi"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemModel|"Redmi 8 (AmiaXf UEFI)"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailModel|"olive"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailSku|"Xiaomi_Redmi_8_olive"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemBoardModel|"Redmi 8"

  # Framebuffer Geometry (720x1520 24bpp RBG on LK fastboot)
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferWidth|720
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferHeight|1520
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferColorDepth|24

[PcdsDynamicDefault]
  gEfiMdeModulePkgTokenSpaceGuid.PcdConOutRow|0
  gEfiMdeModulePkgTokenSpaceGuid.PcdConOutColumn|0
  gEfiMdeModulePkgTokenSpaceGuid.PcdSetupConOutRow|0
  gEfiMdeModulePkgTokenSpaceGuid.PcdSetupConOutColumn|0
  gEfiMdeModulePkgTokenSpaceGuid.PcdSetupVideoHorizontalResolution|0
  gEfiMdeModulePkgTokenSpaceGuid.PcdSetupVideoVerticalResolution|0

[LibraryClasses]
  MemoryMapLib|olivePkg/Library/MemoryMapLib/MemoryMapLib.inf
  RamManagerLib|olivePkg/Library/RamManagerLib/RamManagerLib.inf
  KeypadDeviceLib|olivePkg/Library/KeypadDeviceLib/KeypadDeviceLib.inf
  DeviceBootManagerLib|olivePkg/Library/DeviceBootManagerLib/DeviceBootManagerLib.inf
  PlatformBootOptionsLib|olivePkg/Library/PlatformBootOptionsLib/PlatformBootOptionsLib.inf
  CustomizedDisplayLib|MdeModulePkg/Library/CustomizedDisplayLib/CustomizedDisplayLib.inf
  FileExplorerLib|MdeModulePkg/Library/FileExplorerLib/FileExplorerLib.inf

[Components]
  # Display (MDSS SSPP auto-detect 24bpp RBG GOP)
  olivePkg/Drivers/OliveSimpleFbDxe/OliveSimpleFbDxe.inf

  # Hardware Touchscreen (Novatek NT36525B SPI3 + novatek_ts_fw.bin host-download)
  olivePkg/Drivers/OliveNovatekTouchDxe/OliveNovatekTouchDxe.inf

  # AmiaXf QWERTY + F1-F12 On-Screen Keyboard + 3-Button Nav Bar
  olivePkg/Drivers/OliveOskDxe/OliveOskDxe.inf

  # Hardware Buttons (Fixed release-on-tap VolUp=GPIO91, VolDown/Power=SPMI PON + WDT pet)
  SiliciumPkg/Drivers/KeypadDxe/KeypadDxe.inf
  SiliciumPkg/Drivers/KeypadDeviceDxe/KeypadDeviceDxe.inf

  # Hardware-verified ACPI 6.3 Tables (FADT, MADT, GTDT, DSDT)
  olivePkg/AcpiTables/AcpiTables.inf

  # Classic HII Setup (accessible via Advanced Setup card)
  MdeModulePkg/Universal/DisplayEngineDxe/DisplayEngineDxe.inf
  MdeModulePkg/Application/UiApp/UiApp.inf {
    <LibraryClasses>
      NULL|MdeModulePkg/Library/DeviceManagerUiLib/DeviceManagerUiLib.inf
      NULL|MdeModulePkg/Library/BootManagerUiLib/BootManagerUiLib.inf
      NULL|MdeModulePkg/Library/BootMaintenanceManagerUiLib/BootMaintenanceManagerUiLib.inf
  }

  # AmiaXf UEFI Modern Light Theme Pink/Green Dashboard + Clean Shutdown helper
  olivePkg/Applications/OliveFrontPage/OliveFrontPage.inf
  olivePkg/Applications/OlivePowerOffApp/OlivePowerOffApp.inf
