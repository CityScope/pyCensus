# US elections below the county: what exists (checked 2026-11-27)

Every election is resampled from voting-district results to blocks, block groups, tracts and H3 cells. Nothing comes from county totals; a unit no district reaches is empty.
All 278 state-elections below match the official state totals (FEC for 2020/2024 president, MEDSL state files for the rest) within 1.3%.

| Election | States with data | Left out |
|---|---|---|
| 2024 president | all 50 + DC | none |
| 2020 president | all 50 + DC | none |
| 2016 president | all 50 + DC | none |
| 2012 president | 43 | AK DE DC MT ND SD VT WY (not in the source) |
| 2008 president | 49 | DC (not in the source); NM (Democratic votes 6% and Republican 3.5% short of the official) |
| 2024 Senate | 33 (every state that had a race) | AL AK AR CO DC GA ID IL IA KS KY LA NH NC OK OR SC SD (no 2024 Senate race) |
| 2000, 2004 president | none | no source with geometry (Harvard archive has precinct names only) |

Sources: 2024 president from precinct results (official state files where a loader exists, else NYT precincts), except AK AR FL ME MD MI where the voting-district source replaces it (the precinct data was 1-5% off the FEC total or left block groups empty);
all other elections from Dave's Redistricting `vtd_data` (VEST results on 2020 Census voting districts; block groups in CA HI OR WV).

Notes
- 64 state-elections had a total 0.5-4.7% short of the official one (minor-party and write-in votes missing, mostly 2012). The missing votes were added state by state in proportion to each district's Democratic + Republican votes (`unofficial/dra.py`, `calibrate`).
- Resolution: voting districts or precincts everywhere. Maine (39% of people), New Hampshire and Vermont publish by town, with wards only in the larger cities; their units are towns (median 1,300 / 3,300 / 1,400 people; people in units above 15,000: ME 8%, NH 17%, VT 3%). Connecticut, Massachusetts and Rhode Island are precinct-level. Ward results from city clerks (e.g. Bangor, Biddeford, Salem NH) were not sought: statewide sources only.
- Nebraska 2024 Senate had no Democratic nominee: Democratic share is 0.
- Shares are over the 2020 voting-age population; a few block groups with tiny populations show turnout above 1.
- Details and per-state checks: `unofficial/verification/`; rerun: `usa_fixed_score/add_vtd_elections.py`.

## Open: ward-level results for ME / NH / VT (not done)

Units above 15,000 people are single-reporting towns: ME Bangor 31,753, Biddeford 22,552, Scarborough 22,135, Windham 18,434, Gorham 18,336; NH Salem 30,089, Merrimack 26,632, Londonderry 25,826, Hudson 25,394, Bedford 23,322, Goffstown, Hampton, Milford; VT Colchester 17,524.
To refine one (only where the city has wards or precincts):
1. Get the city clerk's results by ward/precinct for each election in the table (PDF or spreadsheet) and the ward boundaries (Census 2020 VTDs often have them: `voting_districts.load_vtd`; else the city's GIS).
2. Check ward totals against the town total in the source (`unofficial/dra.py`, `load_state`).
3. In `usa_fixed_score/add_vtd_elections.py`, replace the town's row in the district table `P` (`_polys`) by the ward rows with their votes; rerun the state (delete `vtd_elections_dra_v3.done`).
Gain: 8% of Maine's people, 17% of New Hampshire's, 3% of Vermont's.
