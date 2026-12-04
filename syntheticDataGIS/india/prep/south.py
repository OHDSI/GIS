import glob, numpy as np, geopandas as gpd, xarray as xr, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from shapely import points
g = gpd.read_file("/b/geoBoundaries-IND-ADM2.geojson")
s = gpd.read_file("/b/geoBoundaries-IND-ADM1.geojson")
print("ADM1 names:", sorted(s.shapeName.tolist()))
g["rep"] = g.representative_point()
j = gpd.sjoin(gpd.GeoDataFrame(g[["shapeID","rep"]], geometry="rep", crs=4326), s[["shapeName","geometry"]], predicate="within")
g = g.merge(j[["shapeID","shapeName"]].rename(columns={"shapeName":"state"}), on="shapeID", how="left", suffixes=("",""))
print("districts without a state:", int(g.state.isna().sum()), g.loc[g.state.isna(),"shapeName"].tolist()[:10])
south_states = ["Tamil Nadu","Kerala","Karnataka","Andhra Pradesh","Telangana","Puducherry"]
sg = g[g.state.isin(south_states)].copy()
print("south districts:", len(sg)); print(sg.groupby("state").size().to_dict())
print("dup names in south:", sg.shapeName[sg.shapeName.duplicated(keep=False)].tolist())
print("bounds", [round(x,2) for x in sg.total_bounds])
sa = sg.to_crs(6933); sg["km2"] = sa.area/1e6
print("km2 min/median/max", sg.km2.min().round(1), sg.km2.median().round(0), sg.km2.max().round(0))
def cover(lon, lat, valid):
    LON, LAT = np.meshgrid(lon, lat); ok = valid.ravel()
    pts = gpd.GeoDataFrame(geometry=points(LON.ravel()[ok], LAT.ravel()[ok]), crs=4326)
    jj = gpd.sjoin(pts, sg[["shapeID","geometry"]], predicate="within")
    return jj.groupby("shapeID").size().reindex(sg.shapeID, fill_value=0).values
t = xr.open_dataset(sorted(glob.glob("/e/*2018_03.nc"))[0])["t2m"].isel(valid_time=0)
ct = cover(t.longitude.values, t.latitude.values, np.isfinite(t.values))
p = xr.open_dataset(sorted(glob.glob("/p/*201803-201803.nc"))[0])["PM25"].sel(lat=slice(6,20), lon=slice(68,86))
cp = cover(p.lon.values, p.lat.values, (p.values > 0).astype(bool))
for n,c in [("ERA5-Land",ct),("ACAG",cp)]:
    print(n,"zero-cell:",int((c==0).sum()), sg.shapeName[c==0].tolist(), "| <3:", int((c<3).sum()), "| median", int(np.median(c)))
fig, ax = plt.subplots(figsize=(7,8))
sg.plot(ax=ax, column="km2", cmap="Blues", edgecolor="#555", linewidth=.3)
for nm in ["Chennai"]:
    r=sg[sg.shapeName==nm]; r.plot(ax=ax, color="#d62728")
ax.set_axis_off(); ax.set_title(f"Southern study region: {len(sg)} districts (Chennai in red)")
plt.tight_layout(); plt.savefig("/b/south_districts.png", dpi=110)
sg[["shapeID","shapeName","state","km2"]].to_csv("/b/south_districts.csv", index=False)
