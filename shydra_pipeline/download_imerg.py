"""
download_imerg.py
=================
Downloader GPM IMERG Early Run (half-hourly, V07) untuk pipeline S-Hydra.

Beda dengan versi belajar:
  - Rentang waktu OTOMATIS: dari N hari lalu sampai sekarang (default 7 hari).
  - File yang sudah ada dilewati, jadi dijalankan berulang (tiap jam / tiap hari)
    hanya mengunduh granule yang baru atau yang sebelumnya gagal.
    Run pertama = backfill (unduh semua 7 hari), run berikutnya cepat.
  - Simpan langsung ke folder realtime (sama dengan DATA_DIR di rolling_classify.py).
  - Exit code: 0 = semua lengkap, 1 = ada granule yang masih gagal
    (dipakai pipeline harian untuk tahu hasilnya).

Pemakaian:
    python download_imerg.py            # 7 hari terakhir
    python download_imerg.py --hari 2   # 2 hari terakhir

Install:
    pip install earthaccess h5py

Login: pakai ~/.netrc (machine urs.earthdata.nasa.gov), di Windows `_netrc` atau `.netrc`.

Catatan: IMERG Early Run baru tersedia beberapa jam setelah waktu observasi,
jadi granule terbaru selalu tertinggal beberapa jam dari "sekarang". Itu normal.
"""
import os
import sys
import time
import shutil
import argparse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import earthaccess

WIB = ZoneInfo("Asia/Jakarta")  # UTC+7
UTC = ZoneInfo("UTC")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Harus sama dengan DATA_DIR di rolling_classify.py
OUTPUT_DIR = os.environ.get("SHYDRA_DATA_DIR", os.path.join(BASE_DIR, "data-realtime"))
TMP_DIR = os.path.join(OUTPUT_DIR, "_tmp")

SHORT_NAME = "GPM_3IMERGHHE"   # IMERG Early Run, half-hourly
VERSION = "07"

# ======================= PENGATURAN RETRY =======================
MAX_RETRIES = 4      # percobaan per file
BASE_DELAY = 10      # detik, dobel tiap gagal
MAX_DELAY = 120
MAX_PASSES = 2       # putaran ulang untuk file yang gagal
PASS_WAIT = 60
# ================================================================


def login_earthdata():
    """Baca .netrc / _netrc sendiri (earthaccess di Windows cuma cari `_netrc`),
    lalu login lewat environment variable. Kalau tidak ketemu -> tanya manual."""
    import netrc as netrc_lib
    home = os.path.expanduser("~")
    for name in (".netrc", "_netrc"):
        path = os.path.join(home, name)
        if os.path.exists(path):
            try:
                cred = netrc_lib.netrc(path).authenticators("urs.earthdata.nasa.gov")
            except Exception as e:
                print(f"Gagal baca {path}: {e}")
                continue
            if cred:
                os.environ["EARTHDATA_USERNAME"] = cred[0]
                os.environ["EARTHDATA_PASSWORD"] = cred[2]
                auth = earthaccess.login(strategy="environment")
                if auth.authenticated:
                    print(f"Login sebagai: {cred[0]} (dari {name})")
                    return auth
    print("netrc tidak ketemu / tidak valid, login manual...")
    return earthaccess.login(strategy="interactive")


def backoff_delay(attempt):
    return min(BASE_DELAY * (2 ** (attempt - 1)), MAX_DELAY)


def is_valid_hdf5(filepath):
    try:
        import h5py
        with h5py.File(filepath, "r") as f:
            _ = f["/Grid/precipitation"]
        return True
    except Exception:
        return False


def parse_filename_to_utc(filename):
    # contoh: 3B-HHR-E.MS.MRG.3IMERG.20251128-S000000-E002959.0000.V07B.HDF5
    parts = filename.split(".")
    date_str, start_str, _end = parts[4].split("-")
    start_str = start_str.replace("S", "")
    return datetime.strptime(date_str + start_str, "%Y%m%d%H%M%S").replace(tzinfo=UTC)


def search_granules(start_utc, end_utc):
    """Cari granule di CMR (katalog NASA). Return list [(filename, waktu_wib, granule)]
    urut waktu, atau None kalau pencarian gagal total."""
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    results = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            results = earthaccess.search_data(
                short_name=SHORT_NAME,
                version=VERSION,
                temporal=(start_utc.strftime(fmt), end_utc.strftime(fmt)),
                count=-1,
            )
            break
        except Exception as e:
            if attempt == MAX_RETRIES:
                print(f"Pencarian gagal terus ({type(e).__name__}: {e}), menyerah.")
                return None
            delay = backoff_delay(attempt)
            print(f"Pencarian gagal ({type(e).__name__}), coba lagi {delay} detik...")
            time.sleep(delay)

    items = []
    for g in results:
        links = [l for l in g.data_links() if l.upper().endswith(".HDF5")]
        if not links:
            continue
        filename = os.path.basename(links[0])
        try:
            t = parse_filename_to_utc(filename)
        except Exception:
            continue
        if start_utc <= t <= end_utc:
            items.append((filename, t.astimezone(WIB), g))
    items.sort(key=lambda x: x[1])
    return items


