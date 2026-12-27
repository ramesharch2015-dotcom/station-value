# Station Value for QGIS

How much do land and home prices fall with every minute of walking from a station?
Station Value answers this inside QGIS, for land value capture studies, TOD planning and real-estate analysis.

## Tools (Processing Toolbox > Station Value > Land value capture)

1. **Walking distance to stations (street network)**
   Shortest walk on your street layer from each point to a station, in metres and minutes.
   Stations can have several entrances (same name = one station). Points go to the nearest station,
   or to the station named in their own field (as in official land price data).
   Optional output: every street segment with its walking minutes, ready for maps and animations.

2. **Price gradient by walking time (same station)**
   Change in price for every 5 more minutes on foot. Each point is compared only with points at the
   same station (within-station model on log price), with an optional list of controls held fixed
   (for example permitted floor area). 95% range from a bootstrap that redraws whole stations.
   Writes a station table and an HTML report with a chart, the method in plain words and credits for a map footer.

3. **Japan official land prices (MLIT L01 + L02)** and **Japan station value, one click**
   Loads Japan's official land prices (L01, 1 January) and the prefectural land price survey (L02, 1 July)
   for any prefecture and year, straight from MLIT (downloaded once, then cached), and runs the gradient for
   every station using MLIT's own station distances. No street data needed. The survey is held fixed.

## Install
QGIS 3.28 or newer (QGIS 4 ready): Plugins > Manage and Install Plugins > Install from ZIP.
No extra Python packages are needed.

## Tested
QGIS 3.34, Japan's official land prices 2026, homes within 20 minutes:
- L01 only: Tokyo 23 wards -13.2% per 5 minutes (95% range -15% to -11%, 645 points, 192 stations); Sapporo -17.7% (-20% to -15%, 163 points, 45 stations).
- L01 + L02: Tokyo -13.0% (-15% to -11%, 913 points, 229 stations; stations with 6+ points 22 -> 48); Sapporo -17.4% (-20% to -15%, 202 points, 56 stations).

## Licence
GPL-2.0-or-later. (c) 2026 Ramesh A.K. Viswanathan, reachmap.org
