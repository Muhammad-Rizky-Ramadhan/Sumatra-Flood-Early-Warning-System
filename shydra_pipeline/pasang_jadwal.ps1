# pasang_jadwal.ps1
# Mendaftarkan run_pipeline.bat ke Windows Task Scheduler.
#
# Cara pakai (di PowerShell, dari folder shydra_pipeline):
#   powershell -ExecutionPolicy Bypass -File .\pasang_jadwal.ps1
#   powershell -ExecutionPolicy Bypass -File .\pasang_jadwal.ps1 -JamInterval 2   # tiap 2 jam
#
# Tidak butuh hak Administrator. Task berjalan sebagai user yang sedang login.

param(
    [int]$JamInterval = 1,
    [string]$NamaTask = "S-Hydra Pipeline"
)

$ErrorActionPreference = "Stop"

$folder = $PSScriptRoot
$bat = Join-Path $folder "run_pipeline.bat"
$py = Join-Path $folder ".venv\Scripts\python.exe"

# ---------- Pengecekan awal ----------
if (-not (Test-Path $bat)) { throw "run_pipeline.bat tidak ditemukan di $folder" }
if (-not (Test-Path $py))  { throw "Python venv tidak ditemukan: $py" }

Write-Host "Cek paket Python di .venv ..."
& $py -c "import earthaccess, h5py, numpy, xarray, shapely; print('Paket OK')"
if ($LASTEXITCODE -ne 0) {
    throw "Ada paket yang belum terpasang di .venv. Pasang dulu dengan: .\.venv\Scripts\python.exe -m pip install earthaccess h5py numpy xarray netCDF4 shapely"
}

$netrc1 = Join-Path $env:USERPROFILE ".netrc"
$netrc2 = Join-Path $env:USERPROFILE "_netrc"
if (-not ((Test-Path $netrc1) -or (Test-Path $netrc2))) {
    Write-Warning "File .netrc / _netrc tidak ditemukan di $env:USERPROFILE. Login NASA otomatis akan gagal saat dijadwalkan."
}

# ---------- Hapus task lama kalau ada ----------
if (Get-ScheduledTask -TaskName $NamaTask -ErrorAction SilentlyContinue) {
    Write-Host "Task '$NamaTask' sudah ada, diganti dengan yang baru."
    Unregister-ScheduledTask -TaskName $NamaTask -Confirm:$false
}

# ---------- Aksi: jalankan .bat lewat PowerShell tersembunyi (tanpa jendela hitam) ----------
$argumen = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -Command `"& '$bat'; exit `$LASTEXITCODE`""
$aksi = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argumen -WorkingDirectory $folder

# ---------- Pemicu: mulai menit ke-5 jam berikutnya, lalu berulang ----------
$sekarang = Get-Date
$mulai = $sekarang.Date.AddHours($sekarang.Hour + 1).AddMinutes(5)
$pemicu = New-ScheduledTaskTrigger -Once -At $mulai `
    -RepetitionInterval (New-TimeSpan -Hours $JamInterval) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

# ---------- Pengaturan ----------
#  StartWhenAvailable : kalau jadwal terlewat (PC mati/sleep), jalankan begitu PC aktif lagi
#  IgnoreNew          : kalau run sebelumnya belum selesai, run baru diabaikan
#  ExecutionTimeLimit : paksa berhenti kalau satu run melebihi 2 jam
$setelan = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable

Register-ScheduledTask -TaskName $NamaTask -Action $aksi -Trigger $pemicu -Settings $setelan | Out-Null

Write-Host ""
Write-Host "Selesai. Task '$NamaTask' terpasang."
Write-Host "  Jalan pertama : $mulai"
Write-Host "  Interval      : tiap $JamInterval jam"
Write-Host ""
Write-Host "Tes sekarang  : Start-ScheduledTask -TaskName '$NamaTask'"
Write-Host "Lihat log     : Get-Content .\logs\pipeline.log -Tail 30"
Write-Host "Status task   : Get-ScheduledTaskInfo -TaskName '$NamaTask'"
Write-Host "Hapus jadwal  : Unregister-ScheduledTask -TaskName '$NamaTask' -Confirm:`$false"