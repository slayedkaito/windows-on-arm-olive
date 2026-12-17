<#
.SYNOPSIS
  Build & sign AmiaXf Helper (Manga-style Android Dual-Boot App for Redmi 8 WoA)
.DESCRIPTION
  Requires Android SDK (build-tools 34.0.0 + platforms/android-34) and JDK 11+.
  Automatically embeds assets/mu-silicium-olive.img and generates a local debug keystore if absent.
#>
param(
    [string]$AndroidSdk = $env:ANDROID_HOME,
    [string]$BuildToolsVersion = "34.0.0",
    [string]$KeystorePath = "$PSScriptRoot\local_debug.jks",
    [string]$KeyAlias = "amiaxf",
    [string]$KeyPass = "amiaxf123"
)

$ErrorActionPreference = 'Stop'
if (-not $AndroidSdk) {
    $AndroidSdk = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
}

$BT  = Join-Path $AndroidSdk "build-tools\$BuildToolsVersion"
$JAR = Join-Path $AndroidSdk "platforms\android-34\android.jar"

if (-not (Test-Path "$BT\aapt2.exe")) { throw "aapt2.exe not found at $BT. Pass -AndroidSdk <path>." }
if (-not (Test-Path $JAR)) { throw "android.jar (API 34) not found at $JAR." }

Set-Location $PSScriptRoot

# Ensure mu-silicium-olive.img is present in assets/ (from uefi/out or GitHub Releases)
$builtUefi = Join-Path (Split-Path $PSScriptRoot -Parent) "uefi\out\mu-silicium-olive.img"
if ((-not (Test-Path "$PSScriptRoot\assets\mu-silicium-olive.img")) -and (Test-Path $builtUefi)) {
    New-Item -ItemType Directory -Force "$PSScriptRoot\assets" | Out-Null
    Copy-Item -Force $builtUefi "$PSScriptRoot\assets\mu-silicium-olive.img"
}
if (-not (Test-Path "$PSScriptRoot\assets\mu-silicium-olive.img")) {
    throw "Missing assets\mu-silicium-olive.img! Download it from GitHub Releases or build it via uefi/build_uefi.sh first."
}

if (-not (Test-Path $KeystorePath)) {
    Write-Host "[0/6] Generating local signing keystore at $KeystorePath ..."
    keytool -genkeypair -v -keystore $KeystorePath -storepass $KeyPass -keypass $KeyPass `
        -alias $KeyAlias -keyalg RSA -keysize 2048 -validity 10000 `
        -dname "CN=AmiaXf Helper, OU=WoA Olive, O=AmiaXf, C=ID"
}

if (Test-Path "$PSScriptRoot\build") { Remove-Item -Recurse -Force "$PSScriptRoot\build" }
New-Item -ItemType Directory -Force "$PSScriptRoot\build\gen","$PSScriptRoot\build\classes","$PSScriptRoot\build\dex" | Out-Null

Write-Host "[1/6] aapt2 compile..."
& "$BT\aapt2.exe" compile --dir res -o build\res.zip

Write-Host "[2/6] aapt2 link..."
& "$BT\aapt2.exe" link -o build\unaligned.apk -I $JAR --manifest AndroidManifest.xml -A assets `
    --java build\gen --min-sdk-version 26 --target-sdk-version 34 --auto-add-overlay build\res.zip

Write-Host "[3/6] javac (UTF-8)..."
javac -encoding UTF-8 -source 11 -target 11 -classpath $JAR -d build\classes `
    build\gen\id\amiaxf\helper\R.java src\id\amiaxf\helper\MangaDrawables.java src\id\amiaxf\helper\MainActivity.java

Write-Host "[4/6] d8..."
$classes = Get-ChildItem -Path build\classes -Recurse -Filter *.class | ForEach-Object { $_.FullName }
& "$BT\d8.bat" --min-api 26 --lib $JAR --output build\dex $classes

Write-Host "[5/6] package + zipalign + apksigner..."
Push-Location build\dex
jar uf ..\unaligned.apk classes.dex
Pop-Location
& "$BT\zipalign.exe" -f -p 4 build\unaligned.apk build\aligned.apk
& "$BT\apksigner.bat" sign --ks $KeystorePath --ks-key-alias $KeyAlias `
    --ks-pass "pass:$KeyPass" --key-pass "pass:$KeyPass" --out AmiaXfHelper.apk build\aligned.apk

Write-Host "[6/6] verify..."
& "$BT\apksigner.bat" verify --verbose AmiaXfHelper.apk | Select-String "Verifies|Scheme v2|Scheme v3"
Get-Item "$PSScriptRoot\AmiaXfHelper.apk" | Select-Object FullName, Length
