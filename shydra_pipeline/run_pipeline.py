"""
run_pipeline.py
===============
"Dirigen" pipeline S-Hydra. Satu perintah menjalankan semuanya:

    1. kunci proses        (cegah dua pipeline jalan bersamaan)
    2. download_imerg.py   (incremental: hanya granule baru)
    3. cek ada data baru?  (kalau tidak ada, selesai tanpa kerja berat)
    4. export_geojson      -> file SEMENTARA
    5. wilayah_hazard      -> file SEMENTARA
    6. validasi hasil
    7. simpan snapshot harian ke folder arsip
    8. ganti file yang tayang di web (rename atomic)
    9. cleaner: hapus granule realtime yang lebih tua dari 10 hari
       (hanya jalan kalau tahap sebelumnya sukses)

Kalau tahap 4-6 gagal, file yang tayang di web TIDAK disentuh.

Pemakaian:
    python run_pipeline.py                    # normal (dipakai Task Scheduler)
    python run_pipeline.py --paksa            # proses ulang walau tidak ada data baru
    python run_pipeline.py --tanpa-download   # lewati download (buat tes)

Exit code: 0 = sukses / tidak ada data baru, 1 = gagal.
Log: logs/pipeline.log
"""
import os
import sys
import json
import time
import shutil
import logging
import argparse
import datetime
import subprocess
from logging.handlers import RotatingFileHandler

from rolling_classify import DATA_DIR, cari_target_terbaru
from export_geojson import build_geojson, OUTPUT_PATH as RISK_PATH
from wilayah_hazard import hitung_wilayah, OUTPUT_PATH as HAZARD_PATH
from cleaner import bersihkan_data_lama, HARI_SIMPAN

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
ARSIP_DIR = os.path.join(BASE_DIR, "arsip")          # snapshot harian (JANGAN dihapus cleaner)
LOCK_PATH = os.path.join(BASE_DIR, "pipeline.lock")
DOWNLOAD_SCRIPT = os.path.join(BASE_DIR, "download_imerg.py")

# Lock yang lebih tua dari ini dianggap sisa proses yang mati mendadak
LOCK_STALE_JAM = 3

# File sementara: harus satu folder dengan tujuan supaya os.replace benar-benar atomic
RISK_TMP = RISK_PATH + ".tmp"
HAZARD_TMP = HAZARD_PATH + ".tmp"

logger = logging.getLogger("shydra")


# =========================
# LOGGING
# =========================
class _KeLog:
    """Arahkan print() dari script lain (export_geojson dll) ke logger."""

    def __init__(self, log):
        self.log = log
        self.buf = ""

    def write(self, s):
        self.buf += s
        while "\n" in self.buf:
            baris, self.buf = self.buf.split("\n", 1)
            if baris.strip():
                self.log.info(baris.rstrip())

    def flush(self):
        if self.buf.strip():
            self.log.info(self.buf.rstrip())
        self.buf = ""


def siapkan_logging():
    os.makedirs(LOG_DIR, exist_ok=True)
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = RotatingFileHandler(os.path.join(LOG_DIR, "pipeline.log"),
                             maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)   # stdout ASLI (sebelum diganti _KeLog)
    ch.setFormatter(fmt)
    logger.addHandler(ch)


# =========================
# LOCK
# =========================
def ambil_lock():
    if os.path.exists(LOCK_PATH):
        umur = time.time() - os.path.getmtime(LOCK_PATH)
        if umur < LOCK_STALE_JAM * 3600:
            return False
        logger.warning("Lock berumur %.1f jam dianggap sisa proses mati, dihapus.", umur / 3600)
        os.remove(LOCK_PATH)
    try:
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    return True


def lepas_lock():
    try:
        os.remove(LOCK_PATH)
    except FileNotFoundError:
        pass


