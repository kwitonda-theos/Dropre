# DroPre: progress and data report

_As of 11 December 2026. Covers build-plan features 1-9 (data foundation) and
what the data shows before any model is trained._

## 1. Summary

DroPre will forecast, before each rainy season starts, the probability that a
Rwandan district gets an unusually low seasonal rainfall total. It covers the 30
districts and two seasons a year: Season A (September-December rains) and Season B
(March-May rains). Forecasts will be shown on a map-first planning dashboard as
decision support, not as an official warning.

**Where we are:** the data foundation is finished. Rainfall, temperature,
humidity, soil moisture and climate indices are downloaded and averaged to
districts. Drought labels exist for every district and season from 1981 to 2025,
they have been checked against reports and survey yields, and leak-free model
inputs are built. No model has been trained yet. Baselines (feature 10) are next.

**Main findings so far:**

- Drought is not rare: about **13% of Season A** and **15% of Season B**
  district-seasons are moderate drought or worse.
- Drought is **regional, not local.** District rainfall moves together: the
  average correlation between two districts' seasonal SPI is 0.65 in Season A and
  0.71 in Season B. In practice that means about **45 independent examples per
  season**, not 1,350.
- **Season A shows a usable signal; Season B shows almost none.** The strongest
  Season A signals are the previous season's rainfall and deep soil moisture
  (r about 0.2-0.25).
- **The Indian Ocean Dipole is the best Season A predictor we have but cannot yet
  use in time.** The July DMI correlates with Season A rainfall at r = 0.36
  (p = 0.02). Our DMI source is published about 6 months late, so the forecast
  sees January's value instead (r = 0.08).
- The labels measure **seasonal rainfall shortfall**. They do not match reported
  drought damage well, so the forecast must be worded that way.

## 2. Progress

Features are numbered as in [build-plan.md](../blueprint/build-plan.md). IDs 2, 24
and 25 are retired.

| # | Feature | Status |
|---|---|---|
| 1 | Project setup (folders, pinned pipeline requirements) | Done |
| 3 | District boundaries (30 polygons, clean joins) | Done |
| 4 | Rainfall: CHIRPS v3, area-weighted district averages (no cropland weighting) | Done |
| 5 | ERA5-Land: temperature, humidity, VPD, soil moisture | Done |
| 6 | Climate indices: ONI and DMI | Done |
| 7 | Drought labels: monthly SPI/SPEI and season labels | Done |
| 8 | Label checks against reported droughts and survey yields | Done |
| 9 | Leak-free features dated before each issue date | Done |
| 10 | Baselines: historical rate, persistence, logistic regression | **Next** |
| 11 | Testing framework: year-blocked splits, Brier skill, reliability | To do |
| 12 | Random Forest | To do |
| 13 | XGBoost | To do |
| 14 | Calibration and risk tiers | To do |
| 15 | Rainfall validation against Meteo Rwanda stations | Waiting for data |
| 16 | Vulnerability layer | To do |
| 17 | Scheduled prediction pipeline | To do |
| 26 | Forecast API (FastAPI) | To do |
| 18-21 | Dashboard map, district pages, track record, briefs and Kinyarwanda | To do |
| 22-23 | Extra inputs; in-season dry-spell updates | Extensions |

**Milestones:** agree final alert thresholds with users (after 14); a private
Season B 2027 trial forecast; first supervised use at the end of August 2027.

**Outstanding requests:** Meteo Rwanda station data (needed for 15).

## 3. Data sources

All tables join on `district` (30 districts) and, where relevant, `year`, `month`
and `season`. Raw downloads live in `data/raw/` and are not in git.

