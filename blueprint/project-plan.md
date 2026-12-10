Rwanda drought risk dashboard project plan (DroPre)

1. Problem - What problem are we solving?
Rwandan farming depends on two rainy seasons, and drought hits some districts hard, especially in the Eastern Province. Recent examples include crop losses in 2016, food relief in all seven eastern districts in 2021, aid to more than 23,000 Kayonza families in 2025 and dry spells reported by the Prime Minister on 30 November 2026.
Planners need to know before a season starts which districts face an unusually high chance of drought, so they can adjust seed, planting dates, irrigation and relief plans. Existing tools, such as the East Africa Drought Watch and Meteo Rwanda forecasts, are not district probabilities with a documented track record. I found no operational system that does this, though my search was not exhaustive.
Purpose: predict, for each of the 30 districts and each rainy season, the probability of a rainfall drought, and show districts at elevated risk on a dashboard that supports agricultural planning.
Explicit exclusions:
• It is decision support, not an official warning.
• No crop yield forecasts in the MVP.
• No Season C (July to September) in version one.
• No farmer-level or plot-level predictions.
• No LSTM or other deep learning in the MVP: tree models only.
2. Users - Who is this for?
The main users are agricultural and disaster planners, not farmers:
• The Ministry of Agriculture (MINAGRI) and the Rwanda Agriculture Board (RAB), for seed, input and extension planning.
• The emergency management ministry (MINEMA), for early preparedness and relief planning.
• Meteo Rwanda, as the climate data owner and a likely reviewer of forecasts.
• District agriculture officers, who act on district-level risk.
Farmers would be reached through extension staff and existing SMS channels, not through the dashboard. Only 34% of households had a smartphone in 2024.
These users are my assumption from the research. Interview a few of them before designing screens. The institutional partner is not yet known.
3. Features - What does the MVP need?
• Download and district-average rainfall, temperature, humidity, soil moisture and vegetation (NDVI) from open sources. Vegetation is shown on district pages and used as a model input only if it improves skill.
• Compute a seasonal drought label per district for Season A (September to December rains) and Season B (March to May rains): moderate or worse is SPI of -1 or lower, severe or worse is -1.5 or lower, with SPEI computed for comparison. SPI and SPEI are fitted against all available years (1981 onwards). Monthly SPI and SPEI over 1, 3, 4, 6 and 12 months are also kept as rainfall inputs for the models.
• Build features known before each season's rain window opens.
• Train baselines (historical rate, persistence, logistic regression) to beat.
• Train Random Forest and XGBoost classifiers that output drought probabilities.
• Test by year, calibrate probabilities, and report Brier skill score against the historical rate.
• Map of all 30 districts coloured by risk tier, with season and issue-date selectors.
• District page with probability and range, recent rainfall, soil moisture and vegetation, vulnerability and suggested action.
• Separate structural vulnerability layer (drought susceptibility, irrigation, crops).
• Track-record page showing hits, misses and false alarms against baselines.
• Downloadable one-page district briefs in English and Kinyarwanda.
• Check of predicted droughts against district yield shortfalls from the Seasonal Agricultural Survey, using the microdata to compute district yields.
• Validate CHIRPS v3 rainfall against Meteo Rwanda station data once it arrives.
• Test extra inputs (seasonal forecasts, vegetation, satellite soil moisture) and keep them only if skill improves.
• In-season updates: 10-day dry-spell and onset monitoring that can alert even when the seasonal outlook looks wet.
• frontend to show the dashboards and the other relevant data
• backend (FastAPI) that serves the precomputed, archived forecast files and related data to the frontend; it does not run the model live
4. Data - What are we storing?
• District boundaries (30 polygons).
• District-level climate series: rainfall, temperature, humidity, soil moisture, vegetation, by 10-day or monthly step.
• Climate indices: El Niño and Indian Ocean values, monthly.
• Seasonal Agricultural Survey district tables and microdata: crop area, yield, production, irrigation and inputs, by season. Microdata stays private; only derived district aggregates are used in the app.
• A merged monthly district climate table (rainfall, temperature, humidity, soil moisture).
• Monthly SPI and SPEI per district over 1, 3, 4, 6 and 12 months.
• Drought labels per district, season and year (moderate-or-worse and severe-or-worse flags).
• Feature tables used for training, with the date each value was known.
• Model outputs: probability, range, tier, issue date and model version for each district and season.
• Evaluation results: skill scores, reliability and hits and misses.
• Archived forecasts exactly as issued.
• Reported drought events (news and government reports), used only to check labels.
No personal data is stored. Raw downloads are re-creatable and are kept out of the repository. Survey microdata is in scope, since access is available, but it stays out of the repository and the public app, and is bound by its use restrictions.
5. Tech - What stack are we using?
These are proposals, not decisions.
• Language: frontend(nextjs),backend(fastapi),ML model(Python).
• Data handling: pandas, geopandas, xarray and rasterio for district averaging.
• Data access: CHIRPS v3 downloads, ERA5-Land through Google Earth Engine or the Copernicus Climate Data Store, small text files for the climate indices (Niño 3.4 / ONI and the Indian Ocean Dipole Mode Index).
• Models: scikit-learn (Random Forest, calibration) and XGBoost. Tree models only, so no deep learning framework or GPU is needed.
• Storage: CSV and GeoJSON files. No database server.
• Dashboard: Next.js frontend with a district choropleth map, reading from the FastAPI backend.
• Scheduling: a GitHub Actions cron job that runs the pipeline, writes predictions to files and commits them as archived forecasts; no live model server. The FastAPI backend reads and serves those files.
• Tracking: git for code, with every forecast archived as issued.
6. Monetize - How will this make money?
Not decided. For now, treat it as a public-interest tool with no revenue. Possible funding routes to discuss with a partner are grants, a government or development-partner contract, or an institutional host such as Meteo Rwanda or MINAGRI.
This matters for data terms: Survey microdata is limited to statistical and scientific research, and some datasets (for example, EM-DAT) have separate terms. Check each licence before any paid or commercial use.
7. UI/UX - How should this look and feel?
Calm, plain and map-first, like a planning tool rather than a weather app.
• Home screen: a map of the 30 districts coloured by risk tier (Normal, Watch, Alert, Warning), with season and issue-date selectors.
• Tiers: provisional thresholds relative to the historical rate (for example Watch at 1.5x, Alert at 2x, Warning at 3x), kept in a settings file and finalised with users.
• Colours: a colour-blind-safe scale, with tier names printed on the map, not colour alone.
• District page: probability with its range, a few small charts of recent conditions, and a short suggested action: fixed text per tier and season, reviewed by an agronomist.
• Honesty: when the model has no skill for a season or district, say so on screen and show the historical rate instead.
• Labels: every screen states the data dates, model version and that this is decision support, not an official warning.
• Language: English and Kinyarwanda on all screens. All text lives in translation files from the start; English ships first and Kinyarwanda is added once a native speaker has checked it, including season names.
• Light pages and print: works on slow connections and prints as a one-page district brief.
8. Deployment - Where and how will this ship?
Proposed for the prototype:
• Host: Vercel (free) for the Next.js frontend; Render free tier for the FastAPI backend, which sleeps when idle and so suits a prototype only. Plan an institutional host for real use; the Docker setup moves unchanged.
• App type: Next.js frontend plus a FastAPI backend that reads precomputed predictions files.
• Env vars (by name): CDS_API_URL and CDS_API_KEY for Copernicus downloads, EE_SERVICE_ACCOUNT_JSON for Earth Engine. Only the pipeline job needs them, not the public app; they are stored as GitHub Actions secrets.
• Storage: small CSV and GeoJSON files in the repository for now; move to object storage if they grow. No database.
• Scheduled jobs (GitHub Actions cron): the pipeline runs a 10-day update in season, plus seasonal forecasts at the end of August (Season A) and end of February (Season B).
• Health check: the backend's /health endpoint.
• Domain: unknown.
9. Usage model and constraints (optional)
Known or settled:
• Scale is small: 30 districts, two seasons a year, about 45 years of history. About 45 examples of each season is the main limit on the models.
• The public app shows district aggregates only and collects no personal data. Survey microdata stays private; before publishing aggregates derived from it, check NISR's terms (no redistribution, no re-identification, no linking of NISR datasets) and the noisy district samples (20 to 68 survey segments per district).
• It is decision support. A meteorologist or agronomist approves any escalation before it is sent out.
• Timeline: a private trial forecast for Season B 2027, then first supervised use at the end of August 2027.
• If phone numbers or farmer records are ever collected, Rwanda's data protection law (Law 058/2021) adds registration and local storage duties.
Explicit non-requirements for the MVP:
• No live model server, user accounts or farmer logins.
• No SMS or voice delivery.
• No yield forecasting.
Not established: expected number of users, who hosts it, and availability or audit requirements.