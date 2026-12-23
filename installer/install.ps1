#requires -version 5.1
# =============================================================================
#  MLIP Active Learning Studio - Windows kurulum betiği (CPU)
#  Install.bat tarafından çalıştırılır. Yeniden çalıştırmak güvenlidir:
#  kurulu ve güncel parçalar atlanır, eksik ya da güncellenmiş olanlar kurulur.
#
#  Yaptıkları:
#   1. Python 3.12 yoksa python.org'dan indirip kullanıcı hesabına kurar.
#   2. PyTorch için gereken Microsoft Visual C++ Redistributable eksikse
#      Microsoft'un kurulum penceresini açar (lisansı kullanıcı onaylar).
#   3. İstenirse MatterSim için Microsoft C++ Build Tools kurulum penceresini
#      açar (lisansı kullanıcı onaylar).
#   4. %LOCALAPPDATA%\MLIPStudioNext\envs altında ayrı ortamlar kurar:
#      gui, mace, orb, sevenn, chgnet, [mattersim]. Sürümler installer\requirements
#      klasöründe sabitlenmiştir.
#   5. Her ortamda uygulamanın kullandığı içe aktarmaları dener.
#   6. Masaüstüne ve Başlat menüsüne kısayol ekler.
#  Tüm çıktı program klasöründeki install_log.txt dosyasına da yazılır.
# =============================================================================

[CmdletBinding()]
param(
    # Used by the Windows setup wizard (.exe): the interface is already installed, only the
    # model environments are created.
    [switch]$SkipGui,
    [switch]$NoShortcuts
)

$ErrorActionPreference = 'Continue'
$ProgressPreference    = 'SilentlyContinue'
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch { }

$AppName      = 'MLIP Active Learning Studio'
$WbName       = 'MLIP Workbench'
$StartName    = 'MLIP Start'
$InstallerDir = $PSScriptRoot
$ProjectDir   = Split-Path -Parent $InstallerDir
$ReqDir       = Join-Path $InstallerDir 'requirements'
$CheckScript  = Join-Path $InstallerDir 'check_env.py'
$LocalRoot    = Join-Path $env:LOCALAPPDATA 'MLIPStudioNext'
if ($env:MLIP_STUDIO_ENVS) { $EnvRoot = $env:MLIP_STUDIO_ENVS } else { $EnvRoot = Join-Path $LocalRoot 'envs' }
$DownloadDir  = Join-Path $LocalRoot 'downloads'
$LogFile      = Join-Path $ProjectDir 'install_log.txt'
if ($SkipGui) { $LogFile = Join-Path $LocalRoot 'install_log.txt' }

$TorchIndex    = 'https://download.pytorch.org/whl/cpu'
$TorchVersion  = '2.15.0'
$PythonUrl     = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
$VcRedistUrls  = @('https://aka.ms/vc14/vc_redist.x64.exe', 'https://aka.ms/vs/17/release/vc_redist.x64.exe')
$BuildToolsUrl = 'https://aka.ms/vs/17/release/vs_BuildTools.exe'
$MinVcRuntime  = [version]'14.40.0'

$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PYTHONUTF8 = '1'

New-Item -ItemType Directory -Force -Path $LocalRoot, $EnvRoot, $DownloadDir | Out-Null
Set-Content -Path $LogFile -Value ("$AppName kurulum kaydı - " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) -Encoding UTF8

# ---------------------------------------------------------------------------
#  Yardımcı fonksiyonlar
# ---------------------------------------------------------------------------
function Write-Log([string]$Message, [string]$Color = 'Gray') {
    Write-Host $Message -ForegroundColor $Color
    Add-Content -Path $LogFile -Value $Message -Encoding UTF8
}

function Write-Section([string]$Title) {
    Write-Log ''
    Write-Log ('=== ' + $Title + ' ===') 'Cyan'
}

