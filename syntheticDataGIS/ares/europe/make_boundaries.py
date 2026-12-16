#!/usr/bin/env python3
"""Builds the two boundary packs the ARES Geographic Exposures report uses for the European example.

  boundaries_county.geojson  NUTS 3 regions, feature id = NUTS_ID (e.g. NL332)
  boundaries_state.geojson   NUTS 2 regions, feature id = NUTS_ID (e.g. NL33)

The region id schemes are 'custom', so the packs ship with the release. Source: GISCO NUTS 2021,
1:20 million generalised (already simplified for display), downloaded to raw/ by fetch_raw.sh.
Usage: make_boundaries.py <raw dir> <out dir>
"""
import json, sys
from shapely.geometry import shape, mapping

raw, out = sys.argv[1:3]
COUNTRIES = {"NL", "ES", "PL", "AT"}   # IT and DE are not in Eurostat ilc_mdsd08 at NUTS 2
DROP = {"ES70", "ES63", "ES64"}   # Canarias, Ceuta, Melilla: far from the mainland and would shrink the map
ATTRIBUTION = ("Eurostat GISCO, NUTS 2021 regions, 1:20 million (c) EuroGeographics for the administrative boundaries; "
               "reproduction authorised with acknowledgement of the source. Mainland Europe; countries without data are drawn grey.")

# The packs draw all of mainland Europe so that regions without data show up grey in ARES; only COUNTRIES have persons.
# Mainland = representative point inside this box (drops the Canaries, Madeira, Azores, French overseas regions,
# Svalbard and Iceland); Turkey is left out so the map is not stretched east.
BOX = (-12, 34, 35, 72)
def mainland(g, p):
    pt = g.representative_point()
    return p["CNTR_CODE"] != "TR" and BOX[0] <= pt.x <= BOX[2] and BOX[1] <= pt.y <= BOX[3] and p["NUTS_ID"][:4] not in DROP

def load(level, only_cohort=False):
    gj = json.load(open(f"{raw}/nuts_l{level}.geojson"))
    rows = []
    for f in gj["features"]:
        p = f["properties"]; g = shape(f["geometry"])
        if mainland(g, p) and (not only_cohort or p["CNTR_CODE"] in COUNTRIES):
            rows.append((p, g))
    return rows

def rnd(c):   # 4 decimals (~10 m) keeps the packs small
    return [round(c[0], 4), round(c[1], 4)] if isinstance(c[0], float) else [rnd(x) for x in c]

def write(rows, name, level):
    feats = []
    for p, g in rows:
        pt = g.representative_point()
        feats.append({"type": "Feature",
                      "properties": {"id": p["NUTS_ID"], "name": p["NAME_LATN"], "cx": round(pt.x, 3), "cy": round(pt.y, 3)},
                      "geometry": {"type": mapping(g)["type"], "coordinates": rnd(mapping(g)["coordinates"])}})
    gj = {"type": "FeatureCollection", "features": feats, "attribution": ATTRIBUTION,
          "license": "Eurostat GISCO reuse notice (attribution)", "ares": {"aspectScale": 0.66}}  # cos(~49 deg)
    with open(f"{out}/{name}", "w") as f:
        json.dump(gj, f, separators=(",", ":"))
    print(name, len(feats), "features")

county, state = load(3), load(2)
write(county, "boundaries_county.geojson", 3)
write(state, "boundaries_state.geojson", 2)
county = load(3, only_cohort=True)
# lookup used by the cohort builder: NUTS3 -> NUTS2, country, degree of urbanisation (GISCO URBN_TYPE: 1 cities, 2 towns and suburbs, 3 rural)
with open(f"{out}/nuts3_lookup.csv", "w") as f:
    f.write("nuts3,nuts2,country,name,degurba\n")
    for p, _ in sorted(county, key=lambda r: r[0]["NUTS_ID"]):
        f.write(f'{p["NUTS_ID"]},{p["NUTS_ID"][:4]},{p["CNTR_CODE"]},"{p["NAME_LATN"]}",{p["URBN_TYPE"]}\n')
