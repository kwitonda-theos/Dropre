# Drought label checks

Do the season labels from `drought_labels.py` agree with what happened? Checked
against sourced drought reports and NISR district yields.

## Verdict

**The labels are not validated as a measure of drought damage.** They match few
reports, and the yields give no consistent support.

- They remain a clear measure of one thing: an unusually low **rainfall total
  over a whole season**.
- They miss reported droughts where a dry spell inside the season was followed by
  better rain. The clearest case is Season A 2021.
- Training on them is reasonable only if the forecast is described as the chance
  of a seasonal rainfall shortfall, not of crop loss or of drought as reported.

Nothing was tuned to improve agreement. Thresholds and season windows are unchanged.

## Reported events

16 rows in `data/events/reported_drought_events.csv`: 15 district reports and one
province report.

| Result | District-seasons |
|---|---|
| `matches_report` | 3 |
| `conflicts` | 12 |

For scale, 14% of all 2,700 labels are moderate drought or worse, and 3 of 15
reported district-seasons is 20%. All three matches are in Season B (3 of 6).
None of the 9 Season A reports match.

| District | Season | SPI | SPEI | Result | Source |
|---|---|---|---|---|---|
| Bugesera | B 2014 | -2.69 | -2.10 | match | [FEWS NET][f14] |
| Nyagatare | B 2014 | -1.01 | -1.05 | match | [FEWS NET][f14] |
| Kayonza | B 2016 | -1.45 | -1.63 | match | [The New Times][n16] |
| Kirehe | B 2016 | -0.93 | -1.21 | conflict | [The New Times][n16] |
| Nyagatare | B 2016 | -0.64 | -1.00 | conflict | [The New Times][n16] |
| Bugesera | A 2012 | 1.35 | 1.42 | conflict | [FEWS NET][f12] |
| Kirehe | A 2012 | 2.40 | 1.96 | conflict | [FEWS NET][f12] |
| Bugesera | A 2021 | -0.95 | -1.18 | conflict | [The New Times][n21] |
| Gatsibo | A 2021 | -0.36 | -0.64 | conflict | [The New Times][n21] |
| Kayonza | A 2021 | -0.31 | -0.56 | conflict | [The New Times][n21] |
| Kirehe | A 2021 | -0.70 | -1.03 | conflict | [The New Times][n21] |
| Ngoma | A 2021 | -0.68 | -0.96 | conflict | [The New Times][n21] |
| Nyagatare | A 2021 | -0.41 | -0.79 | conflict | [The New Times][n21] |
| Rwamagana | A 2021 | -0.69 | -1.01 | conflict | [The New Times][n21] |
| Kayonza | B 2022 | 0.12 | -0.02 | conflict | [The New Times][n22] |

Province report: [FEWS NET, November 2021][f21] describes low September to
December rain in areas of the Eastern Province. **0 of 7** districts are labelled
drought for Season A 2021.

### Why they conflict

- **Season A 2021:** the monthly SPI shows the dry spell. In the six districts
  other than Bugesera it was between -0.8 and -1.3 in October and -0.6 to -1.2 in
  November (Bugesera: -0.8 and -1.0). December was near or above normal, except
  Bugesera at -0.1, so the four-month total stayed above the threshold.
- **Season B 2016:** Kirehe and Nyagatare had single dry months (monthly SPI down
  to -1.5) between wetter ones. SPEI, which counts evaporation, is close to or
  below -1 for both.
- **Season A 2012:** CHIRPS shows a wet season in both districts, and not even a
  dry September (monthly SPI 0.8 and 0.2), although the source reports poor
  September rain. The cause is unknown: very local or short dry spells, a CHIRPS
  error or a report error are all possible. Worth rechecking with station data
  (feature 15).
- **Season B 2022:** the source is farmers' accounts from one sector (Ndego). The
  district average shows no seasonal shortfall.

SPEI at the same -1 threshold would turn 4 of the 12 conflicts into matches. This
is noted, not proposed: it was seen after looking at the answers.

### Reports left out

The source did not state the season of the failed rains, did not name drought as
the cause, or could not be opened.

