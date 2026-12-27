import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, '/usr/share/qgis/python/plugins'); sys.path.insert(0, '/home/claude/sv')
from qgis.core import QgsApplication, QgsProcessingFeedback, QgsVectorLayer
app = QgsApplication([], False); app.initQgis()
import processing
from processing.core.Processing import Processing
Processing.initialize()
from station_value.provider import StationValueProvider
PROV = StationValueProvider(); QgsApplication.processingRegistry().addProvider(PROV)
G = '/home/claude/sv/test/'
class FB(QgsProcessingFeedback):
    def pushInfo(self, m): print('   ', m)
for city, pref, codes in [('Tokyo 23 wards', 12, '13101-13123'), ('Sapporo', 0, '01101-01110')]:
    for label, src in [('L01 only', [0]), ('L01 + L02', [0, 1])]:
        print('===', city, label)
        r = processing.run('stationvalue:japanstationvalue', {'PREFECTURES': [pref], 'YEAR': 2026, 'SOURCES': src, 'HOMES_ONLY': True,
            'CITY_CODES': codes, 'DEDUPE': True, 'LOCAL_FOLDER': G + 'mlit', 'DOWNLOAD': False, 'MAX_MINUTES': 20, 'MIN_POINTS': 2,
            'REPS': 500, 'OUTPUT': 'memory:', 'OUTPUT_TABLE': 'memory:',
            'OUTPUT_HTML': G + 'out/japan_%s_%s.html' % (city.split()[0].lower(), len(src))}, feedback=FB())
        tbl = r['OUTPUT_TABLE']
        n6 = sum(1 for f in tbl.getFeatures() if f['n'] >= 6)
        print('  RESULT change/5min %+.2f%%  95%% %+.1f%% to %+.1f%%  points %d  stations %d  stations with 6+ points %d  example %s' % (
            100*r['CHANGE_5MIN'], 100*r['CI_LOW'], 100*r['CI_HIGH'], r['N_POINTS'], r['N_STATIONS'], n6, r['EXAMPLE_STATION']))
        if label == 'L01 + L02' and city.startswith('Tokyo'):
            pts = r['OUTPUT']; pts.selectByExpression('"source" = \'L02\''); print('  L02 points loaded:', pts.selectedFeatureCount(), 'of', pts.featureCount())
