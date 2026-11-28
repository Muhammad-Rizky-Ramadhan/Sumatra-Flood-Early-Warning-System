"""
wilayah_hazard.py
Baca sumatra_risk.geojson (pixel) + sumatra_kabkota.geojson (batas kab/kota),
lalu hasilkan hazard_regions.json: daftar kab/kota yang terdeteksi bahaya.

Pemakaian:
    python wilayah_hazard.py
        -> baca sumatra_risk.geojson, tulis hazard_regions.json (realtime)
    python wilayah_hazard.py --risk sumatra_risk_20251126.geojson --output hazard_regions_20251126.json
        -> buat ulang daftar wilayah untuk data arsip 26 Nov
    (nama file tanpa folder dianggap ada di s-hydra/public/data)

Dari kode lain (misal run_pipeline.py):
    from wilayah_hazard import hitung_wilayah
    hitung_wilayah(risk_path=..., output_path=...)
"""
import argparse
import json
import os

from shapely.geometry import shape
from shapely.ops import unary_union
from shapely.strtree import STRtree        # butuh shapely >= 2.0
from shapely.validation import make_valid

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Folder Laravel (sama dengan export_geojson.py, bisa diganti lewat SHYDRA_LARAVEL_DIR)
LARAVEL_DIR = os.environ.get(
    "SHYDRA_LARAVEL_DIR",
    os.path.join(os.path.dirname(BASE_DIR), "s-hydra")
)
DATA_DIR = os.path.join(LARAVEL_DIR, "public", "data")

RISK_PATH = os.path.join(DATA_DIR, "sumatra_risk.geojson")
KABKOTA_PATH = os.path.join(DATA_DIR, "sumatra_kabkota.geojson")
OUTPUT_PATH = os.path.join(DATA_DIR, "hazard_regions.json")

FIELD_KABKOTA = "kab_kota"
FIELD_PROVINSI = "provinsi"

STATUS_HAZARD_MIN = 2      # 2 = mulai Bahaya L1
MIN_OVERLAP_RATIO = 0.10   # pixel dianggap "kena" kalau tumpang tindih >= 10%
                           # dari luas yang lebih kecil (pixel atau kab/kota)

STATUS_LABEL = {0: "Aman", 1: "Waspada", 2: "Bahaya L1", 3: "Bahaya L2", 4: "Bahaya L3"}


def perbaiki_geometri(geom):
    """
    Perbaiki geometri cacat (garis menyilang sendiri, dll) pakai make_valid,
    lalu ambil bagian Polygon/MultiPolygon saja. Return None kalau tidak ada poligon.
    """
    if not geom.is_valid:
        geom = make_valid(geom)

    if geom.is_empty:
        return None

    if geom.geom_type in ("Polygon", "MultiPolygon"):
        return geom

    if geom.geom_type == "GeometryCollection":
        bagian = [g for g in geom.geoms
                  if g.geom_type in ("Polygon", "MultiPolygon") and not g.is_empty]
        if not bagian:
            return None
        return bagian[0] if len(bagian) == 1 else unary_union(bagian)

    return None   # Point / LineString tidak berguna untuk hitung luas


