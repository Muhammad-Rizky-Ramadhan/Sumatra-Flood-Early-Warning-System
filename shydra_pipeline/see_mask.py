import xarray as xr
import matplotlib.pyplot as plt

# 1) buka file dulu (ini yang membuat variabel ds)
ds = xr.open_dataset("GPM_IMERG_LandSeaMask.2.nc4")

# 2) ambil area Sumatra + Bangka Belitung
sumatra = ds["landseamask"].sel(lon=slice(95, 108.6), lat=slice(-6, 6))

# 3) gambar (x="lon", y="lat" supaya sumbunya tidak tertukar)
sumatra.plot(x="lon", y="lat", cmap="Blues")
plt.title("Persen air (0 = darat, 100 = laut)")
plt.show()

# 4) cek rentang nilai, harus 0 dan 100
print(float(ds["landseamask"].min()), float(ds["landseamask"].max()))