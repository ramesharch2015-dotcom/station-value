# Station Value for QGIS

**How much do land and home prices fall with every minute of walking from a station?**

Station Value answers this inside QGIS, for land value capture studies, transit-oriented development (TOD) planning and real-estate analysis.

## Tools
In the Processing Toolbox under **Station Value > Land value capture**:

1. **Walking distance to stations (street network)**: the shortest walk on your street layer from each point to a station, in metres and minutes. Entrances with the same name count as one station. Each point goes to the nearest station, or to the station named in its own field (as in Japan's official land price data). Optional: every street segment with its walking minutes, for maps and animations.
2. **Price gradient by walking time (same station)**: the change in price for every 5 more minutes on foot. Each point is compared only with points at the same station (a within-station model on log price). Controls such as permitted floor area can be held fixed. The 95% range comes from a bootstrap that redraws whole stations. Writes a station table and an HTML report with a chart, the method in plain words and credits for a map footer.

3. **Japan official land prices (MLIT L01 + L02)** and **Japan station value, one click** (Processing Toolbox > Station Value > Japan): load Japan's official land prices (L01, valued 1 January) and the prefectural land price survey (L02, valued 1 July) for any prefecture and year directly from MLIT, then run the gradient for every station with MLIT's own station distances. No street data needed; the survey is held fixed.

## Install
QGIS 3.28 or newer (QGIS 4 ready). Download the ZIP from Releases, then in QGIS: *Plugins > Manage and Install Plugins > Install from ZIP*. No extra Python packages are needed.

## Example result
Japan's official land prices 2026 (MLIT L01), residential points within a 20-minute walk:

| City | Change per 5 minutes | 95% range | Points | Stations |
|---|---|---|---|---|
| Tokyo (23 wards) | −13.2% | −15% to −11% | 645 | 192 |
| Sapporo | −17.7% | −20% to −15% | 163 | 45 |
| Tokyo, L01 + L02 | −13.0% | −15% to −11% | 913 | 229 |
| Sapporo, L01 + L02 | −17.4% | −20% to −15% | 202 | 56 |

Adding the prefectural survey (L02) more than doubles the Tokyo stations with 6 or more points (22 to 48).

This shows that prices fall with distance from stations ("goes with"); on its own it does not show that the station causes the difference.

## Tests
`tests/` has the scripts used to check the plugin in headless QGIS 3.34 against independent code.

## Licence
GPL-2.0-or-later. © 2026 Ramesh A.K. Viswanathan · [reachmap.org](https://reachmap.org)
