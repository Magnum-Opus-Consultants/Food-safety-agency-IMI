# Release build of IMI Inspector (Android): Dart code obfuscated, Java/Kotlin shrunk by R8, signed with the RELEASE key.
#   powershell -ExecutionPolicy Bypass -File .\build_release.ps1                                  (the version in pubspec.yaml)
#   powershell -ExecutionPolicy Bypass -File .\build_release.ps1 -VersionName 0.2.1 -VersionCode 3 -Notes "Test update"
# -VersionName/-VersionCode build another version without editing anything: the same two values go to Flutter (--build-name and
# --build-number: the APK's versionName and versionCode) and to the Dart code (--dart-define IMI_VERSION_NAME / IMI_VERSION_CODE,
# lib/core/config.dart), so the version shown, the version sent with the sync and the one the update check compares always agree.
# An update installs over the app (keeping all its data) only with a HIGHER version code and the SAME signing key: every version is
# signed with ..\imi-signing (never the debug key; checked below).
# Needs ..\imi-signing\key.properties (or IMI_KEY_PROPERTIES); without it the build fails (it is never signed with the debug key).
# Output (build\dist\):
#   imi-inspector-<version>.apk          - all CPU types (the one to publish as the update)
#   imi-inspector-<version>-arm64.apk    - 64-bit ARM only (smaller; every current tablet); left out with -NoArm64
#   app-latest-<version>.json            - the app-latest.json that announces imi-inspector-<version>.apk (size, sha256, -Notes)
# Keep build\symbols\<version>\ for each release: it is what turns an obfuscated crash stack back into readable names
#   (flutter symbolize -i <stack.txt> -d build\symbols\<version>\app.android-arm64.symbols).
param(
  [string]$VersionName,
  [int]$VersionCode = 0,
  [string]$Notes = '',
  [switch]$NoArm64
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$pub = Select-String -Path pubspec.yaml -Pattern '^version:\s*([0-9A-Za-z.\-]+)\+(\d+)\s*$' | Select-Object -First 1
if (-not $pub) { throw 'pubspec.yaml has no "version: x.y.z+n" line' }
if (-not $VersionName) { $VersionName = $pub.Matches[0].Groups[1].Value }
if ($VersionCode -le 0) { $VersionCode = [int]$pub.Matches[0].Groups[2].Value }
if ($VersionName -notmatch '^[0-9A-Za-z][0-9A-Za-z.+\-]{0,31}$') { throw "Bad version name: $VersionName" }
Write-Host "== IMI Inspector $VersionName (version code $VersionCode)"

$flutter = if ($env:FLUTTER) { $env:FLUTTER } else { 'C:\Users\Ethan\flutter\bin\flutter.bat' }
$common = @('build', 'apk', '--release', '--obfuscate', "--split-debug-info=build/symbols/$VersionName",
  "--build-name=$VersionName", "--build-number=$VersionCode",
  "--dart-define=IMI_VERSION_NAME=$VersionName", "--dart-define=IMI_VERSION_CODE=$VersionCode")
$out = 'build\app\outputs\flutter-apk\app-release.apk'
$dist = 'build\dist'
New-Item -ItemType Directory -Force $dist | Out-Null
$universal = "$dist\imi-inspector-$VersionName.apk"
$arm64 = "$dist\imi-inspector-$VersionName-arm64.apk"
$built = @()

if (-not $NoArm64) {
  & $flutter @common --target-platform android-arm64
  if ($LASTEXITCODE -ne 0) { throw 'arm64 build failed' }
  Copy-Item $out $arm64 -Force
  $built += $arm64
}

& $flutter @common
if ($LASTEXITCODE -ne 0) { throw 'universal build failed' }
Copy-Item $out $universal -Force
$built += $universal

# Check each APK: signed with the release certificate (never the debug one), and the version Android will see.
$sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
$tools = Get-ChildItem (Join-Path $sdk 'build-tools') -Directory | Sort-Object { [version]($_.Name -replace '[^0-9.].*$', '') } |
  Select-Object -Last 1
$apksigner = Join-Path $tools.FullName 'apksigner.bat'
$aapt2 = Join-Path $tools.FullName 'aapt2.exe'
foreach ($apk in $built) {
  Write-Host "`n== $(Split-Path $apk -Leaf)"
  $certs = & $apksigner verify --print-certs $apk
  if ($LASTEXITCODE -ne 0) { throw "apksigner verify failed for $apk" }
  $certs | Select-String 'Signer #1 certificate (DN|SHA-256)' | ForEach-Object { Write-Host $_.Line }
  if ($certs -match 'CN=Android Debug') { throw "$apk is signed with the DEBUG key" }
  if (Test-Path $aapt2) {
    $badging = (& $aapt2 dump badging $apk | Select-Object -First 1)
    Write-Host $badging
    if ($badging -notmatch "versionCode='$VersionCode'" -or $badging -notmatch "versionName='$([regex]::Escape($VersionName))'") {
      throw "$apk does not carry version $VersionName ($VersionCode)"
    }
  }
  $item = Get-Item $apk
  Write-Host "size $($item.Length) bytes, sha256 $((Get-FileHash -Algorithm SHA256 $apk).Hash.ToLower())"
}

# The app-latest.json for the universal APK (UTF-8 without a byte order mark).
$latest = [ordered]@{
  version_name = $VersionName
  version_code = $VersionCode
  size         = (Get-Item $universal).Length
  sha256       = (Get-FileHash -Algorithm SHA256 $universal).Hash.ToLower()
  notes        = $Notes
}
$json = $latest | ConvertTo-Json -Compress
$jsonPath = Join-Path (Resolve-Path $dist) "app-latest-$VersionName.json"
[System.IO.File]::WriteAllText($jsonPath, $json, (New-Object System.Text.UTF8Encoding $false))
Write-Host "`n$jsonPath`n$json"
Write-Host "`nDone: $dist"
