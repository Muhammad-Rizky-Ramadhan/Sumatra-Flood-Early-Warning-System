"""
conf_matrix.py
==============
Uji confusion matrix: prediksi S-Hydra (hasil batch_historis.py) vs kejadian banjir BNPB.

Satuan uji   : kab/kota x hari  (154 kab/kota Sumatra x hari yang dievaluasi)
Prediksi (+) : kab/kota ada di hazard_regions_YYYYMMDD.json (status Bahaya L1 ke atas)
Observasi (+): ada kejadian BANJIR BNPB di kab/kota itu pada hari yang dibandingkan
Lag          : prediksi hari D dibandingkan dengan kejadian hari D + lag
    mode "exact"  : kejadian PERSIS pada hari D + lag
    mode "window" : ada kejadian di salah satu hari D .. D + lag
Hari D yang dievaluasi hanya yang D + lag masih di dalam periode uji (supaya adil).

Tahapan:
    1) python conf_matrix.py --cek-nama
         -> hanya mencocokkan nama kab/kota BNPB dengan GeoJSON (belum butuh prediksi)
    2) python batch_historis.py          (hasilnya masuk arsip_historis/)
    3) python conf_matrix.py
         -> confusion matrix + metrik per lag

Hasil di folder hasil_confusion_matrix/:
    confusion_matrix_per_lag.csv   TP, FP, FN, TN dan metrik tiap lag & mode
    detail_tp_fp_fn.csv            daftar TP/FP/FN per kab/kota per hari (TN tidak ditulis)
"""
import os
import re
import sys
import csv
import glob
import json
import difflib
import argparse
import datetime
from datetime import timedelta

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ARSIP_HIST = os.path.join(BASE_DIR, "arsip_historis")
HASIL_DIR = os.path.join(BASE_DIR, "hasil_confusion_matrix")

LARAVEL_DIR = os.environ.get("SHYDRA_LARAVEL_DIR",
                             os.path.join(os.path.dirname(BASE_DIR), "s-hydra"))
KABKOTA_PATH = os.path.join(LARAVEL_DIR, "public", "data", "sumatra_kabkota.geojson")
FIELD_KABKOTA = "kab_kota"
FIELD_PROVINSI = "provinsi"

STATUS_POSITIF_MIN = 2   # Bahaya L1 ke atas

# Koreksi manual nama BNPB -> nama di GeoJSON (isi kalau ada yang tidak cocok otomatis).
# Contoh: "Kota Padang Sidempuan": "Kota Padangsidimpuan"
ALIAS = {
}

# Provinsi Sumatra (sudah dinormalisasi: huruf kecil, tanpa spasi/tanda baca)
PROV_SUMATRA = {"aceh", "sumaterautara", "sumaterabarat", "riau", "kepulauanriau", "jambi",
                "sumateraselatan", "kepulauanbangkabelitung", "bangkabelitung",
                "bengkulu", "lampung"}


# =========================
# NORMALISASI NAMA
# =========================
def norm(s):
    """huruf kecil, buang awalan Kab./Kabupaten, buang spasi & tanda baca ('Kota' tetap dipertahankan)."""
    s = str(s).lower().strip()
    s = re.sub(r"\b(kabupaten|kab\.?)\s+", "", s)
    s = s.replace("kota administrasi", "kota")
    return re.sub(r"[^a-z0-9]", "", s)


# =========================
# BACA DATA
# =========================
def baca_universe(path):
    """Daftar 154 kab/kota dari GeoJSON. Return (set_nama, dict norm->nama, dict nama->provinsi)."""
    with open(path, "r", encoding="utf-8") as f:
        gj = json.load(f)
    nama_set, by_norm, prov_of = set(), {}, {}
    for ft in gj["features"]:
        p = ft["properties"]
        nama = p[FIELD_KABKOTA]
        nama_set.add(nama)
        prov_of[nama] = p.get(FIELD_PROVINSI)
        k = norm(nama)
        if k in by_norm and by_norm[k] != nama:
            print(f"[PERINGATAN] Dua nama kab/kota jadi kembar setelah normalisasi: "
                  f"'{by_norm[k]}' dan '{nama}'")
        by_norm[k] = nama
    return nama_set, by_norm, prov_of


