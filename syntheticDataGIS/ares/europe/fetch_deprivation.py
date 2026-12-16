#!/usr/bin/env python3
"""Eurostat ilc_mdsd08 (material and social deprivation rate, % of population, NUTS 2) -> deprivation_nuts2.csv
for the NUTS 2 regions in nuts3_lookup.csv. Usage: fetch_deprivation.py <ilc_mdsd08 JSON-stat> <nuts3_lookup.csv> <out csv>"""
import csv, json, sys
src, lookup, out = sys.argv[1:4]
d = json.load(open(src))
geo = list(d["dimension"]["geo"]["category"]["index"]); years = list(d["dimension"]["time"]["category"]["index"])
want = {r["nuts2"] for r in csv.DictReader(open(lookup))}
rows = []
for k, v in d["value"].items():
    k = int(k); g, y = geo[k // len(years)], years[k % len(years)]
    if g in want: rows.append((g, int(y), v))
rows.sort()
with open(out, "w") as f:
    f.write("nuts2,year,deprivation_rate_pct\n")
    for r in rows: f.write(f"{r[0]},{r[1]},{r[2]}\n")
have = {r[0] for r in rows}
print(len(rows), "rows;", len(have), "of", len(want), "NUTS2 regions have data; missing:", sorted(want - have))
print("years:", sorted({r[1] for r in rows}))
