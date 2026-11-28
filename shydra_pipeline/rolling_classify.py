"""
rolling_classify.py
===================
Modul KLASIFIKASI saja (tanpa plotting, tanpa input terminal).

Alur:
    folder HDF5 (granule 30 menit)
        -> cari target (otomatis = granule terbaru, atau manual)
        -> ambil_288_file() : 288 slot waktu mundur dari target (slot hilang = None)
        -> akumulasi()      : jumlah hujan untuk 6 durasi (24h..144h)
        -> klasifikasi()    : ubah mm jadi status risiko 0-4

Dua folder data:
    DATA_DIR        : folder REALTIME (downloader menyimpan ke sini, dibersihkan 10 hari)
    DATA_DIR_ARSIP  : folder ARSIP 26 Nov 2025 (statis, jangan dihapus)
"""

import os
import re
import glob
from datetime import datetime, timedelta

import h5py
import numpy as np

# =========================
# KONFIGURASI
# =========================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Folder realtime (bisa diganti lewat environment variable SHYDRA_DATA_DIR)
DATA_DIR = os.environ.get("SHYDRA_DATA_DIR", os.path.join(BASE_DIR, "data-realtime"))

# Folder arsip untuk seminar (data 26 Nov 2025) -- tidak disentuh cleaner
DATA_DIR_ARSIP = os.path.join(BASE_DIR, "data-wib", "data")

# Tanggal target manual (format YYYYMMDD_HHMM, WIB), dipakai untuk data arsip
TGL_TARGET = "20251126_2330"

# Bounding box Sumatra
LON_MIN, LON_MAX = 95.0, 109.3
LAT_MIN, LAT_MAX = -6.2, 6.2

# Pengurang threshold (sengaja dipakai, jangan diubah)
xx = 100

# Batas Waspada (mm) -- hanya dicek di durasi 24h
BATAS_WASPADA = 20

# Threshold per durasi (mm)
THRESHOLD = {
    "24h":  {"L1": 150 - xx, "L2": 210 - xx, "L3": 270 - xx},
    "48h":  {"L1": 230 - xx, "L2": 290 - xx, "L3": 350 - xx},
    "72h":  {"L1": 310 - xx, "L2": 370 - xx, "L3": 430 - xx},
    "96h":  {"L1": 390 - xx, "L2": 450 - xx, "L3": 510 - xx},
    "120h": {"L1": 470 - xx, "L2": 530 - xx, "L3": 590 - xx},
    "144h": {"L1": 500 - xx, "L2": 560 - xx, "L3": 620 - xx},
}

# Jumlah slot granule (per 30 menit) tiap durasi
DURASI_SLOT = {"24h": 48, "48h": 96, "72h": 144, "96h": 192, "120h": 240, "144h": 288}

# Berhenti kalau lebih dari 20% granule di jendela 24h hilang
MAX_HILANG_24H = 0.20

# Label risiko
AMAN = 0
WASPADA = 1
BAHAYA_L1 = 2
BAHAYA_L2 = 3
BAHAYA_L3 = 4

LABEL_KATEGORI = ["No Alert", "Watch", "Warning L1", "Warning L2", "Warning L3"]

# Durasi yang dipakai per skenario (makin ke C6 makin banyak)
KONFIG_C = {
    "C1": ["24h"],
    "C2": ["24h", "48h"],
    "C3": ["24h", "48h", "72h"],
    "C4": ["24h", "48h", "72h", "96h"],
    "C5": ["24h", "48h", "72h", "96h", "120h"],
    "C6": ["24h", "48h", "72h", "96h", "120h", "144h"],
}


# =========================
# 1. BACA DATA
# =========================
def baca_hdf5(path_file):
    """Baca precipitation dari satu file HDF5, crop ke Sumatra, hasil dalam mm per 30 menit."""
    with h5py.File(path_file, "r") as f:
        precip = f["Grid/precipitation"][0]
        precip = precip.T
        lon = f["Grid/lon"][:]
        lat = f["Grid/lat"][:]

    idx_lon = np.where((lon >= LON_MIN) & (lon <= LON_MAX))[0]
    idx_lat = np.where((lat >= LAT_MIN) & (lat <= LAT_MAX))[0]

    precip = precip[np.ix_(idx_lat, idx_lon)]
    lon = lon[idx_lon]
    lat = lat[idx_lat]

    # Buang nilai negatif (termasuk fill value -9999.9)
    precip = np.where(precip < 0, 0.0, precip)

    # mm/jam -> mm per 30 menit
    precip = precip * 0.5

    return precip, lon, lat


# Bagian ".20251125-S170000-E172959" di nama file IMERG (waktu UTC)
POLA_WAKTU = re.compile(r"\.(\d{8})-S(\d{6})-E")


def waktu_wib(path_file):
    """Waktu mulai granule dalam WIB, dibaca dari bagian UTC di nama file. None kalau pola tidak cocok."""
    m = POLA_WAKTU.search(os.path.basename(path_file))
    if not m:
        return None
    utc = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    return utc + timedelta(hours=7)


def daftar_granule(data_dir):
    """Return list (waktu_wib, path), terurut dari paling lama ke paling baru."""
    pasangan = []
    for f in glob.glob(os.path.join(data_dir, "*.HDF5")):
        t = waktu_wib(f)
        if t is not None:
            pasangan.append((t, f))
    pasangan.sort()
    return pasangan


def cari_target_terbaru(data_dir=DATA_DIR):
    """Granule paling baru di folder, dalam format 'YYYYMMDD_HHMM' (WIB)."""
    pasangan = daftar_granule(data_dir)
    if not pasangan:
        raise FileNotFoundError(f"Tidak ada file HDF5 di {data_dir}")
    return pasangan[-1][0].strftime("%Y%m%d_%H%M")