| Source | What it gives | Coverage | Processed file |
|---|---|---|---|
| geoBoundaries ADM2 | 30 district polygons | Current districts | `data/boundaries/geoBoundaries-RWA-ADM2.geojson` |
| CHIRPS v3 | Monthly rainfall (mm), satellite plus gauges, area-weighted over each district | 1981-2025, monthly | `data/processed/rainfall_district.csv` |
| ERA5-Land | Temperature, dewpoint, relative humidity, VPD, soil moisture at 0-7 cm and 7-28 cm | 1981-2025, monthly | `data/processed/era5land_district_monthly.csv` |
| NOAA CPC | Oceanic Niño Index (ONI), El Niño / La Niña state | 1950 - Nov 2026 | `data/processed/climate_indices.csv` |
| NOAA PSL | Indian Ocean Dipole Mode Index (DMI) | 1870 - May 2026 | `data/processed/climate_indices.csv` |
| NISR Seasonal Agricultural Survey | District yields for 17 crops | Seasons 2016-2025 | `data/processed/sas_district_yields.csv` |
| News and FEWS NET reports | 16 reported drought events, collected by hand | 2012-2022 | `data/events/reported_drought_events.csv` |

Derived tables:

| File | One row per | Rows | Contents |
|---|---|---|---|
| `climate_district_monthly.csv` | district, month | 16,200 | Rainfall plus ERA5-Land columns, plus potential evaporation (Thornthwaite) |
| `spi_district_monthly.csv` | district, month | 16,200 | SPI and SPEI over 1, 3, 4, 6 and 12 months |
| `drought_labels_season.csv` | district, season, year | 2,700 | Season SPI/SPEI and the drought flags (the **target**) |
| `features_season.csv` | district, season, year, feature | 27,000 | The 10 model inputs (the **predictors**), long format |
| `label_check_yields.csv` | district, season, year, crop | 1,000 | Maize and bush bean yield anomalies next to the labels |

Survey yields and reported events are used **only to check the labels**. They are
not model inputs, and survey microdata never enters the repository or the app.

## 4. Target variable

Each example is one **district, season and year**. The target is whether that
season's rainfall total was unusually low.

- **SPI (Standardized Precipitation Index)** expresses a rainfall total as a
  standard score against the district's own history (fitted 1981 onwards).
  0 is normal, -1 is roughly the driest 16% of seasons and -1.5 the driest 7%.
- **Season A** uses the 4-month SPI ending in December (Sep-Dec). **Season B** uses
  the 3-month SPI ending in May (Mar-May).

| Column | Definition | Season A | Season B |
|---|---|---|---|
| **`drought_moderate_or_worse`** (main target) | SPI <= -1.0 | 13.3% | 15.3% |
| `drought_severe_or_worse` | SPI <= -1.5 | 7.1% | 8.2% |
| `spi` | Continuous seasonal SPI | - | - |
| `spei` | Same, using rainfall minus evaporation | - | - |

The classes are imbalanced: most seasons are not droughts. Accuracy would
therefore mislead, so models will be scored on probability quality (Brier skill
score, reliability).

**Where and when droughts happen:**

- Drought years cluster. In Season A, 22 of 45 years have at least one district in
  drought, and only 6 have half or more. The worst were 1993 (93% of districts),
  2008 (77%) and 2005 (73%). In Season B the worst were 1984 and 2000 (93% each),
  then 2014 (87%).
- Drought frequency varies by decade. Season A: 3% of district-seasons in the
  1980s, 22% in the 1990s, 27% in the 2000s, 6% in the 2010s and 3% so far in
  the 2020s. Season B peaks in the 2000s (25%). Training and test periods will
  therefore have different base rates.
- Districts differ less than years. Season A rates run from 7% (Gasabo, Ngoma) to
  22% (Karongi). Season B rates run from 11% (Gisagara, Rulindo) to 22% (Gatsibo).
  Western districts (Karongi, Rutsiro, Nyamasheke) top the list in Season A, and
  eastern ones and Kigali (Gatsibo, Nyagatare, Kicukiro) in Season B.
- The two seasons are nearly independent: a district's Season A and Season B SPI
  in the same year correlate at only 0.23.

## 5. Predictor variables

Every feature uses only data that was **published before the issue date**. Each
value carries a `known_at` date, and the pipeline fails if any `known_at` falls
after the issue date.

| Season | Issue date | Latest climate month available | Latest ONI | Latest DMI |
|---|---|---|---|---|
| A | 31 August | July | July | January |
| B | End of February | December | January | July (previous year) |

Publication lags are 30 days for the district climate data, 15 days for ONI and
193 days for DMI.

