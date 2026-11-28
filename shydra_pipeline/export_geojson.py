"""
export_geojson.py
==================
Ambil status risiko dari rolling_classify.py (HDF5 langsung, 288 granule),
filter ke daratan Sumatra, lalu export ke GeoJSON.

Pembagian tugas filter:
- Bounding box          : saringan kasar (cepat)
- NASA IMERG Land-Sea   : menentukan DARAT atau LAUT (minimal MIN_LAND_RATIO daratan)
  Mask V2
- Polygon provinsi      : menentukan WILAYAH (Sumatra saja, buang Malaysia dll.)
                          sekaligus GARIS PANTAI untuk memotong kotak pixel
                          (CLIP_TO_COAST)

Cara pakai:
    python export_geojson.py          -> realtime (granule terbaru di folder realtime)
    python export_geojson.py arsip    -> arsip 26 Nov 2025 (file statis untuk seminar)

Struktur folder yang diharapkan:
    shydra project/
    ├── s-hydra/            (Laravel)
    └── shydra_pipeline/    (folder script ini)
"""

import sys
import numpy as np
import json
import os
import datetime
import xarray as xr
from shapely.geometry import shape, box, mapping
from shapely.ops import clip_by_rect, unary_union
from shapely.prepared import prep

from rolling_classify import (
    hitung_risiko,
    klasifikasi,
    TGL_TARGET,
    DATA_DIR,
    DATA_DIR_ARSIP,
    cari_target_terbaru,
)

# Label status (Indonesia, sama seperti versi lama supaya website tidak berubah)
STATUS_LABEL = {0: "Aman", 1: "Waspada", 2: "Bahaya L1", 3: "Bahaya L2", 4: "Bahaya L3"}

# Skenario peta yang diexport: "C6" = gabungan 24h-144h (index final)
SKENARIO = "C6"

# True  = hanya pixel daratan di wilayah Sumatra (pakai mask NASA + polygon provinsi)
# False = semua pixel dalam bounding box (laut ikut)
USE_LAND_FILTER = True

# Pixel dipakai kalau minimal segini bagian pixelnya daratan (0.20 = 20%)
# Kalau CLIP_TO_COAST = True, nilai ini aman diturunkan (mis. 0.05-0.10) karena
# bagian laut tiap pixel dipotong, jadi pulau kecil tetap berwarna tanpa
# "menggembung" ke laut.
MIN_LAND_RATIO = 0.05

# True  = kotak pixel di pesisir DIPOTONG mengikuti garis pantai (polygon provinsi),
#         jadi warna berhenti persis di pantai. File GeoJSON jadi lebih besar.
# False = kotak utuh (bergerigi di pantai, file lebih kecil)
CLIP_TO_COAST = True

# Potongan pantai yang luasnya kurang dari ini (dibanding luas 1 pixel) dibuang
# supaya tidak ada serpihan super tipis. 0.002 = 0.2% luas pixel (sekitar 0.25 km2),
# cukup kecil supaya pulau-pulau kecil tetap berwarna. Naikkan (mis. 0.02) kalau
# terlalu banyak titik-titik kecil yang mengganggu.
MIN_CLIP_AREA_RATIO = 0.002

# Mask NASA kasar (asalnya 1/6 derajat) sehingga pixel pesisir & pulau kecil sering
# dianggap laut. Kalau True (dan CLIP_TO_COAST = True), pixel yang dianggap laut oleh
# mask TETAP dipakai asal polygon provinsi menutupinya SEBAGIAN (pesisir / pulau kecil).
# Pixel yang polygon-nya menutup PENUH tapi mask bilang air tetap DIPAKAI (karena
# mask kasar sering salah baca pixel darat di tengah pulau, mis. di Belitung),
# KECUALI posisinya di dalam AREA_DANAU di bawah ini.
SELAMATKAN_PULAU_KECIL = True

# Kotak area danau besar: (lon_min, lat_min, lon_max, lat_max).
# Pixel yang polygon-nya menutup penuh tapi mask bilang air HANYA dibuang kalau
# letaknya di dalam salah satu kotak ini. Koordinatnya perkiraan, sesuaikan kalau perlu.
AREA_DANAU = [
    (98.45, 2.25, 99.15, 3.00),   # Danau Toba
]


