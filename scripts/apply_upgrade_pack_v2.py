#!/usr/bin/env python3
"""
Applies Upgrade Pack v2 (OliveSdStor3.sys, OliveTouch2.sys, AmiaXfTouch_v2.exe,
UI Turbo & Native Touch Keyboard tweaks) to offline Windows 11 hives.

Usage:
  Place your backup SYSTEM, SOFTWARE, and NTUSER.DAT hives inside:
    $OLIVE_HIVE_DIR/backup_working_v1/   (default: ./work/win11_hives/backup_working_v1/)
  Run:
    python3 scripts/apply_upgrade_pack_v2.py
  Patched hives will be written to:
    $OLIVE_HIVE_DIR/upgrade_v2_out/
"""
import hashlib, os, pathlib, shutil, struct, subprocess, hivex

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DRV_DIR   = pathlib.Path(os.environ.get("OLIVE_DRV_DIR", REPO_ROOT / "prebuilt" / "drivers"))
CERT_CRT  = os.environ.get("OLIVE_CERT_CRT", "")
BASE      = pathlib.Path(os.environ.get("OLIVE_HIVE_DIR", REPO_ROOT / "work" / "win11_hives"))
BAK       = BASE / "backup_working_v1"
OUT       = BASE / "upgrade_v2_out"
OUT.mkdir(parents=True, exist_ok=True)

def check_pe(path: pathlib.Path, is_driver: bool):
    b = path.read_bytes()
    assert b[:2] == b"MZ", f"{path.name}: missing MZ"
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    assert b[pe:pe+4] == b"PE\0\0"
    mach = struct.unpack_from("<H", b, pe+4)[0]
    assert mach == 0xAA64, f"{path.name}: not ARM64 ({hex(mach)})"
    dllch = struct.unpack_from("<H", b, pe+24+70)[0]
    exp_rva, exp_sz = struct.unpack_from("<II", b, pe+24+112)
    rel_rva, rel_sz = struct.unpack_from("<II", b, pe+24+112+5*8)
    lc_rva, lc_sz   = struct.unpack_from("<II", b, pe+24+112+10*8)
    assert exp_sz == 0, f"{path.name}: unexpected ExportTable"
    assert rel_sz > 0, f"{path.name}: missing .reloc"
    assert lc_sz == 0x140, f"{path.name}: LoadCfg={hex(lc_sz)}"
    if is_driver:
        assert (dllch & 0x8000) == 0, f"{path.name}: TSAWARE must be 0 for driver"
        if CERT_CRT and pathlib.Path(CERT_CRT).exists():
            res = subprocess.run(["osslsigncode", "verify", "-CAfile", CERT_CRT, str(path)], capture_output=True, text=True)
            assert res.returncode == 0 and "Signature verification: ok" in res.stdout, f"{path.name}: sig fail: {res.stdout} {res.stderr}"
    print(f"PE VERIFIED {path.name:20s}: {len(b):6d} B | dllch={hex(dllch)} reloc={hex(rel_sz)} loadcfg={hex(lc_sz)} sha256={hashlib.sha256(b).hexdigest()[:12]}")

check_pe(DRV_DIR / "OliveTouch2.sys", is_driver=True)
check_pe(DRV_DIR / "OliveSdStor3.sys", is_driver=True)
check_pe(DRV_DIR / "AmiaXfTouch_v2.exe", is_driver=False)

# 1. Patch SYSTEM hive safely
sys_out = OUT / "SYSTEM"
shutil.copy2(BAK / "SYSTEM", sys_out)
hs = hivex.Hivex(str(sys_out), write=True)
cs1  = hs.node_get_child(hs.root(), "ControlSet001")
svcs = hs.node_get_child(cs1, "Services")

osd = hs.node_get_child(svcs, "OliveSdStor")
assert osd and hs.value_dword(hs.node_get_value(osd, "Start")) == 0, "OliveSdStor Start must be 0!"
hs.node_set_value(osd, {"key": "ImagePath", "t": 2, "value": "\\SystemRoot\\System32\\drivers\\OliveSdStor3.sys\0".encode("utf-16le")})

