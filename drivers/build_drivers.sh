#!/usr/bin/env bash
# ==============================================================================
# Native Windows 11 ARM64 Driver & Helper Builder for Redmi 8 (olive / SDM439)
# Compiles completely on Linux/WSL using Clang + LLD (Zero WDK required!)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$SCRIPT_DIR/src"
DEF_DIR="$SCRIPT_DIR/defs"
BUILD_DIR="$SCRIPT_DIR/build"
OUT_DIR="$SCRIPT_DIR/out"
CERT_DIR="$BUILD_DIR/cert"

mkdir -p "$BUILD_DIR/libs" "$BUILD_DIR/obj" "$OUT_DIR" "$CERT_DIR"

for tool in clang lld-link llvm-dlltool openssl osslsigncode; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "ERROR: Missing required tool '$tool'."
    echo "Install on Debian/Ubuntu: sudo apt install -y clang lld llvm openssl osslsigncode"
    exit 1
  fi
done

echo "=== [1/4] Building ARM64 import libraries from .def ==="
for name in ntoskrnl storport kernel32 user32 gdi32; do
  llvm-dlltool -m arm64 -d "$DEF_DIR/${name}.def" -l "$BUILD_DIR/libs/${name}.lib"
done

echo "=== [2/4] Generating local Test-Signing CA (if absent) ==="
KEY_P="$CERT_DIR/olive_test.key"
CRT_P="$CERT_DIR/olive_test.crt"
CER_P="$OUT_DIR/olive_test.cer"
if [ ! -f "$KEY_P" ] || [ ! -f "$CRT_P" ]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
    -subj "/CN=AmiaXf Olive WoA Test Signing CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,digitalSignature,keyCertSign" \
    -addext "extendedKeyUsage=codeSigning" \
    -keyout "$KEY_P" -out "$CRT_P" >/dev/null 2>&1
  openssl x509 -in "$CRT_P" -outform DER -out "$CER_P"
fi

sign_sys() {
  local in_sys="$1"
  local out_sys="$2"
  local label="$3"
  rm -f "$out_sys"
  osslsigncode sign -certs "$CRT_P" -key "$KEY_P" -n "$label" -h sha256 -in "$in_sys" -out "$out_sys" >/dev/null
  osslsigncode verify -CAfile "$CRT_P" "$out_sys" | grep -q "Signature verification: ok"
}

echo "=== [3/4] Compiling ARM64 Kernel Drivers (OliveSdStor3.sys & OliveTouch2.sys) ==="
# OliveSdStor3.sys (SDCC2 MicroSD Storport Miniport)
clang --target=aarch64-pc-windows-msvc -march=armv8-a -mno-outline-atomics \
  -O2 -ffreestanding -fno-builtin -fno-stack-protector -Wall -Wextra \
  -c "$SRC_DIR/OliveSdStor3.c" -o "$BUILD_DIR/obj/OliveSdStor3.obj"
lld-link /MACHINE:ARM64 /SUBSYSTEM:NATIVE,10.0 /DRIVER /TSAWARE:NO \
  /VERSION:10.0 /FIXED:NO /BASE:0x1C0000000 /ENTRY:DriverEntry \
  /NODEFAULTLIB /OPT:REF /INCLUDE:_load_config_used /RELEASE \
  /OUT:"$BUILD_DIR/obj/OliveSdStor3.unsigned.sys" \
  "$BUILD_DIR/obj/OliveSdStor3.obj" \
  "$BUILD_DIR/libs/storport.lib" "$BUILD_DIR/libs/ntoskrnl.lib"
sign_sys "$BUILD_DIR/obj/OliveSdStor3.unsigned.sys" "$OUT_DIR/OliveSdStor3.sys" "AmiaXf Redmi 8 SDCC2 MicroSD Storport Driver v3"

# OliveTouch2.sys (Novatek NT36525B 5-Finger SPI Multitouch Driver)
clang --target=aarch64-pc-windows-msvc -march=armv8-a -mno-outline-atomics \
  -O2 -ffreestanding -fno-stack-protector -Wall -Wextra \
  -c "$SRC_DIR/OliveTouch2.c" -o "$BUILD_DIR/obj/OliveTouch2.obj"