def cari_file_bnpb(arg):
    if arg:
        return arg
    kandidat = sorted(glob.glob(os.path.join(BASE_DIR, "Data_Bencana*.xlsx")))
    if kandidat:
        return kandidat[0]
    raise SystemExit("File BNPB tidak ketemu. Taruh di folder ini atau pakai --bnpb \"path\\file.xlsx\"")


def baca_bnpb(path, tgl_awal, tgl_akhir_obs):
    """Baca Excel BNPB, saring: banjir, provinsi Sumatra, dalam rentang tanggal."""
    df = pd.read_excel(path, header=1)   # baris 1 = judul "Data Bencana", baris 2 = header kolom
    df["tanggal"] = pd.to_datetime(df["Tanggal Kejadian"]).dt.date
    total = len(df)

    df = df[df["Kejadian"].astype(str).str.contains("BANJIR", case=False, na=False)]
    df = df[df["Provinsi"].map(lambda p: norm(p) in PROV_SUMATRA)]
    n_sumatra = len(df)
    df = df[(df["tanggal"] >= tgl_awal) & (df["tanggal"] <= tgl_akhir_obs)]
    print(f"BNPB: {total} baris total -> {n_sumatra} banjir di Sumatra -> "
          f"{len(df)} dalam {tgl_awal} s/d {tgl_akhir_obs}")
    return df


def cocokkan_nama(df, nama_set, by_norm):
    """Petakan nama kabupaten BNPB ke nama GeoJSON. Return (dict bnpb->geojson, daftar tak cocok)."""
    peta, tak_cocok, fuzzy = {}, [], []
    for nama in sorted(df["Kabupaten"].dropna().unique()):
        if nama in ALIAS:
            tujuan = ALIAS[nama]
            if tujuan in nama_set:
                peta[nama] = tujuan
                continue
        k = norm(nama)
        if k in by_norm:
            peta[nama] = by_norm[k]
            continue
        cand = difflib.get_close_matches(k, list(by_norm), n=1, cutoff=0.88)
        if cand:
            peta[nama] = by_norm[cand[0]]
            fuzzy.append((nama, by_norm[cand[0]]))
            continue
        saran = [by_norm[c] for c in difflib.get_close_matches(k, list(by_norm), n=3, cutoff=0.6)]
        tak_cocok.append((nama, saran))

    print(f"\nNama kab/kota BNPB: {len(peta) + len(tak_cocok)} unik | cocok: {len(peta)} | TIDAK cocok: {len(tak_cocok)}")
    if fuzzy:
        print("Cocok secara perkiraan (PERIKSA, betul atau tidak):")
        for a, b in fuzzy:
            print(f"   BNPB '{a}'  ->  GeoJSON '{b}'")
    if tak_cocok:
        print("TIDAK cocok (isi ALIAS di atas file ini):")
        for nama, saran in tak_cocok:
            print(f"   BNPB '{nama}'   saran: {saran if saran else '(tidak ada yang mirip)'}")
    return peta, tak_cocok


def baca_prediksi(folder, tanggal):
    """Return dict {(tanggal, kabkota): status} untuk kab/kota yang diprediksi positif."""
    pred, hilang = {}, []
    for d in tanggal:
        path = os.path.join(folder, f"hazard_regions_{d:%Y%m%d}.json")
        if not os.path.exists(path):
            hilang.append(d)
            continue
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for r in data["regions"]:
            if r["status"] >= STATUS_POSITIF_MIN:
                pred[(d, r["kabkota"])] = r["status"]
    return pred, hilang


# =========================
# HITUNG
# =========================
def bagi(a, b):
    return a / b if b else float("nan")