# Bir programı çalıştırır, çıktısını ekrana ve kayda yazar, çıkış kodunu döndürür.
function Invoke-Step([string]$Exe, [string[]]$ArgList) {
    Add-Content -Path $LogFile -Value ('> ' + $Exe + ' ' + ($ArgList -join ' ')) -Encoding UTF8
    if (-not (Test-Path $Exe) -and -not (Get-Command $Exe -ErrorAction SilentlyContinue)) {
        Write-Log ('Program bulunamadı: ' + $Exe) 'Red'
        return 1
    }
    $global:LASTEXITCODE = 0
    & $Exe @ArgList 2>&1 | ForEach-Object {
        $line = "$_"
        Write-Host $line
        Add-Content -Path $LogFile -Value $line -Encoding UTF8
    }
    return $LASTEXITCODE
}

# Dosyayı indirir ve dijital imzasını doğrular. Başarılıysa dosya yolunu döndürür.
function Get-SignedFile([string[]]$Urls, [string]$FileName, [string]$Signer) {
    $out = Join-Path $DownloadDir $FileName
    foreach ($u in $Urls) {
        Write-Log ('İndiriliyor: ' + $u)
        try {
            Invoke-WebRequest -Uri $u -OutFile $out -UseBasicParsing -ErrorAction Stop
        } catch {
            Write-Log ('İndirme başarısız: ' + $_.Exception.Message) 'Yellow'
            continue
        }
        $sig = Get-AuthenticodeSignature -FilePath $out
        if ($sig.Status -eq 'Valid' -and $sig.SignerCertificate -and $sig.SignerCertificate.Subject -match [regex]::Escape($Signer)) {
            Write-Log ('İmza doğrulandı: ' + $Signer) 'Green'
            return $out
        }
        Write-Log ('UYARI: İmza doğrulanamadı (' + $sig.Status + '). Dosya kullanılmayacak.') 'Red'
        Remove-Item -Path $out -Force -ErrorAction SilentlyContinue
    }
    return $null
}

function Get-PyVersion([string]$Exe) {
    $out = & $Exe -c 'import sys; print(sys.version_info[0]*100+sys.version_info[1])' 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $out) { return 0 }
    try { return [int](("$out").Trim()) } catch { return 0 }
}

function Find-Python312 {
    $candidates = @()
    $py = $null
    $cmd = Get-Command py -ErrorAction SilentlyContinue
    if ($cmd) { $py = $cmd.Path }
    else {
        $launcher = Join-Path $env:LOCALAPPDATA 'Programs\Python\Launcher\py.exe'
        if (Test-Path $launcher) { $py = $launcher }
    }
    if ($py) {
        $p = & $py -3.12 -c 'import sys; print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $p) { $candidates += ("$p").Trim() }
    }
    $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe')
    $candidates += 'C:\Program Files\Python312\python.exe'
    foreach ($c in $candidates) {
        if ($c -and (Test-Path $c) -and ((Get-PyVersion $c) -eq 312)) { return $c }
    }
    return $null
}

function Get-VcRuntimeVersion {
    $keys = @(
        'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64'
    )
    foreach ($k in $keys) {
        try {
            $p = Get-ItemProperty -Path $k -ErrorAction Stop
            if ($p.Installed -eq 1) { return [version]('{0}.{1}.{2}' -f $p.Major, $p.Minor, $p.Bld) }
        } catch { }
    }
    return $null
}

function Find-BuildTools {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (-not (Test-Path $vswhere)) { return $null }
    $path = & $vswhere -products * -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2>$null
    if ($LASTEXITCODE -eq 0 -and $path) { return ("$path").Trim() }
    return $null
}

