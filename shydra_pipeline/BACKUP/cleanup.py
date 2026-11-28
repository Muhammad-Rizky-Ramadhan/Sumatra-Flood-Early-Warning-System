"""
cleanup.py
==========
Membersihkan data lama secara otomatis supaya storage tidak penuh.

Kebijakan retensi:
- data/raw/<tanggal>/   : dihapus setelah 10 hari, TAPI HANYA JIKA sudah
                          lengkap 48 file. Folder yang belum lengkap tidak
                          akan dihapus berapa pun umurnya -- ini melindungi
                          dari granule IMERG yang terbit lebih lambat dari
                          perkiraan (sudah teramati di data nyata: ada
                          granule yang baru lengkap setelah lebih dari
                          1 hari). 10 hari dipilih sebagai margin yang lebih
                          longgar dibanding 7 hari, dikombinasikan dengan
                          pengecekan kelengkapan sebagai lapis pengaman kedua.
- data/daily/<tgl>.npy  : dihapus setelah 144 hari (jauh lebih panjang dari
                          window rolling 6 hari/144 jam), karena ukurannya kecil
                          (~25 MB/hari) dan berharga sebagai arsip historis
                          untuk analisis/lampiran skripsi.
- sumatra_risk.geojson  : TIDAK dibersihkan di sini -- file ini selalu ditimpa
                          (overwrite) oleh export_geojson.py, jadi tidak pernah
                          menumpuk dengan sendirinya.

Cara pakai manual:
    python cleanup.py                  -> jalankan dengan retensi default
    python cleanup.py --dry-run        -> tampilkan apa yang AKAN dihapus, tanpa menghapus
    python cleanup.py --raw-days 7 --daily-days 144  -> kustomisasi retensi
"""

import os
import shutil
import datetime
import argparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "data", "raw")
DAILY_DIR = os.path.join(BASE_DIR, "data", "daily")

DEFAULT_RAW_RETENTION_DAYS = 10
DEFAULT_DAILY_RETENTION_DAYS = 144


def _parse_date_from_name(name: str):
    """Folder/file raw dan daily dinamai persis YYYY-MM-DD (plus ekstensi untuk daily)."""
    try:
        date_str = name.replace(".npy", "")
        return datetime.date.fromisoformat(date_str)
    except ValueError:
        return None


EXPECTED_FILES_PER_DAY = 48


def cleanup_raw(retention_days: int, dry_run: bool = False, today: datetime.date = None):
    """
    Hapus folder data/raw/<tanggal>/ yang lebih tua dari retention_days.

    PENGAMAN TAMBAHAN: folder yang belum lengkap (jumlah file < 48) TIDAK
    akan dihapus, berapa pun umurnya -- ini melindungi dari kasus granule
    IMERG yang terbit lebih lambat dari perkiraan (sudah teramati: ada
    granule yang baru lengkap lebih dari 1 hari setelah tanggalnya berlalu).
    Folder yang tidak lengkap akan terus dicoba dilengkapi setiap kali
    pipeline jalan (lewat mekanisme cek ulang H-1), dan baru dihapus
    setelah benar-benar lengkap 48 file DAN sudah lewat retention_days.
    """
    if today is None:
        today = datetime.date.today()
    cutoff = today - datetime.timedelta(days=retention_days)

    if not os.path.isdir(RAW_DIR):
        return []

    removed = []
    for name in sorted(os.listdir(RAW_DIR)):
        folder_path = os.path.join(RAW_DIR, name)
        if not os.path.isdir(folder_path):
            continue

        folder_date = _parse_date_from_name(name)
        if folder_date is None:
            print(f"  [raw] Lewati folder dengan nama tidak dikenali: {name}")
            continue

        if folder_date >= cutoff:
            continue

        file_count = sum(
            1 for f in os.listdir(folder_path)
            if os.path.isfile(os.path.join(folder_path, f)) and f.endswith(".HDF5")
        )
        if file_count < EXPECTED_FILES_PER_DAY:
            print(f"  [raw] DILEWATI (belum lengkap, {file_count}/{EXPECTED_FILES_PER_DAY} file): {name} "
                  f"-- tidak dihapus walau sudah lewat {retention_days} hari, demi keamanan data")
            continue

        if folder_date < cutoff:
            size_mb = sum(
                os.path.getsize(os.path.join(folder_path, f))
                for f in os.listdir(folder_path)
                if os.path.isfile(os.path.join(folder_path, f))
            ) / (1024 * 1024)

            if dry_run:
                print(f"  [raw] AKAN DIHAPUS: {name} ({size_mb:.1f} MB) -- lebih tua dari {retention_days} hari")
            else:
                shutil.rmtree(folder_path)
                print(f"  [raw] Dihapus: {name} ({size_mb:.1f} MB)")
            removed.append(name)

    return removed


def cleanup_daily(retention_days: int, dry_run: bool = False, today: datetime.date = None):
    """Hapus file data/daily/<tanggal>.npy yang lebih tua dari retention_days."""
    if today is None:
        today = datetime.date.today()
    cutoff = today - datetime.timedelta(days=retention_days)

    if not os.path.isdir(DAILY_DIR):
        return []

    removed = []
    for name in sorted(os.listdir(DAILY_DIR)):
        if not name.endswith(".npy"):
            continue

        file_path = os.path.join(DAILY_DIR, name)
        file_date = _parse_date_from_name(name)
        if file_date is None:
            print(f"  [daily] Lewati file dengan nama tidak dikenali: {name}")
            continue

        if file_date < cutoff:
            size_mb = os.path.getsize(file_path) / (1024 * 1024)
            if dry_run:
                print(f"  [daily] AKAN DIHAPUS: {name} ({size_mb:.1f} MB) -- lebih tua dari {retention_days} hari")
            else:
                os.remove(file_path)
                print(f"  [daily] Dihapus: {name} ({size_mb:.1f} MB)")
            removed.append(name)

    return removed


def run_cleanup(raw_retention_days: int = DEFAULT_RAW_RETENTION_DAYS,
                 daily_retention_days: int = DEFAULT_DAILY_RETENTION_DAYS,
                 dry_run: bool = False):
    print(f"Cleanup data/raw/ (retensi {raw_retention_days} hari)...")
    raw_removed = cleanup_raw(raw_retention_days, dry_run=dry_run)

    print(f"Cleanup data/daily/ (retensi {daily_retention_days} hari)...")
    daily_removed = cleanup_daily(daily_retention_days, dry_run=dry_run)

    total = len(raw_removed) + len(daily_removed)
    if total == 0:
        print("Tidak ada data yang perlu dibersihkan saat ini.")
    else:
        verb = "akan dihapus" if dry_run else "dihapus"
        print(f"Total: {len(raw_removed)} folder raw, {len(daily_removed)} file daily {verb}.")

    return raw_removed, daily_removed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bersihkan data lama sesuai kebijakan retensi")
    parser.add_argument("--raw-days", type=int, default=DEFAULT_RAW_RETENTION_DAYS,
                         help=f"Retensi data/raw/ dalam hari (default: {DEFAULT_RAW_RETENTION_DAYS})")
    parser.add_argument("--daily-days", type=int, default=DEFAULT_DAILY_RETENTION_DAYS,
                         help=f"Retensi data/daily/ dalam hari (default: {DEFAULT_DAILY_RETENTION_DAYS})")
    parser.add_argument("--dry-run", action="store_true",
                         help="Tampilkan apa yang akan dihapus tanpa benar-benar menghapus")
    args = parser.parse_args()

    run_cleanup(args.raw_days, args.daily_days, dry_run=args.dry_run)