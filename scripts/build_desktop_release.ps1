param(
  [Parameter(Mandatory = $true)]
  [ValidatePattern('^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?$')]
  [string]$Version
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $root '.venv\Scripts\python.exe'
$pyinstaller = Join-Path $root '.venv\Scripts\pyinstaller.exe'
$spec = Join-Path $root 'LrnMath.spec'
$releaseDir = Join-Path $root 'dist\release'
if (-not [Environment]::Is64BitOperatingSystem -or -not [Environment]::Is64BitProcess) {
  throw 'Сборку Windows x64 нужно выполнять в 64-разрядной Windows и 64-разрядном PowerShell.'
}
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $pyinstaller)) {
  throw 'Сначала установите зависимости Desktop в .venv.'
}
if (-not (Test-Path -LiteralPath (Join-Path $root '.env'))) {
  throw 'Для подготовки публичной конфигурации сборки нужен локальный .env; файл не изменяется и не включается.'
}

New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null
$previousVersion = $env:LRNMATH_RELEASE_VERSION
try {
  $env:LRNMATH_RELEASE_VERSION = $Version
  & $pyinstaller --noconfirm --clean --distpath $releaseDir --workpath (Join-Path $root 'build\release') $spec
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller завершился с кодом $LASTEXITCODE." }
  $exe = Join-Path $releaseDir 'LrnMath.exe'
  if (-not (Test-Path -LiteralPath $exe)) { throw 'PyInstaller не создал ожидаемый LrnMath.exe.' }

  $zip = Join-Path $releaseDir 'LrnMath-Portable.zip'
  Compress-Archive -LiteralPath $exe -DestinationPath $zip -Force
  $setupCompiler = Get-Command 'ISCC.exe' -ErrorAction SilentlyContinue
  if (-not $setupCompiler) {
    Write-Warning 'Inno Setup (ISCC.exe) не найден; portable ZIP готов, установщик Setup.exe не собран.'
  } else {
    & $setupCompiler.Source "/DAppVersion=$Version" (Join-Path $root 'installer\LrnMath.iss')
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup завершился с кодом $LASTEXITCODE." }
  }

  $builtFiles = @(Get-ChildItem -LiteralPath $releaseDir -File | Where-Object { $_.Extension -in '.exe', '.zip' } | ForEach-Object {
    $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -LiteralPath ($_.FullName + '.sha256') -Value "$hash  $($_.Name)" -Encoding ascii
    [pscustomobject]@{ file = $_.Name; size = $_.Length; sha256 = $hash }
  })
  [ordered]@{
    version = $Version
    built_at_utc = [DateTimeOffset]::UtcNow.ToString('o')
    assets = $builtFiles
  } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $releaseDir 'release-manifest.json') -Encoding utf8
  Write-Host "Готовые файлы и контрольные суммы находятся в $releaseDir"
} finally {
  if ($null -eq $previousVersion) { Remove-Item Env:LRNMATH_RELEASE_VERSION -ErrorAction SilentlyContinue }
  else { $env:LRNMATH_RELEASE_VERSION = $previousVersion }
}
