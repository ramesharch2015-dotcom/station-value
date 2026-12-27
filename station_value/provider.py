# Station Value - QGIS plugin. GPL-2.0-or-later, see LICENSE.
import os
from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon
from .alg_walk import WalkDistanceAlgorithm
from .alg_gradient import PriceGradientAlgorithm
from .alg_japan import JapanPricesAlgorithm, JapanStationValueAlgorithm


class StationValueProvider(QgsProcessingProvider):
    def loadAlgorithms(self):
        self.addAlgorithm(WalkDistanceAlgorithm())
        self.addAlgorithm(PriceGradientAlgorithm())
        self.addAlgorithm(JapanPricesAlgorithm())
        self.addAlgorithm(JapanStationValueAlgorithm())

    def id(self):
        return 'stationvalue'

    def name(self):
        return 'Station Value'

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), 'icon.svg'))
