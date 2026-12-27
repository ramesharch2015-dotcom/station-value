# Station Value - QGIS plugin. GPL-2.0-or-later, see LICENSE.
import os
from qgis.PyQt.QtCore import QVariant, QCoreApplication, QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingParameterEnum, QgsProcessingParameterNumber,
                       QgsProcessingParameterString, QgsProcessingParameterBoolean, QgsProcessingParameterFile,
                       QgsProcessingParameterFeatureSink, QgsProcessingParameterFileDestination, QgsProcessing,
                       QgsProcessingException, QgsProcessingOutputNumber, QgsProcessingOutputString,
                       QgsFields, QgsField, QgsFeature, QgsFeatureSink, QgsGeometry, QgsPointXY, QgsWkbTypes,
                       QgsCoordinateReferenceSystem, QgsBlockingNetworkRequest, QgsApplication, QgsProcessingUtils)
from . import japan


def tr(s):
    return QCoreApplication.translate('StationValue', s)


def _fetch_factory(feedback):
    def fetch(u):
        req = QgsBlockingNetworkRequest()
        err = req.get(QNetworkRequest(QUrl(u)), forceRefresh=False, feedback=feedback)
        if err != QgsBlockingNetworkRequest.NoError:
            raise QgsProcessingException(tr('Could not download {}: {}').format(u, req.errorMessage()))
        return bytes(req.reply().content())
    return fetch


def cache_dir():
    return os.path.join(QgsApplication.qgisSettingsDirPath(), 'station_value', 'mlit')


FIELDS_OUT = [('source', QVariant.String), ('is_l02', QVariant.Int), ('year', QVariant.Int), ('price', QVariant.Double),
              ('station', QVariant.String), ('mlit_m', QVariant.Double), ('mlit_min', QVariant.Double), ('use', QVariant.String),
              ('zone', QVariant.String), ('coverage', QVariant.Double), ('far', QVariant.Double), ('city_code', QVariant.String),
              ('address', QVariant.String)]


