# Station Value - QGIS plugin. GPL-2.0-or-later, see LICENSE.
from qgis.core import QgsApplication
from .provider import StationValueProvider


class StationValuePlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None

    def initProcessing(self):
        self.provider = StationValueProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()

    def unload(self):
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)
