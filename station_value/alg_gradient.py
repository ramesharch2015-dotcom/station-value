# Station Value - QGIS plugin. GPL-2.0-or-later, see LICENSE.
import html
import math
import numpy as np
from qgis.PyQt.QtCore import QVariant, QCoreApplication
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingParameterFeatureSource, QgsProcessingParameterField,
                       QgsProcessingParameterNumber, QgsProcessingParameterEnum, QgsProcessingParameterString,
                       QgsProcessingParameterFeatureSink, QgsProcessingParameterFileDestination, QgsProcessing,
                       QgsProcessingOutputNumber, QgsProcessingOutputString, QgsProcessingException,
                       QgsFields, QgsField, QgsFeature, QgsFeatureSink, QgsWkbTypes)
from . import core


def tr(s):
    return QCoreApplication.translate('StationValue', s)


class PriceGradientAlgorithm(QgsProcessingAlgorithm):
    INPUT, PRICE, TIME, UNIT, SPEED, STATION, CONTROLS = 'INPUT', 'PRICE', 'TIME', 'UNIT', 'SPEED', 'STATION', 'CONTROLS'
    MAXMIN, MINPTS, REPS, SEED, PSRC, SSRC, TABLE, REPORT = 'MAX_MINUTES', 'MIN_POINTS', 'REPS', 'SEED', 'PRICE_SOURCE', 'STREET_SOURCE', 'OUTPUT_TABLE', 'OUTPUT_HTML'

    def name(self):
        return 'pricegradient'

    def displayName(self):
        return tr('Price gradient by walking time (same station)')

    def group(self):
        return tr('Land value capture')

    def groupId(self):
        return 'lvc'

    def shortHelpString(self):
        return tr('How much prices fall for every 5 more minutes on foot from a station.\n\n'
                  'Each point is compared only with other points at the same station (a within-station, '
                  'fixed-effects model on log price), so being near the city centre does not count as being near a station. '
                  'The 95% range comes from a bootstrap that resamples whole stations.\n\n'
                  'Inputs: a point layer with a price, a walking time or distance (for example from '
                  '"Walking distance to stations"), and a station name. Optional controls, such as permitted floor area, '
                  'are held fixed.\n\nOutputs: a station table and an HTML report with the result, a chart, the method in '
                  'plain words, and source credits ready for a map footer.')

    def createInstance(self):
        return PriceGradientAlgorithm()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(self.INPUT, tr('Price points'), [QgsProcessing.TypeVectorAnyGeometry]))
        self.addParameter(QgsProcessingParameterField(self.PRICE, tr('Price field'), parentLayerParameterName=self.INPUT,
                                                      type=QgsProcessingParameterField.Numeric))
        self.addParameter(QgsProcessingParameterField(self.TIME, tr('Walking time or distance field'), parentLayerParameterName=self.INPUT,
                                                      type=QgsProcessingParameterField.Numeric))
        self.addParameter(QgsProcessingParameterEnum(self.UNIT, tr('That field is in'), options=[tr('minutes'), tr('metres')], defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(self.SPEED, tr('Walking speed (metres per minute), used for metres'),
                                                       QgsProcessingParameterNumber.Double, 80.0, minValue=10.0, maxValue=200.0))
        self.addParameter(QgsProcessingParameterField(self.STATION, tr('Station field'), parentLayerParameterName=self.INPUT))
        self.addParameter(QgsProcessingParameterField(self.CONTROLS, tr('Controls held fixed (optional, numeric)'), parentLayerParameterName=self.INPUT,
                                                      type=QgsProcessingParameterField.Numeric, allowMultiple=True, optional=True))
        self.addParameter(QgsProcessingParameterNumber(self.MAXMIN, tr('Longest walk to include (minutes)'), QgsProcessingParameterNumber.Double, 20.0, minValue=1.0))
        self.addParameter(QgsProcessingParameterNumber(self.MINPTS, tr('Fewest points per station'), QgsProcessingParameterNumber.Integer, 2, minValue=2))
        self.addParameter(QgsProcessingParameterNumber(self.REPS, tr('Bootstrap repetitions'), QgsProcessingParameterNumber.Integer, 500, minValue=0, maxValue=20000))
        self.addParameter(QgsProcessingParameterNumber(self.SEED, tr('Random seed'), QgsProcessingParameterNumber.Integer, 1))
        self.addParameter(QgsProcessingParameterString(self.PSRC, tr('Price data source (for credits)'), optional=True, defaultValue=''))
        self.addParameter(QgsProcessingParameterString(self.SSRC, tr('Street data source (for credits)'), optional=True, defaultValue=''))
        self.addParameter(QgsProcessingParameterFeatureSink(self.TABLE, tr('Station table'), QgsProcessing.TypeVector))
        self.addParameter(QgsProcessingParameterFileDestination(self.REPORT, tr('Report'), tr('HTML files (*.html)')))
        for o, d in [('CHANGE_5MIN', 'Change per 5 minutes'), ('CI_LOW', '95% range, low'), ('CI_HIGH', '95% range, high'),
                     ('N_POINTS', 'Points used'), ('N_STATIONS', 'Stations used')]:
            self.addOutput(QgsProcessingOutputNumber(o, tr(d)))
        self.addOutput(QgsProcessingOutputString('EXAMPLE_STATION', tr('Station closest to the overall result')))

    def processAlgorithm(self, parameters, context, feedback):
        src = self.parameterAsSource(parameters, self.INPUT, context)
        fp = self.parameterAsString(parameters, self.PRICE, context)
        ft = self.parameterAsString(parameters, self.TIME, context)
        unit = self.parameterAsEnum(parameters, self.UNIT, context)
        speed = self.parameterAsDouble(parameters, self.SPEED, context)
        fs = self.parameterAsString(parameters, self.STATION, context)
        fc = (self.parameterAsStrings(parameters, self.CONTROLS, context) if hasattr(self, 'parameterAsStrings')
              else self.parameterAsFields(parameters, self.CONTROLS, context)) or []
        maxmin = self.parameterAsDouble(parameters, self.MAXMIN, context)
        minpts = self.parameterAsInt(parameters, self.MINPTS, context)
        reps = self.parameterAsInt(parameters, self.REPS, context)
        seed = self.parameterAsInt(parameters, self.SEED, context)
        psrc = self.parameterAsString(parameters, self.PSRC, context).strip()
        ssrc = self.parameterAsString(parameters, self.SSRC, context).strip()
        out_html = self.parameterAsFileOutput(parameters, self.REPORT, context)

        def num(v):
            try:
                return float(v) if v is not None and str(v) not in ('', 'NULL') else float('nan')
            except (TypeError, ValueError):
                return float('nan')

        st, mi, pr, ctl = [], [], [], []
        for f in src.getFeatures():
            if feedback.isCanceled():
                return {}
            st.append(None if f[fs] in (None, '') or str(f[fs]) == 'NULL' else str(f[fs]))
            t = num(f[ft])
            mi.append(t / speed if unit == 1 else t)
            pr.append(num(f[fp]))
            ctl.append([num(f[c]) for c in fc])
        n_in = len(pr)
        st = np.array(st, dtype=object); mi = np.array(mi); pr = np.array(pr)
        ctl = np.array(ctl, dtype=float).reshape(n_in, len(fc))
        keep = core.usable(st, mi, pr, maxmin, minpts)
        if fc:
            keep &= np.all(np.isfinite(ctl), axis=1)
            keep = keep & core.usable(st, mi, np.where(keep, pr, np.nan), maxmin, minpts)
        st, mi, pr, ctl = st[keep], mi[keep], pr[keep], ctl[keep]
        if keep.sum() < 3 or len(set(st)) < 1:
            raise QgsProcessingException(tr('Too few usable points: need stations with at least {} points within {} minutes.').format(minpts, maxmin))
        b, cc = core.fit(st, mi, pr, ctl if fc else None)
        change = core.per5(b)
        feedback.pushInfo('Points used: {} of {}; stations: {}'.format(len(pr), n_in, len(set(st))))
        feedback.pushInfo('Change per 5 minutes: {:+.1%}'.format(change))
        lo = hi = float('nan')
        if reps > 0 and len(set(st)) >= 5:
            boots = []
            step = max(1, reps // 20)
            rng_seed = seed
            for k in range(0, reps, step):
                if feedback.isCanceled():
                    return {}
                boots.append(core.bootstrap(st, mi, pr, ctl if fc else None, reps=min(step, reps - k), seed=rng_seed + k))
                feedback.setProgress(100.0 * (k + step) / reps)
            boots = np.concatenate(boots)
            lo, hi = np.percentile(boots, [2.5, 97.5])
            feedback.pushInfo('95% range: {:+.1%} to {:+.1%}'.format(lo, hi))
        else:
            feedback.pushWarning('Fewer than 5 stations or 0 repetitions: no 95% range.')

        rows = core.station_table(st, mi, pr, b)
        fields = QgsFields()
        for nm, ty in [('station', QVariant.String), ('n', QVariant.Int), ('min_from', QVariant.Double), ('min_to', QVariant.Double),
                       ('price_min', QVariant.Double), ('price_max', QVariant.Double), ('chg_5min', QVariant.Double), ('gap_city', QVariant.Double)]:
            fields.append(QgsField(nm, ty))
        sink, dest = self.parameterAsSink(parameters, self.TABLE, context, fields, QgsWkbTypes.NoGeometry)
        for r in rows:
            f = QgsFeature(fields)
            f.setAttributes([r['station'], r['n'], r['min_from'], r['min_to'], r['price_min'], r['price_max'],
                             None if math.isnan(r['change_5min']) else round(r['change_5min'], 4),
                             None if math.isnan(r['gap_to_city']) else round(r['gap_to_city'], 4)])
            sink.addFeature(f, QgsFeatureSink.FastInsert)
        ranked = sorted([r for r in rows if r['n'] >= max(6, minpts) and not math.isnan(r['gap_to_city'])], key=lambda r: r['gap_to_city'])
        example = ranked[0]['station'] if ranked else ''
        prof = core.binned_profile(st, mi, pr, b, max_minutes=maxmin)
        self._report(out_html, change, lo, hi, len(pr), n_in, len(set(st)), maxmin, minpts, reps, fc, cc, ranked[:10], prof, b,
                     psrc, ssrc, src.sourceName(), unit, speed)
        return {self.TABLE: dest, self.REPORT: out_html, 'CHANGE_5MIN': change, 'CI_LOW': float(lo), 'CI_HIGH': float(hi),
                'N_POINTS': int(len(pr)), 'N_STATIONS': int(len(set(st))), 'EXAMPLE_STATION': example}

    @staticmethod
    def _svg(prof, b, maxmin):
        W, H, L, R, T, B = 640, 300, 60, 20, 20, 50
        ys = [p[1] for p in prof] + [100 * math.exp(b * maxmin), 100]
        y0, y1 = math.floor(min(ys) / 10) * 10 - 5, max(105, math.ceil(max(ys) / 10) * 10)
        X = lambda m: L + (W - L - R) * m / maxmin
        Y = lambda v: T + (H - T - B) * (y1 - v) / (y1 - y0)
        s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="100%%" style="max-width:%dpx">' % (W, H, W)]
        for v in range(int(y0 // 10 * 10 + 10), int(y1) + 1, 10):
            s.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#ddd"/><text x="%d" y="%.1f" font-size="13" text-anchor="end" fill="#444">%d%%</text>'
                     % (L, W - R, Y(v), Y(v), L - 6, Y(v) + 4, v))
        for m in range(0, int(maxmin) + 1, 5):
            s.append('<text x="%.1f" y="%d" font-size="13" text-anchor="middle" fill="#444">%d</text>' % (X(m), H - B + 20, m))
        s.append('<text x="%.1f" y="%d" font-size="13" text-anchor="middle" fill="#444">minutes on foot from the station</text>' % ((L + W - R) / 2, H - 8))
        pts = ' '.join('%.1f,%.1f' % (X(m), Y(100 * math.exp(b * m))) for m in np.linspace(0, maxmin, 40))
        s.append('<polyline points="%s" fill="none" stroke="#b5532a" stroke-width="3"/>' % pts)
        for m, v, n in prof:
            s.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#3a78b8" fill-opacity="0.8"><title>%d points</title></circle>' % (X(m), Y(v), 3 + min(8, math.sqrt(n)), n))
        s.append('</svg>')
        return ''.join(s)

    def _report(self, path, change, lo, hi, n, n_in, ns, maxmin, minpts, reps, fc, cc, ranked, prof, b, psrc, ssrc, layer, unit, speed):
        e = html.escape
        rng = '' if math.isnan(lo) else ' (95% range {:+.0%} to {:+.0%})'.format(lo, hi).replace('-', '−')
        word = 'cheaper' if change < 0 else 'more expensive'
        head = 'Every 5 more minutes on foot from a station, prices are about {:.0%} {}{}.'.format(abs(change), word, rng)
        ctrl = ''
        if fc:
            ctrl = '<p>Held fixed: ' + ', '.join('%s (coefficient %.4f)' % (e(f), c) for f, c in zip(fc, cc)) + '.</p>'
        tbl = ''.join('<tr><td>%s</td><td>%d</td><td>%.0f–%.0f</td><td>%+.0f%%</td></tr>' % (e(r['station']), r['n'], r['min_from'], r['min_to'], 100 * r['change_5min'])
                      for r in ranked)
        credits = 'Source: ' + '; '.join(x for x in [psrc, ssrc] if x) if (psrc or ssrc) else 'Source: (add the price and street data sources)'
        dist = 'walking distance converted at %.0f m a minute' % speed if unit == 1 else 'walking time in minutes'
        doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Station Value report</title>
<style>body{{font-family:'Fira Sans',Arial,sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#191919;background:#f6f2e3}}
h1{{font-size:26px;margin-bottom:4px}} .big{{font-size:22px;color:#1a7282;font-weight:600}} table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #ddd;padding:4px 6px;text-align:left}} .note{{color:#666;font-size:14px}} code{{background:#fff;padding:2px 4px}}</style></head><body>
<h1>Station Value</h1><p class="big">{e(head)}</p>
<p>{n} price points at {ns} stations, from {n_in} in layer <b>{e(layer)}</b>; walks up to {maxmin:g} minutes; stations with at least {minpts} points.</p>
{self._svg(prof, b, maxmin)}
<p class="note">Line: the estimated fall, as % of each station's own price at minute 0. Dots: points grouped in 2-minute bands (bigger = more points).</p>
{ctrl}
<h2>Method in plain words</h2>
<p>Each price is compared only with prices around the same station, so a station in an expensive district does not make "near a station" look more valuable.
The model is log(price) = station level + slope × minutes ({e(dist)}). The change per 5 minutes is exp(5 × slope) − 1.
The 95% range comes from {reps} bootstrap samples that redraw whole stations. This shows that prices fall with distance from stations ("goes with"); it does not by itself show that the station causes the difference.</p>
<h2>Stations closest to the overall result</h2><p class="note">Good candidates for an example map (6+ points).</p>
<table><tr><th>Station</th><th>Points</th><th>Minutes</th><th>Change per 5 min</th></tr>{tbl}</table>
<h2>Credits for the map footer</h2><p><code>{e(credits)} | Analysis: Station Value for QGIS</code></p>
<p class="note">Made with Station Value 0.2 for QGIS (GPL). Check prices, units and station names before publishing.</p></body></html>"""
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(doc)
