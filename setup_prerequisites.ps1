param(
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

function Write-Step { param($Message) Write-Host "[*] $Message" -ForegroundColor Cyan }
function Write-Ok { param($Message) Write-Host "[v] $Message" -ForegroundColor Green }
function Write-Warn { param($Message) Write-Host "[!] $Message" -ForegroundColor Yellow }
function Write-Err { param($Message) Write-Host "[X] $Message" -ForegroundColor Red }

if (-not $DryRun) {
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Write-Err 'Jalankan setup_prerequisites.bat sebagai Administrator.'
        exit 1
    }
} else {
    Write-Host '[i] Dry run: tidak ada yang diunduh atau diinstal.' -ForegroundColor DarkGray
}

if (-not [Environment]::Is64BitOperatingSystem) {
    Write-Err 'Script ini hanya mendukung Windows 64-bit.'
    Write-Host '    Install manual: https://mosquitto.org/download/ dan https://www.python.org/downloads/'
    exit 1
}

$MosquittoPin = '2.1.4'
$MosquittoInstallerUrl = "https://mosquitto.org/files/binary/win64/mosquitto-$MosquittoPin-install-windows-x64.exe"
$MosquittoInstallerSha256 = '034017C8F8E3B5B86BDBD971F6C5184370311058E4DE7B96A0F10204BBB9E7C8'

$PythonPin = '3.13.17'
$PythonInstallerUrl = "https://www.python.org/ftp/python/$PythonPin/python-$PythonPin-amd64.exe"
$PythonInstallerSha256 = '5DA012101BA2E17113A9A1CD901E9CE1441086F2B7ECB5DE06EC94163899A190'

$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Get-MosquittoExe {
    $candidates = @()
    $machineDir = [Environment]::GetEnvironmentVariable('MOSQUITTO_DIR', 'Machine')
    if ($machineDir) { $candidates += (Join-Path $machineDir 'mosquitto.exe') }
    if ($env:MOSQUITTO_DIR) { $candidates += (Join-Path $env:MOSQUITTO_DIR 'mosquitto.exe') }
    $candidates += (Join-Path $env:ProgramFiles 'mosquitto\mosquitto.exe')
    $pf86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
    if ($pf86) { $candidates += (Join-Path $pf86 'Mosquitto\mosquitto.exe') }
    $cmd = Get-Command mosquitto.exe -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
    return $null
}

function Get-PythonExe {
    $candidates = @()
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        $exe = & $py.Source -3 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $exe) { $candidates += ($exe | Select-Object -First 1).Trim() }
    }
    $candidates += (Join-Path $env:ProgramFiles 'Python313\python.exe')
    if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe') }
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notmatch '\\WindowsApps\\') { $candidates += $cmd.Source }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
    return $null
}

function Get-PythonVersion {
    param($Exe)
    if (-not $Exe) { return $null }
    $out = & $Exe -c "import sys; print('%d.%d.%d' % sys.version_info[:3])" 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    return ($out | Select-Object -First 1).Trim()
}

function Get-PlatformIOInfo {
    param($PythonExe)
    $candidates = @()
    $cmd = Get-Command pio.exe -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
    if ($env:USERPROFILE) { $candidates += (Join-Path $env:USERPROFILE '.platformio\penv\Scripts\pio.exe') }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) {
            $ver = & $candidate --version 2>$null
            if ($LASTEXITCODE -eq 0 -and $ver) {
                $verText = ($ver | Select-Object -First 1).Trim() -replace '^PlatformIO Core, version ', ''
                return @{ Command = $candidate; Version = $verText }
            }
        }
    }
    if ($PythonExe) {
        $ver = & $PythonExe -m platformio --version 2>$null
        if ($LASTEXITCODE -eq 0 -and $ver) {
            $verText = ($ver | Select-Object -First 1).Trim() -replace '^PlatformIO Core, version ', ''
            return @{ Command = "$PythonExe -m platformio"; Version = $verText }
        }
    }
    return $null
}