| Feature | Source | Meaning |
|---|---|---|
| `oni_latest` | NOAA ONI | Current El Niño (+) / La Niña (-) state |
| `oni_change_3m` | NOAA ONI | ONI now minus 3 months earlier (ENSO building or fading) |
| `dmi_latest` | NOAA DMI | Indian Ocean Dipole state (+ means warmer western Indian Ocean) |
| `dmi_change_3m` | NOAA DMI | DMI trend over 3 months |
| `spi_1` | CHIRPS | Rainfall anomaly of the last available month |
| `spi_3` | CHIRPS | Rainfall anomaly over the last 3 months |
| `spei_3` | CHIRPS + ERA5-Land | 3-month water balance (rain minus evaporation) |
| `soil_l2_anomaly` | ERA5-Land | Deep soil moisture (7-28 cm) z-score for the calendar month |
| `prev_season_spi` | CHIRPS | SPI of the most recent completed rainy season |
| `prev_season_spei` | CHIRPS + ERA5-Land | Same, as water balance |

All 10 features are filled for every row: 1,350 Season A rows (1981-2025) and
1,320 Season B rows (1982-2025, since Season B 1981 would need December 1980).
Season B 2026 also has features but no label yet.

The saved feature file fits SPI and the soil anomaly on all years, which is fine
for inspection. During evaluation, the features are rebuilt for each fold from
the training years only.

## 6. How the data correlates

Method: Pearson correlation (r) between each feature and the seasonal SPI, which
is the continuous form of the target. A positive r means a higher feature value
goes with a wetter season. These numbers are computed on the full 1981-2025
history, so they describe the data. They are not evidence of forecast skill;
that comes from the year-blocked tests in feature 11.

**How to read the significance.** ONI and DMI take the same value for all 30
districts in a year, and district rainfall moves together. The honest sample is
therefore about 45 years, not 1,350 rows. With 45 points, |r| has to reach about
0.29 to be significant at p < 0.05. The "year-level r" column averages the 30
districts in each year before correlating.

### 6.1 Predictors vs target

**Season A (Sep-Dec rains), issue 31 August**

| Feature | r (all rows) | Year-level r | p (year) | Mean in drought seasons | Mean in other seasons |
|---|---|---|---|---|---|
| `prev_season_spi` | **0.23** | 0.25 | 0.09 | -0.65 | 0.10 |
| `prev_season_spei` | **0.23** | 0.25 | 0.09 | -0.64 | 0.10 |
| `soil_l2_anomaly` | **0.18** | 0.24 | 0.11 | -0.15 | 0.02 |
| `spi_1` | 0.16 | 0.22 | 0.14 | -0.14 | 0.00 |
| `spei_3` | 0.12 | 0.15 | 0.33 | -0.12 | 0.02 |
| `oni_change_3m` | 0.11 | 0.14 | 0.36 | -0.01 | 0.00 |
| `spi_3` | 0.11 | 0.13 | 0.38 | -0.10 | 0.02 |
| `oni_latest` | 0.10 | 0.13 | 0.41 | -0.01 | 0.05 |
| `dmi_latest` | 0.06 | 0.08 | 0.61 | 0.00 | -0.02 |
| `dmi_change_3m` | 0.01 | 0.01 | 0.94 | 0.11 | 0.05 |

**Season B (Mar-May rains), issue end of February**

| Feature | r (all rows) | Year-level r | p (year) | Mean in drought seasons | Mean in other seasons |
|---|---|---|---|---|---|
| `dmi_change_3m` | -0.14 | -0.17 | 0.28 | 0.13 | -0.05 |
| `prev_season_spi` | 0.11 | 0.07 | 0.67 | -0.15 | 0.03 |
| `prev_season_spei` | 0.11 | 0.07 | 0.64 | -0.12 | 0.04 |
| `soil_l2_anomaly` | 0.09 | 0.10 | 0.52 | -0.01 | 0.05 |
| `spi_3` | 0.08 | 0.03 | 0.85 | -0.17 | 0.02 |
| `oni_latest` | 0.07 | 0.09 | 0.58 | -0.38 | 0.11 |
| `spei_3` | 0.06 | 0.02 | 0.91 | -0.12 | 0.02 |
| `dmi_latest` | 0.03 | 0.03 | 0.83 | 0.02 | -0.05 |
| `oni_change_3m` | -0.02 | -0.02 | 0.91 | -0.10 | 0.01 |
| `spi_1` | 0.00 | -0.05 | 0.75 | -0.06 | -0.01 |

