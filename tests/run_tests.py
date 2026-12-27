# Run Station Value in headless QGIS and compare with independent results.
import os, sys, pickle, math
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, '/usr/share/qgis/python/plugins'); sys.path.insert(0, '/home/claude/sv')
from qgis.core import QgsApplication, QgsVectorLayer, QgsProcessingFeedback
app = QgsApplication([], False); app.initQgis()
import processing
from processing.core.Processing import Processing
Processing.initialize()
from station_value.provider import StationValueProvider
prov = StationValueProvider(); QgsApplication.processingRegistry().addProvider(prov)
fb = QgsProcessingFeedback()
G = '/home/claude/sv/test/'
os.makedirs(G + 'out', exist_ok=True)

print('=== TEST 1: walking distance, Funabori, named station mode ===')
r = processing.run('stationvalue:walkdistance', {
    'POINTS': G + 'funabori.gpkg|layername=prices', 'STATIONS': G + 'funabori.gpkg|layername=stations', 'STATION_NAME': 'name',
    'STREETS': G + 'funabori.gpkg|layername=streets', 'MODE': 1, 'POINT_STATION': 'station', 'SPEED': 80, 'MAX_DISTANCE': 3000,
    'TOLERANCE': 0.5, 'OUTPUT': G + 'out/funabori_walk.gpkg', 'OUTPUT_STREETS': G + 'out/funabori_streets.gpkg'}, feedback=fb)
lay = QgsVectorLayer(r['OUTPUT'], 'o', 'ogr')
import json; mine = json.load(open(G + 'my_funabori.json'))
mine = {int(k): v for k, v in mine.items()}
for f in lay.getFeatures():
    print('  price %7d  MLIT %5d m  plugin %7.1f m (snap %5.1f)  my 27 Dec networkx %7.1f m' % (f['price'], f['mlit_m'], f['sv_walk_m'] or -1, f['sv_snap_m'] or -1, mine.get(int(f['price']), float('nan'))))
sl = QgsVectorLayer(r['OUTPUT_STREETS'], 's', 'ogr'); print('  street segments written:', sl.featureCount())

print('=== TEST 1b: nearest station mode ===')
r = processing.run('stationvalue:walkdistance', {
    'POINTS': G + 'funabori.gpkg|layername=prices', 'STATIONS': G + 'funabori.gpkg|layername=stations', 'STATION_NAME': 'name',
    'STREETS': G + 'funabori.gpkg|layername=streets', 'MODE': 0, 'OUTPUT': 'memory:'}, feedback=fb)
print('  ', [(f['sv_station'], f['sv_walk_m']) for f in r['OUTPUT'].getFeatures()])

print('=== TEST 2: price gradient, MLIT distance, Tokyo 23 wards and Sapporo ===')
for city in ['tokyo23', 'sapporo']:
    r = processing.run('stationvalue:pricegradient', {
        'INPUT': G + 'cities.gpkg|layername=' + city, 'PRICE': 'price', 'TIME': 'mlit_m', 'UNIT': 1, 'SPEED': 80, 'STATION': 'station',
        'MAX_MINUTES': 20, 'MIN_POINTS': 2, 'REPS': 500, 'SEED': 1, 'PRICE_SOURCE': 'MLIT Official Land Prices (L01) 2026',
        'STREET_SOURCE': '', 'OUTPUT_TABLE': 'memory:', 'OUTPUT_HTML': G + 'out/report_%s.html' % city}, feedback=QgsProcessingFeedback())
    print('  %-8s change/5min %+.2f%%  95%% %+.1f%% to %+.1f%%  points %d stations %d example %s' % (
        city, 100*r['CHANGE_5MIN'], 100*r['CI_LOW'], 100*r['CI_HIGH'], r['N_POINTS'], r['N_STATIONS'], r['EXAMPLE_STATION']))
    r2 = processing.run('stationvalue:pricegradient', {
        'INPUT': G + 'cities.gpkg|layername=' + city, 'PRICE': 'price', 'TIME': 'mlit_m', 'UNIT': 1, 'STATION': 'station', 'CONTROLS': ['far'],
        'REPS': 0, 'OUTPUT_TABLE': 'memory:', 'OUTPUT_HTML': G + 'out/report_%s_far.html' % city}, feedback=QgsProcessingFeedback())
    print('  %-8s with floor-area control: %+.2f%%' % (city, 100*r2['CHANGE_5MIN']))
