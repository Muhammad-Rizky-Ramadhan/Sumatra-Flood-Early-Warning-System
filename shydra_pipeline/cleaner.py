"""
cleaner.py
==========
Hapus granule HDF5 di folder REALTIME yang lebih tua dari HARI_SIMPAN hari.

Pengaman:
  - Hanya menyentuh folder realtime (DATA_DIR). Menolak jalan kalau diarahkan
    ke folder arsip 26 Nov (DATA_DIR_ARSIP).
  - Umur file dihitung dari WAKTU GRANULE (dari nama file), bukan waktu file dibuat,
    dan relatif terhadap granule TERBARU di folder (bukan jam sekarang).
    Jadi kalau download macet berhari-hari, data yang masih dibutuhkan jendela
    rolling tidak ikut terhapus.
  - HARI_SIMPAN tidak boleh kurang dari 7 (jendela 144 jam = 6 hari + cadangan).
  - File yang namanya tidak dikenali tidak pernah dihapus.
  - Kalau yang mau dihapus lebih dari 50% isi folder, dibatalkan (tanda ada yang salah).
  - Folder arsip snapshot (arsip/) dan hasil GeoJSON tidak disentuh sama sekali.

Pemakaian:
    python cleaner.py                 # SIMULASI: hanya menampilkan apa yang akan dihapus
    python cleaner.py --hapus         # benar-benar menghapus
    python cleaner.py --hari 8        # ubah batas hari (minimal 7)
"""
import os
import glob
import time
import argparse
from datetime import timedelta

from rolling_classify import DATA_DIR, DATA_DIR_ARSIP, daftar_granule

HARI_SIMPAN = 10        # simpan granule sampai 10 hari ke belakang
MIN_HARI_AMAN = 7       # batas bawah yang diizinkan
MAX_PERSEN_HAPUS = 50   # batalkan kalau lebih dari ini yang akan terhapus
TMP_UMUR_HARI = 1       # sisa file di _tmp yang lebih tua dari ini dibersihkan


def _pastikan_bukan_arsip(data_dir):
    if os.path.realpath(data_dir) == os.path.realpath(DATA_DIR_ARSIP):
        raise RuntimeError(f"Menolak membersihkan folder arsip: {data_dir}")


def bersihkan_data_lama(data_dir=DATA_DIR, hari=HARI_SIMPAN, hapus=False, paksa=False):
    """
    Hapus granule yang lebih tua dari `hari` hari dibanding granule terbaru.
    hapus=False -> simulasi saja. Return jumlah file (yang dihapus / yang akan dihapus).
    """
    if hari < MIN_HARI_AMAN:
        raise ValueError(f"hari={hari} terlalu kecil, minimal {MIN_HARI_AMAN} "
                         f"(jendela rolling 144 jam butuh 6 hari + cadangan).")
    _pastikan_bukan_arsip(data_dir)

    pasangan = daftar_granule(data_dir)          # hanya file yang namanya dikenali
    semua = glob.glob(os.path.join(data_dir, "*.HDF5"))
    tak_dikenal = len(semua) - len(pasangan)

    mode = "HAPUS" if hapus else "SIMULASI"
    print(f"[cleaner/{mode}] Folder: {data_dir}")

    if tak_dikenal:
        print(f"[cleaner] {tak_dikenal} file bernama tidak dikenali dilewati (tidak dihapus).")

    if not pasangan:
        print("[cleaner] Tidak ada granule di folder. Selesai.")
        return 0

    terbaru = pasangan[-1][0]
    batas = terbaru - timedelta(days=hari)
    lama = [(t, f) for t, f in pasangan if t < batas]

    print(f"[cleaner] Granule: {len(pasangan)} | terbaru: {terbaru:%Y-%m-%d %H:%M} WIB | "
          f"batas simpan: {batas:%Y-%m-%d %H:%M} WIB ({hari} hari)")

    jumlah = 0
    if not lama:
        print("[cleaner] Tidak ada granule yang lebih tua dari batas.")
    else:
        persen = len(lama) / len(pasangan) * 100
        if persen > MAX_PERSEN_HAPUS and not paksa:
            raise RuntimeError(
                f"Cleaner dibatalkan: {len(lama)} dari {len(pasangan)} file ({persen:.0f}%) "
                f"akan dihapus, lebih dari batas {MAX_PERSEN_HAPUS}%. Cek isi folder."
            )

        ukuran = 0
        for t, f in lama:
            try:
                ukuran += os.path.getsize(f)
                if hapus:
                    os.remove(f)
                jumlah += 1
            except OSError as e:
                print(f"[cleaner] Gagal menghapus {os.path.basename(f)}: {e}")

        awal = "Dihapus" if hapus else "Akan dihapus"
        print(f"[cleaner] {awal}: {jumlah} granule ({ukuran / 1024 / 1024:.1f} MB), "
              f"paling lama {lama[0][0]:%Y-%m-%d %H:%M} s/d {lama[-1][0]:%Y-%m-%d %H:%M} WIB")

    # Sisa file unduhan setengah jadi di _tmp (kalau download pernah mati mendadak)
    if hapus:
        tmp_dir = os.path.join(data_dir, "_tmp")
        if os.path.isdir(tmp_dir):
            batas_tmp = time.time() - TMP_UMUR_HARI * 86400
            for p in glob.glob(os.path.join(tmp_dir, "*")):
                try:
                    if os.path.isfile(p) and os.path.getmtime(p) < batas_tmp:
                        os.remove(p)
                        print(f"[cleaner] Sisa unduhan dihapus: {os.path.basename(p)}")
                except OSError:
                    pass

    return jumlah


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hapus granule realtime yang sudah lama")
    parser.add_argument("--hapus", action="store_true", help="benar-benar menghapus (default: simulasi)")
    parser.add_argument("--hari", type=int, default=HARI_SIMPAN, help=f"batas hari (default {HARI_SIMPAN}, minimal {MIN_HARI_AMAN})")
    parser.add_argument("--paksa", action="store_true", help="abaikan batas pengaman 50%%")
    a = parser.parse_args()

    bersihkan_data_lama(DATA_DIR, hari=a.hari, hapus=a.hapus, paksa=a.paksa)