def metrik(tp, fp, fn, tn):
    pod = bagi(tp, tp + fn)
    prec = bagi(tp, tp + fp)
    f1 = bagi(2 * prec * pod, prec + pod) if (tp + fp and tp + fn and (prec + pod)) else float("nan")
    return {
        "POD_recall": pod,
        "precision": prec,
        "FAR": bagi(fp, tp + fp),
        "F1": f1,
        "CSI": bagi(tp, tp + fp + fn),
        "accuracy": bagi(tp + tn, tp + fp + fn + tn),
        "POFD": bagi(fp, fp + tn),
    }


def hitung(tanggal, universe, prov_of, pred, events, lag, mode, tgl_akhir):
    """Hitung TP/FP/FN/TN untuk satu lag & mode. Return (hasil, detail)."""
    tp = fp = fn = tn = 0
    detail = []
    hari = [d for d in tanggal if d + timedelta(days=lag) <= tgl_akhir]

    for d in hari:
        for kab in universe:
            p = (d, kab) in pred
            if mode == "exact":
                o = (kab, d + timedelta(days=lag)) in events
            else:
                o = any((kab, d + timedelta(days=k)) in events for k in range(lag + 1))

            if p and o:
                tp += 1; kat = "TP"
            elif p and not o:
                fp += 1; kat = "FP"
            elif (not p) and o:
                fn += 1; kat = "FN"
            else:
                tn += 1; continue
            detail.append([mode, lag, f"{d:%Y-%m-%d}", kab, prov_of.get(kab), pred.get((d, kab), 0), int(o), kat])

    hasil = {"mode": mode, "lag": lag, "hari_dievaluasi": len(hari),
             "pasangan": len(hari) * len(universe), "TP": tp, "FP": fp, "FN": fn, "TN": tn}
    hasil.update(metrik(tp, fp, fn, tn))
    return hasil, detail


def fmt(x):
    return "   -  " if x != x else f"{x:6.3f}"


def buka_tulis(path):
    """Buka CSV untuk ditulis. Kalau terkunci (biasanya sedang dibuka di Excel),
    simpan ke nama lain berakhiran jam supaya hasil tidak hilang."""
    try:
        return open(path, "w", newline="", encoding="utf-8")
    except PermissionError:
        alt = path[:-4] + f"_{datetime.datetime.now():%H%M%S}.csv"
        print(f"[PERINGATAN] {os.path.basename(path)} sedang terkunci (dibuka di Excel?). "
              f"Disimpan sebagai {os.path.basename(alt)}. Tutup Excel supaya lain kali memakai nama asli.")
        return open(alt, "w", newline="", encoding="utf-8")


