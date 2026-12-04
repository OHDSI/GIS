import calendar, sys, time
from pathlib import Path
import cdsapi

OUT = Path("/data")
HOURS = [f"{h:02d}:00" for h in range(5, 13)]   # 05:00-12:00 UTC
AREA = [37.5, 68, 6, 98]                        # N, W, S, E

# usage: fetch_era5land.py START_YEAR END_YEAR [MONTH]
y0, y1 = int(sys.argv[1]), int(sys.argv[2])
months = [int(sys.argv[3])] if len(sys.argv) > 3 else range(1, 13)

client = cdsapi.Client()
for year in range(y0, y1 + 1):
    for month in months:
        target = OUT / f"era5land_t2m_{year}_{month:02d}.nc"
        if target.exists():
            continue
        tmp = target.with_suffix(".part")
        t = time.time()
        client.retrieve("reanalysis-era5-land", {
            "variable": ["2m_temperature"],
            "year": str(year), "month": f"{month:02d}",
            "day": [f"{d:02d}" for d in range(1, calendar.monthrange(year, month)[1] + 1)],
            "time": HOURS,
            "data_format": "netcdf", "download_format": "unarchived",
            "area": AREA,
        }, str(tmp))
        tmp.rename(target)
        print(f"saved {target.name} {target.stat().st_size/1e6:.1f} MB in {time.time()-t:.0f}s", flush=True)