def _di_area_danau(lon, lat):
    """True kalau titik (lon, lat) berada di dalam salah satu kotak AREA_DANAU."""
    return any(x1 <= lon <= x2 and y1 <= lat <= y2 for x1, y1, x2, y2 in AREA_DANAU)


# Jumlah desimal koordinat hasil potongan (4 desimal = presisi sekitar 11 meter)
COORD_DECIMALS = 4

# Pelebaran polygon provinsi (derajat) untuk cek wilayah. Pelebaran kecil ini
# mencegah pixel pantai terbuang gara-gara selisih garis pantai polygon vs mask.
REGION_BUFFER_DEG = 0.05

# Durasi (dari terpendek) dan jamnya
DURASI_URUT = ["24h", "48h", "72h", "96h", "120h", "144h"]
DURASI_JAM = {"24h": 24, "48h": 48, "72h": 72, "96h": 96, "120h": 120, "144h": 144}


def hujan_durasi_pemenang(hasil):
    """
    Untuk tiap pixel, cari durasi yang MENANG (status tertinggi) lalu ambil
    nilai hujan dari durasi itu.
    Kalau status seri, durasi yang lebih pendek yang menang (pakai '>' bukan '>=').

    Return:
        status_final : array status 0-4 (sama dengan hasil gabungan 24h-144h)
        rain_final   : hujan (mm) dari durasi pemenang
        durasi_jam   : durasi pemenang dalam jam (24..144)
    """
    status_final = klasifikasi(hasil, ["24h"])
    rain_final = hasil["24h"].copy()
    durasi_jam = np.full(rain_final.shape, DURASI_JAM["24h"], dtype=np.int16)

    for d in DURASI_URUT[1:]:
        status_d = klasifikasi(hasil, [d])
        menang = status_d > status_final

        status_final = np.where(menang, status_d, status_final)
        rain_final = np.where(menang, hasil[d], rain_final)
        durasi_jam = np.where(menang, DURASI_JAM[d], durasi_jam)

    return status_final.astype(np.int8), rain_final, durasi_jam


def _json_safe(obj):
    """Ubah tipe NumPy jadi tipe Python native sebelum di-serialize ke JSON."""
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


# =========================
# PATH (semua relatif, jadi aman kalau folder dipindah)
# =========================
# Folder script ini (shydra_pipeline)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Folder Laravel: bersebelahan dengan shydra_pipeline (shydra project/s-hydra).
# Kalau letaknya beda, set environment variable SHYDRA_LARAVEL_DIR.
LARAVEL_DIR = os.environ.get(
    "SHYDRA_LARAVEL_DIR",
    os.path.join(os.path.dirname(BASE_DIR), "s-hydra")
)
LARAVEL_DATA_DIR = os.path.join(LARAVEL_DIR, "public", "data")

# Output realtime (ditimpa tiap update)
OUTPUT_PATH = os.environ.get(
    "SHYDRA_GEOJSON_OUTPUT",
    os.path.join(LARAVEL_DATA_DIR, "sumatra_risk.geojson")
)
# Output arsip 26 Nov 2025 (dibuat sekali, statis, untuk tombol di web)
OUTPUT_PATH_ARSIP = os.path.join(LARAVEL_DATA_DIR, "sumatra_risk_20251126.geojson")

SUMATRA_BOUNDARY_PATH = os.environ.get(
    "SHYDRA_SUMATRA_BOUNDARY",
    os.path.join(LARAVEL_DATA_DIR, "sumatra_provinces.geojson")
)
MASK_PATH = os.environ.get(
    "SHYDRA_LANDSEA_MASK",
    os.path.join(BASE_DIR, "GPM_IMERG_LandSeaMask.2.nc4")
)

# Bounding box Sumatra + Bangka Belitung -- PRE-FILTER tahap 1 saja
LON_MIN, LON_MAX = 95.01, 109.30
LAT_MIN, LAT_MAX = -6.17, 6.08

_geometry_cache = None