def download_one(granule, save_path, tag):
    os.makedirs(TMP_DIR, exist_ok=True)
    for attempt in range(1, MAX_RETRIES + 1):
        reason = None
        try:
            paths = earthaccess.download(granule, TMP_DIR, show_progress=False)
            if paths:
                tmp_file = str(paths[0])
                if is_valid_hdf5(tmp_file):
                    os.replace(tmp_file, save_path)   # baru muncul di folder utama kalau valid
                    return True
                os.remove(tmp_file)
                reason = "file rusak setelah download"
            else:
                reason = "tidak ada file terunduh"
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"

        if attempt < MAX_RETRIES:
            delay = backoff_delay(attempt)
            print(f"  {tag} Percobaan {attempt}/{MAX_RETRIES} gagal ({reason}), ulang dalam {delay} detik...")
            time.sleep(delay)
        else:
            print(f"  {tag} Menyerah untuk putaran ini ({reason}).")
    return False


def run_pass(start_utc, end_utc):
    """Satu putaran: cari granule, unduh yang belum ada. Return (ok, gagal)."""
    items = search_granules(start_utc, end_utc)
    if items is None:
        return 0, 1
    print(f"Granule tersedia di NASA untuk rentang ini: {len(items)}")
    if not items:
        print("Kosong. Datanya mungkin belum tersedia.")
        return 0, 0

    # Pisahkan yang sudah ada dan yang perlu diunduh.
    # File hanya masuk folder utama setelah lolos validasi, jadi "ada" = valid.
    perlu = []
    sudah = 0
    for filename, t_wib, granule in items:
        nama_baru = f"{t_wib.strftime('%Y%m%d_%H%M')}_{filename}"
        save_path = os.path.join(OUTPUT_DIR, nama_baru)
        if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
            sudah += 1
        else:
            perlu.append((nama_baru, filename, granule, save_path))

    print(f"Sudah ada: {sudah}, perlu diunduh: {len(perlu)}")

    ok, fail = sudah, 0
    total = len(perlu)
    for i, (nama_baru, filename, granule, save_path) in enumerate(perlu, start=1):
        tag = f"[{i}/{total}]"
        if download_one(granule, save_path, tag):
            ok += 1
            print(f"  {tag} OK: {nama_baru}")
        else:
            fail += 1
            print(f"  {tag} GAGAL: {filename}")
    return ok, fail


def main():
    parser = argparse.ArgumentParser(description="Download IMERG Early Run N hari terakhir")
    parser.add_argument("--hari", type=float, default=7,
                        help="berapa hari ke belakang (default 7, minimal 6 untuk rolling 144 jam)")
    args = parser.parse_args()

    end_utc = datetime.now(UTC)
    start_utc = end_utc - timedelta(days=args.hari)
    print(f"Rentang WIB : {start_utc.astimezone(WIB):%Y-%m-%d %H:%M}  s/d  {end_utc.astimezone(WIB):%Y-%m-%d %H:%M}")
    print(f"Rentang UTC : {start_utc:%Y-%m-%d %H:%M}  s/d  {end_utc:%Y-%m-%d %H:%M}")
    print(f"Folder tujuan: {OUTPUT_DIR}")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    login_earthdata()
    print("Login Earthdata berhasil.")

    total_ok = total_fail = 0
    for putaran in range(1, MAX_PASSES + 1):
        print(f"\n===== PUTARAN {putaran}/{MAX_PASSES} =====")
        total_ok, total_fail = run_pass(start_utc, end_utc)
        print(f"Putaran {putaran}: berhasil/sudah ada = {total_ok}, gagal = {total_fail}")
        if total_fail == 0:
            break
        if putaran < MAX_PASSES:
            print(f"Tunggu {PASS_WAIT} detik lalu coba lagi...")
            time.sleep(PASS_WAIT)

    shutil.rmtree(TMP_DIR, ignore_errors=True)
    print(f"\n=== SELESAI. Berhasil/sudah ada: {total_ok}, masih gagal: {total_fail} ===")
    sys.exit(1 if total_fail else 0)


if __name__ == "__main__":
    main()