function Get-VerifiedInstaller {
    param($Url, $Destination, $Sha256, $Label)
    if (Test-Path -LiteralPath $Destination) {
        $existing = (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash
        if ($existing -eq $Sha256.ToUpper()) {
            Write-Ok "$Label sudah diunduh dan checksum cocok."
            return
        }
        Remove-Item -LiteralPath $Destination -Force
    }
    Write-Step "Mengunduh $Label..."
    Invoke-WebRequest -Uri $Url -OutFile $Destination -UseBasicParsing
    $actual = (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash
    if ($actual -ne $Sha256.ToUpper()) {
        Remove-Item -LiteralPath $Destination -Force
        throw "Checksum $Label tidak cocok. Unduhan dibatalkan."
    }
    Write-Ok "Checksum $Label cocok."
}

try {
    Write-Host ''
    Write-Step 'Memeriksa Mosquitto...'
    $mosquittoExe = Get-MosquittoExe
    $mosquittoService = Get-Service -Name 'mosquitto' -ErrorAction SilentlyContinue

    if ($mosquittoExe -and $mosquittoService) {
        Write-Ok "Mosquitto sudah terpasang: $mosquittoExe"
        Write-Ok "Service: $($mosquittoService.Status)"
    } elseif ($DryRun) {
        if (-not $mosquittoExe) { Write-Warn 'Mosquitto belum terpasang; akan diunduh dan diinstal.' }
        if (-not $mosquittoService) { Write-Warn 'Service mosquitto belum ada; akan didaftarkan.' }
    } else {
        if (-not $mosquittoExe) {
            $installer = Join-Path $env:TEMP "mosquitto-$MosquittoPin-install-windows-x64.exe"
            Get-VerifiedInstaller -Url $MosquittoInstallerUrl -Destination $installer -Sha256 $MosquittoInstallerSha256 -Label 'Mosquitto'
            Write-Step 'Memasang Mosquitto (silent)...'
            $process = Start-Process -FilePath $installer -ArgumentList '/S' -Wait -PassThru
            if ($process.ExitCode -ne 0 -and -not (Get-MosquittoExe)) {
                throw "Installer Mosquitto gagal (exit $($process.ExitCode))."
            }
            $mosquittoExe = Get-MosquittoExe
            if (-not $mosquittoExe) { throw 'Mosquitto terpasang, tetapi mosquitto.exe tidak ditemukan.' }
            Write-Ok "Mosquitto terpasang: $mosquittoExe"
        }

        $mosquittoDir = Split-Path -Parent $mosquittoExe
        $currentMosquittoDir = [Environment]::GetEnvironmentVariable('MOSQUITTO_DIR', 'Machine')
        if ($currentMosquittoDir -ne $mosquittoDir) {
            [Environment]::SetEnvironmentVariable('MOSQUITTO_DIR', $mosquittoDir, 'Machine')
            Write-Ok "MOSQUITTO_DIR diset ke $mosquittoDir"
        }
        $env:MOSQUITTO_DIR = $mosquittoDir

        if (-not (Get-Service -Name 'mosquitto' -ErrorAction SilentlyContinue)) {
            Write-Step 'Mendaftarkan Mosquitto sebagai Windows service...'
            & $mosquittoExe install
            if (-not (Get-Service -Name 'mosquitto' -ErrorAction SilentlyContinue)) {
                throw "Gagal mendaftarkan service Mosquitto (exit $LASTEXITCODE)."
            }
        }

        $service = Get-Service -Name 'mosquitto' -ErrorAction Stop
        if ($service.Status -ne 'Running') {
            Write-Step 'Menjalankan service Mosquitto...'
            Start-Service -Name 'mosquitto'
            $service.WaitForStatus('Running', [TimeSpan]::FromSeconds(15))
        }
        Write-Ok "Service Mosquitto: $((Get-Service -Name 'mosquitto').Status)"
    }

    Write-Host ''
    Write-Step 'Memeriksa Python 3...'
    $pythonExe = Get-PythonExe
    $pythonVersion = Get-PythonVersion -Exe $pythonExe
    $pythonOk = $false
    if ($pythonVersion) {
        $parts = $pythonVersion.Split('.')
        if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 10) { $pythonOk = $true }
    }

    if ($pythonOk) {
        Write-Ok "Python $pythonVersion sudah terpasang: $pythonExe"
    } elseif ($DryRun) {
        if ($pythonVersion) {
            Write-Warn "Python $pythonVersion terlalu lama; Python 3.10+ akan diinstal."
        } else {
            Write-Warn 'Python 3 belum terpasang; akan diunduh dan diinstal.'
        }
    } else {
        $installer = Join-Path $env:TEMP "python-$PythonPin-amd64.exe"
        Get-VerifiedInstaller -Url $PythonInstallerUrl -Destination $installer -Sha256 $PythonInstallerSha256 -Label 'Python'
        Write-Step 'Memasang Python 3 (silent)...'
        $installerArgs = @('/quiet', 'InstallAllUsers=1', 'PrependPath=1', 'Include_test=0', 'Include_launcher=1')
        $process = Start-Process -FilePath $installer -ArgumentList $installerArgs -Wait -PassThru
        if ($process.ExitCode -notin @(0, 3010)) {
            throw "Installer Python gagal (exit $($process.ExitCode))."
        }
        $pythonExe = Join-Path $env:ProgramFiles 'Python313\python.exe'
        if (-not (Test-Path -LiteralPath $pythonExe)) { $pythonExe = Get-PythonExe }
        $pythonVersion = Get-PythonVersion -Exe $pythonExe
        if (-not $pythonVersion) { throw 'Python terpasang, tetapi tidak bisa dijalankan.' }
        Write-Ok "Python $pythonVersion terpasang: $pythonExe"
    }

    Write-Host ''
    Write-Step 'Memeriksa PlatformIO...'
    $platformio = Get-PlatformIOInfo -PythonExe $pythonExe
    if ($platformio) {
        Write-Ok "PlatformIO $($platformio.Version) sudah terpasang."
    } elseif ($DryRun) {
        Write-Warn 'PlatformIO belum terpasang; akan diinstal lewat pip.'
    } else {
        if (-not $pythonExe) { throw 'Python tidak ditemukan; PlatformIO tidak bisa diinstal.' }
        Write-Step 'Memasang PlatformIO...'
        & $pythonExe -m pip install --upgrade platformio
        if ($LASTEXITCODE -ne 0) { throw 'pip install platformio gagal.' }
        $platformio = Get-PlatformIOInfo -PythonExe $pythonExe
        if (-not $platformio) { throw 'PlatformIO terpasang, tetapi perintahnya tidak bisa dijalankan.' }
        Write-Ok "PlatformIO $($platformio.Version) terpasang."
    }

    Write-Host ''
    if ($DryRun) {
        Write-Warn 'Dry run selesai. Tidak ada perubahan.'
        exit 0
    }

    Write-Host '========================================================' -ForegroundColor White
    Write-Host ' Prasyarat selesai.' -ForegroundColor White
    Write-Host '========================================================' -ForegroundColor White
    Write-Host ''
    Write-Host 'Langkah berikutnya:' -ForegroundColor White
    Write-Host '  1. setup_mosquitto.bat   (listener 1883 + firewall)'
    Write-Host '  2. setup_dashboard.bat   (dependensi FastAPI/uvicorn/paho)'
    Write-Host '  3. Isi firmware/zentra_demo/include/config.h, lalu flash ESP32.'
    Write-Host '  4. start_dashboard.bat'
    Write-Host ''
    Write-Host 'Catatan: jika perintah pio tidak dikenali, pakai: py -m platformio' -ForegroundColor DarkGray
    exit 0
} catch {
    Write-Host ''
    Write-Err $_.Exception.Message
    exit 1
}