def load_sumatra_geometry():
    """
    Load & gabungkan semua provinsi jadi satu shape daratan. Di-cache sekali per eksekusi.

    Return (land_raw, land_prep, region_prep):
    - land_raw    : polygon daratan asli (garis pantai), untuk MEMOTONG kotak pixel
    - land_prep   : versi prep() dari land_raw, untuk cek cepat "pixel ini utuh di darat?"
    - region_prep : polygon yang dilebarkan sedikit (REGION_BUFFER_DEG), untuk cek WILAYAH
    """
    global _geometry_cache
    if _geometry_cache is not None:
        return _geometry_cache

    with open(SUMATRA_BOUNDARY_PATH, "r") as f:
        boundary_geojson = json.load(f)

    # buffer(0): perbaiki geometri cacat supaya union() tidak TopologyException
    shapes = []
    for feature in boundary_geojson["features"]:
        s = shape(feature["geometry"])
        if not s.is_valid:
            s = s.buffer(0)
        shapes.append(s)

    union_shape = shapes[0]
    for s in shapes[1:]:
        try:
            union_shape = union_shape.union(s)
        except Exception:
            union_shape = union_shape.buffer(0)
            union_shape = union_shape.union(s.buffer(0))

    region_shape = union_shape.buffer(REGION_BUFFER_DEG) if REGION_BUFFER_DEG > 0 else union_shape

    _geometry_cache = (union_shape, prep(union_shape), prep(region_shape))
    return _geometry_cache


def load_land_fraction(lons, lats):
    """
    Baca NASA IMERG Land-Sea Mask V2 dan samakan dengan grid IMERG kita.

    Mask berisi persen AIR (100 = air semua, 0 = darat semua), dimensi (lon, lat).
    Return: array [lat, lon] berisi fraksi DARATAN 0..1, bentuknya sama dengan
    grid hasil hitung_risiko().
    """
    ds = xr.open_dataset(MASK_PATH)
    try:
        water = ds["landseamask"].sel(lon=lons, lat=lats, method="nearest")

        # Sanity check: koordinat mask harus nyaris sama dengan grid kita
        selisih_lon = float(np.abs(water["lon"].values - lons).max())
        selisih_lat = float(np.abs(water["lat"].values - lats).max())
        if selisih_lon > 0.01 or selisih_lat > 0.01:
            print(f"[PERINGATAN] Grid mask beda dari grid IMERG "
                  f"(selisih lon {selisih_lon:.3f}, lat {selisih_lat:.3f})")

        water = water.transpose("lat", "lon").values.astype(float)
    finally:
        ds.close()

    # Nilai kosong (NaN) dianggap air supaya tidak ikut berwarna
    water = np.nan_to_num(water, nan=100.0)
    land = 1.0 - np.clip(water, 0.0, 100.0) / 100.0
    return land


# =========================
# POTONG KOTAK PIXEL MENGIKUTI GARIS PANTAI
# =========================
def _ambil_polygon(geom):
    """Ambil bagian Polygon/MultiPolygon saja dari hasil pemotongan. None kalau kosong."""
    if geom is None or geom.is_empty:
        return None
    if geom.geom_type in ("Polygon", "MultiPolygon"):
        return geom
    if geom.geom_type == "GeometryCollection":
        bagian = [g for g in geom.geoms
                  if g.geom_type in ("Polygon", "MultiPolygon") and not g.is_empty]
        if not bagian:
            return None
        return bagian[0] if len(bagian) == 1 else unary_union(bagian)
    return None


def _bulatkan(coords, nd):
    """Bulatkan semua angka koordinat (rekursif) supaya file GeoJSON tidak membengkak."""
    if isinstance(coords, (list, tuple)):
        if len(coords) > 0 and isinstance(coords[0], (int, float)):
            return [round(float(c), nd) for c in coords]
        return [_bulatkan(c, nd) for c in coords]
    return coords


def geom_ke_geojson(geom):
    """Ubah geometri shapely jadi dict geometry GeoJSON (koordinat dibulatkan)."""
    g = mapping(geom)
    return {"type": g["type"], "coordinates": _bulatkan(g["coordinates"], COORD_DECIMALS)}


