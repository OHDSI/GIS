"""Step 3b - the gaiaDB link: keep the external_exposure rows of the 300 pulse persons from the Gaia build (out/gaia/external_exposure.csv)."""
import pandas as pd
from common import *
man = pd.read_csv(SRC / "recording_manifest.csv"); keep = set(man.person_id)
src = INDIA / "out" / "gaia" / "external_exposure.csv"
parts = [c[c.person_id.isin(keep)] for c in pd.read_csv(src, chunksize=1_000_000)]
x = pd.concat(parts).sort_values(["person_id", "exposure_source_value", "exposure_start_date"])
x.to_csv(SRC / "external_exposure_pulse.csv", index=False); print(len(x), "exposure rows for", x.person_id.nunique(), "persons")