def ambil_288_file(tgl_target, data_dir=DATA_DIR):
    """
    Bentuk 288 slot waktu (per 30 menit) mundur dari target (termasuk target),
    urut dari paling lama ke paling baru.
    Slot yang filenya tidak ada diisi None (jendela TIDAK bergeser).
    """
    t_target = datetime.strptime(tgl_target, "%Y%m%d_%H%M")
    ada = {t: f for t, f in daftar_granule(data_dir)}

    if t_target not in ada:
        raise FileNotFoundError(f"File target {tgl_target} tidak ditemukan di {data_dir}")

    langkah = timedelta(minutes=30)
    return [ada.get(t_target - k * langkah) for k in range(287, -1, -1)]


# =========================
# 2. AKUMULASI ROLLING
# =========================
def akumulasi(files_288):
    """
    Jumlahkan hujan untuk 6 durasi dari 288 slot (urut lama -> baru).
    Tiap file dibaca SEKALI lalu ditambahkan ke semua jendela yang memuatnya.
    Slot None (file hilang) dilewati dan dihitung.
    Return: (hasil, lon, lat), hasil = {"24h": array, ..., "144h": array}
    """
    n = len(files_288)
    total = {d: None for d in DURASI_SLOT}
    hilang = {d: 0 for d in DURASI_SLOT}
    lon = lat = None

    for i, f in enumerate(files_288):
        posisi = n - i   # 1 = paling baru, 288 = paling lama
        jendela_ini = [d for d, slot in DURASI_SLOT.items() if posisi <= slot]

        if f is None:
            for d in jendela_ini:
                hilang[d] += 1
            continue

        precip, lon, lat = baca_hdf5(f)
        for d in jendela_ini:
            if total[d] is None:
                total[d] = np.zeros_like(precip)
            total[d] += precip

    if total["24h"] is None:
        raise ValueError("Tidak ada data sama sekali di jendela 24h.")

    # Laporan kelengkapan data
    for d, slot in DURASI_SLOT.items():
        if hilang[d]:
            print(f"[INFO] {d}: {hilang[d]}/{slot} granule hilang (dianggap 0 mm)")

    if hilang["24h"] / DURASI_SLOT["24h"] > MAX_HILANG_24H:
        raise ValueError(
            f"Granule 24h hilang {hilang['24h']}/{DURASI_SLOT['24h']}, terlalu banyak untuk dipercaya."
        )

    # Jendela yang kosong total (misal data realtime baru mulai) diisi 0
    hasil = {
        d: total[d] if total[d] is not None else np.zeros_like(total["24h"])
        for d in DURASI_SLOT
    }
    return hasil, lon, lat


# =========================
# 3. KLASIFIKASI
# =========================
def klasifikasi(hasil, durasi_list):
    """
    Klasifikasi risiko memakai durasi-durasi pada durasi_list.
      - Aman/Waspada hanya dicek di 24h
      - L1/L2/L3 dicek di semua durasi, status TERTINGGI yang menang
    Return: array status 0-4 (int8)
    """
    shape = hasil[durasi_list[0]].shape
    risk = np.zeros(shape, dtype=np.int8)

    for durasi in durasi_list:
        thresh = THRESHOLD[durasi]
        data = hasil[durasi]

        if durasi == "24h":
            # Waspada: 20 mm sampai sebelum L1 24h
            risk = np.where(
                (data >= BATAS_WASPADA) & (data < THRESHOLD["24h"]["L1"]),
                WASPADA,
                risk,
            )

        # Tindih kalau lebih tinggi
        risk = np.where(data >= thresh["L1"], np.maximum(risk, BAHAYA_L1), risk)
        risk = np.where(data >= thresh["L2"], np.maximum(risk, BAHAYA_L2), risk)
        risk = np.where(data >= thresh["L3"], np.maximum(risk, BAHAYA_L3), risk)

    return risk.astype(np.int8)


def klasifikasi_semua(hasil):
    """Hitung peta risiko untuk semua skenario C1..C6. Return {"C1": array, ...}"""
    return {label: klasifikasi(hasil, durasi) for label, durasi in KONFIG_C.items()}


def hitung_risiko(tgl_target=None, data_dir=DATA_DIR):
    """
    Fungsi utama untuk dipanggil dari tempat lain (Laravel/Flask/dll).
    tgl_target=None -> otomatis pakai granule terbaru di data_dir.
    Return: (risk_maps, hasil, lon, lat)
    """
    if tgl_target is None:
        tgl_target = cari_target_terbaru(data_dir)
    files_288 = ambil_288_file(tgl_target, data_dir)
    hasil, lon, lat = akumulasi(files_288)
    risk_maps = klasifikasi_semua(hasil)
    return risk_maps, hasil, lon, lat


# =========================
# TEST CEPAT
# =========================
# python rolling_classify.py          -> data realtime (granule terbaru)
# python rolling_classify.py arsip    -> data arsip 26 Nov 2025
if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "arsip":
        folder, target = DATA_DIR_ARSIP, TGL_TARGET
    else:
        folder = DATA_DIR
        target = cari_target_terbaru(folder)

    print(f"Tanggal target: {target}")
    print(f"Folder data   : {folder}")
    print("Mohon tunggu, sedang diproses...")

    risk_maps, hasil, lon, lat = hitung_risiko(target, folder)

    for label, risk in risk_maps.items():
        print(f"\n{label}: {KONFIG_C[label]}")
        for s in range(5):
            print(f"  {LABEL_KATEGORI[s]:<11}: {int(np.sum(risk == s))} pixel")