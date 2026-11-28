"""
download_imerg.py
==================
Download 48 file HDF5 (interval 30 menit) untuk SATU hari tertentu.
Defaultnya otomatis ambil H-1 (kemarin) karena IMERG Early Run punya latensi ~4 jam.

Bedanya dengan versi lama:
- Versi lama  : target_date di-hardcode di dalam kode
- Versi baru  : target_date default ke "kemarin", dan file disimpan ke folder per tanggal
                data/raw/<YYYY-MM-DD>/  -> supaya rapi & gampang dicocokkan dengan accumulate_imerg.py
"""

import netrc
import requests
import datetime
import os
import time
import argparse
from html.parser import HTMLParser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "data", "raw")


def get_credentials():
    netrc_path = os.path.join(os.path.expanduser("~"), ".netrc")
    netrc_file = netrc.netrc(netrc_path)
    username, _, password = netrc_file.authenticators("urs.earthdata.nasa.gov")
    return username, password


def request_with_retry(url, username, password, max_retries=4, base_delay=5, **kwargs):
    """
    Request HTTP dengan retry otomatis, dan SESSION BARU di setiap percobaan.

    Awalnya retry ini reuse 1 session yang sama, tapi terbukti tidak cukup
    untuk mengatasi error "Exceeded 30 redirects" -- ini pola yang dikenal
    di forum Earthdata NASA, biasanya terkait state cookie/auth pada server
    URS (otentikasi NASA) yang jadi tidak konsisten setelah banyak request
    berturut-turut dalam 1 session yang sama. Membuat session BARU di tiap
    percobaan retry memaksa ulang seluruh proses login dari awal, alih-alih
    melanjutkan dari state yang mungkin sudah "kotor".

    max_redirects dinaikkan dari default 30 ke 50 sebagai pengaman tambahan,
    karena proses otentikasi URS NASA kadang butuh beberapa kali redirect
    secara legitimate (bukan loop tak berujung).
    """
    last_exception = None
    for attempt in range(1, max_retries + 1):
        session = requests.Session()
        session.auth = (username, password)
        session.max_redirects = 50
        try:
            response = session.get(url, **kwargs)
            return response
        except (requests.exceptions.ConnectionError, requests.exceptions.TooManyRedirects) as e:
            last_exception = e
            if attempt < max_retries:
                delay = base_delay * (2 ** (attempt - 1))
                print(f"  Percobaan {attempt}/{max_retries} gagal ({type(e).__name__}), "
                      f"coba lagi dalam {delay} detik...")
                time.sleep(delay)
            else:
                print(f"  Percobaan {attempt}/{max_retries} gagal, menyerah.")
        finally:
            session.close()
    raise last_exception


def is_valid_hdf5(filepath: str) -> bool:
    """
    Cek apakah file HDF5 di disk itu VALID (bisa dibuka utuh), bukan cuma
    sekedar "ada namanya". File yang gagal download di tengah jalan (koneksi
    putus, listrik mati, dsb) tetap tersimpan dengan nama yang benar tapi
    isinya terpotong -- kalau cuma dicek os.path.exists(), file rusak ini
    akan dianggap "sudah sukses" selamanya dan tidak pernah didownload ulang.
    """
    try:
        import h5py
        with h5py.File(filepath, "r") as f:
            # coba akses dataset utama -- kalau file terpotong, ini akan gagal
            _ = f["/Grid/precipitation"]
        return True
    except Exception:
        return False


