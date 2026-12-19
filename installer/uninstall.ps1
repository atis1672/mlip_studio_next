#requires -version 5.1
# MLIP Active Learning Studio - kaldırma betiği. Uninstall.bat tarafından çalıştırılır.
# Kaldırılanlar: %LOCALAPPDATA%\MLIPStudioNext (ortamlar, indirilen kurulum
# dosyaları) ve masaüstü / Başlat menüsü kısayolları.
# Kaldırılmayanlar: program klasörü, Python, Visual C++ Redistributable,
# C++ Build Tools ve ~/.mlip_studio içindeki ayarlar (başka programlar da
# kullanabileceği için bunlara dokunulmaz).

[CmdletBinding()]
param([switch]$EnginesOnly)   # installed (.exe) build: remove only the Python environments

$ErrorActionPreference = 'Continue'
$AppName   = 'MLIP Active Learning Studio'
$WbName    = 'MLIP Workbench'
$LocalRoot = Join-Path $env:LOCALAPPDATA 'MLIPStudioNext'
$desktopLink = Join-Path ([Environment]::GetFolderPath('Desktop')) "$WbName.lnk"
$startLink   = Join-Path ([Environment]::GetFolderPath('Desktop')) 'MLIP Start.lnk'
$startDir    = Join-Path ([Environment]::GetFolderPath('Programs')) $AppName

Write-Host ''
Write-Host "=== $AppName kaldırma ===" -ForegroundColor Cyan
Write-Host 'Şunlar silinecek:'
Write-Host ('  ' + $LocalRoot + '  (Python ortamları ve indirilen kurulum dosyaları)')
if (-not $EnginesOnly) {
    Write-Host ('  ' + $desktopLink)
    Write-Host ('  ' + $startLink)
    Write-Host ('  ' + $startDir)
}
Write-Host 'Program klasörü, Python ve Microsoft bileşenleri silinmez.'
Write-Host ''
$ans = Read-Host 'Devam etmek için E yazıp Enter''a basın'
if ($ans -notmatch '^\s*[EeYy]') {
    Write-Host 'İptal edildi; hiçbir şey silinmedi.' -ForegroundColor Yellow
    exit 0
}

$targets = if ($EnginesOnly) { @($LocalRoot) } else { @($desktopLink, $startLink, $startDir, $LocalRoot) }
foreach ($p in $targets) {
    if (Test-Path $p) {
        try {
            Remove-Item -Path $p -Recurse -Force -ErrorAction Stop
            Write-Host ('Silindi: ' + $p) -ForegroundColor Green
        } catch {
            Write-Host ('Silinemedi: ' + $p + ' (' + $_.Exception.Message + ')') -ForegroundColor Red
            Write-Host 'Program açıksa kapatıp tekrar deneyin.' -ForegroundColor Yellow
        }
    }
}

$legacy = @('mace_env', 'orb_env', 'sevenn_env', 'mattersim_env') | ForEach-Object { Join-Path $env:USERPROFILE $_ } | Where-Object { Test-Path $_ }
if ($legacy) {
    Write-Host ''
    Write-Host 'Eski sürümden kalan şu ortam klasörleri silinmedi (başka programlar da kullanıyor olabilir):' -ForegroundColor Yellow
    foreach ($l in $legacy) { Write-Host ('  ' + $l) -ForegroundColor Yellow }
}
Write-Host ''
Write-Host 'Kaldırma tamamlandı.' -ForegroundColor Green
