# VOLTERRA Dataset Documentation

## Authentic Data Sources

### 1. UCI Individual Household Electric Power Consumption
- **Source**: https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption
- **License**: CC BY 4.0
- **Attribution**: Georges Hebrail & Alice Berard, EDF R&D, Clamart, France
- **Sampling Interval**: 1 minute
- **Measurements**: `Date`, `Time`, `Global_active_power` (kW), `Global_reactive_power` (kVAR), `Voltage` (V), `Global_intensity` (A), `Sub_metering_1..3` (Wh)
- **Built-in Importer**: `POST /api/v1/datasets/import-uci` or `python backend/scripts/download_sample_datasets.py`

### 2. REFIT Electrical Load Measurements (Cleaned)
- **Source**: https://pureportal.strath.ac.uk/en/datasets/refit-electrical-load-measurements-cleaned/
- **License**: CC BY 4.0 (University of Strathclyde)
- **Attribution**: Murray, D., Stankovic, L. & Stankovic, V. (2017), Scientific Data 4, 160122
- **Sampling Interval**: 8 seconds
- **Measurements**: `Time`, `Unix`, `Aggregate` (W), `Appliance1`..`Appliance9` (W)
- **Ingestion**: Upload REFIT CSV via **Dataset Management** selecting `REFIT Electrical Format`; VOLTERRA automatically maps `Aggregate` (W) and generates per-appliance hourly rollups (`appliance:Appliance1..9`).

## Data Ingestion Pipeline & Rules
1. Supports `.csv`, `.txt` (`;`, `,`, `\t` auto-detected), `.xlsx`, `.xls`, and `.zip`.
2. Detects missing markers (`?`, `NA`, `null`, blank), duplicate timestamps, and invalid values (negative power/current, out-of-range voltage `< 50V` or `> 1000V`, invalid PF outside `[0, 1]`).
3. Normalizes power to Watts (`active_power_w`) and derives `energy_kwh` using observed median sampling interval `dt_hours` if explicit `energy_kwh` is absent.
4. Preserves `origin_type = HISTORICAL`, `dataset_id`, and `household_or_site_key` so distinct households/datasets are never silently merged.
