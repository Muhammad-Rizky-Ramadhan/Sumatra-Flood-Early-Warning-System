"""
run_daily_pipeline.py
======================
Satu pintu masuk untuk dijalankan oleh scheduler (cron / Task Scheduler) SETIAP HARI.
Urutan: download -> akumulasi harian -> rolling classify -> export GeoJSON.

Cara pakai manual (testing):
    python run_daily_pipeline.py
    python run_daily_pipeline.py --date 2026-06-20

Cara pakai otomatis: lihat instruksi cron/Task Scheduler di bawah file ini.
"""

import datetime
import argparse
import logging
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from BACKUP.download_imerg import download_imerg_halfhourly, get_credentials
from BACKUP.accumulate_imerg import accumulate_one_day
from export_geojson import build_geojson
from BACKUP.cleanup import run_cleanup

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(LOG_DIR, "pipeline.log")),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("shydra_pipeline")


def run_pipeline(target_date: datetime.date):
    log.info(f"===== Mulai pipeline untuk tanggal: {target_date} =====")

    # Cleanup SELALU dijalankan di akhir lewat finally, terlepas dari apakah
    # langkah download/akumulasi/export di bawah berhasil atau gagal --
    # cleanup itu independen dari hasil pemrosesan hari ini, jadi tidak
    # boleh ikut ter-skip kalau, misalnya, data hari ini belum tersedia
    # di NASA (kasus umum kalau pipeline dijalankan terlalu pagi).
    try:
        return _run_pipeline_steps(target_date)
    finally:
        try:
            run_cleanup()
        except Exception as e:
            log.warning(f"Cleanup error (tidak fatal): {e}")


def _run_pipeline_steps(target_date: datetime.date):
    username, password = get_credentials()

    # --- Step 0: Cek ulang KEMARIN dulu (reconcile granule yang "ngaret") ---
    # Karena cek tiap 1 jam, ada kemungkinan kemarin masih ada granule yang
    # belum terbit waktu kita cek terakhir, tapi sudah terbit sekarang.
    # Ini cuma 1 request directory listing tambahan (murah), lalu download
    # file yang memang baru muncul -- file yang sudah ada otomatis di-skip
    # (lihat download_imerg.py baris pengecekan os.path.exists).
    yesterday = target_date - datetime.timedelta(days=1)
    try:
        log.info(f"Cek ulang granule yang mungkin baru terbit untuk {yesterday}...")
        ok_yesterday = download_imerg_halfhourly(yesterday, username, password)
        if ok_yesterday:
            # kalau ada file baru yang ketangkep, re-akumulasi hari itu juga
            # supaya data/daily/<kemarin>.npy ikut ter-update
            accumulate_one_day(yesterday)
    except Exception as e:
        log.warning(f"Cek ulang {yesterday} gagal (tidak fatal, lanjut ke hari ini): {e}")

    # Jeda sebelum lanjut ke tanggal target -- mencegah dua batch download
    # besar (H-1 lalu hari ini, total bisa sampai ~96 request file) menumpuk
    # jadi request beruntun yang terlalu padat ke server NASA dalam waktu
    # singkat (terbukti memicu ConnectionResetError / TooManyRedirects).
    time.sleep(5)

    # --- Step 1: Download HARI INI ---
    try:
        ok = download_imerg_halfhourly(target_date, username, password)
        if not ok:
            log.warning(f"Download tidak lengkap untuk {target_date}, lanjut tetap dicoba diproses.")
    except Exception as e:
        log.error(f"Download gagal total: {e}")
        return False

    # --- Step 2: Akumulasi harian ---
    try:
        result = accumulate_one_day(target_date)
        if result is None:
            log.error(f"Akumulasi gagal untuk {target_date} (tidak ada file HDF5 valid).")
            return False
    except Exception as e:
        log.error(f"Akumulasi error: {e}")
        return False

    # --- Step 3 & 4: Rolling classify + export GeoJSON ---
    try:
        build_geojson(target_date)
    except Exception as e:
        log.error(f"Export GeoJSON error: {e}")
        return False

    log.info(f"===== Pipeline SELESAI untuk tanggal: {target_date} =====\n")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Jalankan pipeline tiap 4 jam untuk S-Hydra")
    parser.add_argument("--date", type=str, default=None, help="Format YYYY-MM-DD, default: HARI INI (bukan H-1, karena update real-time tiap 4 jam)")
    args = parser.parse_args()

    if args.date:
        target_date = datetime.date.fromisoformat(args.date)
    else:
        # Mode real-time: proses HARI INI (waktu lokal) dengan file yang sudah ada
        # sejauh ini. Data akan parsial di awal hari dan makin lengkap tiap 4 jam.
        target_date = datetime.date.today()

    success = run_pipeline(target_date)
    sys.exit(0 if success else 1)