What this shows:

- **Season A:** all signs point the physically expected way. A dry previous
  season and dry deep soil go with a dry Season A: in drought seasons the previous
  season's SPI averaged -0.65, against +0.10 otherwise. No single feature is
  significant at the year level, but several weak, consistent signals together
  may give the models some skill.
- **Season B:** nothing is close to significant. The Mar-May rains in Rwanda are
  known to be hard to predict from conditions in February. Expect the Season B
  model to struggle to beat the historical rate. The dashboard's "no skill: show
  historical rate" rule exists for this case.
- **Within a year,** district-to-district differences in the climate features
  explain little. The ocean indices cannot explain them at all, because they are
  the same for every district. Most of the predictable signal is about **which
  years** are dry, not **which districts** within a year.

### 6.2 The ocean indices: signal exists but arrives late

Seasonal rainfall averaged over all districts, correlated with each month's index
value:

| Index month | DMI vs Season A SPI | ONI vs Season A SPI |
|---|---|---|
| January | +0.08 (p = 0.61) | -0.04 |
| May | +0.12 (p = 0.42) | -0.01 |
| **July** | **+0.36 (p = 0.02)** | +0.13 |
| August | +0.40 (p = 0.01) | +0.18 |
| October (during the season) | +0.38 (p = 0.01) | +0.20 |
| November (during the season) | +0.43 (p < 0.01) | +0.23 |

- A **positive Indian Ocean Dipole** brings wetter short rains, and a negative one
  drier. This is the strongest physical link in the data. It builds from about
  July, so a July or August value already carries the signal.
- Our DMI file is published about 193 days late. At the 31 August issue date the
  latest value is **January's**, which has no signal. The current `dmi_latest`
  feature is therefore close to useless for Season A.
- ENSO (ONI) has a weaker positive link, which strengthens during the season.
- For Season B, neither index correlates at any lead (|r| <= 0.10).

**Recommendation:** find a faster DMI source, so the July value is known by
31 August. Options include Australia's Bureau of Meteorology weekly IOD or
computing DMI from a monthly sea-surface-temperature product. This is likely the
single biggest gain available for Season A.

### 6.3 Predictors vs each other

| Pair | Season A r | Season B r | Implication |
|---|---|---|---|
| `spi_3` vs `spei_3` | 0.98 | 0.98 | Near duplicates: keep one |
| `prev_season_spi` vs `prev_season_spei` | 0.99 | 0.98 | Near duplicates: keep one |
| `spi_3` vs `prev_season_spi` | 0.48 | **0.93** | In Season B the last 3 months (Oct-Dec) are almost the previous season itself |
| `spi_3` vs `soil_l2_anomaly` | 0.47 | 0.43 | Soil stores recent rain |
| `oni_latest` vs `oni_change_3m` | 0.26 | 0.81 | Overlap in Season B |
| `dmi_latest` vs `dmi_change_3m` | 0.02 | 0.73 | Overlap in Season B |
| `oni_change_3m` vs `dmi_change_3m` | 0.51 | -0.01 | ENSO and IOD trends co-move before Season A |

The 10 features carry about 5-6 independent pieces of information. Tree models
tolerate duplicates, but logistic regression and feature-importance plots will be
cleaner with one of each near-duplicate pair. With only about 45 years per season,
fewer features also means less overfitting.

### 6.4 The monthly climate variables

Correlations of monthly anomalies (each value minus its district's average for
that calendar month), 30 districts x 540 months:

| | Rain | Temperature | Rel. humidity | VPD | Soil 0-7 cm | Soil 7-28 cm |
|---|---|---|---|---|---|---|
| Rain | 1 | -0.26 | 0.46 | -0.43 | 0.37 | 0.34 |
| Temperature | | 1 | -0.73 | 0.81 | -0.64 | -0.61 |
| Rel. humidity | | | 1 | -0.98 | 0.87 | 0.79 |
| VPD | | | | 1 | -0.87 | -0.78 |
| Soil 0-7 cm | | | | | 1 | 0.93 |