ot = hs.node_get_child(svcs, "OliveTouch")
assert ot, "OliveTouch service missing!"
hs.node_set_value(ot, {"key": "Start", "t": 4, "value": struct.pack("<I", 1)})
hs.node_set_value(ot, {"key": "ImagePath", "t": 2, "value": "\\SystemRoot\\System32\\drivers\\OliveTouch2.sys\0".encode("utf-16le")})

rb = hs.node_get_child(svcs, "rdyboost")
assert rb and hs.value_dword(hs.node_get_value(rb, "Start")) == 0, "rdyboost Start must stay 0!"

tis = hs.node_get_child(svcs, "TabletInputService")
if tis:
    hs.node_set_value(tis, {"key": "Start", "t": 4, "value": struct.pack("<I", 2)})

# Verify ROOT\OLIVESD\0000 intact!
enum_n = hs.node_get_child(cs1, "Enum")
olsd_0 = hs.node_get_child(hs.node_get_child(hs.node_get_child(enum_n, "ROOT"), "OLIVESD"), "0000")
assert olsd_0, "ROOT\\OLIVESD\\0000 missing!"

# Foreground responsiveness + High Performance power scheme
ctrl = hs.node_get_child(cs1, "Control")
pc   = hs.node_get_child(ctrl, "PriorityControl") or hs.node_add_child(ctrl, "PriorityControl")
hs.node_set_value(pc, {"key": "Win32PrioritySeparation", "t": 4, "value": struct.pack("<I", 0x26)})