function New-AppShortcut([string]$LinkPath, [string]$Target, [string]$Arguments, [string]$WorkDir, [string]$Description) {
    try {
        $ws = New-Object -ComObject WScript.Shell
        $sc = $ws.CreateShortcut($LinkPath)
        $sc.TargetPath       = $Target
        $sc.Arguments        = $Arguments
        $sc.WorkingDirectory = $WorkDir
        $sc.Description      = $Description
        $sc.IconLocation     = $Target + ',0'
        $sc.Save()
        return $true
    } catch {
        Write-Log ('Kısayol oluşturulamadı: ' + $LinkPath + ' (' + $_.Exception.Message + ')') 'Yellow'
        return $false
    }
}

# ---------------------------------------------------------------------------
#  Giriş ve onay
# ---------------------------------------------------------------------------
Write-Host ''
Write-Log "=== $AppName kurulumu (CPU) ===" 'Cyan'
Write-Log ('Program klasörü : ' + $ProjectDir)
Write-Log ('Ortamlar        : ' + $EnvRoot)
Write-Log ''
Write-Log 'Bu kurulum internetten şu bileşenleri indirir:'
Write-Log '  - Python 3.12 (yoksa)                              Python Software Foundation lisansı'
Write-Log '  - Microsoft Visual C++ Redistributable (yoksa)     Microsoft lisansı; kurulum penceresinde onayınız istenir'
Write-Log '  - PyTorch (CPU), ASE, NumPy, Matplotlib ve bağımlılıkları   açık kaynak lisanslar'
Write-Log '  - MACE (MIT; bazı modeller ASL: yalnızca akademik ve ticari olmayan kullanım)'
Write-Log '  - ORB (Apache-2.0), SevenNet (MIT), CHGNet (BSD-3), isteğe bağlı MatterSim (MIT)'
Write-Log 'Ayrıntılar: THIRD_PARTY_LICENSES.md. Gereken alan yaklaşık 6-8 GB, süre internet hızına göre 15-45 dakika.'

try {
    $drive = New-Object System.IO.DriveInfo ([System.IO.Path]::GetPathRoot($EnvRoot))
    $freeGb = [math]::Round($drive.AvailableFreeSpace / 1GB, 1)
    Write-Log ('Boş alan: ' + $freeGb + ' GB')
    if ($freeGb -lt 8) { Write-Log 'UYARI: Boş alan 8 GB''tan az; kurulum yarıda kalabilir.' 'Yellow' }
} catch { }

Write-Host ''
$null = Read-Host 'Devam etmek için Enter tuşuna basın (vazgeçmek için bu pencereyi kapatın)'

# MatterSim isteğe bağlı: Windows'ta derleyici gerektirir.
$WantMatterSim = $false
$BuildTools = Find-BuildTools
if ($BuildTools) {
    $WantMatterSim = $true
    Write-Log 'Microsoft C++ Build Tools bulundu; MatterSim de kurulacak.' 'Green'
} else {
    Write-Host ''
    Write-Log 'MatterSim modeli Windows için hazır paket sunmuyor ve derlenmesi için'
    Write-Log 'Microsoft C++ Build Tools (yaklaşık 6-8 GB ek alan) gerekiyor. MACE, ORB, SevenNet ve CHGNet bundan etkilenmez.'
    $ans = Read-Host 'MatterSim de kurulsun mu? [E/H] (Enter = Hayır)'
    if ($ans -match '^\s*[EeYy]') { $WantMatterSim = $true }
}

# icet isteğe bağlı: Workbench'teki "Küme açılımı + MC" adımı için ayrı ortam. Kaynaktan derlenir, bu yüzden
# Windows'ta da Microsoft C++ Build Tools gerekir. Diğer hesaplar bundan etkilenmez.
$WantIcet = $false
if ($env:MLIP_WITH_ICET -eq '1') { $WantIcet = $true }
elseif ($env:MLIP_WITH_ICET -ne '0') {
    Write-Host ''
    Write-Log 'Küme açılımı (icet): alaşım, katkı ve boşluk dizilimi için hızlı Monte Carlo. İsteğe bağlıdır;'
    Write-Log 'icet derlendiği için Microsoft C++ Build Tools gerekir (MatterSim ile aynı araç).'
    $ans = Read-Host 'icet de kurulsun mu? [E/H] (Enter = Hayır)'
    if ($ans -match '^\s*[EeYy]') { $WantIcet = $true }
}

