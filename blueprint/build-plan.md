# Build Plan

List the features that make up your project, high level and in rough build order.
Keep each item to one line; the details come later in `/feature`.

Plain bullets are fine. When both planning docs are ready, run `/overview`.
It adds tracking numbers and checkboxes to your feature list before generating
the project overview.

Run `/feature` to spec the next unchecked item, or `/feature 2` to pick one.
Keep completed items checked and append new features as the project grows.
Do not renumber completed features; their archived specs refer to those IDs.

Scaffolding the app and prototyping its look are pre-build steps, not features.
Start with your first real slice of functionality.

## Your features

- [x] 1. Project setup: remove the ml-service and Postgres from the scaffold, add folders for raw data, features, models and forecasts, and a pinned pipeline requirements file.
- [x] 3. District boundaries: load the 30 districts and check they join cleanly to every other dataset.
- [x] 4. Rainfall: download CHIRPS v3 and average it to districts, weighted by cropland.
- [x] 5. Temperature, humidity, soil moisture and vegetation: download ERA5-Land, derive humidity and vapour pressure deficit, and add vegetation (NDVI) per district for display.
- [x] 6. Climate indices: add the El Niño (Niño 3.4 / ONI) and Indian Ocean Dipole (DMI) series.
- [x] 7. Drought labels: merge the district climate tables, compute monthly SPI and SPEI (1, 3, 4, 6 and 12 months), and label Season A (Sep-Dec) and Season B (Mar-May) droughts per district (moderate SPI <= -1, severe <= -1.5).
- [x] 8. Label checks: compare labels with reported drought events and district yield shortfalls from the survey.
- [x] 9. Features: build leak-free inputs dated before each season's issue date.
- [x] 10. Baselines: historical rate, persistence and logistic regression.
- [x] 11. Testing framework: year-blocked splits with Brier skill score, reliability diagrams and precision-recall.
- [x] 12. Random Forest: first model, tuned only inside the training years.
- [x] 13. XGBoost: second model, compared against the Random Forest and the baselines.
- [x] 14. Calibration and tiers: calibrate the Random Forest's probabilities (it beat XGBoost on all four season/target scores in #13; where it shows no skill over the historical rate, as in Season B, show the historical rate) and assign risk tiers using provisional thresholds kept in a settings file.
- [ ] 15. Rainfall validation: compare CHIRPS v3 with Meteo Rwanda stations once the data arrives.
- [x] 16. Vulnerability layer: combine risk atlas susceptibility, irrigation and main crops, shown separately from the forecast.
- [x] 17. Prediction pipeline: a scheduled job that writes predictions to a file and archives each forecast as issued.
  - [x] 17a. Issue a forecast: a command that trains the final model, predicts every district for one season and archives the forecast file, never overwriting an issued one.
  - [x] 17b. Data refresh: download CHIRPS v3, ERA5-Land and the climate indices and rebuild the processed tables up to the latest month.
  - [x] 17c. Schedule: a GitHub Actions cron at the end of August and February that runs the refresh, issues the forecast and archives it.
- [x] 26. Forecast API: FastAPI backend serves the archived forecast files, district data and evaluation results to the frontend.
- [x] 18. Dashboard map: 30 districts coloured by risk tier, with season and issue-date selectors, with all text in translation files (English first).
- [x] 19. District pages: probability and range, recent conditions, vulnerability and suggested action.
- [x] 20. Track-record page: hits, misses and false alarms against the baselines.
- [x] 21. District briefs and Kinyarwanda: one-page downloads in English and Kinyarwanda, plus the Kinyarwanda translation of all screens, checked by a native speaker.
  - [x] 21a. District brief: a print-styled one-page brief per district (English), with a print / save-as-PDF button, linked from the district page.
  - [x] 21b. Language switch: Kinyarwanda under a /rw/ path prefix with a draft rw.json for all screens and the brief, and a visible English/Kinyarwanda switch (decided: no draft banner; the native-speaker review follows in 21c).
  - [x] 21c. Native-speaker review: apply the reviewer's corrections (including season names) and turn Kinyarwanda on for users.
- [ ] 22. Extra inputs: test seasonal forecasts, vegetation and satellite soil moisture as model inputs, kept only if skill improves.
  - [x] 22a. Satellite soil moisture: download ESA CCI soil moisture (combined, via CDS), average it to districts, add it as a feature and compare the Random Forest with and without it (decided: kept for a season only if the overall Brier score improves on both moderate and severe).
  - [ ] 22b. Vegetation: download NDVI, average it to districts, and test it as an input with the same comparison and keep rule.
  - [x] 22c. Seasonal forecasts: download seasonal rainfall forecasts, average them to districts, and test them as an input with the same comparison and keep rule.
- [ ] 23. In-season updates: 10-day dry-spell and onset monitoring that can alert even when the seasonal outlook looks wet.

## Pre-build tasks (not features)

- Data request (formerly #2): send the Meteo Rwanda station and gridded data request, and register for survey microdata access.

## Milestones (not features)

- Agree final alert thresholds with users (follows #14).
- Private trial (formerly #24): issue a Season B 2027 forecast and score it afterwards.
- Supervised launch (formerly #25): first forecast shared with planners at the end of August 2027.

IDs 2, 24 and 25 are retired; do not reuse them.
