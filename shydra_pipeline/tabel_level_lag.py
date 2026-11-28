"""
tabel_level_lag.py
==================
Tabel level sistem (0-4) x lag (H0, H-1, H-2) untuk kejadian banjir BNPB di Sumatra.
Membaca arsip_historis/status_semua_YYYYMMDD.json (hasil semua_status.py).

Hanya memakai kejadian banjir yang benar-benar terjadi, jadi yang bisa dihitung
adalah TP, FN, POD, dan miss rate. FP, TN, precision, FAR, accuracy tetap
diambil dari conf_matrix.py (tabel lama).

Pemakaian:
    python tabel_level_lag.py
    python tabel_level_lag.py --mulai 2025-11-17 --akhir 2025-11-30 --bnpb "path\\file.xlsx"

Hasil di folder hasil_confusion_matrix/:
    tabel_level_lag.csv           tabel level x lag + TP/FN/POD/miss rate
    detail_event_level_lag.csv    level tiap kejadian di H0, H-1, H-2
"""
import os
import sys
import csv
import json
import argparse
import datetime
from datetime import timedelta

from conf_matrix import (baca_universe, cari_file_bnpb, baca_bnpb, cocokkan_nama,
                         buka_tulis, KABKOTA_PATH, HASIL_DIR)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(BASE_DIR, "arsip_historis")

NAMA_LEVEL = {0: "0 Aman", 1: "1 Waspada", 2: "2 Bahaya L1", 3: "3 Bahaya L2", 4: "4 Bahaya L3"}
AMBANG = ((1, ">= Waspada"), (2, ">= Bahaya L1"))

_cache = {}


def status_hari(d):
    """dict {kabkota: status} untuk tanggal d, atau None kalau file-nya tidak ada."""
    if d not in _cache:
        path = os.path.join(FOLDER, f"status_semua_{d:%Y%m%d}.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                _cache[d] = json.load(f)["status"]
        else:
            _cache[d] = None
    return _cache[d]


def persen(a, b):
    return 100 * a / b if b else float("nan")


def main():
    ap = argparse.ArgumentParser(description="Tabel level x lag untuk kejadian banjir BNPB")
    ap.add_argument("--mulai", default="2025-11-17")
    ap.add_argument("--akhir", default="2025-11-30")
    ap.add_argument("--lag", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--bnpb", default=None, help="path Excel BNPB")
    ap.add_argument("--kabkota", default=KABKOTA_PATH, help="path sumatra_kabkota.geojson")
    a = ap.parse_args()

    tgl_awal = datetime.date.fromisoformat(a.mulai)
    tgl_akhir = datetime.date.fromisoformat(a.akhir)
    lags = a.lag
    nama_lag = {lag: ("H0" if lag == 0 else f"H-{lag}") for lag in lags}

    # 1. Kejadian BNPB (banjir, Sumatra, dalam rentang) + pencocokan nama
    nama_set, by_norm, _ = baca_universe(a.kabkota)
    df = baca_bnpb(cari_file_bnpb(a.bnpb), tgl_awal, tgl_akhir)
    peta, tak_cocok = cocokkan_nama(df, nama_set, by_norm)
    if tak_cocok:
        print("\nBerhenti: masih ada nama BNPB yang tidak cocok. Isi ALIAS di conf_matrix.py.")
        return 1
    df = df[df["Kabupaten"].isin(peta)]
    events = sorted({(peta[k], t) for k, t in zip(df["Kabupaten"], df["tanggal"])},
                    key=lambda x: (x[1], x[0]))
    print(f"\nKejadian unik (kab/kota, tanggal): {len(events)}")

    # 2. Ambil level tiap kejadian di tiap lag (H-n = tanggal kejadian dikurangi n hari)
    detail, dikeluarkan = [], []
    for kab, t in events:
        lv = {}
        for lag in lags:
            st = status_hari(t - timedelta(days=lag))
            lv[lag] = None if st is None else st.get(kab)
        if any(v is None for v in lv.values()):
            dikeluarkan.append((kab, t, lv))
            continue
        detail.append((kab, t, lv))

    if dikeluarkan:
        print(f"[PERINGATAN] {len(dikeluarkan)} kejadian dikeluarkan karena data prediksi tidak lengkap "
              f"(biasanya file status_semua tanggal H-n belum ada):")
        for kab, t, lv in dikeluarkan[:10]:
            print(f"   {t} {kab}")
    n = len(detail)
    if n == 0:
        print("Tidak ada kejadian yang bisa dihitung.")
        return 1

    # 3. Tabel level x lag
    cnt = {lag: {lv: 0 for lv in NAMA_LEVEL} for lag in lags}
    for kab, t, lv in detail:
        for lag in lags:
            cnt[lag][lv[lag]] += 1

    print(f"\n===== Level sistem vs lag (N = {n} kejadian) =====")
    print(f"{'Level':<14}" + "".join(f"{nama_lag[l]:>14}" for l in lags))
    for lv, nama in NAMA_LEVEL.items():
        print(f"{nama:<14}" + "".join(f"{cnt[l][lv]:>7} ({persen(cnt[l][lv], n):4.1f}%)" for l in lags))
    print(f"{'Total':<14}" + "".join(f"{n:>14}" for _ in lags))

    # 4. TP, FN, POD, miss rate untuk tiap ambang
    hasil_ambang = {}   # {ambang: {lag: (tp, fn, pod, miss)}}
    for ambang, label in AMBANG:
        print(f"\nAmbang terdeteksi: {label}")
        hasil_ambang[ambang] = {}
        for l in lags:
            tp = sum(cnt[l][v] for v in range(ambang, 5))
            fn = n - tp
            pod = persen(tp, n)
            miss = persen(fn, n)
            hasil_ambang[ambang][l] = (tp, fn, pod, miss)
            print(f"  {nama_lag[l]:<5} TP={tp:<5} FN={fn:<5} POD={pod:5.1f}%  Miss rate={miss:5.1f}%")

    # 5. Simpan
    os.makedirs(HASIL_DIR, exist_ok=True)
    with buka_tulis(os.path.join(HASIL_DIR, "tabel_level_lag.csv")) as f:
        w = csv.writer(f)
        w.writerow(["level"] + [f"{nama_lag[l]}_jumlah" for l in lags]
                   + [f"{nama_lag[l]}_persen" for l in lags])
        for lv, nama in NAMA_LEVEL.items():
            w.writerow([nama] + [cnt[l][lv] for l in lags]
                       + [round(persen(cnt[l][lv], n), 1) for l in lags])
        w.writerow(["Total"] + [n for _ in lags] + [100.0 for _ in lags])
        w.writerow([])
        w.writerow(["ambang", "lag", "TP", "FN", "POD_persen", "miss_rate_persen"])
        for ambang, label in AMBANG:
            for l in lags:
                tp, fn, pod, miss = hasil_ambang[ambang][l]
                w.writerow([label, nama_lag[l], tp, fn, round(pod, 1), round(miss, 1)])

    with buka_tulis(os.path.join(HASIL_DIR, "detail_event_level_lag.csv")) as f:
        w = csv.writer(f)
        w.writerow(["tanggal_kejadian", "kabkota"] + [f"level_{nama_lag[l]}" for l in lags])
        for kab, t, lv in detail:
            w.writerow([f"{t:%Y-%m-%d}", kab] + [lv[l] for l in lags])

    print(f"\nHasil disimpan di: {HASIL_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())