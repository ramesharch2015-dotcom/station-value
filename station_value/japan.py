# Station Value - QGIS plugin. GPL-2.0-or-later, see LICENSE.
"""Japan's official land price points: MLIT National Land Numerical Information.

L01 = Official Land Prices (地価公示), valued 1 January each year.
L02 = Prefectural Land Price Survey (都道府県地価調査), valued 1 July each year.
Both list the nearest station (name) and the distance to it (metres, MLIT's own figure).
Field codes below were read from the 2026 files (L01-26, L02-26).
"""
import io
import json
import os
import zipfile

BASE = 'https://nlftp.mlit.go.jp/ksj/gml/data/{L}/{L}-{yy}/{L}-{yy}_{pp}_GML.zip'

PREFECTURES = [
    ('01', 'Hokkaido 北海道'), ('02', 'Aomori 青森県'), ('03', 'Iwate 岩手県'), ('04', 'Miyagi 宮城県'), ('05', 'Akita 秋田県'),
    ('06', 'Yamagata 山形県'), ('07', 'Fukushima 福島県'), ('08', 'Ibaraki 茨城県'), ('09', 'Tochigi 栃木県'), ('10', 'Gunma 群馬県'),
    ('11', 'Saitama 埼玉県'), ('12', 'Chiba 千葉県'), ('13', 'Tokyo 東京都'), ('14', 'Kanagawa 神奈川県'), ('15', 'Niigata 新潟県'),
    ('16', 'Toyama 富山県'), ('17', 'Ishikawa 石川県'), ('18', 'Fukui 福井県'), ('19', 'Yamanashi 山梨県'), ('20', 'Nagano 長野県'),
    ('21', 'Gifu 岐阜県'), ('22', 'Shizuoka 静岡県'), ('23', 'Aichi 愛知県'), ('24', 'Mie 三重県'), ('25', 'Shiga 滋賀県'),
    ('26', 'Kyoto 京都府'), ('27', 'Osaka 大阪府'), ('28', 'Hyogo 兵庫県'), ('29', 'Nara 奈良県'), ('30', 'Wakayama 和歌山県'),
    ('31', 'Tottori 鳥取県'), ('32', 'Shimane 島根県'), ('33', 'Okayama 岡山県'), ('34', 'Hiroshima 広島県'), ('35', 'Yamaguchi 山口県'),
    ('36', 'Tokushima 徳島県'), ('37', 'Kagawa 香川県'), ('38', 'Ehime 愛媛県'), ('39', 'Kochi 高知県'), ('40', 'Fukuoka 福岡県'),
    ('41', 'Saga 佐賀県'), ('42', 'Nagasaki 長崎県'), ('43', 'Kumamoto 熊本県'), ('44', 'Oita 大分県'), ('45', 'Miyazaki 宮崎県'),
    ('46', 'Kagoshima 鹿児島県'), ('47', 'Okinawa 沖縄県')]

# standard field -> source field, per dataset
FIELDS = {
    'L01': dict(year='L01_007', price='L01_008', city='L01_001', address='L01_025', use='L01_028', station='L01_048',
                dist='L01_050', zone='L01_051', coverage='L01_057', far='L01_058'),
    'L02': dict(year='L02_005', price='L02_006', city='L02_020', address='L02_022', use='L02_025', station='L02_045',
                dist='L02_046', zone='L02_047', coverage='L02_051', far='L02_052'),
}
LABEL = {'L01': 'MLIT Official Land Prices (L01)', 'L02': 'MLIT Prefectural Land Price Survey (L02)'}


def url(dataset, year, pref):
    return BASE.format(L=dataset, yy='%02d' % (year % 100), pp=pref)


def file_name(dataset, year, pref):
    return '%s-%02d_%s_GML.zip' % (dataset, year % 100, pref)


def _clean(v):
    if v is None:
        return None
    if isinstance(v, str) and v.strip() in ('', '_', '-'):
        return None
    return v


def parse_city_codes(text):
    """'13101-13123, 14100' -> set of 5-digit codes; empty -> None (all)."""
    text = (text or '').replace('、', ',').replace(' ', '')
    if not text:
        return None
    out = set()
    for part in text.split(','):
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            out.update('%05d' % i for i in range(int(a), int(b) + 1))
        else:
            out.add('%05d' % int(part))
    return out


def read_zip(data, dataset):
    """Yield (lon, lat, record) from an MLIT L01/L02 zip (bytes)."""
    f = FIELDS[dataset]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.lower().endswith('.geojson')]
        if not names:
            raise ValueError('No GeoJSON inside the MLIT file (expected the 2019+ format).')
        gj = json.loads(z.read(names[0]).decode('utf-8-sig'))
    for feat in gj.get('features', []):
        p = feat.get('properties') or {}
        g = feat.get('geometry') or {}
        if g.get('type') != 'Point':
            continue
        lon, lat = g['coordinates'][:2]
        rec = {k: _clean(p.get(src)) for k, src in f.items()}
        rec['city'] = None if rec['city'] is None else str(rec['city'])[:5]
        rec['source'] = dataset
        yield lon, lat, rec


def load(datasets, year, prefs, cache_dir=None, local_dir=None, fetch=None, homes_only=True, cities=None, dedupe=True, log=print):
    """Return a list of (lon, lat, record). fetch(url) -> bytes is used when no local or cached copy exists."""
    rows = []
    for pref in prefs:
        for ds in datasets:
            name = file_name(ds, year, pref)
            data = None
            for d in [local_dir, cache_dir]:
                if d and os.path.exists(os.path.join(d, name)):
                    with open(os.path.join(d, name), 'rb') as fh:
                        data = fh.read()
                    log('Using %s from %s' % (name, d))
                    break
            if data is None:
                if fetch is None:
                    raise ValueError('%s not found locally and downloading is off.' % name)
                log('Downloading ' + url(ds, year, pref))
                data = fetch(url(ds, year, pref))
                if cache_dir:
                    os.makedirs(cache_dir, exist_ok=True)
                    with open(os.path.join(cache_dir, name), 'wb') as fh:
                        fh.write(data)
            n0 = len(rows)
            for lon, lat, rec in read_zip(data, ds):
                if homes_only and rec['use'] != '住宅':   # residential use only, as in MLIT's 住宅 class
                    continue
                if cities is not None and rec['city'] not in cities:
                    continue
                rows.append((lon, lat, rec))
            log('%s: %d points kept' % (name, len(rows) - n0))
    if dedupe and len(datasets) > 1:
        # a site surveyed in both: keep the L01 record (same land, same year)
        seen, out, dropped = set(), [], 0
        for lon, lat, rec in sorted(rows, key=lambda r: r[2]['source']):
            key = (round(lon, 5), round(lat, 5))
            if key in seen:
                dropped += 1
                continue
            seen.add(key)
            out.append((lon, lat, rec))
        log('Points surveyed in both L01 and L02 (kept once): %d' % dropped)
        rows = out
    return rows
