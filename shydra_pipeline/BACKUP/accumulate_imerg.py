"""
accumulate_imerg.py
====================
Mengakumulasi 48 file HDF5 (30 menit) jadi 1 hari, lalu SIMPAN PER TANGGAL
ke folder data/daily/, contoh: data/daily/2026-06-25.npy

Bedanya dengan versi lama:
- Versi lama  : selalu nulis ke satu file "daily_accumulated.npy" (ke-overwrite tiap run)
- Versi baru  : nulis ke file bertanggal, supaya bisa dipakai rolling window nanti
"""

import numpy as np
import h5py
import os
import glob
import datetime
import argparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "data", "raw")          # tempat file .HDF5 mentah
DAILY_DIR = os.path.join(BASE_DIR, "data", "daily")       # tempat hasil akumulasi harian
META_DIR = os.path.join(BASE_DIR, "data", "meta")          # tempat lats.npy / lons.npy (sekali aja)


def accumulate_one_day(date: datetime.date, raw_dir: str = None):
    """
    Akumulasi semua file HDF5 untuk SATU tanggal tertentu.
    raw_dir: folder tempat file HDF5 untuk tanggal itu disimpan
             (default: RAW_DIR/<date>/ , sesuaikan dengan struktur folder download kamu)
    """
    if raw_dir is None:
        raw_dir = os.path.join(RAW_DIR, date.strftime("%Y-%m-%d"))

    files = sorted(glob.glob(os.path.join(raw_dir, "*.HDF5")))

    if not files:
        print(f"[{date}] Tidak ada file HDF5 ditemukan di {raw_dir}")
        return None

    print(f"[{date}] Ditemukan {len(files)} file. Mulai akumulasi...")

    accumulated = None
    lats = None
    lons = None
    files_processed = 0

    for filepath in files:
        with h5py.File(filepath, "r") as f:
            precip = f["/Grid/precipitation"][0].astype(np.float32)

            if lats is None:
                lats = f["/Grid/lat"][:]
                lons = f["/Grid/lon"][:]

            # fill value -9999.9 dan nilai minus lainnya -> dianggap 0 mm (tidak hujan),
            # BUKAN NaN. Alasan: fill value paling sering muncul karena gap orbit satelit,
            # bukan hujan ekstrem yang gagal terekam. Kalau dijadikan NaN murni, satu pixel
            # NaN saja bisa merusak seluruh rolling sum 6 hari untuk pixel itu (NaN + x = NaN).
            precip = np.where(precip < 0, 0.0, precip)

            if accumulated is None:
                accumulated = np.zeros_like(precip, dtype=np.float32)

            accumulated = accumulated + precip
            files_processed += 1

    # IMERG unit mm/jam, tiap file = interval 30 menit = 0.5 jam
    accumulated = accumulated * 0.5

    # peringatan kalau file harian ini belum lengkap (bukan auto diam-diam jadi 0,
    # tapi tetap diproses dengan data yang ada -> mendukung mode update tiap 4 jam)
    if files_processed < 48:
        print(f"[{date}] Catatan: baru {files_processed}/48 file diproses "
              f"(data hari ini masih parsial, akan lebih akurat di update berikutnya)")

    # simpan metadata lat/lon sekali saja (tidak berubah antar hari)
    os.makedirs(META_DIR, exist_ok=True)
    lat_path = os.path.join(META_DIR, "lats.npy")
    lon_path = os.path.join(META_DIR, "lons.npy")
    if not os.path.exists(lat_path):
        np.save(lat_path, lats)
        np.save(lon_path, lons)

    # simpan hasil HARIAN dengan nama file bertanggal
    # CATATAN PENTING: kalau file untuk tanggal ini sudah ada (misal dari run 4 jam
    # sebelumnya), file lama akan DI-OVERWRITE dengan hasil terbaru -- ini SENGAJA,
    # bukan bug. Karena tiap run menghitung ulang dari SEMUA file HDF5 yang ada
    # di folder raw/<tanggal> saat itu (lihat glob.glob di atas), bukan menambahkan
    # ke hasil lama. Jadi tidak ada resiko dobel-hitung; hasil akhir selalu konsisten
    # dengan jumlah file yang benar-benar ada di disk saat run itu dieksekusi.
    os.makedirs(DAILY_DIR, exist_ok=True)
    out_path = os.path.join(DAILY_DIR, f"{date.isoformat()}.npy")
    if os.path.exists(out_path):
        print(f"[{date}] File daily sudah ada sebelumnya, akan di-update (overwrite) "
              f"dengan hasil akumulasi {files_processed} file terbaru.")
    np.save(out_path, accumulated)

    valid_pixels = accumulated[accumulated > 0]
    if len(valid_pixels) > 0:
        print(f"[{date}] Selesai. Max: {valid_pixels.max():.2f} mm, "
              f"Rata-rata: {valid_pixels.mean():.2f} mm")
    print(f"[{date}] Tersimpan di: {out_path}")

    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Akumulasi IMERG (mode real-time tiap 4 jam)")
    parser.add_argument(
        "--date", type=str, default=None,
        help="Tanggal target format YYYY-MM-DD. Default: HARI INI (mode real-time)."
    )
    args = parser.parse_args()

    if args.date:
        target_date = datetime.date.fromisoformat(args.date)
    else:
        target_date = datetime.date.today()

    accumulate_one_day(target_date)