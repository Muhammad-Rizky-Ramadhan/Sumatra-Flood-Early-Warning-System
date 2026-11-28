import json, glob, os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FOLDER_INPUT = os.path.join(BASE_DIR, "batas_kabupaten")
OUTPUT = os.path.join(os.path.dirname(BASE_DIR), "s-hydra", "public", "data", "sumatra_kabkota.geojson")

fitur = []
for path in sorted(glob.glob(os.path.join(FOLDER_INPUT, "*.geojson"))):
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    print(os.path.basename(path), "->", len(d["features"]), "kab/kota")
    fitur.extend(d["features"])

print("\nContoh properti satu feature:")
print(fitur[0]["properties"])

os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
with open(OUTPUT, "w", encoding="utf-8") as f:
    json.dump({"type": "FeatureCollection", "features": fitur}, f, ensure_ascii=False)

print("\nTotal kab/kota:", len(fitur))
print("Disimpan di:", OUTPUT)