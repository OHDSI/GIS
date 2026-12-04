import glob, numpy as np, pandas as pd, geopandas as gpd, xarray as xr
D="/d"
g=gpd.read_file(f"{D}/boundaries/geoBoundaries-IND-ADM2.geojson")
s=pd.read_csv(f"{D}/boundaries/south_districts.csv")
g=g.merge(s[["shapeID","state"]],on="shapeID").reset_index(drop=True)
ids=g.shapeID.tolist()

def cellmap(lat,lon,valid):
    """district index per grid cell (-1 none) by cell-centre-in-polygon; nearest valid cell fallback."""
    LON,LAT=np.meshgrid(lon,lat)
    pts=gpd.GeoDataFrame(geometry=gpd.points_from_xy(LON.ravel(),LAT.ravel()),crs=g.crs)
    j=gpd.sjoin(pts,g[["geometry"]],how="left",predicate="within")
    j=j[~j.index.duplicated()]
    idx=j.index_right.fillna(-1).astype(int).values.reshape(LON.shape)
    idx=np.where(valid,idx,-1)
    fb={}
    for i in range(len(g)):
        if not (idx==i).any():
            p=g.geometry[i].representative_point()
            d=(LON-p.x)**2+(LAT-p.y)**2; d=np.where(valid,d,np.inf)
            k=np.unravel_index(np.argmin(d),d.shape); fb[i]=k
    return idx,fb
def zonal(arr,idx,fb):
    out=np.full(len(g),np.nan)
    for i in range(len(g)):
        m=idx==i
        out[i]=arr[m].mean() if m.any() else arr[fb[i]]
    return out,{i:int((idx==i).sum()) for i in range(len(g))}

# --- PM2.5
rows=[]; idx=None
for f in sorted(glob.glob(f"{D}/acag_pm25_v6gl03_0p10/*.nc")):
    ds=xr.open_dataset(f); ds=ds.sel(lat=slice(5,22),lon=slice(72,89))
    a=ds.PM25.values.astype(float); a[a<0]=np.nan
    if idx is None:
        idx,fb=cellmap(ds.lat.values,ds.lon.values,~np.isnan(a))
    v,n=zonal(a,idx,fb)
    ym=f.split(".")[-2].split("-")[0]
    for i in range(len(g)): rows.append((ids[i],int(ym[:4]),int(ym[4:]),v[i],n[i]))
pm=pd.DataFrame(rows,columns=["shapeID","year","month","pm25","n_cells_pm"])
print("pm rows",len(pm),"nan",pm.pm25.isna().sum(),"range",pm.pm25.min(),pm.pm25.max())

# --- temperature daily max
rows=[]; idx=None
for f in sorted(glob.glob(f"{D}/era5land_t2m/*.nc")):
    ds=xr.open_dataset(f).sel(latitude=slice(22,5),longitude=slice(72,89))
    dm=(ds.t2m.groupby(ds.valid_time.dt.floor("D")).max()-273.15)
    days=pd.to_datetime(dm.floor.values if hasattr(dm,'floor') else dm["floor"].values)
    arr=dm.values
    if idx is None:
        idx,fbt=cellmap(ds.latitude.values,ds.longitude.values,~np.isnan(arr[0]))
    for t,day in enumerate(days):
        v,n=zonal(arr[t],idx,fbt)
        for i in range(len(g)): rows.append((ids[i],day,v[i],n[i]))
dd=pd.DataFrame(rows,columns=["shapeID","date","tmax_c","n_cells_t"])
print("daily rows",len(dd),"nan",dd.tmax_c.isna().sum(),"days",dd.date.nunique(),dd.date.min(),dd.date.max())
dd[["shapeID","date","tmax_c"]].round({"tmax_c":2}).to_csv(f"{D}/exposure_daily_tmax.csv",index=False)
thr=dd.groupby("shapeID").tmax_c.quantile(0.95).rename("p95_c")
dd=dd.join(thr,on="shapeID")
dd["hot_p95"]=dd.tmax_c>dd.p95_c; dd["hot_40"]=dd.tmax_c>=40
dd["year"]=dd.date.dt.year; dd["month"]=dd.date.dt.month
tm=dd.groupby(["shapeID","year","month"]).agg(tmax_mean=("tmax_c","mean"),hot_days_p95=("hot_p95","sum"),hot_days_40=("hot_40","sum"),n_days=("date","count")).reset_index()
out=pm.merge(tm,on=["shapeID","year","month"]).merge(s[["shapeID","shapeName","state"]],on="shapeID")
out.to_csv(f"{D}/exposure_district_month_south.csv",index=False)
thr.reset_index().to_csv(f"{D}/boundaries/south_district_tmax_p95.csv",index=False)
print(out.shape); print(out.describe().round(2).T)
print("districts w/o cells PM:",[g.shapeName[i] for i in fb],"T:",[g.shapeName[i] for i in fbt])
print("n_days mismatch:",(out.n_days!=pd.to_datetime(dict(year=out.year,month=out.month,day=1)).dt.days_in_month).sum())