# ---------------------------------------------------------------------------
#  1. Python 3.12
# ---------------------------------------------------------------------------
Write-Section 'Python 3.12'
$Python = Find-Python312
if (-not $Python) {
    Write-Log 'Python 3.12 bulunamadı; python.org''dan indirilip kullanıcı hesabına kurulacak.' 'Yellow'
    $pyExe = Get-SignedFile -Urls @($PythonUrl) -FileName 'python-3.12.10-amd64.exe' -Signer 'Python Software Foundation'
    if ($pyExe) {
        $pyArgs = @('/passive', 'InstallAllUsers=0', 'PrependPath=0', 'Include_test=0', 'Include_doc=0',
                  'Include_tcltk=1', 'Include_launcher=1', 'InstallLauncherAllUsers=0', 'Shortcuts=0', 'AssociateFiles=0')
        $p = Start-Process -FilePath $pyExe -ArgumentList $pyArgs -Wait -PassThru
        Write-Log ('Python kurulumu çıkış kodu: ' + $p.ExitCode)
        $Python = Find-Python312
    }
}
if (-not $Python) {
    Write-Log 'HATA: Python 3.12 kurulamadı. https://www.python.org/downloads/release/python-31210/ adresinden' 'Red'
    Write-Log '"Windows installer (64-bit)" dosyasını indirip kurun, sonra Install.bat dosyasını yeniden çalıştırın.' 'Red'
    exit 1
}
Write-Log ('Kullanılacak Python: ' + $Python) 'Green'
if ((-not $SkipGui) -and ((Invoke-Step $Python @('-c', 'import tkinter')) -ne 0)) {
    Write-Log 'HATA: Bu Python kurulumunda tkinter yok. Python 3.12''yi "tcl/tk and IDLE" seçeneğiyle yeniden kurun.' 'Red'
    exit 1
}

# ---------------------------------------------------------------------------
#  2. Microsoft Visual C++ Redistributable (PyTorch için gerekli)
# ---------------------------------------------------------------------------
Write-Section 'Microsoft Visual C++ Redistributable'
$RestartNeeded = $false
$vc = Get-VcRuntimeVersion
if ($vc -and $vc -ge $MinVcRuntime) {
    Write-Log ('Kurulu sürüm: ' + $vc + ' (yeterli)') 'Green'
} else {
    if ($vc) { Write-Log ('Kurulu sürüm eski: ' + $vc) 'Yellow' } else { Write-Log 'Kurulu değil.' 'Yellow' }
    $vcExe = Get-SignedFile -Urls $VcRedistUrls -FileName 'vc_redist.x64.exe' -Signer 'Microsoft Corporation'
    if ($vcExe) {
        Write-Log 'Microsoft''un kurulum penceresi açılacak. Lisans koşullarını okuyup onay kutusunu işaretleyin' 'Yellow'
        Write-Log 've "Yükle" (Install) düğmesine tıklayın. Windows yönetici izni isteyebilir.' 'Yellow'
        $p = Start-Process -FilePath $vcExe -ArgumentList @('/install', '/norestart') -Wait -PassThru
        switch ($p.ExitCode) {
            0       { Write-Log 'Visual C++ Redistributable kuruldu.' 'Green' }
            1638    { Write-Log 'Daha yeni bir sürüm zaten kurulu.' 'Green' }
            3010    { Write-Log 'Kuruldu; değişikliğin tamamlanması için bilgisayarı yeniden başlatmanız gerekebilir.' 'Yellow'; $RestartNeeded = $true }
            1602    { Write-Log 'Kurulum iptal edildi. Modeller PyTorch hatası verecek.' 'Red' }
            default { Write-Log ('Kurulum çıkış kodu: ' + $p.ExitCode) 'Yellow' }
        }
    } else {
        Write-Log 'Visual C++ Redistributable indirilemedi. https://aka.ms/vc14/vc_redist.x64.exe adresinden elle kurabilirsiniz.' 'Red'
    }
}