def potong_ke_pantai(pixel_box, land_raw):
    """
    Potong kotak pixel dengan polygon daratan. Return geometri hasil potongan,
    atau None kalau hasilnya kosong / terlalu kecil (serpihan).
    """
    xmin, ymin, xmax, ymax = pixel_box.bounds
    try:
        hasil = clip_by_rect(land_raw, xmin, ymin, xmax, ymax)   # cepat
    except Exception:
        hasil = land_raw.intersection(pixel_box)                 # cadangan

    hasil = _ambil_polygon(hasil)
    if hasil is None:
        return None
    if hasil.area / pixel_box.area < MIN_CLIP_AREA_RATIO:
        return None
    return hasil


def build_geojson(tgl_target=None, output_path=OUTPUT_PATH, data_dir=DATA_DIR):
    """
    tgl_target : format 'YYYYMMDD_HHMM' (WIB), contoh '20251126_2330'.
                 None = otomatis pakai granule terbaru di data_dir.
    output_path: lokasi file GeoJSON hasil.
    data_dir   : folder HDF5 (realtime atau arsip).
    """
    if tgl_target is None:
        tgl_target = cari_target_terbaru(data_dir)

    ref_dt = datetime.datetime.strptime(tgl_target, "%Y%m%d_%H%M")
    print(f"Menghitung risiko rolling untuk tanggal acuan: {ref_dt}")
    print(f"Folder data: {data_dir}")

    risk_maps, hasil, lons, lats = hitung_risiko(tgl_target, data_dir)

    # Array dari rolling_classify berbentuk [lat, lon] (baris = lat, kolom = lon)
    final_status = risk_maps[SKENARIO]
    status_cek, final_rain, win_dur = hujan_durasi_pemenang(hasil)

    # Sanity check: status dari cara pemenang harus sama dengan C6
    if not np.array_equal(status_cek, final_status):
        print("[PERINGATAN] Status durasi pemenang tidak sama dengan risk_maps['C6']!")

    lon_res = float(abs(lons[1] - lons[0]))
    lat_res = float(abs(lats[1] - lats[0]))

    # TAHAP 1: bounding box
    lon_idx = np.where((lons >= LON_MIN) & (lons <= LON_MAX))[0]
    lat_idx = np.where((lats >= LAT_MIN) & (lats <= LAT_MAX))[0]

    print(f"Kandidat pixel dalam bounding box (tahap 1): {len(lon_idx)} lon x {len(lat_idx)} lat")

    if USE_LAND_FILTER:
        land_frac = load_land_fraction(lons, lats)   # bentuk [lat, lon]
        land_raw, land_prep, region_prep = load_sumatra_geometry()
        print(f"Filter daratan aktif: minimal {MIN_LAND_RATIO * 100:.0f}% pixel harus daratan "
              f"(mask NASA) dan berada di wilayah Sumatra (polygon provinsi)")
        if CLIP_TO_COAST:
            print("Pemotongan garis pantai aktif (CLIP_TO_COAST = True)")

    features = []
    status_counts = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0}
    skipped_sea = 0
    skipped_region = 0
    skipped_sliver = 0
    clipped_count = 0
    rescued_count = 0

    for i in lon_idx:
        lon = float(lons[i])
        for j in lat_idx:
            lat = float(lats[j])

            land_pct = 100
            geometry = None   # None = pakai kotak utuh

            if USE_LAND_FILTER:
                pixel_box = box(
                    lon - lon_res / 2, lat - lat_res / 2,
                    lon + lon_res / 2, lat + lat_res / 2,
                )
                lolos_mask = land_frac[j][i] >= MIN_LAND_RATIO
                diselamatkan = False

                # TAHAP 2a: darat atau laut? (mask NASA)
                if not lolos_mask:
                    # Mask bilang laut. Selamatkan kalau polygon provinsi menyentuh pixel ini
                    # (pesisir, pulau kecil, atau pixel darat yang salah dibaca mask).
                    if not (CLIP_TO_COAST and SELAMATKAN_PULAU_KECIL):
                        skipped_sea += 1
                        continue
                    if not land_prep.intersects(pixel_box):
                        skipped_sea += 1
                        continue
                    # Polygon menutup penuh tapi mask bilang air: buang hanya kalau memang danau
                    if land_prep.contains(pixel_box) and _di_area_danau(lon, lat):
                        skipped_sea += 1
                        continue
                    diselamatkan = True

                # TAHAP 2b: wilayah Sumatra? (polygon provinsi)
                if not region_prep.intersects(pixel_box):
                    skipped_region += 1
                    continue

                # Pixel darat yang diselamatkan (mask salah baca) dianggap 100% darat
                if diselamatkan and land_prep.contains(pixel_box):
                    land_pct = 100
                else:
                    land_pct = int(round(float(land_frac[j][i]) * 100))

                # TAHAP 3: potong kotak pesisir mengikuti garis pantai
                # Pixel yang seluruhnya di darat tidak perlu dipotong (hemat waktu)
                if CLIP_TO_COAST and not land_prep.contains(pixel_box):
                    potongan = potong_ke_pantai(pixel_box, land_raw)
                    if potongan is None:
                        skipped_sliver += 1
                        continue
                    geometry = geom_ke_geojson(potongan)
                    clipped_count += 1
                    if diselamatkan:
                        rescued_count += 1
                    # persen daratan sesuai bentuk yang digambar (dari polygon)
                    land_pct = round(potongan.area / pixel_box.area * 100, 1)

            if geometry is None:
                geometry = {
                    "type": "Polygon",
                    "coordinates": [[
                        [lon - lon_res / 2, lat - lat_res / 2],
                        [lon + lon_res / 2, lat - lat_res / 2],
                        [lon + lon_res / 2, lat + lat_res / 2],
                        [lon - lon_res / 2, lat + lat_res / 2],
                        [lon - lon_res / 2, lat - lat_res / 2],
                    ]]
                }

            # PENTING: indeks [j][i] = [lat][lon]
            status = int(final_status[j][i])
            rain = float(final_rain[j][i])

            features.append({
                "type": "Feature",
                "properties": {
                    "rain": round(rain, 2),
                    "duration_h": int(win_dur[j][i]),
                    "status": status,
                    "status_label": STATUS_LABEL[status],
                    "land_pct": land_pct,
                    "reference_date": ref_dt.date().isoformat(),
                },
                "geometry": geometry,
            })
            status_counts[status] += 1

    print(f"Pixel dibuang karena kurang daratan / laut (tahap 2a): {skipped_sea}")
    print(f"Pixel dibuang karena di luar wilayah Sumatra (tahap 2b): {skipped_region}")
    if CLIP_TO_COAST and USE_LAND_FILTER:
        print(f"Pixel pesisir dipotong mengikuti pantai (tahap 3): {clipped_count}")
        print(f"  - di antaranya diselamatkan polygon (mask: laut, polygon: pesisir/pulau kecil): {rescued_count}")
        print(f"Pixel dibuang karena potongan terlalu kecil (tahap 3): {skipped_sliver}")
    print(f"\nTotal fitur GeoJSON: {len(features)}")
    print("Distribusi status:")
    for s in sorted(status_counts):
        print(f"  {STATUS_LABEL[s]:<12}: {status_counts[s]} pixel")

    geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "reference_date": ref_dt.date().isoformat(),
            "reference_datetime": ref_dt.isoformat(),
            "generated_at": datetime.datetime.now().isoformat(),
            "durations_used_hours": [24, 48, 72, 96, 120, 144],
            "min_land_ratio": MIN_LAND_RATIO if USE_LAND_FILTER else None,
            "clip_to_coast": bool(CLIP_TO_COAST and USE_LAND_FILTER),
            "rescue_small_islands": bool(SELAMATKAN_PULAU_KECIL and CLIP_TO_COAST and USE_LAND_FILTER),
            "land_sea_mask": "GPM_IMERG_LandSeaMask.2 (DOI 10.5067/6P5EM1HPR3VD)" if USE_LAND_FILTER else None,
        },
        "features": features,
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(geojson, f, default=_json_safe)

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"\nSelesai! Disimpan di: {output_path} ({size_mb:.2f} MB)")


# python export_geojson.py          -> realtime (granule terbaru)
# python export_geojson.py arsip    -> arsip 26 Nov 2025 (statis, untuk seminar)
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "arsip":
        build_geojson(TGL_TARGET, output_path=OUTPUT_PATH_ARSIP, data_dir=DATA_DIR_ARSIP)
    else:
        build_geojson()