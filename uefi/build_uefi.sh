#!/usr/bin/env bash
# ==============================================================================
# AmiaXf UEFI v3.16 Builder for Xiaomi Redmi 8 (olive / Qualcomm SDM439)
# Based on Project Mu / Project Silicium (AArch64)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
MU_ROOT="${MU_ROOT:-$SCRIPT_DIR/Mu-Silicium}"
VENV_DIR="${VENV_DIR:-$SCRIPT_DIR/.venv-mu}"
TARGET="${1:-RELEASE}"
OUT_IMG="${2:-$SCRIPT_DIR/out/mu-silicium-olive.img}"
SILICIUM_COMMIT="0842714"

echo "=== [1/6] Checking Linux/WSL build dependencies ==="
for tool in git python3 clang lld aarch64-linux-gnu-gcc aarch64-linux-gnu-objcopy iasl; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "ERROR: Missing required tool '$tool'."
    echo "Install on Debian/Ubuntu:"
    echo "  sudo apt update && sudo apt install -y git python3 python3-venv python3-pip clang lld llvm gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu acpica-tools nasm build-essential uuid-dev mono-complete"
    exit 1
  fi
done

echo "=== [2/6] Preparing Project-Silicium/Mu-Silicium @ $SILICIUM_COMMIT ==="
if [ ! -d "$MU_ROOT/.git" ]; then
  git clone --recursive https://github.com/Project-Silicium/Mu-Silicium.git "$MU_ROOT"
  git -C "$MU_ROOT" checkout "$SILICIUM_COMMIT"
  git -C "$MU_ROOT" submodule update --init --recursive
fi

if [ ! -d "$VENV_DIR" ]; then
  python3 -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install --upgrade pip
  "$VENV_DIR/bin/pip" install -r "$MU_ROOT/pip-requirements.txt"
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export CLANG_BIN=/usr/bin/

echo "=== [3/6] Overlaying AmiaXf UEFI v3.16 (olivePkg + SDM439Pkg) ==="
mkdir -p "$MU_ROOT/Platforms/Xiaomi" "$MU_ROOT/Silicon/Qualcomm" "$MU_ROOT/Resources/Configs"
rm -rf "$MU_ROOT/Platforms/Xiaomi/olivePkg" "$MU_ROOT/Silicon/Qualcomm/SDM439Pkg"
cp -a "$SCRIPT_DIR/Platforms/Xiaomi/olivePkg" "$MU_ROOT/Platforms/Xiaomi/"
cp -a "$SCRIPT_DIR/Silicon/Qualcomm/SDM439Pkg" "$MU_ROOT/Silicon/Qualcomm/"
cp -a "$SCRIPT_DIR/Resources/Configs/olive.toml" "$MU_ROOT/Resources/Configs/"

cd "$MU_ROOT"

# Apply upstream Mu_Basecore patches idempotently
for patch_name in Auth-Service.patch Boot-Manager.patch Timer.patch Usb-Bus.patch; do
  PATCH_FILE="$MU_ROOT/Resources/Patches/$patch_name"
  if [ -f "$PATCH_FILE" ] && git -C "$MU_ROOT/Mu_Basecore" apply --check "$PATCH_FILE" 2>/dev/null; then
    echo "Applying Mu_Basecore patch: $patch_name"
    git -C "$MU_ROOT/Mu_Basecore" apply "$PATCH_FILE"
  fi
done

if [ ! -f "$MU_ROOT/.olive_stuart_ready" ]; then
  echo "=== [4/6] Running stuart_update (first-time BaseTools/NuGet fetch) ==="
  python3 "$MU_ROOT/Platforms/Xiaomi/olivePkg/DeviceBuild.py" \
    --update TARGET="$TARGET" FD_BASE=0x20000000 FD_SIZE=0x00400000 FD_BLOCKS=0x400 ENABLE_SECUREBOOT=0
  touch "$MU_ROOT/.olive_stuart_ready"
fi

echo "=== [5/6] Building AmiaXf UEFI [$TARGET] for Redmi 8 (olive) ==="
python3 "$MU_ROOT/Platforms/Xiaomi/olivePkg/DeviceBuild.py" \
  TARGET="$TARGET" \
  FD_BASE=0x20000000 \
  FD_SIZE=0x00400000 \
  FD_BLOCKS=0x400 \
  ENABLE_SECUREBOOT=0

FD_PATH="$MU_ROOT/Build/olivePkg/${TARGET}_CLANGPDB/FV/SILICIUM_UEFI.fd"
if [ ! -f "$FD_PATH" ]; then
  echo "ERROR: Expected FD not found at $FD_PATH"
  exit 1
fi

echo "=== [6/6] Assembling 4KB OliveBootShim & packing ANDROID! v1 boot image ==="
mkdir -p "$(dirname "$OUT_IMG")" "$MU_ROOT/Build/olivePkg/BootShim"
aarch64-linux-gnu-gcc -c "$SCRIPT_DIR/bootshim/OliveBootShim.S" -o "$MU_ROOT/Build/olivePkg/BootShim/OliveBootShim.o"
aarch64-linux-gnu-objcopy -O binary "$MU_ROOT/Build/olivePkg/BootShim/OliveBootShim.o" "$MU_ROOT/Build/olivePkg/BootShim/OliveBootShim.bin"
truncate -s 4096 "$MU_ROOT/Build/olivePkg/BootShim/OliveBootShim.bin"

cat "$MU_ROOT/Build/olivePkg/BootShim/OliveBootShim.bin" "$FD_PATH" > "$MU_ROOT/Build/olivePkg/BootShim/SILICIUM_SHIM.fd"

python3 "$SCRIPT_DIR/bootshim/mkbootimg_olive.py" \
  "$MU_ROOT/Build/olivePkg/BootShim/SILICIUM_SHIM.fd" \
  "$SCRIPT_DIR/bootshim/fdt.dtb" \
  "$OUT_IMG"

echo "=== SUCCESS ==="
ls -lh "$OUT_IMG"
sha256sum "$OUT_IMG"