| Event | Why left out | What the labels show |
|---|---|---|
| Kayonza, 2025 dry spells and food aid ([New Times][o25], [allAfrica][o25b]) | No season given | Neither 2025 season is drought (SPI 0.03 and 0.58) |
| Kayonza, Kirehe, Nyagatare, below-average Season A harvest ([FEWS NET, March 2016][o15]) | No cause or rain months given | No drought in Season A 2015 |
| Bugesera, Kayonza, Kirehe, Ngoma, below-average Season A harvest ([FEWS NET, April 2017][o16]) | Drought not stated as the cause | Season A 2016: Kirehe only of these is at or below -1 (-1.21); Ngoma is just above (-0.99) |
| Kirehe and Kayonza food aid ([New Times, January 2018][o17]) | "Past season" not identified | Not compared |
| Eastern zone, early end of Season B 2013 rains ([FEWS NET][o13]) | Names a livelihood zone, not districts | Not compared |
| Earlier droughts (for example 1999-2000) | Pages found by search could not be opened | Not compared |

No usable report was found for any season before 2012.

## Crop yields

Anomaly is the yield against the district's own median for that season and crop.
A shortfall is 15% or more below it. Drought means SPI <= -1.

| Crop | Season | Drought: median anomaly | Other: median anomaly | Drought: shortfall | Other: shortfall | Spearman SPI |
|---|---|---|---|---|---|---|
| Maize | A | -4.5% | 0.0% | 3 of 23 | 40 of 247 | 0.22 |
| Maize | B | -7.1% | 0.0% | 10 of 21 | 40 of 249 | -0.07 |
| Bush beans | A | 3.1% | 0.0% | 3 of 23 | 40 of 209 | -0.08 |
| Bush beans | B | -3.3% | 0.3% | 4 of 20 | 12 of 208 | 0.12 |

The Season B contrast comes from one year, 2017:

| Season B shortfalls | Drought | Other |
|---|---|---|
| Maize, 2017 | 10 of 13 | 12 of 17 |
| Maize, other years | 0 of 8 | 28 of 232 |
| Bush beans, 2017 | 4 of 12 | 2 of 17 |
| Bush beans, other years | 0 of 8 | 10 of 191 |

In Season B 2017 maize fell short in most districts whether or not they were
labelled drought. In the reported Season A 2021, bush bean yields in the seven
eastern districts were 4% to 20% below their medians, and maize ranged from 14%
below to 3% above.

## Limits

- About 9 survey years per district. Few drought seasons fall inside them, and
  neighbouring districts share weather, so district-seasons are not independent.
  No significance is claimed.
- Yields also move with seed, inputs, pests, floods and survey method.
- The median includes drought years and no trend is removed.
- Reports are patchy and favour severe, recent and eastern events. Absence of a
  report is not evidence of a good season.
- An in-season dry spell can damage crops without a low seasonal SPI.
- The reports were collected by web search, not from MINEMA, MINAGRI or RAB records.

## Decision needed before feature 9

What should the forecast predict?

1. **Keep the SPI season labels** and describe the forecast as seasonal rainfall
   shortfall. Dry spells are left to the in-season updates (feature 23).
2. **Change the label definition** (for example SPEI, or counting dry months).
   This needs its own feature and evidence not already used above.
3. **Get better evidence first:** official drought records and Meteo Rwanda
   station data.

[f12]: https://fews.net/east-africa/rwanda/food-security-outlook/october-2012
[f14]: https://fews.net/east-africa/rwanda/food-security-outlook-update/june-2014
[f21]: https://fews.net/east-africa/rwanda/key-message-update/november-2021
[n16]: https://www.newtimes.co.rw/article/131679/News/govt-moves-to-address-food-shortage-in-drought-hit-areas/amp
[n21]: https://newtimes.co.rw/news/dry-spells-govt-distribute-food-relief-over-36000-households
[n22]: https://www.newtimes.co.rw/article/200293/Business/how-drought-affected-kayonza-farmers-income
[o25]: https://www.newtimes.co.rw/article/31903/news/agriculture/over-20000-drought-hit-families-get-food-relief/amp
[o25b]: https://allafrica.com/stories/202611030075.html
[o15]: https://fews.net/east-africa/rwanda/key-message-update/march-2016
[o16]: https://fews.net/east-africa/rwanda/remote-monitoring-report/april-2017
[o17]: https://www.newtimes.co.rw/article/147607/News/15000-in-kirehe-kayonza-affected-by-drought-receive-food-assistance/amp
[o13]: https://fews.net/east-africa/rwanda/food-security-outlook/july-2013