def hitung_wilayah(risk_path=RISK_PATH, kabkota_path=KABKOTA_PATH, output_path=OUTPUT_PATH):
    """
    Hitung daftar kab/kota berstatus bahaya, simpan ke output_path (JSON).
    Return: dict yang sama dengan isi file output.
    """
    # 1. Baca pixel risiko
    with open(risk_path, "r", encoding="utf-8") as f:
        risk = json.load(f)

    pixel_geoms = []
    pixel_info = []
    pixel_dilewati = 0
    for ft in risk["features"]:
        g = perbaiki_geometri(shape(ft["geometry"]))
        if g is None:
            pixel_dilewati += 1
            continue
        pixel_geoms.append(g)
        p = ft["properties"]
        pixel_info.append({
            "status": p["status"],
            "rain": p["rain"],
            "duration_h": p["duration_h"],
        })
    print(f"Pixel dibaca: {len(pixel_geoms)} (dilewati karena geometri rusak: {pixel_dilewati})")

    tree = STRtree(pixel_geoms)

    # 2. Baca batas kab/kota
    with open(kabkota_path, "r", encoding="utf-8") as f:
        kab = json.load(f)
    print(f"Kab/kota dibaca: {len(kab['features'])}")

    # 3. Rangkum per kab/kota
    hasil = []
    peringatan = 0

    for ft in kab["features"]:
        props = ft["properties"]
        nama = props.get(FIELD_KABKOTA)

        poly = perbaiki_geometri(shape(ft["geometry"]))
        if poly is None:
            print(f"[PERINGATAN] Geometri {nama} tidak bisa diperbaiki, dilewati")
            peringatan += 1
            continue

        total_area = 0.0
        hazard_area = 0.0
        terpilih = []   # pixel yang dianggap benar-benar masuk kab/kota ini

        for idx in tree.query(poly, predicate="intersects"):
            try:
                irisan = pixel_geoms[idx].intersection(poly).area
            except Exception as e:
                print(f"[PERINGATAN] Gagal hitung irisan di {nama}: {e}")
                peringatan += 1
                continue

            if irisan <= 0:
                continue
            total_area += irisan

            info = pixel_info[idx]
            if info["status"] >= STATUS_HAZARD_MIN:
                hazard_area += irisan

            # abaikan pixel yang cuma nyenggol pojok
            if irisan / min(pixel_geoms[idx].area, poly.area) >= MIN_OVERLAP_RATIO:
                terpilih.append(info)

        if not terpilih:
            continue

        # pixel dengan status tertinggi (kalau seri, hujan terbesar)
        puncak = max(terpilih, key=lambda p: (p["status"], p["rain"]))
        if puncak["status"] < STATUS_HAZARD_MIN:
            continue   # tidak hazard, tidak masuk list

        minx, miny, maxx, maxy = poly.bounds
        hasil.append({
            "kabkota": nama,
            "provinsi": props.get(FIELD_PROVINSI),
            "status": puncak["status"],
            "status_label": STATUS_LABEL[puncak["status"]],
            "rain_max": round(puncak["rain"], 2),
            "duration_h": puncak["duration_h"],
            "hazard_pct": round(hazard_area / total_area * 100, 1) if total_area else 0,
            "bounds": [[miny, minx], [maxy, maxx]],   # format Leaflet [[lat,lon],[lat,lon]]
        })

    hasil.sort(key=lambda r: (-r["status"], -r["rain_max"]))

    # 4. Simpan
    meta = risk.get("metadata", {})
    output = {
        "reference_date": meta["reference_date"],
        "reference_datetime": meta.get("reference_datetime"),
        "total": len(hasil),
        "regions": hasil,
    }
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False)

    # 5. Ringkasan (buat ngecek)
    print(f"\nJumlah peringatan: {peringatan}")
    print(f"Kab/kota terdeteksi hazard: {len(hasil)}")
    for r in hasil[:15]:
        print(f"  {r['status_label']:<10} {str(r['kabkota']):<28} {str(r['provinsi']):<22} "
              f"{r['rain_max']:>7} mm  {r['hazard_pct']:>5}% wilayah")
    if len(hasil) > 15:
        print(f"  ... dan {len(hasil) - 15} lainnya")
    print(f"\nDisimpan di: {output_path}")

    return output


def _path_data(nama):
    """Nama file tanpa folder dianggap ada di public/data."""
    return nama if os.path.isabs(nama) else os.path.join(DATA_DIR, nama)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Daftar kab/kota berstatus bahaya")
    parser.add_argument("--risk", default=RISK_PATH, help="file GeoJSON pixel risiko (input)")
    parser.add_argument("--kabkota", default=KABKOTA_PATH, help="file GeoJSON batas kab/kota")
    parser.add_argument("--output", default=OUTPUT_PATH, help="file JSON hasil")
    a = parser.parse_args()

    hitung_wilayah(_path_data(a.risk), _path_data(a.kabkota), _path_data(a.output))