class _JapanBase(QgsProcessingAlgorithm):
    PREFS, YEAR, SOURCES, HOMES, CITIES, DEDUPE, LOCAL, ONLINE = ('PREFECTURES', 'YEAR', 'SOURCES', 'HOMES_ONLY', 'CITY_CODES',
                                                                   'DEDUPE', 'LOCAL_FOLDER', 'DOWNLOAD')

    def group(self):
        return tr('Japan (MLIT open data)')

    def groupId(self):
        return 'japan'

    def _add_common(self):
        self.addParameter(QgsProcessingParameterEnum(self.PREFS, tr('Prefectures'), options=[n for _, n in japan.PREFECTURES],
                                                     allowMultiple=True, defaultValue=[12]))
        self.addParameter(QgsProcessingParameterNumber(self.YEAR, tr('Year'), QgsProcessingParameterNumber.Integer, 2026, minValue=2019, maxValue=2100))
        self.addParameter(QgsProcessingParameterEnum(self.SOURCES, tr('Price data'), allowMultiple=True, defaultValue=[0, 1],
                                                     options=[tr('Official Land Prices, L01 (地価公示, 1 January)'),
                                                              tr('Prefectural Land Price Survey, L02 (都道府県地価調査, 1 July)')]))
        self.addParameter(QgsProcessingParameterBoolean(self.HOMES, tr('Residential points only (住宅)'), defaultValue=True))
        self.addParameter(QgsProcessingParameterString(self.CITIES, tr('City codes to keep (optional, e.g. 13101-13123 for the 23 wards)'),
                                                       optional=True, defaultValue=''))
        self.addParameter(QgsProcessingParameterBoolean(self.DEDUPE, tr('Count a site in both surveys once (keep L01)'), defaultValue=True))
        self.addParameter(QgsProcessingParameterFile(self.LOCAL, tr('Folder with MLIT zip files already downloaded (optional)'),
                                                     behavior=QgsProcessingParameterFile.Folder, optional=True))
        self.addParameter(QgsProcessingParameterBoolean(self.ONLINE, tr('Download missing files from MLIT'), defaultValue=True))

    def _load(self, parameters, context, feedback):
        prefs = [japan.PREFECTURES[i][0] for i in self.parameterAsEnums(parameters, self.PREFS, context)]
        if not prefs:
            raise QgsProcessingException(tr('Choose at least one prefecture.'))
        year = self.parameterAsInt(parameters, self.YEAR, context)
        ds = [['L01', 'L02'][i] for i in sorted(self.parameterAsEnums(parameters, self.SOURCES, context))] or ['L01']
        cities = japan.parse_city_codes(self.parameterAsString(parameters, self.CITIES, context))
        local = self.parameterAsFile(parameters, self.LOCAL, context) or None
        online = self.parameterAsBool(parameters, self.ONLINE, context)
        rows = japan.load(ds, year, prefs, cache_dir=cache_dir(), local_dir=local, fetch=_fetch_factory(feedback) if online else None,
                          homes_only=self.parameterAsBool(parameters, self.HOMES, context), cities=cities,
                          dedupe=self.parameterAsBool(parameters, self.DEDUPE, context), log=feedback.pushInfo)
        if not rows:
            raise QgsProcessingException(tr('No points matched. Check the prefecture, year and city codes.'))
        return rows, ds, year

    @staticmethod
    def _write(sink, fields, rows):
        for lon, lat, r in rows:
            f = QgsFeature(fields)
            f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(lon, lat)))
            d = r.get('dist')
            f.setAttributes([r['source'], 1 if r['source'] == 'L02' else 0, r.get('year'), r.get('price'), r.get('station'),
                             d, None if d is None else round(float(d) / 80.0, 2), r.get('use'), r.get('zone'),
                             r.get('coverage'), r.get('far'), r.get('city'), r.get('address')])
            sink.addFeature(f, QgsFeatureSink.FastInsert)

    @staticmethod
    def _fields():
        fs = QgsFields()
        for n, t in FIELDS_OUT:
            fs.append(QgsField(n, t))
        return fs


class JapanPricesAlgorithm(_JapanBase):
    OUTPUT = 'OUTPUT'

    def name(self):
        return 'japanprices'

    def displayName(self):
        return tr('Japan official land prices (MLIT L01 + L02)')

    def shortHelpString(self):
        return tr('Loads Japan\'s official land price points for any prefecture and year, from MLIT\'s National Land '
                  'Numerical Information: Official Land Prices (L01, valued 1 January) and the Prefectural Land Price '
                  'Survey (L02, valued 1 July). Each point keeps MLIT\'s nearest station and its distance in metres '
                  '(mlit_m) and minutes at 80 m a minute (mlit_min). Files are downloaded once and cached. '
                  'Source: MLIT National Land Numerical Information (国土数値情報), processed by Station Value.')

    def createInstance(self):
        return JapanPricesAlgorithm()

    def initAlgorithm(self, config=None):
        self._add_common()
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, tr('Land price points'), QgsProcessing.TypeVectorPoint))

    def processAlgorithm(self, parameters, context, feedback):
        rows, ds, year = self._load(parameters, context, feedback)
        fields = self._fields()
        sink, dest = self.parameterAsSink(parameters, self.OUTPUT, context, fields, QgsWkbTypes.Point,
                                          QgsCoordinateReferenceSystem('EPSG:6668'))
        self._write(sink, fields, rows)
        feedback.pushInfo('%d points written' % len(rows))
        return {self.OUTPUT: dest}


