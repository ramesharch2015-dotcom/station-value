# Build GeoPackage test inputs from the 27 Dec data (run with the notebook Python that has geopandas)
import json, geopandas as gpd, pandas as pd
from shapely.geometry import LineString, Point
W = {'footway','path','pedestrian','steps','residential','living_street','service','unclassified','tertiary','tertiary_link',
     'secondary','secondary_link','primary','primary_link','track','cycleway','road','corridor'}
d = json.load(open('/home/claude/raw/osm/osm_funabori_2026-12-27.json'))
lines = []
for e in d['streets']['elements']:
    t = e.get('tags', {}); g = e.get('geometry')
    if g and len(g) > 1 and t.get('highway') in W and t.get('access') not in ('private','no') and t.get('foot') != 'no':
        lines.append(dict(osm_id=e['id'], highway=t['highway'], geometry=LineString([(p['lon'], p['lat']) for p in g])))
gpd.GeoDataFrame(lines, crs=4326).to_file('/home/claude/sv/test/funabori.gpkg', layer='streets', driver='GPKG')
st = []
lat0, lon0 = 35.6838309, 139.864297
for e in d['other']['elements']:
    t = e.get('tags', {})
    if e['type'] == 'node' and t.get('railway') == 'station':
        st.append(dict(name=t.get('name'), kind='station', geometry=Point(e['lon'], e['lat'])))
    if e['type'] == 'node' and t.get('railway') == 'subway_entrance':
        if abs(e['lat']-lat0) < 0.0032 and abs(e['lon']-lon0) < 0.0039:   # within ~350 m of Funabori
            st.append(dict(name='船堀', kind='entrance', geometry=Point(e['lon'], e['lat'])))
gpd.GeoDataFrame(st, crs=4326).to_file('/home/claude/sv/test/funabori.gpkg', layer='stations', driver='GPKG')
L = gpd.read_file('/home/claude/raw/l01/L01-26_13_GML/L01-26_13.geojson')
L = L[(L.L01_048 == '船堀') & (L.L01_028 == '住宅')][['L01_008','L01_048','L01_050','L01_025','geometry']]
L.columns = ['price','station','mlit_m','address','geometry']
L.to_file('/home/claude/sv/test/funabori.gpkg', layer='prices', driver='GPKG')
# city-wide price files for the gradient test
for pref, codes, name in [('13', [f'131{i:02d}' for i in range(1,24)], 'tokyo23'), ('01', [f'0110{i}' for i in range(1,10)]+['01110'], 'sapporo')]:
    g = gpd.read_file(f'/home/claude/raw/l01/L01-26_{pref}_GML/L01-26_{pref}.geojson')
    g = g[g.L01_001.astype(str).str[:5].isin(codes) & (g.L01_028 == '住宅')][['L01_008','L01_048','L01_050','L01_058','geometry']]
    g.columns = ['price','station','mlit_m','far','geometry']
    g.to_file('/home/claude/sv/test/cities.gpkg', layer=name, driver='GPKG')
    print(name, len(g))
print('streets', len(lines), 'stations', len(st), 'prices', len(L))