lld-link /MACHINE:ARM64 /SUBSYSTEM:NATIVE,10.0 /DRIVER /TSAWARE:NO \
  /VERSION:10.0 /FIXED:NO /BASE:0x1C0000000 /ENTRY:DriverEntry \
  /NODEFAULTLIB /OPT:REF /INCLUDE:_load_config_used /RELEASE \
  /OUT:"$BUILD_DIR/obj/OliveTouch2.unsigned.sys" \
  "$BUILD_DIR/obj/OliveTouch2.obj" \
  "$BUILD_DIR/libs/ntoskrnl.lib"
sign_sys "$BUILD_DIR/obj/OliveTouch2.unsigned.sys" "$OUT_DIR/OliveTouch2.sys" "AmiaXf Redmi 8 NT36525B Multitouch Driver v2"

echo "=== [4/4] Compiling ARM64 Usermode Helpers (AmiaXfTouch_v2, AmiaXfWinPE, AmiaXfProbe) ==="
clang --target=aarch64-pc-windows-msvc -march=armv8-a -mno-outline-atomics \
  -O2 -fno-stack-protector -Wall -Wextra \
  -c "$SRC_DIR/AmiaXfTouch2.c" -o "$BUILD_DIR/obj/AmiaXfTouch2.obj"
lld-link /MACHINE:ARM64 /SUBSYSTEM:WINDOWS,10.0 /VERSION:10.0 \
  /FIXED:NO /ENTRY:WinMainCRTStartup /NODEFAULTLIB /OPT:REF \
  /INCLUDE:_load_config_used /STACK:1048576,262144 /HEAP:1048576,65536 /RELEASE \
  /OUT:"$OUT_DIR/AmiaXfTouch_v2.exe" \
  "$BUILD_DIR/obj/AmiaXfTouch2.obj" \
  "$BUILD_DIR/libs/kernel32.lib" "$BUILD_DIR/libs/user32.lib"

clang --target=aarch64-pc-windows-msvc -march=armv8-a -mno-outline-atomics \
  -O2 -fno-stack-protector -Wall -Wextra \
  -c "$SRC_DIR/AmiaXfWinPE.c" -o "$BUILD_DIR/obj/AmiaXfWinPE.obj"
lld-link /MACHINE:ARM64 /SUBSYSTEM:WINDOWS,10.0 /VERSION:10.0 \
  /FIXED:NO /ENTRY:WinMainCRTStartup /NODEFAULTLIB /OPT:REF \
  /INCLUDE:_load_config_used /STACK:1048576,262144 /HEAP:1048576,65536 /RELEASE \
  /OUT:"$OUT_DIR/AmiaXfWinPE.exe" \
  "$BUILD_DIR/obj/AmiaXfWinPE.obj" \
  "$BUILD_DIR/libs/kernel32.lib" "$BUILD_DIR/libs/user32.lib" "$BUILD_DIR/libs/gdi32.lib"

clang --target=aarch64-pc-windows-msvc -march=armv8-a -mno-outline-atomics \
  -O2 -fno-stack-protector -Wall -Wextra \
  -c "$SRC_DIR/AmiaXfProbe.c" -o "$BUILD_DIR/obj/AmiaXfProbe.obj"
lld-link /MACHINE:ARM64 /SUBSYSTEM:CONSOLE,10.0 /VERSION:10.0 \
  /FIXED:NO /ENTRY:mainCRTStartup /NODEFAULTLIB /OPT:REF \
  /INCLUDE:_load_config_used /STACK:1048576,262144 /RELEASE \
  /OUT:"$OUT_DIR/AmiaXfProbe.exe" \
  "$BUILD_DIR/obj/AmiaXfProbe.obj" \
  "$BUILD_DIR/libs/kernel32.lib" "$BUILD_DIR/libs/user32.lib"

echo "=== SUCCESS: Built ARM64 Drivers & Tools in $OUT_DIR ==="
ls -lh "$OUT_DIR"
