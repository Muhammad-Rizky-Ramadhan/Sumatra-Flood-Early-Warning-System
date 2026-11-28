"""
status_semua.py
Hitung status (0-4) SEMUA kab/kota per hari dari sumatra_risk_YYYYMMDD.geojson
di arsip_historis/. Khusus untuk pengujian (tabel level x lag).
Tidak mengubah wilayah_hazard.py maupun file hasil lainnya.
"""
import os
import glob
import json
from shapely.geometry import shape
from shapely.strtree import STRtree

from wilayah_hazard import (perbaiki_geometri, KABKOTA_PATH, FIELD_KABKOTA,
                            FIELD_PROVINSI, MIN_OVERLAP_RATIO)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(BASE_DIR, "arsip_historis")


def baca_kabkota(path):
    with open(path, "r", encoding="utf-8") as f:
        kab = json.load(f)
    hasil = []
    for ft in kab["features"]:
        nama = ft["properties"].get(FIELD_KABKOTA)
        poly = perbaiki_geometri(shape(ft["geometry"]))
        if poly is None:
            print(f"[PERINGATAN] Geometri {nama} tidak bisa diperbaiki, dilewati")
            continue
        hasil.append((nama, ft["properties"].get(FIELD_PROVINSI), poly))
    return hasil


def status_per_kabkota(risk_path, kabkota):
    with open(risk_path, "r", encoding="utf-8") as f:
        risk = json.load(f)

    geoms, info = [], []
    for ft in risk["features"]:
        g = perbaiki_geometri(shape(ft["geometry"]))
        if g is None:
            continue
        geoms.append(g)
        info.append((ft["properties"]["status"], ft["properties"]["rain"]))
    tree = STRtree(geoms)

    status, tanpa_pixel = {}, []
    for nama, prov, poly in kabkota:
        terpilih = []
        for idx in tree.query(poly, predicate="intersects"):
            irisan = geoms[idx].intersection(poly).area
            if irisan > 0 and irisan / min(geoms[idx].area, poly.area) >= MIN_OVERLAP_RATIO:
                terpilih.append(info[idx])
        if terpilih:
            status[nama] = max(terpilih)[0]     # status tertinggi
        else:
            status[nama] = 0                    # tidak tertutup pixel -> dianggap Aman
            tanpa_pixel.append(nama)
    return status, tanpa_pixel


if __name__ == "__main__":
    kabkota = baca_kabkota(KABKOTA_PATH)
    print(f"Kab/kota dibaca: {len(kabkota)}")

    for risk in sorted(glob.glob(os.path.join(FOLDER, "sumatra_risk_*.geojson"))):
        ymd = os.path.basename(risk)[len("sumatra_risk_"):-len(".geojson")]
        status, tanpa = status_per_kabkota(risk, kabkota)
        out = os.path.join(FOLDER, f"status_semua_{ymd}.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"tanggal": ymd, "status": status, "tanpa_pixel": tanpa},
                      f, ensure_ascii=False)

        hitung = {lv: sum(1 for s in status.values() if s == lv) for lv in range(5)}
        print(f"{ymd}: {hitung}  | tanpa pixel: {len(tanpa)}")