# =========================
# MAIN
# =========================
def main():
    ap = argparse.ArgumentParser(description="Confusion matrix S-Hydra vs BNPB")
    ap.add_argument("--mulai", default="2025-11-16")
    ap.add_argument("--akhir", default="2025-11-30")
    ap.add_argument("--lag", type=int, nargs="+", default=[0, 1, 2, 3], help="daftar lag (hari)")
    ap.add_argument("--bnpb", default=None, help="path Excel BNPB")
    ap.add_argument("--kabkota", default=KABKOTA_PATH, help="path sumatra_kabkota.geojson")
    ap.add_argument("--prediksi", default=ARSIP_HIST, help="folder hazard_regions_YYYYMMDD.json")
    ap.add_argument("--cek-nama", action="store_true", help="hanya cek kecocokan nama, lalu berhenti")
    ap.add_argument("--abaikan-tak-cocok", action="store_true",
                    help="lanjut walau ada nama BNPB yang tidak cocok (kejadiannya DIBUANG)")
    a = ap.parse_args()

    tgl_awal = datetime.date.fromisoformat(a.mulai)
    tgl_akhir = datetime.date.fromisoformat(a.akhir)
    tanggal = [tgl_awal + timedelta(days=i) for i in range((tgl_akhir - tgl_awal).days + 1)]

    # 1. Universe kab/kota
    nama_set, by_norm, prov_of = baca_universe(a.kabkota)
    universe = sorted(nama_set)
    print(f"Kab/kota di GeoJSON: {len(universe)}")

    # 2. Kejadian BNPB (kejadian setelah tgl_akhir tidak dipakai: hari D + lag dijaga <= tgl_akhir)
    path_bnpb = cari_file_bnpb(a.bnpb)
    print(f"File BNPB: {path_bnpb}")
    df = baca_bnpb(path_bnpb, tgl_awal, tgl_akhir)
    peta, tak_cocok = cocokkan_nama(df, nama_set, by_norm)

    if tak_cocok and not a.abaikan_tak_cocok:
        print("\nBerhenti: masih ada nama BNPB yang tidak cocok. Kejadiannya akan terhitung salah "
              "(hilang dari data observasi, jadi FN terlalu kecil). Perbaiki lewat ALIAS lalu jalankan lagi.")
        return 1

    df = df[df["Kabupaten"].isin(peta)]
    events = {(peta[k], t) for k, t in zip(df["Kabupaten"], df["tanggal"])}
    print(f"\nKejadian dipakai: {len(df)} baris -> {len(events)} pasangan (kab/kota, tanggal) unik, "
          f"{len({k for k, _ in events})} kab/kota berbeda")

    if a.cek_nama:
        print("\n--cek-nama selesai. Kalau semua cocok, lanjut jalankan batch_historis.py.")
        return 0 if not tak_cocok else 1

    # 3. Prediksi
    pred, hilang = baca_prediksi(a.prediksi, tanggal)
    if hilang:
        print(f"\nBerhenti: file prediksi hilang untuk {len(hilang)} tanggal "
              f"({hilang[0]} dst) di {a.prediksi}. Jalankan batch_historis.py dulu.")
        return 1
    print(f"Prediksi positif: {len(pred)} pasangan (kab/kota, tanggal) di {len(tanggal)} hari")

    # 4. Hitung
    os.makedirs(HASIL_DIR, exist_ok=True)
    semua, semua_detail = [], []
    for mode in ("exact", "window"):
        for lag in a.lag:
            if mode == "window" and lag == 0:
                continue   # sama persis dengan exact lag 0
            h, det = hitung(tanggal, universe, prov_of, pred, events, lag, mode, tgl_akhir)
            semua.append(h)
            semua_detail.extend(det)

    # 5. Tampilkan
    judul = {"exact": "Kejadian PERSIS pada hari D + lag",
             "window": "Ada kejadian di salah satu hari D .. D + lag"}
    for mode in ("exact", "window"):
        baris = [h for h in semua if h["mode"] == mode]
        if not baris:
            continue
        print(f"\n===== MODE {mode.upper()}: {judul[mode]} =====")
        print(f"{'lag':>3} {'hari':>4} {'TP':>5} {'FP':>5} {'FN':>5} {'TN':>6} | "
              f"{'POD':>6} {'Prec':>6} {'FAR':>6} {'F1':>6} {'CSI':>6} {'Acc':>6}")
        for h in baris:
            print(f"{h['lag']:>3} {h['hari_dievaluasi']:>4} {h['TP']:>5} {h['FP']:>5} {h['FN']:>5} {h['TN']:>6} | "
                  f"{fmt(h['POD_recall'])} {fmt(h['precision'])} {fmt(h['FAR'])} "
                  f"{fmt(h['F1'])} {fmt(h['CSI'])} {fmt(h['accuracy'])}")

    # 6. Simpan
    kolom = ["mode", "lag", "hari_dievaluasi", "pasangan", "TP", "FP", "FN", "TN",
             "POD_recall", "precision", "FAR", "F1", "CSI", "accuracy", "POFD"]
    with buka_tulis(os.path.join(HASIL_DIR, "confusion_matrix_per_lag.csv")) as f:
        w = csv.writer(f)
        w.writerow(kolom)
        for h in semua:
            w.writerow([round(h[k], 4) if isinstance(h[k], float) else h[k] for k in kolom])
    with buka_tulis(os.path.join(HASIL_DIR, "detail_tp_fp_fn.csv")) as f:
        w = csv.writer(f)
        w.writerow(["mode", "lag", "tanggal_prediksi", "kabkota", "provinsi", "status_prediksi", "observasi", "kategori"])
        w.writerows(semua_detail)

    print(f"\nHasil disimpan di: {HASIL_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())