# =====================================================================
# CARA SETUP SCHEDULER OTOMATIS TIAP 1 JAM
# =====================================================================
#
# Kenapa 1 jam, padahal target latensi IMERG Early Run cuma 4 jam?
# Karena 4 jam itu TARGET RATA-RATA, bukan garansi pasti -- pada praktiknya
# beberapa granule bisa terbit lebih cepat atau lebih lambat dari target
# (sudah dibuktikan: tanggal 24 Juni cuma 44/48 file, 4 granule terakhir
# menyusul belakangan). Cek tiap 1 jam membuat granule yang "ngaret" itu
# tetap bisa langsung tertangkap begitu muncul, tanpa nunggu siklus 4 jam
# berikutnya -- penting untuk web yang sudah di-hosting dan diakses publik,
# supaya keterlambatan tampilan ke user diminimalkan.
#
# Soal rate limit: server GES DISC NASA punya kapasitas hingga puluhan/
# ratusan request per DETIK per IP (jauh di atas kebutuhan kita yang cuma
# request per jam), jadi cek tiap 1 jam aman dari sisi rate limit.
#
# PENTING soal zona waktu: server NASA merilis data berbasis UTC, bukan
# WIB (WIB = UTC+7). Karena kita cek tiap 1 jam (bukan kelipatan 4 jam),
# masalah "selaras jam rilis" jadi otomatis tidak relevan lagi -- toh tiap
# jam kita cek, jadi paling lambat 1 jam setelah file baru terbit di NASA,
# kita sudah menangkapnya. Tidak perlu hitung-hitungan jam UTC vs WIB lagi.
#
# Tanggal yang diproses tetap pakai datetime.date.today() versi LOKAL (WIB),
# sesuai keputusan sebelumnya -- ini tidak berubah.
#
# OPSI A — Linux/Mac (cron):
#   1. crontab -e
#   2. Tambahkan baris ini (jalan tiap jam, di menit ke-0):
#
#      0 * * * * /usr/bin/python3 /path/ke/shydra_pipeline/run_daily_pipeline.py >> /path/ke/logs/cron.log 2>&1
#
#   3. Simpan. "0 * * * *" artinya "tiap jam, pas menit ke-0" (01:00, 02:00, dst).
#
# OPSI B — Windows (Task Scheduler):
#   1. Buka "Task Scheduler" -> Create Task
#   2. Tab "Triggers" -> New -> Daily, Start time 00:00
#      -> centang "Repeat task every: 1 hour" -> "for a duration of: 1 day"
#   3. Tab "Actions" -> Start a program
#        Program/script : C:\path\ke\python.exe
#        Add arguments  : C:\path\ke\shydra_pipeline\run_daily_pipeline.py
#        Start in       : C:\path\ke\shydra_pipeline\
#   4. Selesai. Cek "Last Run Result" untuk lihat sukses/gagal di tiap run.
#
# OPSI C — Hosting di server/VPS (untuk production, lebih disarankan
# daripada Task Scheduler Windows kalau web sudah live):
#   - Pakai cron Linux di VPS (Opsi A), bukan program yang selalu nyala.
#     Cron lebih ringan, tidak makan resource saat idle, dan otomatis
#     pulih sendiri kalau server sempat restart.
#
# CATATAN UNTUK SKRIPSI: karena GeoJSON diupdate tiap 1 jam dengan data
# yang masih berjalan, nilai akumulasi "hari ini" yang tampil di web
# bersifat PROVISIONAL dan membesar progresif sepanjang hari -- baru
# benar-benar final mendekati tengah malam. Frekuensi cek 1 jam dipilih
# untuk meminimalkan keterlambatan tampilan data ke pengguna publik,
# dengan trade-off jumlah request yang lebih banyak ke server NASA
# (24 request/hari, masih jauh di bawah kapasitas rate limit NASA).
# =====================================================================