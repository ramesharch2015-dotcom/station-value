# Station Value - QGIS plugin
# Copyright (C) 2026 Ramesh A.K. Viswanathan
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU General Public License as published by the Free Software Foundation, either version 2 of the
# License, or (at your option) any later version. See LICENSE.


def classFactory(iface):
    from .plugin import StationValuePlugin
    return StationValuePlugin(iface)
