#!/usr/bin/env python3
"""
Builds Ultra-Lite Windows 11 21H2 ARM64 (Build 22000.318) for Xiaomi Redmi 8 (olive / SDM439)
with 100% PRESERVED MICROSOFT NTFS ACLs / Security Descriptors / Reparse Points!

Pipeline (100% offline in Linux/WSL using wimlib-imagex update + python3-hivex):
  1. Inspects $OLIVE_WIN11_WORK/22000.318_arm64.esd (default: ./work/win11_21h2/22000.318_arm64.esd) and selects Windows 11 Home ARM64 (lightest edition).
  2. Exports that single index to a fast uncompressed working WIM (work_21h2.wim) — preserves 100% NTFS ACLs!
  3. Extracts ONLY storport.sys + SYSTEM + SOFTWARE (~60 MB) to verify 21H2 storport.sys & patch hives offline.
  4. Lists all paths inside work.wim and generates a surgical `wimlib-imagex update` script that:
     - Deletes Winre.wim (~500 MB), Edge, OneDrive, WinSxS\Backup, SoftwareDistribution
     - Deletes all consumer bloat Appx packages in Program Files\WindowsApps & SystemApps
       (KEEPS StartMenu, ShellExperience, Search, Settings, CredDialog, LockApp, VCLibs/UI.Xaml/NET.Native, Calc, Paint, Notepad, Terminal)
     - Deletes unused desktop/server DriverStore packages (printers, Intel/AMD/NVIDIA desktop GPU/NIC/modem/fax/scanners/FC/HyperV)
       (STRICTLY KEEPS all ARM64 core, ACPI, storage, basicdisplay, USB, HID, input, filesystem, audio-core, network-core!)
     - Deletes CJK IME dictionaries, huge TTS voices, Defender folders, giant CJK fonts
     - Injects zero-retry OliveSdStor.sys v2 (Start=0 BootStart), OliveTouch.sys (Start=1), AmiaXfTouch.exe, AmiaXfProbe.exe,
       patched SYSTEM & SOFTWARE hives, and zero-OOBE unattend.xml (auto-login local Admin 'AmiaXf')!
  5. Exports work.wim -> win11_21h2_ultralite.esd (--compress=LZMS --solid) -> compact ~1.0-1.4 GB ESD!
"""
import hashlib
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import hivex

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK_DIR  = pathlib.Path(os.environ.get("OLIVE_WIN11_WORK", REPO_ROOT / "work" / "win11_21h2"))
ESD_IN    = pathlib.Path(os.environ.get("OLIVE_ESD_IN", WORK_DIR / "22000.318_arm64.esd"))
WORK_WIM  = WORK_DIR / "work_21h2.wim"
TMP_DIR   = WORK_DIR / "tmp_patch"
OUT_ESD   = pathlib.Path(os.environ.get("OLIVE_OUT_ESD", WORK_DIR / "win11_21h2_ultralite.esd"))
DRV_OUT   = pathlib.Path(os.environ.get("OLIVE_DRV_OUT", REPO_ROOT / "work" / "winpe_drv" / "out"))
CERT_DER  = pathlib.Path(os.environ.get("OLIVE_CERT_DER", REPO_ROOT / "work" / "winpe_drv" / "cert" / "amiaxf_test.cer"))

if not DRV_OUT.exists():
    DRV_OUT = REPO_ROOT / "prebuilt" / "drivers"
if not CERT_DER.exists():
    CERT_DER = REPO_ROOT / "prebuilt" / "drivers" / "amiaxf_test.cer"
WORK_DIR.mkdir(parents=True, exist_ok=True)
OUT_ESD.parent.mkdir(parents=True, exist_ok=True)