# ---------------------------------------------------------------------------
#  3. MatterSim için Microsoft C++ Build Tools (isteğe bağlı)
# ---------------------------------------------------------------------------
if (($WantMatterSim -or $WantIcet) -and -not $BuildTools) {
    Write-Section 'Microsoft C++ Build Tools (MatterSim / icet için)'
    $btExe = Get-SignedFile -Urls @($BuildToolsUrl) -FileName 'vs_BuildTools.exe' -Signer 'Microsoft Corporation'
    if ($btExe) {
        Write-Log 'Visual Studio Installer penceresi "C++ ile masaüstü geliştirme" seçili olarak açılacak.' 'Yellow'
        Write-Log 'Lisans koşullarını okuyup "Yükle" (Install) düğmesine tıklayın ve kurulum bitene kadar bekleyin.' 'Yellow'
        $p = Start-Process -FilePath $btExe -ArgumentList @('--add', 'Microsoft.VisualStudio.Workload.VCTools', '--includeRecommended', '--wait') -Wait -PassThru
        Write-Log ('Build Tools kurulumu çıkış kodu: ' + $p.ExitCode)
        if ($p.ExitCode -eq 3010) { $RestartNeeded = $true }
        $BuildTools = Find-BuildTools
    }
    if (-not $BuildTools) {
        Write-Log 'Build Tools bulunamadı; MatterSim ve icet bu sefer atlanacak. İsterseniz daha sonra Install.bat ile tekrar deneyebilirsiniz.' 'Yellow'
        $WantMatterSim = $false
        $WantIcet = $false
    }
}

# ---------------------------------------------------------------------------
#  4-5. Ortamlar
# ---------------------------------------------------------------------------
$Envs = @(
    @{ Key = 'gui';       Name = 'Arayüz';    Torch = $false },
    @{ Key = 'mace';      Name = 'MACE';      Torch = $true },
    @{ Key = 'orb';       Name = 'ORB';       Torch = $true },
    @{ Key = 'sevenn';    Name = 'SevenNet';  Torch = $true },
    @{ Key = 'chgnet';    Name = 'CHGNet';    Torch = $true }
)
if ($WantMatterSim) { $Envs += @{ Key = 'mattersim'; Name = 'MatterSim'; Torch = $true } }
if ($WantIcet) { $Envs += @{ Key = 'icet'; Name = 'icet (küme açılımı)'; Torch = $false } }
if ($SkipGui) { $Envs = @($Envs | Where-Object { $_.Key -ne 'gui' }) }

