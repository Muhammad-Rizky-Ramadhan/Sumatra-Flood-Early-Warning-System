"""
batch_historis.py
=================
Hitung ulang prediksi harian dari data HDF5 historis, untuk bahan confusion matrix.
Default mulai 15 Nov (hari sebelum periode uji 16-30 Nov), supaya conf_matrix.py bisa
menentukan apakah 16 Nov itu hari 'mulai' atau 'lanjutan' sebuah peringatan.
Memakai kode yang SAMA dengan pipeline (build_geojson + hitung_wilayah), jadi
hasilnya konsisten dengan yang tampil di web.

Untuk tiap tanggal, targetnya granule jam 23:30 WIB (jendela 24h = hampir seluruh hari itu).

Hasil (folder arsip_historis/):
    sumatra_risk_YYYYMMDD.geojson     peta pixel per hari
    hazard_regions_YYYYMMDD.json      daftar kab/kota bahaya per hari  <- bahan confusion matrix
    ringkasan_historis.csv            ringkasan jumlah kab/kota per level per hari

Pemakaian:
    python batch_historis.py
    python batch_historis.py --mulai 2025-11-15 --akhir 2025-11-30
    python batch_historis.py --folder "D:\\data\\hdf5"     # kalau HDF5 ada di folder lain
    python batch_historis.py --ulang                       # hitung ulang walau hasilnya sudah ada

Aman dijalankan berulang: hari yang hasilnya sudah ada dilewati (bisa dilanjutkan
kalau terputus di tengah).
"""
import os
import csv
import json
import argparse
import datetime
from datetime import timedelta

from rolling_classify import DATA_DIR_ARSIP, daftar_granule
from export_geojson import build_geojson
from wilayah_hazard import hitung_wilayah

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "arsip_historis")

LANGKAH = timedelta(minutes=30)
JUMLAH_SLOT = 288   # jendela 144 jam


def daftar_tanggal(mulai, akhir):
    d = mulai
    while d <= akhir:
        yield d
        d += timedelta(days=1)


def ringkas(d):
    """Hitung jumlah kab/kota per level dari isi hazard_regions."""
    cnt = {2: 0, 3: 0, 4: 0}
    for r in d["regions"]:
        cnt[r["status"]] = cnt.get(r["status"], 0) + 1
    return cnt


def main():
    parser = argparse.ArgumentParser(description="Prediksi harian historis untuk confusion matrix")
    parser.add_argument("--mulai", default="2025-11-15", help="tanggal pertama (YYYY-MM-DD)")
    parser.add_argument("--akhir", default="2025-11-30", help="tanggal terakhir (YYYY-MM-DD)")
    parser.add_argument("--folder", default=DATA_DIR_ARSIP, help="folder HDF5 historis")
    parser.add_argument("--jam", default="2330", help="jam target tiap hari, HHMM WIB (default 2330)")
    parser.add_argument("--ulang", action="store_true", help="hitung ulang walau hasil sudah ada")
    a = parser.parse_args()

    mulai = datetime.datetime.strptime(a.mulai, "%Y-%m-%d")
    akhir = datetime.datetime.strptime(a.akhir, "%Y-%m-%d")
    jam, menit = int(a.jam[:2]), int(a.jam[2:])
    tanggal = list(daftar_tanggal(mulai, akhir))

    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"Folder HDF5   : {a.folder}")
    print(f"Folder hasil  : {OUT_DIR}")
    print(f"Rentang       : {a.mulai} s/d {a.akhir} ({len(tanggal)} hari), target jam {a.jam[:2]}:{a.jam[2:]} WIB")

    # ---- Cek kelengkapan data sebelum mulai ----
    ada = {t for t, _ in daftar_granule(a.folder)}
    t_awal = tanggal[0].replace(hour=jam, minute=menit) - (JUMLAH_SLOT - 1) * LANGKAH
    t_akhir = tanggal[-1].replace(hour=jam, minute=menit)
    harus = int((t_akhir - t_awal) / LANGKAH) + 1
    punya = sum(1 for t in ada if t_awal <= t <= t_akhir)
    print(f"Data dibutuhkan: {t_awal:%Y-%m-%d %H:%M} s/d {t_akhir:%Y-%m-%d %H:%M} WIB")
    print(f"Granule tersedia: {punya} dari {harus}" +
          ("  (LENGKAP)" if punya == harus else f"  (KURANG {harus - punya})"))
    if punya == 0:
        print("Tidak ada data di rentang itu. Cek --folder.")
        return 1

    # ---- Proses tiap hari ----
    baris = []
    gagal = []
    for i, tgl in enumerate(tanggal, start=1):
        ymd = f"{tgl:%Y%m%d}"
        target = f"{ymd}_{a.jam}"
        risk_path = os.path.join(OUT_DIR, f"sumatra_risk_{ymd}.geojson")
        haz_path = os.path.join(OUT_DIR, f"hazard_regions_{ymd}.json")

        print(f"\n===== [{i}/{len(tanggal)}] {tgl:%Y-%m-%d} (target {target}) =====")

        if os.path.exists(haz_path) and not a.ulang:
            print("Sudah ada, dilewati (pakai --ulang untuk menghitung ulang).")
            with open(haz_path, "r", encoding="utf-8") as f:
                d = json.load(f)
        else:
            try:
                build_geojson(target, output_path=risk_path, data_dir=a.folder)
                d = hitung_wilayah(risk_path=risk_path, output_path=haz_path)
            except Exception as e:
                print(f"[GAGAL] {tgl:%Y-%m-%d}: {type(e).__name__}: {e}")
                gagal.append((f"{tgl:%Y-%m-%d}", f"{type(e).__name__}: {e}"))
                continue

        c = ringkas(d)
        baris.append([f"{tgl:%Y-%m-%d}", d["total"], c[2], c[3], c[4]])

    # ---- Ringkasan ----
    csv_path = os.path.join(OUT_DIR, "ringkasan_historis.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tanggal", "total_kabkota_bahaya", "level1", "level2", "level3"])
        w.writerows(baris)

    print("\n================ RINGKASAN ================")
    print(f"{'Tanggal':<12}{'Total':>7}{'L1':>6}{'L2':>6}{'L3':>6}")
    for b in baris:
        print(f"{b[0]:<12}{b[1]:>7}{b[2]:>6}{b[3]:>6}{b[4]:>6}")
    print(f"\nBerhasil: {len(baris)} hari | Gagal: {len(gagal)} hari")
    for tgl, alasan in gagal:
        print(f"  GAGAL {tgl}: {alasan}")
    print(f"Ringkasan CSV: {csv_path}")
    return 1 if gagal else 0


if __name__ == "__main__":
    raise SystemExit(main())