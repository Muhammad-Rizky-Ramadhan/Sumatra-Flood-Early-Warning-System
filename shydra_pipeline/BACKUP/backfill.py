"""
backfill.py
============
Isi data historis sekaligus, supaya rolling window 6 hari (144h) langsung
bisa dihitung dari hari pertama kamu jalankan sistem -- tanpa harus nunggu
6 hari nyata berlalu satu-satu.

Cara pakai:
    python backfill.py                  -> isi 6 hari ke belakang dari hari ini
    python backfill.py --days 10        -> isi 10 hari ke belakang (kalau mau buffer lebih)
    python backfill.py --end 2026-06-24 -> isi 6 hari ke belakang dari tanggal tertentu

Catatan: backfill HANYA download + akumulasi harian (data/daily/*.npy).
Export GeoJSON tetap dilakukan terpisah lewat run_daily_pipeline.py atau
export_geojson.py setelah backfill selesai, supaya kamu bisa cek dulu
hasil akumulasi harian sebelum lanjut ke tahap klasifikasi.
"""

import datetime
import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from BACKUP.download_imerg import download_imerg_halfhourly, get_credentials
from BACKUP.accumulate_imerg import accumulate_one_day


def backfill(end_date: datetime.date, n_days: int):
    print(f"===== Backfill {n_days} hari, dari {end_date - datetime.timedelta(days=n_days-1)} sampai {end_date} =====\n")

    username, password = get_credentials()

    results = []
    for offset in range(n_days - 1, -1, -1):  # urut dari paling lama ke paling baru
        d = end_date - datetime.timedelta(days=offset)
        print(f"--- Memproses {d} ({n_days - offset}/{n_days}) ---")

        try:
            ok = download_imerg_halfhourly(d, username, password)
            if not ok:
                print(f"[{d}] Download gagal total, dilewati.\n")
                results.append((d, "GAGAL DOWNLOAD"))
                continue
        except Exception as e:
            print(f"[{d}] Error download: {e}\n")
            results.append((d, f"ERROR: {e}"))
            continue

        try:
            out_path = accumulate_one_day(d)
            if out_path is None:
                results.append((d, "GAGAL AKUMULASI"))
            else:
                results.append((d, "OK"))
        except Exception as e:
            print(f"[{d}] Error akumulasi: {e}\n")
            results.append((d, f"ERROR: {e}"))

        print()

    print("===== Ringkasan Backfill =====")
    for d, status in results:
        print(f"  {d} : {status}")

    success = sum(1 for _, s in results if s == "OK")
    print(f"\n{success}/{n_days} hari berhasil diproses.")

    if success < n_days:
        print("Catatan: hari yang gagal akan tetap dianggap 'hilang' oleh rolling_classify.py "
              "(akan muncul peringatan saat rolling sum dihitung, bukan error fatal).")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backfill data historis IMERG")
    parser.add_argument("--days", type=int, default=6, help="Jumlah hari ke belakang (default: 6, sesuai window terlama Mazzoglio)")
    parser.add_argument("--end", type=str, default=None, help="Tanggal akhir backfill, format YYYY-MM-DD (default: hari ini)")
    args = parser.parse_args()

    end_date = datetime.date.fromisoformat(args.end) if args.end else datetime.date.today()

    backfill(end_date, args.days)