$Results = @()
$VcProblem = $false
foreach ($e in $Envs) {
    $dir    = Join-Path $EnvRoot $e.Key
    $pyExe  = Join-Path $dir 'Scripts\python.exe'
    $req    = Join-Path $ReqDir ($e.Key + '.txt')
    $marker = Join-Path $dir '.mlip_studio_done'
    $hash   = (Get-FileHash -Algorithm SHA256 -Path $req).Hash
    Write-Section ($e.Name + ' ortamı (' + $dir + ')')

    $status = ''
    $upToDate = (Test-Path $pyExe) -and (Test-Path $marker) -and ("$(Get-Content -Path $marker -Raw)".Trim() -eq $hash)
    if ($upToDate) {
        Write-Log 'Güncel; yeniden kurulmadı.' 'Green'
        $status = 'GÜNCEL'
    } else {
        $ok = $true
        if (-not (Test-Path $pyExe)) {
            if ((Invoke-Step $Python @('-m', 'venv', $dir)) -ne 0) { $ok = $false }
        }
        if ($ok) {
            if ((Invoke-Step $pyExe @('-m', 'pip', 'install', '--upgrade', 'pip', '--no-color')) -ne 0) { $ok = $false }
        }
        if ($ok -and $e.Torch) {
            Write-Log ('PyTorch ' + $TorchVersion + ' (CPU) kuruluyor...')
            if ((Invoke-Step $pyExe @('-m', 'pip', 'install', ('torch==' + $TorchVersion), '--index-url', $TorchIndex, '--no-color')) -ne 0) {
                # firmaların ağında download.pytorch.org kapalı olabilir; PyPI'deki Windows paketi de CPU sürümüdür
                Write-Log 'download.pytorch.org adresinden alınamadı; PyPI deneniyor...' 'Yellow'
                if ((Invoke-Step $pyExe @('-m', 'pip', 'install', ('torch==' + $TorchVersion), '--no-color')) -ne 0) { $ok = $false }
            }
        }
        if ($ok) {
            Write-Log ('Paketler kuruluyor: ' + $req)
            if ((Invoke-Step $pyExe @('-m', 'pip', 'install', '-r', $req, '--no-color')) -ne 0) { $ok = $false }
        }
        if ($ok) {
            Set-Content -Path $marker -Value $hash -Encoding ASCII
            $status = 'KURULDU'
        } else {
            $status = 'HATA'
            Write-Log 'Bu ortamın kurulumu başarısız oldu; ayrıntılar install_log.txt dosyasında.' 'Red'
        }
    }

    $check = 'YOK'
    if (Test-Path $pyExe) {
        Write-Log 'İçe aktarma kontrolü...'
        $rc = Invoke-Step $pyExe @($CheckScript, $e.Key, $ProjectDir)
        if ($rc -eq 0) { $check = 'ÇALIŞIYOR' }
        elseif ($rc -eq 3) { $check = 'PyTorch DLL hatası'; $VcProblem = $true }
        else { $check = 'HATA' }
    }
    $Results += [pscustomobject]@{ Ortam = $e.Name; Kurulum = $status; Kontrol = $check }
}

# ---------------------------------------------------------------------------
#  6. Kısayollar
# ---------------------------------------------------------------------------
Write-Section 'Kısayollar'
$guiPyw = Join-Path $EnvRoot 'gui\Scripts\pythonw.exe'
if ($NoShortcuts) {
    Write-Log 'Kısayol oluşturma atlandı (kurulum sihirbazı kısayolları kendisi ekler).'
} elseif (Test-Path $guiPyw) {
    $desktop = [Environment]::GetFolderPath('Desktop')
    $startDir = Join-Path ([Environment]::GetFolderPath('Programs')) $AppName
    New-Item -ItemType Directory -Force -Path $startDir | Out-Null
    $wb = '"' + (Join-Path $ProjectDir 'launch_workbench.py') + '"'
    $al = '"' + (Join-Path $ProjectDir 'launch_active_learning.py') + '"'
    $lab = '"' + (Join-Path $ProjectDir 'launch_particle_lab.py') + '"'
    $optics = '"' + (Join-Path $ProjectDir 'launch_optics_lab.py') + '"'
    # Masaüstünde tek kapı: başlangıç ekranı doğru pencereyi açar. İki pencere Başlat menüsünde ayrıca durur.
    $startArgs = $wb + ' --start'
    if (New-AppShortcut (Join-Path $desktop "$StartName.lnk") $guiPyw $startArgs $ProjectDir "$AppName - başlangıç ekranı") {
        Write-Log ('Masaüstü kısayolu: ' + (Join-Path $desktop "$StartName.lnk")) 'Green'
    }
    $null = New-AppShortcut (Join-Path $startDir "$StartName.lnk") $guiPyw $startArgs $ProjectDir "$AppName - başlangıç ekranı"
    $null = New-AppShortcut (Join-Path $startDir "$WbName.lnk") $guiPyw $wb $ProjectDir "$WbName - Materials AI Workbench"
    $null = New-AppShortcut (Join-Path $startDir "$AppName.lnk") $guiPyw $al $ProjectDir "$AppName"
    $null = New-AppShortcut (Join-Path $startDir "Particle Lab.lnk") $guiPyw $lab $ProjectDir "Particle Lab"
    $null = New-AppShortcut (Join-Path $startDir "Optics Lab.lnk") $guiPyw $optics $ProjectDir "Optics & Laser Lab"
    # Eski kurulumların "MLIP Vertical Studio" kısayolu (kullanılmayan eski pencere) Başlat menüsünden kalkar.
    $oldVs = Join-Path $startDir 'MLIP Vertical Studio.lnk'
    if (Test-Path $oldVs) { Remove-Item -Path $oldVs -Force -ErrorAction SilentlyContinue }
    Write-Log ('Başlat menüsü: ' + $startDir) 'Green'
} else {
    Write-Log 'Arayüz ortamı kurulmadığı için kısayol oluşturulmadı.' 'Yellow'
}