# =========================
# TAHAP-TAHAP
# =========================
def jalankan_download():
    """Jalankan download_imerg.py, tampilkan outputnya ke log. Return exit code-nya."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(
        [sys.executable, DOWNLOAD_SCRIPT],
        cwd=BASE_DIR, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    for baris in proc.stdout:
        if baris.strip():
            logger.info("[download] %s", baris.rstrip())
    return proc.wait()


def baca_ref_tayang():
    """reference_datetime dari GeoJSON yang sedang tayang di web (None kalau belum ada)."""
    try:
        with open(RISK_PATH, "r", encoding="utf-8") as f:
            return json.load(f).get("metadata", {}).get("reference_datetime")
    except (FileNotFoundError, ValueError):
        return None


def validasi_risk(path, target_iso):
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    n = len(d.get("features", []))
    ref = d.get("metadata", {}).get("reference_datetime")
    if n == 0:
        raise ValueError("GeoJSON risiko kosong (0 fitur).")
    if ref != target_iso:
        raise ValueError(f"reference_datetime GeoJSON ({ref}) tidak sama dengan target ({target_iso}).")
    logger.info("Validasi GeoJSON OK: %d fitur, acuan %s", n, ref)


def validasi_hazard(path, target_iso):
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if "regions" not in d or "total" not in d:
        raise ValueError("hazard_regions tidak lengkap (kunci 'regions'/'total' hilang).")
    if d.get("reference_datetime") != target_iso:
        raise ValueError("reference_datetime hazard_regions tidak sama dengan target.")
    logger.info("Validasi hazard_regions OK: %d kab/kota", d["total"])


def simpan_snapshot(hazard_tmp, ref_date):
    """Salin hazard_regions ke arsip, satu file per tanggal (ditimpa run berikutnya di hari yang sama)."""
    os.makedirs(ARSIP_DIR, exist_ok=True)
    tujuan = os.path.join(ARSIP_DIR, f"hazard_regions_{ref_date.replace('-', '')}.json")
    shutil.copyfile(hazard_tmp, tujuan)
    logger.info("Snapshot arsip: %s", tujuan)


def ganti_file(tmp, tujuan, coba=5):
    """Ganti file tayang dengan file sementara (atomic). Ulangi kalau Windows sedang mengunci file."""
    for i in range(1, coba + 1):
        try:
            os.replace(tmp, tujuan)
            return
        except PermissionError:
            if i == coba:
                raise
            time.sleep(1)


def bersihkan_tmp():
    for p in (RISK_TMP, HAZARD_TMP):
        try:
            os.remove(p)
        except FileNotFoundError:
            pass


def jalankan_cleaner():
    """Hapus granule realtime > HARI_SIMPAN hari. Kegagalan cleaner tidak menggagalkan pipeline
    (hasil sudah tayang di web), cukup dicatat sebagai peringatan."""
    try:
        bersihkan_data_lama(DATA_DIR, hari=HARI_SIMPAN, hapus=True)
    except Exception:
        logger.exception("Cleaner gagal (tidak memengaruhi hasil pipeline).")


# =========================
# ALUR UTAMA
# =========================
def jalankan(args):
    mulai = time.time()
    logger.info("=== PIPELINE MULAI ===")

    # 1. Download (tidak fatal: download incremental, dan tahap berikutnya
    #    akan berhenti sendiri kalau memang tidak ada data baru)
    if args.tanpa_download:
        logger.info("Download dilewati (--tanpa-download).")
    else:
        kode = jalankan_download()
        if kode != 0:
            logger.warning("Download selesai dengan kode %s (ada granule gagal / error jaringan). "
                           "Lanjut dengan data yang sudah ada.", kode)

    # 2. Ada data baru?
    target = cari_target_terbaru(DATA_DIR)
    target_iso = datetime.datetime.strptime(target, "%Y%m%d_%H%M").isoformat()
    tayang = baca_ref_tayang()
    logger.info("Granule terbaru: %s | yang tayang di web: %s", target_iso, tayang)

    if tayang == target_iso and not args.paksa:
        logger.info("Tidak ada data baru.")
        jalankan_cleaner()
        logger.info("Selesai (%.0f detik).", time.time() - mulai)
        return 0

    # 3. Export + wilayah ke file SEMENTARA
    bersihkan_tmp()
    build_geojson(target, output_path=RISK_TMP, data_dir=DATA_DIR)
    validasi_risk(RISK_TMP, target_iso)

    hitung_wilayah(risk_path=RISK_TMP, output_path=HAZARD_TMP)
    validasi_hazard(HAZARD_TMP, target_iso)

    # 4. Snapshot arsip (kegagalan di sini tidak boleh menahan publikasi)
    try:
        simpan_snapshot(HAZARD_TMP, target_iso[:10])
    except Exception:
        logger.exception("Snapshot arsip gagal (publikasi tetap dilanjutkan).")

    # 5. Publikasi: ganti file yang tayang
    ganti_file(RISK_TMP, RISK_PATH)
    ganti_file(HAZARD_TMP, HAZARD_PATH)
    logger.info("File web diperbarui ke data %s.", target_iso)

    # 6. Bersihkan data lama (hanya sampai sini kalau semua tahap di atas sukses)
    jalankan_cleaner()

    logger.info("=== PIPELINE SELESAI (%.0f detik) ===", time.time() - mulai)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Pipeline harian S-Hydra")
    parser.add_argument("--paksa", action="store_true", help="proses ulang walau tidak ada data baru")
    parser.add_argument("--tanpa-download", action="store_true", help="lewati download (untuk tes)")
    args = parser.parse_args()

    siapkan_logging()

    if not ambil_lock():
        logger.warning("Pipeline lain masih berjalan (%s ada). Keluar.", LOCK_PATH)
        return 0

    stdout_asli = sys.stdout
    sys.stdout = _KeLog(logger)
    try:
        return jalankan(args)
    except Exception:
        logger.exception("PIPELINE GAGAL. File di web tidak diubah.")
        return 1
    finally:
        sys.stdout.flush()
        sys.stdout = stdout_asli
        bersihkan_tmp()
        lepas_lock()


if __name__ == "__main__":
    sys.exit(main())