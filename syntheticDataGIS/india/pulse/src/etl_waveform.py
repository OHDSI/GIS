"""Step 2 - WFDB headers + export manifest -> Waveform Extension tables (occurrence, registry, channel metadata) and concept.csv.
Wearable recordings are not hospital visits, so visit_occurrence_id is empty."""
import datetime as dt, pandas as pd, wfdb
from common import *


def main():
    man = pd.read_csv(SRC / "recording_manifest.csv", parse_dates=["acquisition_datetime"]).sort_values("accession").reset_index(drop=True)
    occ, reg, chan = [], [], []; cm = 0
    for n, row in man.iterrows():
        oid, h = n + 1, wfdb.rdheader(str(WFDB / row.accession))
        start = dt.datetime.combine(h.base_date, h.base_time); assert start == row.acquisition_datetime
        end = start + dt.timedelta(seconds=h.sig_len / h.fs)
        occ.append(dict(waveform_occurrence_id=oid, waveform_occurrence_concept_id=C_DIAGNOSTIC_ECG, person_id=int(row.person_id),
                        waveform_occurrence_start_datetime=start, waveform_occurrence_end_datetime=end, visit_occurrence_id="", visit_detail_id="",
                        preceding_waveform_occurrence_id="", waveform_format_concept_id=C_WFDB, waveform_occurrence_source_value=row.accession,
                        num_of_files=2, waveform_format_source_value="WFDB"))
        for ext, cid in ((".hea", C_HEA), (".dat", C_DAT)):
            rid = len(reg) + 1
            reg.append(dict(waveform_registry_id=rid, waveform_occurrence_id=oid, waveform_feature_id="", person_id=int(row.person_id),
                            waveform_file_start_datetime=start, waveform_file_end_datetime=end, visit_occurrence_id="", visit_detail_id="",
                            file_extension_concept_id=cid, file_extension_source_value=ext,
                            waveform_source_file_uri=row.export_path.replace(".hea", ext), waveform_target_file_uri=f"wfdb/{row.accession}{ext}"))
            if ext == ".dat":
                for src, c, val, uc, us in (("sampling_rate", C_SAMPLERATE, h.fs, C_SPS, "sps"), ("resolution", C_RESOLUTION, h.adc_gain[0], C_ADU_PER_MV, "ADU/mV")):
                    cm += 1
                    chan.append(dict(waveform_channel_metadata_id=cm, waveform_registry_id=rid, procedure_occurrence_id="", device_exposure_id="",
                                     waveform_channel_source_value=f"Lead {LEAD}", channel_concept_id=C_LEAD_II, metadata_source_value=src,
                                     metadata_concept_id=c, value_as_number=val, value_as_concept_id="", value_as_string="", unit_concept_id=uc, unit_source_value=us))
    o = pd.DataFrame(occ).sort_values(["person_id", "waveform_occurrence_start_datetime"])
    o["preceding_waveform_occurrence_id"] = o.groupby("person_id").waveform_occurrence_id.shift(1).astype("Int64")
    o.sort_values("waveform_occurrence_id").to_csv(WFE / "waveform_occurrence.csv", index=False)
    pd.DataFrame(reg).to_csv(WFE / "waveform_registry.csv", index=False); pd.DataFrame(chan).to_csv(WFE / "waveform_channel_metadata.csv", index=False)
    cc = {**{k: (*v, "WAVEFORM") for k, v in STANDARD.items()}, **{k: (*v, "TutorialLocal") for k, v in LOCAL.items()}}
    pd.DataFrame([dict(concept_id=k, concept_name=v[0], domain_id=v[1], vocabulary_id=v[2]) for k, v in sorted(cc.items())]).to_csv(OMOP / "concept.csv", index=False)
    print(f"occurrences={len(occ)} registry={len(reg)} channel_metadata={len(chan)}")


if __name__ == "__main__":
    main()
