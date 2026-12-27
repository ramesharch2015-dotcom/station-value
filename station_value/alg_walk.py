# Station Value - QGIS plugin. GPL-2.0-or-later, see LICENSE.
import math
import numpy as np
from qgis.PyQt.QtCore import QVariant, QCoreApplication
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingParameterFeatureSource, QgsProcessingParameterField,
                       QgsProcessingParameterNumber, QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink,
                       QgsProcessing, QgsProcessingException, QgsFields, QgsField, QgsFeature, QgsFeatureSink,
                       QgsWkbTypes, QgsGeometry, QgsPointXY, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsProject, QgsVectorLayer, QgsFeatureRequest)
from qgis.analysis import QgsVectorLayerDirector, QgsNetworkDistanceStrategy, QgsGraphBuilder, QgsGraphAnalyzer


def tr(s):
    return QCoreApplication.translate('StationValue', s)


def utm_crs(lon, lat):
    zone = int((lon + 180) // 6) + 1
    return QgsCoordinateReferenceSystem('EPSG:%d' % ((32600 if lat >= 0 else 32700) + zone))


class WalkDistanceAlgorithm(QgsProcessingAlgorithm):
    POINTS, STATIONS, SNAME, STREETS, MODE, PSTATION, SPEED, MAXD, TOL = (
        'POINTS', 'STATIONS', 'STATION_NAME', 'STREETS', 'MODE', 'POINT_STATION', 'SPEED', 'MAX_DISTANCE', 'TOLERANCE')
    OUTPUT, OUT_STREETS = 'OUTPUT', 'OUTPUT_STREETS'

    def name(self):
        return 'walkdistance'

    def displayName(self):
        return tr('Walking distance to stations (street network)')

    def group(self):
        return tr('Land value capture')

    def groupId(self):
        return 'lvc'

    def shortHelpString(self):
        return tr('The shortest walk on the street network from each point to a station, in metres and minutes.\n\n'
                  'Stations can have several entrances: give the entrances the same name and choose that name field, '
                  'and the walk ends at the nearest entrance. Points can go to the nearest station on the streets, or to '
                  'the station named in one of their own fields (for example the station given in official land price data).\n\n'
                  'The walk includes the straight step from each point to the nearest street. Work is done in a metric UTM '
                  'projection chosen automatically. Optional output: every street segment with its walking minutes '
                  'from the nearest station, for maps and animations.')

    def createInstance(self):
        return WalkDistanceAlgorithm()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(self.POINTS, tr('Points (prices, homes, schools...)'), [QgsProcessing.TypeVectorPoint]))
        self.addParameter(QgsProcessingParameterFeatureSource(self.STATIONS, tr('Stations or station entrances'), [QgsProcessing.TypeVectorPoint]))
        self.addParameter(QgsProcessingParameterField(self.SNAME, tr('Station name field (entrances with the same name form one station)'),
                                                      parentLayerParameterName=self.STATIONS, optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(self.STREETS, tr('Walkable streets and paths'), [QgsProcessing.TypeVectorLine]))
        self.addParameter(QgsProcessingParameterEnum(self.MODE, tr('Which station for each point'),
                                                     options=[tr('Nearest station on the streets'), tr('Station named in a field of the points')], defaultValue=0))
        self.addParameter(QgsProcessingParameterField(self.PSTATION, tr('Points field with the station name (second option)'),
                                                      parentLayerParameterName=self.POINTS, optional=True))
        self.addParameter(QgsProcessingParameterNumber(self.SPEED, tr('Walking speed (metres per minute)'), QgsProcessingParameterNumber.Double, 80.0, minValue=10.0, maxValue=200.0))
        self.addParameter(QgsProcessingParameterNumber(self.MAXD, tr('Longest walk to report (metres)'), QgsProcessingParameterNumber.Double, 3000.0, minValue=50.0))
        self.addParameter(QgsProcessingParameterNumber(self.TOL, tr('Join street ends closer than (metres)'), QgsProcessingParameterNumber.Double, 0.5, minValue=0.0))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, tr('Points with walking distance'), QgsProcessing.TypeVectorPoint))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUT_STREETS, tr('Streets with walking minutes'), QgsProcessing.TypeVectorLine,
                                                            optional=True, createByDefault=False))

    def processAlgorithm(self, parameters, context, feedback):
        pts = self.parameterAsSource(parameters, self.POINTS, context)
        sts = self.parameterAsSource(parameters, self.STATIONS, context)
        streets = self.parameterAsSource(parameters, self.STREETS, context)
        sname = self.parameterAsString(parameters, self.SNAME, context)
        mode = self.parameterAsEnum(parameters, self.MODE, context)
        pfield = self.parameterAsString(parameters, self.PSTATION, context)
        speed = self.parameterAsDouble(parameters, self.SPEED, context)
        maxd = self.parameterAsDouble(parameters, self.MAXD, context)
        tol = self.parameterAsDouble(parameters, self.TOL, context)
        if mode == 1 and not pfield:
            raise QgsProcessingException(tr('Choose the points field with the station name, or use the nearest station.'))

        # metric working CRS from the centre of the points
        wgs = QgsCoordinateReferenceSystem('EPSG:4326')
        ext = QgsCoordinateTransform(pts.sourceCrs(), wgs, context.transformContext()).transformBoundingBox(pts.sourceExtent())
        crs = utm_crs(ext.center().x(), ext.center().y())
        feedback.pushInfo('Working projection: ' + crs.authid())
        tp = QgsCoordinateTransform(pts.sourceCrs(), crs, context.transformContext())
        ts = QgsCoordinateTransform(sts.sourceCrs(), crs, context.transformContext())
        tl = QgsCoordinateTransform(streets.sourceCrs(), crs, context.transformContext())

        # streets into a memory layer in the working CRS
        mem = QgsVectorLayer('MultiLineString?crs=' + crs.authid(), 'streets', 'memory')
        feats = []
        for f in streets.getFeatures(QgsFeatureRequest().setNoAttributes()):
            g = QgsGeometry(f.geometry())
            if g.isEmpty():
                continue
            g.transform(tl)
            nf = QgsFeature(); nf.setGeometry(g); feats.append(nf)
        mem.dataProvider().addFeatures(feats)
        feedback.pushInfo('Street features: %d' % len(feats))

        # stations grouped by name
        st_pts, st_key = [], []
        for f in sts.getFeatures():
            g = f.geometry()
            if g.isEmpty():
                continue
            g = QgsGeometry(g); g.transform(ts)
            st_pts.append(g.asPoint() if not g.isMultipart() else g.asMultiPoint()[0])
            st_key.append(str(f[sname]) if sname else str(f.id()))
        if not st_pts:
            raise QgsProcessingException(tr('No stations found.'))
        keys = sorted(set(st_key))
        # price points
        p_feats, p_pts = [], []
        for f in pts.getFeatures():
            g = f.geometry()
            if g.isEmpty():
                p_feats.append(f); p_pts.append(None); continue
            g = QgsGeometry(g); g.transform(tp)
            p_feats.append(f); p_pts.append(QgsPointXY(g.asPoint() if not g.isMultipart() else g.asMultiPoint()[0]))

        director = QgsVectorLayerDirector(mem, -1, '', '', '', QgsVectorLayerDirector.DirectionBoth)
        director.addStrategy(QgsNetworkDistanceStrategy())
        builder = QgsGraphBuilder(crs, False, tol, 'NONE')
        tie_in = [QgsPointXY(p) for p in st_pts] + [p for p in p_pts if p is not None]
        feedback.pushInfo('Building the street graph...')
        tied = director.makeGraph(builder, tie_in, feedback)
        graph = builder.graph()
        nv = graph.vertexCount()
        feedback.pushInfo('Graph: %d vertices, %d edges' % (nv, graph.edgeCount()))
        st_tied = tied[:len(st_pts)]
        p_tied, k = [], len(st_pts)
        for p in p_pts:
            if p is None:
                p_tied.append(None)
            else:
                p_tied.append(tied[k]); k += 1

        # shortest walk from every station (min over its entrances)
        cost_by_station = {}
        best = np.full(nv, np.inf); best_key = np.full(nv, -1, dtype=int)
        for i, key in enumerate(keys):
            if feedback.isCanceled():
                return {}
            c = np.full(nv, np.inf)
            for p, p0, kk in zip(st_tied, st_pts, st_key):
                if kk != key:
                    continue
                v = graph.findVertex(p)
                if v < 0:
                    continue
                snap = math.hypot(p.x() - p0.x(), p.y() - p0.y())   # step from the station point to the street
                _, cost = QgsGraphAnalyzer.dijkstra(graph, v, 0)
                cost = np.array(cost, dtype=float)
                cost[cost > 1e300] = np.inf
                c = np.minimum(c, cost + snap)
            if mode == 1:
                cost_by_station[key] = c
            better = c < best
            best[better] = c[better]; best_key[better] = i
            feedback.setProgress(90.0 * (i + 1) / len(keys))

        fields = pts.fields()
        for nm, ty in [('sv_station', QVariant.String), ('sv_walk_m', QVariant.Double), ('sv_walk_min', QVariant.Double), ('sv_snap_m', QVariant.Double)]:
            fields.append(QgsField(nm, ty))
        sink, dest = self.parameterAsSink(parameters, self.OUTPUT, context, fields, pts.wkbType(), pts.sourceCrs())
        missing = far = 0
        for f, p0, pt in zip(p_feats, p_pts, p_tied):
            attrs = f.attributes()
            name, d, snap = None, None, None
            if pt is not None:
                v = graph.findVertex(pt)
                snap = math.hypot(p0.x() - pt.x(), p0.y() - pt.y())
                if v >= 0:
                    if mode == 0:
                        if best_key[v] >= 0 and np.isfinite(best[v]):
                            name, d = keys[best_key[v]], best[v] + snap
                    else:
                        nm = None if f[pfield] in (None, '') else str(f[pfield])
                        if nm in cost_by_station and np.isfinite(cost_by_station[nm][v]):
                            name, d = nm, cost_by_station[nm][v] + snap
                        elif nm not in cost_by_station:
                            missing += 1
            if d is not None and d > maxd:
                far += 1; d = None
            nf = QgsFeature(fields); nf.setGeometry(f.geometry())
            nf.setAttributes(attrs + [name, None if d is None else round(float(d), 1),
                                      None if d is None else round(float(d) / speed, 2), None if snap is None else round(snap, 1)])
            sink.addFeature(nf, QgsFeatureSink.FastInsert)
        if missing:
            feedback.pushWarning('%d points name a station that is not in the station layer.' % missing)
        if far:
            feedback.pushInfo('%d points are farther than %.0f m and were left empty.' % (far, maxd))

        result = {self.OUTPUT: dest}
        if parameters.get(self.OUT_STREETS):
            sf = QgsFields(); sf.append(QgsField('walk_min', QVariant.Double)); sf.append(QgsField('station', QVariant.String))
            ssink, sdest = self.parameterAsSink(parameters, self.OUT_STREETS, context, sf, QgsWkbTypes.LineString, crs)
            if ssink is not None:
                seen = set()
                for e in range(graph.edgeCount()):
                    ed = graph.edge(e)
                    a, b = ed.fromVertex(), ed.toVertex()
                    key2 = (min(a, b), max(a, b))
                    if key2 in seen:
                        continue
                    seen.add(key2)
                    m = min(best[a], best[b])
                    if not np.isfinite(m) or m > maxd:
                        continue
                    i = best_key[a] if best[a] <= best[b] else best_key[b]
                    nf = QgsFeature(sf)
                    nf.setGeometry(QgsGeometry.fromPolylineXY([graph.vertex(a).point(), graph.vertex(b).point()]))
                    nf.setAttributes([round(float(m) / speed, 2), keys[i] if i >= 0 else None])
                    ssink.addFeature(nf, QgsFeatureSink.FastInsert)
                result[self.OUT_STREETS] = sdest
        return result