$info = [ordered]@{ app = $AppName; project_dir = $ProjectDir; envs = $EnvRoot; python = $Python; installed = (Get-Date -Format s); mattersim = $WantMatterSim; icet = $WantIcet }
($info | ConvertTo-Json) | Set-Content -Path (Join-Path $LocalRoot 'install_info.json') -Encoding UTF8

# Eski (v1.1) ortamlar hakkında bilgi
$legacy = @('mace_env', 'orb_env', 'sevenn_env', 'mattersim_env') | ForEach-Object { Join-Path $env:USERPROFILE $_ } | Where-Object { Test-Path $_ }
if ($legacy) {
    Write-Log ''
    Write-Log 'Not: Eski sürümün ortam klasörleri bulundu. Yeni kurulum bunları kullanmaz; isterseniz silebilirsiniz:' 'Yellow'
    foreach ($l in $legacy) { Write-Log ('  ' + $l) 'Yellow' }
}

# ---------------------------------------------------------------------------
#  Özet
# ---------------------------------------------------------------------------
Write-Section 'ÖZET'
$table = $Results | Format-Table -AutoSize | Out-String
Write-Host $table
Add-Content -Path $LogFile -Value $table -Encoding UTF8

if ($VcProblem) {
    if ($RestartNeeded) {
        Write-Log 'PyTorch açılamadı. Bilgisayarı yeniden başlatıp Install.bat dosyasını tekrar çalıştırın.' 'Yellow'
    } else {
        Write-Log 'PyTorch açılamadı (Visual C++ Redistributable eksik ya da yeniden başlatma bekliyor).' 'Yellow'
        Write-Log 'Bilgisayarı yeniden başlatıp Install.bat dosyasını tekrar çalıştırın; sorun sürerse' 'Yellow'
        Write-Log 'https://aka.ms/vc14/vc_redist.x64.exe adresinden Visual C++ Redistributable''ı elle kurun.' 'Yellow'
    }
}
if (-not $WantMatterSim) { Write-Log 'MatterSim kurulmadı (isteğe bağlı). İsterseniz Install.bat ile daha sonra ekleyebilirsiniz.' }
if (-not $WantIcet) { Write-Log 'icet (küme açılımı) kurulmadı (isteğe bağlı). İsterseniz Install.bat ile daha sonra ekleyebilirsiniz.' }
Write-Log ''
Write-Log ("Programı açmak için masaüstündeki '$StartName' kısayolunu (başlangıç ekranı) ya da program klasöründeki MLIP_Start.bat dosyasını kullanın.") 'Green'
Write-Log ("'$WbName' ve '$AppName' Başlat menüsünde ayrıca durur.") 'Green'
Write-Log 'Model ağırlıkları ilk hesapta internetten indirilir.'
Write-Log ('Kurulum kaydı: ' + $LogFile)