- Wet months are cooler, more humid and have wetter soils, as expected.
- Humidity and vapour pressure deficit are almost mirror images (-0.98), so only
  one is needed. Potential evaporation tracks temperature (0.99) because
  Thornthwaite is computed from temperature.
- Soil moisture follows humidity and temperature more closely than rainfall. That
  is why it adds information beyond SPI and earns its place as a feature.

### 6.5 Districts vs each other

| | Season A | Season B |
|---|---|---|
| Average correlation of seasonal SPI between two districts | 0.65 | 0.71 |
| Range across district pairs | 0.08 to 0.97 | 0.37 to 0.96 |
| Years with at least one district in drought | 22 of 45 | 17 of 45 |
| Years with half or more districts in drought | 6 | 5 |

Neighbouring districts behave almost identically, while far west and far east can
differ (the 0.08 pair). The 1,350 rows per season are therefore far from 1,350
independent cases. All testing must hold out **whole years** (all 30 districts
together). Otherwise a model would see a test year's weather through its
neighbours, and skill would be overstated.

## 7. Label checks and limitations

Details are in [pipeline/LABEL_CHECKS.md](../pipeline/LABEL_CHECKS.md).

- **Reported droughts:** only 3 of 15 reported district droughts match a
  label, all in Season B. None of the 9 Season A reports match. The clearest miss
  is Season A 2021 in the Eastern Province. October and November were dry
  (monthly SPI -0.8 to -1.3), but a normal December kept the four-month total
  above the threshold.
- **Crop yields:** no consistent link. Maize yields fall a median of 4.5% (A) and
  7.1% (B) in drought seasons, but the Season B contrast comes almost entirely
  from 2017, when maize fell short across most districts regardless of label.
- **Conclusion:** the labels reliably measure low **total seasonal rainfall**.
  They miss dry spells within a season and are not a measure of crop damage. The
  forecast will be described as the chance of a seasonal rainfall shortfall. Dry
  spells within a season are left to the in-season updates (feature 23).

Other limitations:

- **Small sample:** about 45 effective examples per season.
- **Changing base rate:** drought was much more frequent in 1990-2009 than since.
  A model trained on the dry decades may over-predict now.
- **Satellite rainfall only:** CHIRPS v3 has not yet been checked against Meteo
  Rwanda stations (feature 15). Season A 2012 shows a wet CHIRPS season against a
  report of poor September rain.
- **Reports are patchy:** they come from web search, mostly cover recent and
  eastern events, and none is usable before 2012.

## 8. Modelling plan and next steps

1. **Baselines (10):** historical drought rate per district and season,
   persistence (previous season), and logistic regression on a reduced feature
   set. Every model must beat the historical rate.
2. **Testing framework (11):** year-blocked splits (all 30 districts of a test
   year held out together), features rebuilt from training years only, and scores
   by Brier skill score against the historical rate, reliability diagrams and
   precision-recall.
3. **Random Forest (12) and XGBoost (13):** probably one model per season using
   all districts. Hyperparameters are tuned only inside the training years.
4. **Calibration and tiers (14):** calibrated probabilities with a range. Tiers
   relative to the historical rate (provisionally Watch 1.5x, Alert 2x, Warning
   3x) live in a settings file and are agreed with users. Where a season or
   district shows no skill, the dashboard shows the historical rate.
5. **Operations (17, 26, 18-21):** a scheduled GitHub Actions job issues forecasts
   at the end of August and the end of February and archives each one in git
   unchanged. The FastAPI backend serves the files, and the Next.js dashboard
   shows them.

**Suggested additions from this report:**

- Add a faster DMI source so the July/August IOD value reaches the Season A
  forecast.
- Drop one of each near-duplicate pair (SPI/SPEI) for the linear baseline.
- Report results by decade as well as overall, given the changing drought rate.
- Set expectations for Season B: it may not beat the historical rate, and the
  dashboard should say so honestly.
