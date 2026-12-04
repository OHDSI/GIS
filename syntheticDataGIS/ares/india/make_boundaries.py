#!/usr/bin/env python3
"""Builds the two boundary packs the ARES Geographic Exposures report uses for the India example.

  boundaries_county.geojson  districts (geoBoundaries gbOpen ADM2, ODbL), feature id = shapeID
  boundaries_state.geojson   states, dissolved from those districts, feature id = ISO 3166-2:IN code

The region id schemes are 'custom', so the packs ship with the release. Geometries are simplified
for the browser. Usage: make_boundaries.py <ADM2 geojson> <south_districts_pop2020.csv> <out dir>
"""
import json, sys
import geopandas as gpd, pandas as pd

adm2, districts, out = sys.argv[1:4]
DROP = {"Yanam", "Karaikal", "Mahe"}   # enclaves left out of the synthetic cohort (see india/model.py)
ISO = {"Andhra Pradesh": "AP", "Karnataka": "KA", "Kerala": "KL", "Puducherry": "PY", "Tamil Nadu": "TN", "Telangana": "TG"}

d = pd.read_csv(districts)
d = d[~d.district.isin(DROP)]
g = gpd.read_file(adm2)[["shapeID", "geometry"]].merge(d, on="shapeID")
g["id"] = g.shapeID
g["name"] = g.district
g["state_id"] = g.state.map(ISO)
assert g.state_id.notna().all() and len(g) == len(d)

ATTRIBUTION = ("Adapted from geoBoundaries gbOpen IND ADM2 (boundary ID IND-ADM2-76128533; source Pathways Data Pvt. Ltd., lgdirectory.gov.in), "
               "licensed ODbL 1.0; geometries simplified" + ", states dissolved from districts. Runfola et al. 2020, PLoS ONE 15(4): e0231866.")

def write(df, name, aspect=0.97):
    df = df.copy()
    df["geometry"] = df.geometry.simplify(0.01, preserve_topology=True)
    df["cx"] = df.geometry.representative_point().x.round(3)
    df["cy"] = df.geometry.representative_point().y.round(3)
    gj = json.loads(df[["id", "name", "cx", "cy", "geometry"]].to_json())
    gj["attribution"] = ATTRIBUTION
    gj["license"] = "ODbL-1.0"
    gj["ares"] = {"aspectScale": aspect}   # lon/lat pack: shrink x by cos(latitude ~ 14 deg)
    with open(f"{out}/{name}", "w") as f:
        json.dump(gj, f, separators=(",", ":"))
    print(name, len(df), "features")

write(g, "boundaries_county.geojson")
s = g.dissolve(by="state_id", as_index=False)
s["id"] = s.state_id
s["name"] = s.state
write(s, "boundaries_state.geojson")