class JapanStationValueAlgorithm(_JapanBase):
    MAXMIN, MINPTS, REPS, OUTPUT, TABLE, REPORT = 'MAX_MINUTES', 'MIN_POINTS', 'REPS', 'OUTPUT', 'OUTPUT_TABLE', 'OUTPUT_HTML'

    def name(self):
        return 'japanstationvalue'

    def displayName(self):
        return tr('Japan station value, one click (MLIT data)')

    def shortHelpString(self):
        return tr('One step for any area of Japan: loads the official land price points (L01 and L02), then estimates '
                  'how much prices fall for every 5 more minutes on foot from a station, comparing points only within '
                  'the same station. Uses MLIT\'s own distance to the nearest station, so no street data is needed. '
                  'When both surveys are used, the survey (January or July valuation) is held fixed. Outputs the points, '
                  'a table with every station, and an HTML report.')

    def createInstance(self):
        return JapanStationValueAlgorithm()

    def initAlgorithm(self, config=None):
        self._add_common()
        self.addParameter(QgsProcessingParameterNumber(self.MAXMIN, tr('Longest walk to include (minutes)'), QgsProcessingParameterNumber.Double, 20.0, minValue=1.0))
        self.addParameter(QgsProcessingParameterNumber(self.MINPTS, tr('Fewest points per station'), QgsProcessingParameterNumber.Integer, 2, minValue=2))
        self.addParameter(QgsProcessingParameterNumber(self.REPS, tr('Bootstrap repetitions'), QgsProcessingParameterNumber.Integer, 500, minValue=0, maxValue=20000))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, tr('Land price points'), QgsProcessing.TypeVectorPoint))
        self.addParameter(QgsProcessingParameterFeatureSink(self.TABLE, tr('Station table'), QgsProcessing.TypeVector))
        self.addParameter(QgsProcessingParameterFileDestination(self.REPORT, tr('Report'), tr('HTML files (*.html)')))
        for o, d in [('CHANGE_5MIN', 'Change per 5 minutes'), ('CI_LOW', '95% range, low'), ('CI_HIGH', '95% range, high'),
                     ('N_POINTS', 'Points used'), ('N_STATIONS', 'Stations used')]:
            self.addOutput(QgsProcessingOutputNumber(o, tr(d)))
        self.addOutput(QgsProcessingOutputString('EXAMPLE_STATION', tr('Station closest to the overall result')))

    def processAlgorithm(self, parameters, context, feedback):
        import processing
        rows, ds, year = self._load(parameters, context, feedback)
        fields = self._fields()
        sink, dest = self.parameterAsSink(parameters, self.OUTPUT, context, fields, QgsWkbTypes.Point,
                                          QgsCoordinateReferenceSystem('EPSG:6668'))
        self._write(sink, fields, rows)
        del sink
        prefs = [japan.PREFECTURES[i][1] for i in self.parameterAsEnums(parameters, self.PREFS, context)]
        credit = '; '.join('%s %d' % (japan.LABEL[d], year) for d in ds) + ' (' + ', '.join(prefs) + ')'
        layer = QgsProcessingUtils.mapLayerFromString(dest, context)
        res = processing.run('stationvalue:pricegradient', {
            'INPUT': layer, 'PRICE': 'price', 'TIME': 'mlit_m', 'UNIT': 1, 'SPEED': 80.0, 'STATION': 'station',
            'CONTROLS': ['is_l02'] if len(ds) > 1 else [],
            'MAX_MINUTES': self.parameterAsDouble(parameters, self.MAXMIN, context),
            'MIN_POINTS': self.parameterAsInt(parameters, self.MINPTS, context),
            'REPS': self.parameterAsInt(parameters, self.REPS, context), 'SEED': 1,
            'PRICE_SOURCE': credit + ', MLIT National Land Numerical Information', 'STREET_SOURCE': '',
            'OUTPUT_TABLE': parameters[self.TABLE], 'OUTPUT_HTML': parameters[self.REPORT]},
            context=context, feedback=feedback, is_child_algorithm=True)
        out = {self.OUTPUT: dest, self.TABLE: res['OUTPUT_TABLE'], self.REPORT: res['OUTPUT_HTML']}
        for k in ['CHANGE_5MIN', 'CI_LOW', 'CI_HIGH', 'N_POINTS', 'N_STATIONS', 'EXAMPLE_STATION']:
            out[k] = res[k]
        return out