def download_imerg_halfhourly(date: datetime.date, username: str, password: str):
    year = date.strftime("%Y")
    doy = date.strftime("%j")

    base_url = (
        f"https://gpm1.gesdisc.eosdis.nasa.gov/data/GPM_L3/GPM_3IMERGHHE.07/"
        f"{year}/{doy}/"
    )

    output_dir = os.path.join(RAW_DIR, date.isoformat())
    os.makedirs(output_dir, exist_ok=True)

    print(f"[{date}] Mengambil daftar file...")

    try:
        response = request_with_retry(base_url, username, password, timeout=30)
    except (requests.exceptions.ConnectionError, requests.exceptions.TooManyRedirects) as e:
        print(f"[{date}] Gagal akses direktori setelah beberapa percobaan (network/DNS/redirect): {e}")
        return False

    if response.status_code != 200:
        print(f"[{date}] Gagal akses direktori: {response.status_code}")
        return False

    class LinkParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                for attr, val in attrs:
                    if attr == "href" and val.endswith(".HDF5"):
                        self.links.append(val)

    parser = LinkParser()
    parser.feed(response.text)
    files = list(dict.fromkeys(parser.links))

    if not files:
        print(f"[{date}] Tidak ada file ditemukan!")
        return False

    print(f"[{date}] Ditemukan {len(files)} file. Mulai download...")

    success_count = 0
    redownloaded_count = 0
    for i, filename in enumerate(files):
        file_url = base_url + filename
        save_path = os.path.join(output_dir, filename)

        if os.path.exists(save_path):
            if is_valid_hdf5(save_path):
                success_count += 1
                continue
            else:
                # file ada tapi RUSAK (kemungkinan download sebelumnya terputus
                # di tengah jalan) -- hapus dan download ulang dari awal
                print(f"  [{i+1}/{len(files)}] File rusak terdeteksi, download ulang: {filename}")
                os.remove(save_path)
                redownloaded_count += 1

        try:
            r = request_with_retry(file_url, username, password, max_retries=3, base_delay=3, stream=True, timeout=60)
        except (requests.exceptions.ConnectionError, requests.exceptions.TooManyRedirects) as e:
            print(f"  [{i+1}/{len(files)}] Gagal download (network/DNS/redirect) setelah beberapa percobaan: {filename} ({e})")
            continue
        finally:
            # Jeda antar tiap file -- mencegah request beruntun yang terlalu
            # cepat ke server NASA, yang terbukti bisa memicu error koneksi
            # diputus paksa (ConnectionResetError) atau loop redirect otentikasi
            # (TooManyRedirects) kalau server mendeteksi pola request terlalu padat.
            # Ini pola yang juga dilaporkan pengguna lain di forum Earthdata NASA
            # saat mendownload banyak file berturut-turut dalam waktu singkat.
            time.sleep(1.0)

        if r.status_code == 200:
            # tulis ke file SEMENTARA dulu (.part), baru rename ke nama final
            # setelah selesai utuh -- supaya kalau koneksi putus DI TENGAH
            # proses tulis, yang tersisa di disk cuma file .part yang rusak,
            # BUKAN file final dengan nama asli. Ini mencegah file korup
            # "menyamar" sebagai file yang sudah valid di run selanjutnya.
            tmp_path = save_path + ".part"
            try:
                with open(tmp_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
                os.replace(tmp_path, save_path)
            except Exception as e:
                print(f"  [{i+1}/{len(files)}] Gagal menulis file: {filename} ({e})")
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                continue

            # validasi lagi setelah selesai download, jangan asal anggap sukses
            if is_valid_hdf5(save_path):
                success_count += 1
            else:
                print(f"  [{i+1}/{len(files)}] Download selesai tapi file tetap rusak: {filename}")
                if os.path.exists(save_path):
                    os.remove(save_path)
        else:
            print(f"  [{i+1}/{len(files)}] Gagal: {filename} ({r.status_code})")

    print(f"[{date}] Selesai: {success_count}/{len(files)} file tersedia & tersimpan di {output_dir}")
    if redownloaded_count > 0:
        print(f"[{date}] Catatan: {redownloaded_count} file rusak ditemukan dan didownload ulang.")

    if success_count < 48:
        print(f"[{date}] Catatan: {success_count}/48 file (mode real-time, normal jika masih "
              f"berjalan dalam hari ini -- akan lengkap seiring waktu).")

    return success_count > 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download IMERG (mode real-time tiap 4 jam)")
    parser.add_argument(
        "--date", type=str, default=None,
        help="Tanggal target format YYYY-MM-DD. Default: HARI INI (mode real-time)."
    )
    args = parser.parse_args()

    if args.date:
        target_date = datetime.date.fromisoformat(args.date)
    else:
        target_date = datetime.date.today()

    username, password = get_credentials()
    print(f"Login sebagai: {username}")
    download_imerg_halfhourly(target_date, username, password)