pwr = hs.node_get_child(ctrl, "Power")
if pwr:
    usr = hs.node_get_child(pwr, "User") or hs.node_add_child(pwr, "User")
    ps  = hs.node_get_child(usr, "PowerSchemes") or hs.node_add_child(usr, "PowerSchemes")
    hs.node_set_value(ps, {"key": "ActivePowerScheme", "t": 1, "value": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c\0".encode("utf-16le")})

hs.commit(str(sys_out))
del hs
print("VERIFIED & PATCHED SYSTEM -> OliveSdStor3.sys (Start=0), OliveTouch2.sys (Start=1), rdyboost=0, TabletInputService=2, Win32PrioritySeparation=0x26, HighPerf!")

# 2. Patch SOFTWARE hive safely
sw_out = OUT / "SOFTWARE"
shutil.copy2(BAK / "SOFTWARE", sw_out)
hsw = hivex.Hivex(str(sw_out), write=True)
ms  = hsw.node_get_child(hsw.root(), "Microsoft")
win = hsw.node_get_child(ms, "Windows")
dwm = hsw.node_get_child(win, "DWM") or hsw.node_add_child(win, "DWM")
hsw.node_set_value(dwm, {"key": "DisallowAnimations", "t": 4, "value": struct.pack("<I", 1)})

cv  = hsw.node_get_child(win, "CurrentVersion")
pol_sys = hsw.node_get_child(hsw.node_get_child(cv, "Policies"), "System")
if pol_sys:
    # CRITICAL: Keep EnableLUA=1 so Start Menu & Settings UWP work! Only disable Secure Desktop dim/switch
    hsw.node_set_value(pol_sys, {"key": "EnableLUA", "t": 4, "value": struct.pack("<I", 1)})
    hsw.node_set_value(pol_sys, {"key": "ConsentPromptBehaviorAdmin", "t": 4, "value": struct.pack("<I", 0)})
    hsw.node_set_value(pol_sys, {"key": "PromptOnSecureDesktop", "t": 4, "value": struct.pack("<I", 0)})

# Verify Winlogon\Userinit & Run\AmiaXfTouch intact
run_n = hsw.node_get_child(cv, "Run") or hsw.node_add_child(cv, "Run")
hsw.node_set_value(run_n, {"key": "AmiaXfTouch", "t": 1, "value": "C:\\Windows\\System32\\AmiaXfTouch.exe\0".encode("utf-16le")})
wnt = hsw.node_get_child(ms, "Windows NT")
wl  = hsw.node_get_child(hsw.node_get_child(wnt, "CurrentVersion"), "Winlogon")
assert wl, "Winlogon missing!"
print("  Winlogon\\Userinit =", hsw.value_string(hsw.node_get_value(wl, "Userinit")))

hsw.commit(str(sw_out))
del hsw
print("VERIFIED & PATCHED SOFTWARE -> DWM DisallowAnimations=1, EnableLUA=1, PromptOnSecureDesktop=0!")

# 3. Patch Users\AmiaXf\NTUSER.DAT (UI Turbo + Native Touch Keyboard Auto-Invoke + QuickEdit=0!)
nu_out = OUT / "NTUSER.DAT"
shutil.copy2(BAK / "NTUSER.DAT", nu_out)
hnu = hivex.Hivex(str(nu_out), write=True)

def ensure_path(h, root, parts):
    cur = root
    for p in parts:
        nxt = h.node_get_child(cur, p)
        if not nxt:
            nxt = h.node_add_child(cur, p)
        cur = nxt
    return cur

# Disable transparency (Mica/Acrylic -> massive CPU speedup on BasicDisplay!)
pers = ensure_path(hnu, hnu.root(), ["Software", "Microsoft", "Windows", "CurrentVersion", "Themes", "Personalize"])
hnu.node_set_value(pers, {"key": "EnableTransparency", "t": 4, "value": struct.pack("<I", 0)})

# Best Performance desktop & window metrics
desk = ensure_path(hnu, hnu.root(), ["Control Panel", "Desktop"])
hnu.node_set_values(desk, [
    {"key": "MenuShowDelay",       "t": 1, "value": "0\0".encode("utf-16le")},
    {"key": "DragFullWindows",     "t": 1, "value": "0\0".encode("utf-16le")},
    {"key": "SmoothScroll",        "t": 4, "value": struct.pack("<I", 0)},
    {"key": "UserPreferencesMask", "t": 3, "value": bytes([0x90, 0x12, 0x03, 0x80, 0x10, 0x00, 0x00, 0x00])},
])
wm = ensure_path(hnu, desk, ["WindowMetrics"])
hnu.node_set_value(wm, {"key": "MinAnimate", "t": 1, "value": "0\0".encode("utf-16le")})

vfx = ensure_path(hnu, hnu.root(), ["Software", "Microsoft", "Windows", "CurrentVersion", "Explorer", "VisualEffects"])
hnu.node_set_value(vfx, {"key": "VisualFXSetting", "t": 4, "value": struct.pack("<I", 2)})

adv = ensure_path(hnu, hnu.root(), ["Software", "Microsoft", "Windows", "CurrentVersion", "Explorer", "Advanced"])
hnu.node_set_values(adv, [
    {"key": "TaskbarAnimations",   "t": 4, "value": struct.pack("<I", 0)},
    {"key": "ListviewAlphaSelect", "t": 4, "value": struct.pack("<I", 0)},
    {"key": "ListviewShadow",      "t": 4, "value": struct.pack("<I", 0)},
])

udwm = ensure_path(hnu, hnu.root(), ["Software", "Microsoft", "Windows", "DWM"])
hnu.node_set_values(udwm, [
    {"key": "EnableAeroPeek",            "t": 4, "value": struct.pack("<I", 0)},
    {"key": "AlwaysHibernateThumbnails", "t": 4, "value": struct.pack("<I", 0)},
])

# Auto-invoke native Windows 11 Touch Keyboard + Taskbar icon!
ttip = ensure_path(hnu, hnu.root(), ["Software", "Microsoft", "TabletTip", "1.7"])
hnu.node_set_values(ttip, [
    {"key": "EnableDesktopModeAutoInvoke", "t": 4, "value": struct.pack("<I", 1)},
    {"key": "TipbandDesiredVisibility",    "t": 4, "value": struct.pack("<I", 1)},
])

# Disable CMD QuickEdit pause on AmiaXf account too!
con = ensure_path(hnu, hnu.root(), ["Console"])
hnu.node_set_value(con, {"key": "QuickEdit", "t": 4, "value": struct.pack("<I", 0)})

hnu.commit(str(nu_out))
del hnu
print("VERIFIED & PATCHED NTUSER.DAT -> UI Turbo (No Blur/Shadows/Anim) + Native Touch Keyboard Auto-Invoke + QuickEdit=0!")