def run(cmd, **kw):
    print("+", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


if not ESD_IN.exists():
    sys.exit(f"ERROR: ESD not found at {ESD_IN}")

# ---------------------------------------------------------------------------
# 1. Inspect ESD & select Windows 11 Home ARM64
# ---------------------------------------------------------------------------
info = subprocess.check_output(["wimlib-imagex", "info", str(ESD_IN)], text=True)
print("=== ESD Info ===", flush=True)
target_idx = None
cur_idx = None
for line in info.splitlines():
    m = re.match(r"^Index:\s+(\d+)", line.strip())
    if m:
        cur_idx = int(m.group(1))
    if line.strip().startswith(("Index:", "Name:", "Architecture:", "Build:", "Total Bytes:")):
        print(" ", line.strip(), flush=True)
    if line.strip().startswith("Name:") and cur_idx is not None:
        nm = line.split(":", 1)[1].strip()
        if nm in ("Windows 11 Home", "Windows 10 Home"):
            target_idx = cur_idx
if target_idx is None:
    cur_idx = None
    for line in info.splitlines():
        m = re.match(r"^Index:\s+(\d+)", line.strip())
        if m:
            cur_idx = int(m.group(1))
        if line.strip().startswith("Name:") and cur_idx and cur_idx >= 4 and "Windows 11" in line:
            target_idx = cur_idx
            break
assert target_idx is not None, "Could not find Windows 11 Home index in ESD!"
print(f"\n>>> Selected Index {target_idx} (Windows 11 21H2 ARM64 Home) <<<\n", flush=True)

# ---------------------------------------------------------------------------
# 2. Export index -> uncompressed working WIM (100% preserves NTFS ACLs!)
#    Pass --pass2 to reuse already-patched work_21h2.wim for fast re-slimming.
# ---------------------------------------------------------------------------
REUSE_WORK = ("--pass2" in sys.argv) and WORK_WIM.exists()
if not REUSE_WORK:
    if WORK_WIM.exists():
        WORK_WIM.unlink()
    run(["wimlib-imagex", "export", str(ESD_IN), str(target_idx), str(WORK_WIM), "--compress=none"])

orig_info = subprocess.check_output(["wimlib-imagex", "info", str(WORK_WIM), "1"], text=True)
for l in orig_info.splitlines():
    if "Total Bytes" in l or "File Count" in l:
        print("Base WIM:", l.strip(), flush=True)

# ---------------------------------------------------------------------------
# 3. Extract storport.sys + SYSTEM + SOFTWARE to verify & patch offline
# ---------------------------------------------------------------------------
if TMP_DIR.exists():
    shutil.rmtree(TMP_DIR)
TMP_DIR.mkdir(parents=True, exist_ok=True)

run([
    "wimlib-imagex", "extract", str(WORK_WIM), "1",
    "/Windows/System32/drivers/storport.sys",
    "/Windows/System32/config/SYSTEM",
    "/Windows/System32/config/SOFTWARE",
    f"--dest-dir={TMP_DIR}", "--no-acls", "--no-attributes",
])

sp_21h2 = TMP_DIR / "storport.sys"
sp_ex = subprocess.check_output(["llvm-readobj", "--coff-exports", str(sp_21h2)], text=True)
for sym in ("StorPortInitialize", "StorPortNotification", "StorPortExtendedFunction"):
    assert f"Name: {sym}" in sp_ex, f"21H2 storport.sys missing {sym}!"
print(f"VERIFIED 21H2 storport.sys ({sp_21h2.stat().st_size} bytes): all required exports present!", flush=True)

# ---------------------------------------------------------------------------
# 4. Patch Offline SYSTEM Hive (BootStart OliveSdStor + OliveTouch + Debloat)
# ---------------------------------------------------------------------------
sys_hive = TMP_DIR / "SYSTEM"
sw_hive  = TMP_DIR / "SOFTWARE"

hs = hivex.Hivex(str(sys_hive), write=True)
cs1  = hs.node_get_child(hs.root(), "ControlSet001")
svcs = hs.node_get_child(cs1, "Services")

# Register OliveSdStor.sys as Start=0 (SERVICE_BOOT_START!)
osd = hs.node_get_child(svcs, "OliveSdStor") or hs.node_add_child(svcs, "OliveSdStor")
hs.node_set_values(osd, [
    {"key": "Type",         "t": 4, "value": struct.pack("<I", 1)},
    {"key": "Start",        "t": 4, "value": struct.pack("<I", 0)},  # SERVICE_BOOT_START!!
    {"key": "ErrorControl", "t": 4, "value": struct.pack("<I", 1)},
    {"key": "Group",        "t": 1, "value": "SCSI miniport\0".encode("utf-16le")},
    {"key": "Tag",          "t": 4, "value": struct.pack("<I", 1)},
    {"key": "ImagePath",    "t": 2, "value": "\\SystemRoot\\System32\\drivers\\OliveSdStor.sys\0".encode("utf-16le")},
    {"key": "DisplayName",  "t": 1, "value": "AmiaXf Redmi 8 SDCC2 MicroSD Storport Miniport\0".encode("utf-16le")},
])
osd_params = hs.node_get_child(osd, "Parameters") or hs.node_add_child(osd, "Parameters")
hs.node_set_values(osd_params, [
    {"key": "BusType", "t": 4, "value": struct.pack("<I", 1)},
])
osd_pnp = hs.node_get_child(osd_params, "PnpInterface") or hs.node_add_child(osd_params, "PnpInterface")
hs.node_set_values(osd_pnp, [
    {"key": "0", "t": 4, "value": struct.pack("<I", 1)},
    {"key": "5", "t": 4, "value": struct.pack("<I", 1)},
])
osd_sts = hs.node_get_child(osd, "Status") or hs.node_add_child(osd, "Status")
hs.node_set_value(osd_sts, {"key": "InitStage", "t": 4, "value": struct.pack("<I", 0)})

# Pre-seed ROOT\OLIVESD\0000 PnP device so kernel binds OliveSdStor.sys BEFORE mounting C:\!
enum_n = hs.node_get_child(cs1, "Enum") or hs.node_add_child(cs1, "Enum")
root_n = hs.node_get_child(enum_n, "ROOT") or hs.node_add_child(enum_n, "ROOT")
olsd_n = hs.node_get_child(root_n, "OLIVESD") or hs.node_add_child(root_n, "OLIVESD")
inst_n = hs.node_get_child(olsd_n, "0000") or hs.node_add_child(olsd_n, "0000")
hs.node_set_values(inst_n, [
    {"key": "HardwareID",   "t": 7, "value": "ROOT\\OliveSdStor\0\0".encode("utf-16le")},
    {"key": "Service",      "t": 1, "value": "OliveSdStor\0".encode("utf-16le")},
    {"key": "ClassGUID",    "t": 1, "value": "{4d36e97b-e325-11ce-bfc1-08002be10318}\0".encode("utf-16le")},
    {"key": "Class",        "t": 1, "value": "SCSIAdapter\0".encode("utf-16le")},
    {"key": "DeviceDesc",   "t": 1, "value": "AmiaXf Redmi 8 SDCC2 MicroSD Storport Controller\0".encode("utf-16le")},
    {"key": "Mfg",          "t": 1, "value": "AmiaXf\0".encode("utf-16le")},
    {"key": "ConfigFlags",  "t": 4, "value": struct.pack("<I", 0)},
    {"key": "Capabilities", "t": 4, "value": struct.pack("<I", 0)},
])

# Ensure core storage stack is BootStart (Start=0)
for core_s in ("storport", "disk", "partmgr", "volmgr", "volsnap", "ntfs"):
    cn = hs.node_get_child(svcs, core_s)
    if cn:
        hs.node_set_value(cn, {"key": "Start", "t": 4, "value": struct.pack("<I", 0)})

# Register OliveTouch.sys (Start=1)
ot = hs.node_get_child(svcs, "OliveTouch") or hs.node_add_child(svcs, "OliveTouch")
hs.node_set_values(ot, [
    {"key": "Type",         "t": 4, "value": struct.pack("<I", 1)},
    {"key": "Start",        "t": 4, "value": struct.pack("<I", 1)},
    {"key": "ErrorControl", "t": 4, "value": struct.pack("<I", 1)},
    {"key": "Group",        "t": 1, "value": "System Bus Extender\0".encode("utf-16le")},
    {"key": "Tag",          "t": 4, "value": struct.pack("<I", 1)},
    {"key": "ImagePath",    "t": 2, "value": "\\SystemRoot\\System32\\drivers\\OliveTouch.sys\0".encode("utf-16le")},
    {"key": "DisplayName",  "t": 1, "value": "AmiaXf Redmi 8 NT36525B Touch Driver\0".encode("utf-16le")},
])

# Disable sdbus + ALL heavy non-essential background services
disable_services = [
    "sdbus", "WinDefend", "WdNisSvc", "WdNisDrv", "WdFilter", "WdBoot", "Sense", "SecurityHealthService", "wscsvc",
    "wuauserv", "UsoSvc", "WaaSMedicSvc", "DoSvc", "BITS",
    "WSearch", "SysMain", "DiagTrack", "dmwappushservice", "WerSvc", "Spooler", "MapsBroker", "Fax",
    "PcaSvc", "DPS", "WdiServiceHost", "WdiSystemHost", "TrkWks", "SgrmBroker", "SgrmAgent",
    "edgeupdate", "edgeupdatem", "OneSyncSvc", "CDPUserSvc", "WpnService", "WpnUserService",
    "XblAuthManager", "XblGameSave", "XboxGipSvc", "XboxNetApiSvc", "InstallService", "LicenseManager",
    "RetailDemo", "SensorDataService", "SensorService", "SensrSvc", "lfsvc", "RemoteRegistry",
    "TermService", "UmRdpService", "SessionEnv", "SCardSvr", "ScDeviceEnum", "WalletService",
    "PhoneSvc", "SEMgrSvc", "wisvc", "TabletInputService", "PrintNotify", "DusmSvc", "stisvc",
    "bthserv", "BTAGService", "fhsvc", "defragsvc", "SDRSVC", "VSS", "swprv",
]
disabled_cnt = 0
for sn in disable_services:
    sn_node = hs.node_get_child(svcs, sn)
    if sn_node:
        hs.node_set_value(sn_node, {"key": "Start", "t": 4, "value": struct.pack("<I", 4)})
        disabled_cnt += 1

# Disable Hibernation & Pagefile (saves 2-4 GB & eliminates flash thrashing!)
ctrl = hs.node_get_child(cs1, "Control")
pwr  = hs.node_get_child(ctrl, "Power") or hs.node_add_child(ctrl, "Power")
hs.node_set_values(pwr, [
    {"key": "HibernateEnabled",        "t": 4, "value": struct.pack("<I", 0)},
    {"key": "HibernateEnabledDefault", "t": 4, "value": struct.pack("<I", 0)},
    {"key": "HiberFileSizePercent",    "t": 4, "value": struct.pack("<I", 0)},
])
sm = hs.node_get_child(ctrl, "Session Manager")
if sm:
    mm = hs.node_get_child(sm, "Memory Management")
    if mm:
        hs.node_set_value(mm, {"key": "PagingFiles", "t": 7, "value": "\0\0".encode("utf-16le")})

setup_n = hs.node_get_child(hs.root(), "Setup") or hs.node_add_child(hs.root(), "Setup")
lab_n   = hs.node_get_child(setup_n, "LabConfig") or hs.node_add_child(setup_n, "LabConfig")
for k in ("BypassTPMCheck", "BypassSecureBootCheck", "BypassRAMCheck", "BypassCPUCheck", "BypassStorageCheck"):
    hs.node_set_value(lab_n, {"key": k, "t": 4, "value": struct.pack("<I", 1)})

hs.commit(str(sys_hive))
del hs
print(f"Patched SYSTEM hive: OliveSdStor (Start=0), OliveTouch (Start=1), disabled {disabled_cnt} heavy services!", flush=True)

# ---------------------------------------------------------------------------
# 5. Patch Offline SOFTWARE Hive (Test CA + Auto-Launch Touch/OSK + Policies)
# ---------------------------------------------------------------------------
cert_der  = CERT_DER.read_bytes()
thumb     = hashlib.sha1(cert_der).hexdigest().upper()
cert_blob = struct.pack("<III", 32, 1, len(cert_der)) + cert_der

hsw = hivex.Hivex(str(sw_hive), write=True)
ms  = hsw.node_get_child(hsw.root(), "Microsoft")
sc  = hsw.node_get_child(ms, "SystemCertificates") or hsw.node_add_child(ms, "SystemCertificates")
for store in ("ROOT", "TrustedPublisher"):
    st = hsw.node_get_child(sc, store) or hsw.node_add_child(sc, store)
    ct = hsw.node_get_child(st, "Certificates") or hsw.node_add_child(st, "Certificates")
    tn = hsw.node_get_child(ct, thumb) or hsw.node_add_child(ct, thumb)
    hsw.node_set_value(tn, {"key": "Blob", "t": 3, "value": cert_blob})

win_n = hsw.node_get_child(ms, "Windows")
cv_n  = hsw.node_get_child(win_n, "CurrentVersion")
run_n = hsw.node_get_child(cv_n, "Run") or hsw.node_add_child(cv_n, "Run")
hsw.node_set_value(run_n, {"key": "AmiaXfTouch", "t": 1, "value": "C:\\Windows\\System32\\AmiaXfTouch.exe\0".encode("utf-16le")})

oobe_n = hsw.node_get_child(cv_n, "OOBE") or hsw.node_add_child(cv_n, "OOBE")
hsw.node_set_values(oobe_n, [
    {"key": "BypassNRO",               "t": 4, "value": struct.pack("<I", 1)},
    {"key": "HideWirelessSetupInOOBE", "t": 4, "value": struct.pack("<I", 1)},
])

pol_n = hsw.node_get_child(hsw.root(), "Policies") or hsw.node_add_child(hsw.root(), "Policies")
p_ms  = hsw.node_get_child(pol_n, "Microsoft") or hsw.node_add_child(pol_n, "Microsoft")
p_win = hsw.node_get_child(p_ms, "Windows") or hsw.node_add_child(p_ms, "Windows")
p_def = hsw.node_get_child(p_win, "Windows Defender") or hsw.node_add_child(p_win, "Windows Defender")
hsw.node_set_value(p_def, {"key": "DisableAntiSpyware", "t": 4, "value": struct.pack("<I", 1)})
p_dc  = hsw.node_get_child(p_win, "DataCollection") or hsw.node_add_child(p_win, "DataCollection")
hsw.node_set_value(p_dc, {"key": "AllowTelemetry", "t": 4, "value": struct.pack("<I", 0)})
p_dsh = hsw.node_get_child(p_win, "Dsh") or hsw.node_add_child(p_win, "Dsh")
hsw.node_set_value(p_dsh, {"key": "AllowNewsAndInterests", "t": 4, "value": struct.pack("<I", 0)})
p_cc  = hsw.node_get_child(p_win, "CloudContent") or hsw.node_add_child(p_win, "CloudContent")
hsw.node_set_values(p_cc, [
    {"key": "DisableWindowsConsumerFeatures", "t": 4, "value": struct.pack("<I", 1)},
    {"key": "DisableSoftLanding",             "t": 4, "value": struct.pack("<I", 1)},
])

wnt = hsw.node_get_child(ms, "Windows NT")
if wnt:
    wnt_cv = hsw.node_get_child(wnt, "CurrentVersion")
    if wnt_cv:
        wl = hsw.node_get_child(wnt_cv, "Winlogon")
        if wl:
            hsw.node_set_value(wl, {"key": "Userinit", "t": 1, "value": "C:\\Windows\\system32\\userinit.exe,C:\\Windows\\System32\\AmiaXfTouch.exe,\0".encode("utf-16le")})

hsw.commit(str(sw_hive))
del hsw
print(f"Patched SOFTWARE hive: Test CA {thumb}, Auto-Launch AmiaXfTouch, BypassNRO, Defender/Telemetry/Widgets off!", flush=True)

# ---------------------------------------------------------------------------
# 6. Write Zero-OOBE Unattend.xml (Auto-Create Local Admin 'AmiaXf' + AutoLogon)
# ---------------------------------------------------------------------------
UNATTEND_XML = r"""<?xml version="1.0" encoding="utf-8"?>
<unattend xmlns="urn:schemas-microsoft-com:unattend">
  <settings pass="specialize">
    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="arm64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">
      <ComputerName>REDMI8-OLIVE</ComputerName>
      <TimeZone>SE Asia Standard Time</TimeZone>
    </component>
  </settings>
  <settings pass="oobeSystem">
    <component name="Microsoft-Windows-International-Core" processorArchitecture="arm64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <InputLocale>en-US</InputLocale>
      <SystemLocale>en-US</SystemLocale>
      <UILanguage>en-US</UILanguage>
      <UserLocale>en-US</UserLocale>
    </component>
    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="arm64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">
      <OOBE>
        <HideEULAPage>true</HideEULAPage>
        <HideLocalAccountScreen>true</HideLocalAccountScreen>
        <HideOEMRegistrationScreen>true</HideOEMRegistrationScreen>
        <HideOnlineAccountScreens>true</HideOnlineAccountScreens>
        <HideWirelessSetupInOOBE>true</HideWirelessSetupInOOBE>
        <ProtectYourPC>3</ProtectYourPC>
        <SkipMachineOOBE>true</SkipMachineOOBE>
        <SkipUserOOBE>true</SkipUserOOBE>
      </OOBE>
      <UserAccounts>
        <LocalAccounts>
          <LocalAccount wcm:action="add">
            <Name>AmiaXf</Name>
            <DisplayName>AmiaXf</DisplayName>
            <Group>Administrators</Group>
            <Password>
              <Value></Value>
              <PlainText>true</PlainText>
            </Password>
          </LocalAccount>
        </LocalAccounts>
      </UserAccounts>
      <AutoLogon>
        <Enabled>true</Enabled>
        <Username>AmiaXf</Username>
        <Password>
          <Value></Value>
          <PlainText>true</PlainText>
        </Password>
      </AutoLogon>
      <FirstLogonCommands>
        <SynchronousCommand wcm:action="add">
          <Order>1</Order>
          <CommandLine>reg add HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize /v EnableTransparency /t REG_DWORD /d 0 /f</CommandLine>
        </SynchronousCommand>
        <SynchronousCommand wcm:action="add">
          <Order>2</Order>
          <CommandLine>reg add "HKCU\Control Panel\Desktop\WindowMetrics" /v MinAnimate /t REG_SZ /d 0 /f</CommandLine>
        </SynchronousCommand>
        <SynchronousCommand wcm:action="add">
          <Order>3</Order>
          <CommandLine>reg add HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects /v VisualFXSetting /t REG_DWORD /d 2 /f</CommandLine>
        </SynchronousCommand>
        <SynchronousCommand wcm:action="add">
          <Order>4</Order>
          <CommandLine>powercfg -h off</CommandLine>
        </SynchronousCommand>
        <SynchronousCommand wcm:action="add">
          <Order>5</Order>
          <CommandLine>cmd /c start "" C:\Windows\System32\AmiaXfTouch.exe</CommandLine>
        </SynchronousCommand>
      </FirstLogonCommands>
    </component>
  </settings>
</unattend>
"""
unattend_p = TMP_DIR / "unattend.xml"
unattend_p.write_text(UNATTEND_XML, encoding="utf-8")

# ---------------------------------------------------------------------------
# 7. Build Surgical wimlib-imagex update Command List (100% Preserves NTFS ACLs!)
# ---------------------------------------------------------------------------
def list_dir(wim_path: str):
    try:
        out = subprocess.check_output(["wimdir", str(WORK_WIM), "1", f"--path={wim_path}"], text=True, stderr=subprocess.DEVNULL)
        return [l.strip() for l in out.splitlines() if l.strip() and l.strip() != wim_path]
    except subprocess.CalledProcessError:
        return []

cmds = []

# 7A. Direct heavy bloat deletions (including legacy 32-bit ARM32 SysArm32 — unused on ARM64 Win11!
#     We KEEP SysWOW64 + SyChpe32 so 32-bit x86 Windows apps still run!)
direct_deletes = [
    "/Windows/System32/Recovery/Winre.wim",
    "/Windows/System32/OneDriveSetup.exe",
    "/Windows/SysWOW64/OneDriveSetup.exe",
    "/Windows/SysArm32",
    "/Program Files (Arm)",
    "/Windows/assembly/NativeImages_v4.0.30319_32",
    "/Windows/System32/IME",
    "/Windows/System32/Speech_OneCore",
    "/Windows/System32/Speech",
    "/Windows/System32/migwiz",
    "/Program Files (x86)/Microsoft/Edge",
    "/Program Files (x86)/Microsoft/EdgeCore",
    "/Program Files (x86)/Microsoft/EdgeUpdate",
    "/Program Files (x86)/Microsoft/EdgeWebView",
    "/Program Files/Microsoft/Edge",
    "/Program Files/Microsoft/EdgeCore",
    "/Program Files/Microsoft/EdgeUpdate",
    "/Windows/SoftwareDistribution",
    "/Windows/WinSxS/Backup",
    "/Windows/IME/IMEJP",
    "/Windows/IME/IMEKR",
    "/Windows/IME/IMETC",
    "/Windows/IME/IMESC",
    "/Windows/Speech_OneCore",
    "/Windows/Speech",
    "/ProgramData/Microsoft/Windows Defender",
    "/Program Files/Windows Defender",
    "/Program Files/Windows Defender Advanced Threat Protection",
    "/Windows/System32/InputMethod/JPN",
    "/Windows/System32/InputMethod/KOR",
    "/Windows/System32/InputMethod/CHS",
    "/Windows/System32/InputMethod/CHT",
    "/Windows/Help",
    "/Windows/Media",
]
for dp in direct_deletes:
    cmds.append(f'delete --force --recursive "{dp}"')

# 7B. Bloat Appx in /Program Files/WindowsApps (KEEP essential runtimes, Calc, Paint, Notepad, Terminal!)
keep_appx = (
    "microsoft.vclibs", "microsoft.ui.xaml", "microsoft.net.native",
    "microsoft.windowscalculator", "microsoft.paint",
    "microsoft.windowsnotepad", "microsoft.windowsterminal",
)
wapps_entries = list_dir("/Program Files/WindowsApps")
appx_del = 0
for p in wapps_entries:
    rel = p[len("/Program Files/WindowsApps/"):]
    if "/" in rel:
        continue  # top-level children only
    if not any(rel.lower().startswith(k) for k in keep_appx):
        cmds.append(f'delete --force --recursive "{p}"')
        appx_del += 1

# 7C. Bloat SystemApps (KEEP StartMenu, ShellExperience, Search, CredDialog, LockApp, Settings!)
drop_sysapps = (
    "microsoft.microsoftedge", "microsoft.xbox", "microsoft.win32webviewhost",
    "microsoft.windows.contentdeliverymanager", "microsoft.windows.peopleexperiencehost",
    "microsoft.windows.parentalcontrols", "microsoft.windows.narratorquickstart",
    "microsoft.windows.callingshellapp", "microsoft.windows.apprep.chxapp",
    "microsoft.windows.sechealthui", "microsoft.aad.brokerplugin",
    "microsoft.accountscontrol", "microsoft.asynctextservice",
    "microsoft.bioenrollment", "microsoft.ecapp",
    "microsoft.windows.assignedaccesslockapp", "microsoft.windows.capturepicker",
    "microsoft.windows.oobenetworkcaptiveportal", "microsoft.windows.oobenetworkconnectionflow",
    "microsoft.windows.xgpuejectdialog", "microsoft.windows.pinningconfirmationdialog",
    "microsoft.windows.printqueueactioncenter", "ncsiuwpapp", "printdialog",
)
sysapps_del = 0
for p in list_dir("/Windows/SystemApps"):
    rel = p[len("/Windows/SystemApps/"):]
    if "/" in rel:
        continue
    if any(rel.lower().startswith(r) for r in drop_sysapps):
        cmds.append(f'delete --force --recursive "{p}"')
        sysapps_del += 1

# 7D. Unused desktop/server DriverStore packages (printers, desktop GPUs, fax, scanners, RAID/FC)
drop_drv = (
    "prn", "ntprint", "print", "fx", "fax", "mdm", "modem", "sti", "wia", "scan",
    "igdlh", "nv_", "nvdm", "ati", "amdkmd", "bth", "ibt", "qca", "rtw", "netr", "netw",
    "e1", "e2", "ix", "mlx", "bnx", "qlogic", "lsi", "mega", "perc", "smart", "tape",
    "iscsi", "fcoe", "hba", "ql", "emulex", "brocade", "hyperv", "wvmbus", "vmbus", "netvsc", "storvsc",
    "xbox", "xusb", "kinect", "cam", "avc", "1394", "sbp2", "pcmcia", "floppy", "fdc", "cir", "ehstor",
    "scard", "usbcid", "c_printer", "c_fax", "c_image", "c_modem", "c_smartcard", "c_tape",
)
drv_del = 0
for p in list_dir("/Windows/System32/DriverStore/FileRepository"):
    rel = p[len("/Windows/System32/DriverStore/FileRepository/"):]
    if "/" in rel:
        continue
    rl = rel.lower()
    if any(rl.startswith(d) for d in drop_drv) and not any(k in rl for k in ("usb", "hid", "disk", "stor", "basic", "acpi", "vol", "part", "rndis")):
        cmds.append(f'delete --force --recursive "{p}"')
        drv_del += 1

# 7E. Giant CJK fonts (keep all Latin/UI/Consolas/Symbol fonts)
cjk_fonts = (
    "mingliub", "msyh", "msjh", "malgun", "meiryo", "yugoth", "simsun", "simhei",
    "simkai", "simfang", "msgothic", "msmincho", "batang", "gulim", "deng", "kaiu",
    "fzlth", "nirmala", "leelaw", "ebrima", "gadugi", "javatext", "mmrtext",
    "mongolian", "mvboli", "myanmar", "phagspa", "taile",
)
font_del = 0
for p in list_dir("/Windows/Fonts"):
    rel = p[len("/Windows/Fonts/"):]
    if "/" in rel:
        continue
    if rel.lower().startswith(cjk_fonts):
        cmds.append(f'delete --force "{p}"')
        font_del += 1

# 7E2. WinSxS twin cleanup for already-removed bloat & legacy ARM32
#      (Without deleting the WinSxS hardlink twin, wimlib retains the entire stream!)
#      STRICTLY NEVER touches Manifests, Catalogs, FileMaps, servicingstack, directui,
#      userexperience-desktop, shell32, common-controls, gdiplus, or core ARM64/WOW64 OS!
ws_drop_keywords = (
    "speech", "peech-en-us", "onedrive", "defender", "helloface", "shell-sounds",
    "forime", "imejp", "imekr", "imesc", "imetc", "ime-jp", "ime-kr", "ime-chs", "ime-cht",
    "font-truetype-mingliub", "font-truetype-simsun", "font-truetype-simhei",
    "font-truetype-simkai", "font-truetype-simfang", "font-truetype-yugothic",
    "font-truetype-malgungothic", "font-truetype-meiryo", "font-truetype-msgothic",
    "font-truetype-msmincho", "font-truetype-batang", "font-truetype-gulim",
    "font-truetype-dengxian", "font-truetype-kaiu", "font-truetype-nirmala",
    "font-truetype-leelaw", "font-truetype-ebrima", "font-truetype-gadugi",
    "font-truetype-javatext", "font-truetype-mmrtext", "font-truetype-mongolian",
    "font-truetype-mvboli", "font-truetype-myanmar", "font-truetype-phagspa",
    "font-truetype-taile", "microsoftjhenghei", "microsoftyahei", "yugothic",
    "malgungothic", "meiryo", "mingliub", "simsun",
    "microsoft-windows-edge", "microsoft-edge", "msedge", "edgecontent",
    "xbox", "retaildemo", "migwiz", "fodmetadata", "mapcontrol", "windowscodecraw",
    "mediaplayer-core", "windows-help", "wallpaper",
    "dual_prn", "dual_ntprint", "dual_c_printer", "dual_fax", "dual_mdm",
    "dual_sti", "dual_wia", "dual_bth", "dual_xbox", "dual_hyperv",
    "dual_wvmbus", "dual_vmbus", "dual_netvsc", "dual_storvsc",
    "dual_igdlh", "dual_nv_", "dual_amdkmd", "dual_cam", "dual_scard",
    "dual_fcoe", "dual_iscsi", "dual_tape", "dual_floppy", "dual_pcmcia",
    "dual_qca", "dual_rtw", "dual_netr", "dual_netw", "dual_e1", "dual_e2",
    "dual_ix", "dual_mlx", "dual_bnx", "dual_lsi", "dual_mega", "dual_perc",
    "dual_smart", "dual_cir", "dual_ehstor", "dual_1394", "dual_sbp2",
)
ws_del = 0
for p in list_dir("/Windows/WinSxS"):
    rel = p[len("/Windows/WinSxS/"):]
    if "/" in rel:
        continue
    rl = rel.lower()
    if rl in ("manifests", "catalogs", "filemaps", "temp", "installtemp", "backup"):
        continue
    if rl.startswith(("arm_", "arm64.arm_", "wowarmhw_")) or any(k in rl for k in ws_drop_keywords):
        cmds.append(f'delete --force --recursive "{p}"')
        ws_del += 1

# 7F. Inject our verified drivers, Touch/OSK bridge, patched hives & Unattend.xml!
for src, dst in [
    (DRV_OUT / "OliveSdStor.sys",  "/Windows/System32/drivers/OliveSdStor.sys"),
    (DRV_OUT / "OliveTouch.sys",   "/Windows/System32/drivers/OliveTouch.sys"),
    (DRV_OUT / "AmiaXfWinPE.exe",  "/Windows/System32/AmiaXfTouch.exe"),
    (DRV_OUT / "AmiaXfProbe.exe",  "/Windows/System32/AmiaXfProbe.exe"),
    (sys_hive,                     "/Windows/System32/config/SYSTEM"),
    (sw_hive,                      "/Windows/System32/config/SOFTWARE"),
    (unattend_p,                   "/Windows/Panther/unattend.xml"),
]:
    assert src.exists(), f"Missing file to inject: {src}"
    cmds.append(f'add "{src}" "{dst}"')

print(f"Prepared wimupdate plan: -{appx_del} WindowsApps, -{sysapps_del} SystemApps, -{drv_del} DriverStore, -{font_del} CJK fonts, -{ws_del} WinSxS twins + 7 injected files!", flush=True)

cmd_file = TMP_DIR / "update_cmds.txt"
cmd_file.write_text("\n".join(cmds) + "\n", encoding="utf-8")
run(["wimlib-imagex", "update", str(WORK_WIM), "1"], stdin=cmd_file.open("rb"))

# ---------------------------------------------------------------------------
# 8. Export Final Ultra-Lite LZMS Solid ESD (reclaims all deleted stream space!)
# ---------------------------------------------------------------------------
OUT_ESD.parent.mkdir(parents=True, exist_ok=True)
if OUT_ESD.exists():
    OUT_ESD.unlink()
run([
    "wimlib-imagex", "export", str(WORK_WIM), "1", str(OUT_ESD),
    "Windows 11 21H2 ARM64 AmiaXf Ultra-Lite",
    "--compress=LZMS", "--solid",
])

final_info = subprocess.check_output(["wimlib-imagex", "info", str(OUT_ESD), "1"], text=True)
print("\n=== FINAL ULTRA-LITE ESD STATS ===", flush=True)
for l in final_info.splitlines():
    if any(k in l for k in ("Name:", "Total Bytes", "File Count", "Architecture")):
        print(" ", l.strip(), flush=True)
print(f"  ESD File Size : {OUT_ESD.stat().st_size / (1024*1024):.1f} MiB -> {OUT_ESD}", flush=True)
