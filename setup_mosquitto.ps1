param(
    [string]$ConfigPath,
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
        Write-Err 'Jalankan setup_mosquitto.bat sebagai Administrator.'
        exit 1
    }
} else {
    Write-Host '[i] Dry run: config, firewall, dan service tidak diubah.' -ForegroundColor DarkGray
}

$candidates = @()
if ($ConfigPath) { $candidates += $ConfigPath }
if ($env:ProgramFiles) { $candidates += (Join-Path $env:ProgramFiles 'Mosquitto\mosquitto.conf') }
$pf86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
if ($pf86) { $candidates += (Join-Path $pf86 'Mosquitto\mosquitto.conf') }
$candidates += 'C:\Program Files\Mosquitto\mosquitto.conf'
$candidates += 'C:\Program Files (x86)\Mosquitto\mosquitto.conf'
$candidates = $candidates | Select-Object -Unique

$conf = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $conf) {
    Write-Err 'mosquitto.conf tidak ditemukan.'
    Write-Host '    Jalankan setup_prerequisites.bat, atau install Mosquitto dari https://mosquitto.org/download/'
    Write-Host '    Saat installer berjalan, pilih opsi pemasangan sebagai Windows service.'
    exit 1
}
Write-Ok "Config: $conf"

$service = Get-Service -Name 'mosquitto' -ErrorAction SilentlyContinue
if (-not $service) {
    Write-Err "Service 'mosquitto' tidak ditemukan."
    Write-Host '    Jalankan setup_prerequisites.bat untuk mendaftarkan service.'
    exit 1
}
Write-Ok "Service: $($service.Status)"

$lines = [System.Collections.Generic.List[string]]::new()
Get-Content -LiteralPath $conf | ForEach-Object { $lines.Add($_) }

$listenerIndexes = @()
for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^\s*listener\s+1883(\s|$)') { $listenerIndexes += $i }
}
if ($listenerIndexes.Count -gt 1) {
    Write-Err "Ada lebih dari satu baris 'listener 1883' di $conf."
    foreach ($i in $listenerIndexes) {
        Write-Host ("    baris {0}: {1}" -f ($i + 1), $lines[$i])
    }
    Write-Host '    Hapus duplikatnya, lalu jalankan ulang script ini.'
    exit 1
}

$changed = $false
$listenerIndex = -1
if ($listenerIndexes.Count -eq 0) {
    $lines.Add('')
    $lines.Add('# --- ZENTRA External Access ---')
    $lines.Add('listener 1883 0.0.0.0')
    $listenerIndex = $lines.Count - 1
    $changed = $true
    Write-Step 'Listener 1883 0.0.0.0 akan ditambahkan.'
} else {
    $listenerIndex = $listenerIndexes[0]
    if ($lines[$listenerIndex] -notmatch '^\s*listener\s+1883\s+(0\.0\.0\.0|::)\s*$') {
        $lines[$listenerIndex] = 'listener 1883 0.0.0.0'
        $changed = $true
        Write-Step 'Listener 1883 akan diubah agar bind ke 0.0.0.0.'
    } else {
        Write-Ok 'Listener 1883 sudah bind ke semua interface.'
    }
}

for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^\s*allow_anonymous\s+false\s*$') {
        $lines[$i] = 'allow_anonymous true'
        $changed = $true
    }
}

$next = $listenerIndex + 1
while ($next -lt $lines.Count -and ($lines[$next].Trim() -eq '' -or $lines[$next].Trim().StartsWith('#'))) {
    $next++
}
if ($next -ge $lines.Count -or $lines[$next] -notmatch '^\s*allow_anonymous\s+true\s*$') {
    $lines.Insert($listenerIndex + 1, 'allow_anonymous true')
    $changed = $true
    Write-Step 'allow_anonymous true akan ditambahkan setelah listener 1883.'
} else {
    Write-Ok 'allow_anonymous true sudah ada.'
}

if ($DryRun) {
    if ($changed) {
        Write-Warn 'Dry run: ada perubahan yang belum ditulis.'
    } else {
        Write-Ok 'Dry run: konfigurasi sudah sesuai.'
    }
    exit 0
}

if ($changed) {
    $backup = "$conf.zentra-backup-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
    Copy-Item -LiteralPath $conf -Destination $backup -Force
    Write-Ok "Backup: $backup"
    Set-Content -LiteralPath $conf -Value $lines -Encoding ASCII
    Write-Ok 'mosquitto.conf diperbarui.'
} else {
    Write-Ok 'mosquitto.conf sudah sesuai; tidak ada perubahan.'
}

Write-Step 'Membuka port 1883 di Windows Firewall...'
$ruleName = 'ZENTRA MQTT 1883'
& netsh advfirewall firewall delete rule name="$ruleName" | Out-Null
& netsh advfirewall firewall delete rule name="Mosquitto Broker 1883" | Out-Null
& netsh advfirewall firewall add rule name="$ruleName" dir=in action=allow protocol=TCP localport=1883 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Warn 'Gagal menambah rule firewall. Buka port TCP 1883 secara manual.'
} else {
    Write-Ok 'Firewall port 1883 terbuka.'
}

Write-Step 'Me-restart service Mosquitto...'
try {
    if ((Get-Service -Name 'mosquitto').Status -eq 'Running') {
        Stop-Service -Name 'mosquitto' -Force -ErrorAction Stop
        Start-Sleep -Seconds 2
    }
    Start-Service -Name 'mosquitto' -ErrorAction Stop
    (Get-Service -Name 'mosquitto').WaitForStatus('Running', [TimeSpan]::FromSeconds(10))
    Write-Ok 'Service Mosquitto berjalan.'
} catch {
    Write-Err "Gagal restart service: $($_.Exception.Message)"
    Write-Host "    Cek konfigurasi: $conf"
    exit 1
}

Start-Sleep -Seconds 1
$listen = Get-NetTCPConnection -LocalPort 1883 -State Listen -ErrorAction SilentlyContinue
if ($listen) {
    $addresses = ($listen | Select-Object -ExpandProperty LocalAddress -Unique) -join ', '
    Write-Ok "Port 1883 listen di: $addresses"
} else {
    Write-Warn 'Port 1883 belum listen. Cek service dan konfigurasi Mosquitto.'
}

Write-Host ''
Write-Host 'Alamat IPv4 PC ini:' -ForegroundColor White
Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    Sort-Object InterfaceAlias |
    ForEach-Object { Write-Host ("  {0,-16} {1}" -f $_.IPAddress, $_.InterfaceAlias) }

Write-Host ''
Write-Warn 'Mosquitto siap di PC ini, tetapi ESP32 belum tentu bisa menjangkaunya.'
Write-Host '    1. Dari PC: ping <IP-ESP32>.'
Write-Host '    2. Jika unreachable, hotspot HP memblokir client-to-client.'
Write-Host '       Pakai router, atau USB tethering + Windows Mobile Hotspot.'
Write-Host '    3. Isi firmware/zentra_demo/include/config.h:'
Write-Host '       ZENTRA_WIFI_SSID, ZENTRA_WIFI_PASS, ZENTRA_MQTT_HOST=<IP PC di atas>.'
Write-Host ''
Write-Warn 'allow_anonymous true + port 1883 terbuka hanya untuk demo.'

exit 0
