import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio import features
from rasterio.windows import from_bounds
g = gpd.read_file("/b/geoBoundaries-IND-ADM2.geojson")
d = pd.read_csv("/b/south_districts.csv")
g = g.merge(d[["shapeID","state"]], on="shapeID")
src = rasterio.open("/pop/ind_ppp_2020_constrained.tif")
print("raster", src.shape, src.crs, "res", src.res, "nodata", src.nodata, "dtype", src.dtypes[0])
rows=[]
for _, r in g.iterrows():
    w = from_bounds(*r.geometry.bounds, transform=src.transform).round_offsets().round_lengths()
    a = src.read(1, window=w, masked=True)
    m = features.geometry_mask([r.geometry], out_shape=a.shape, transform=src.window_transform(w), invert=True, all_touched=False)
    v = np.where(m & ~np.ma.getmaskarray(a), a.filled(0), 0)
    rows.append((r.shapeID, r.shapeName, r.state, float(v.sum())))
o = pd.DataFrame(rows, columns=["shapeID","district","state","pop2020"])
o.to_csv("/b/south_districts_pop2020.csv", index=False)
print("total south pop (M):", round(o.pop2020.sum()/1e6,1))
print((o.groupby("state").pop2020.sum()/1e6).round(1).to_dict())
print(o.sort_values("pop2020", ascending=False).head(5)[["district","pop2020"]].round(0).values.tolist())
print(o.sort_values("pop2020").head(5)[["district","pop2020"]].round(0).values.tolist())
print("zero-pop districts:", o.district[o.pop2020<1].tolist())
print("Chennai:", round(o.loc[o.district=="Chennai","pop2020"].sum()))
