# Étape 1 : liste des clichés d'une mission qui touchent la zone, téléchargement des scans,
# du modèle de terrain et de l'orthophoto de référence de la même époque.
#   python3 e1_sources.py 1976
import sys, json
from concurrent.futures import ThreadPoolExecutor
from pyproj import Transformer
from commun import *

T3857 = Transformer.from_crs(3857, 2154, always_xy=True)
T2154 = Transformer.from_crs(2154, 4326, always_xy=True)


def mnt():
    dst = os.path.join(DATA, 'dem.npy')
    if os.path.exists(dst):
        return
    import rasterio
    w = int((D['x1'] - D['x0']) / D['res']); h = int((D['y1'] - D['y0']) / D['res'])
    f = os.path.join(DATA, 'dem.tif')
    u = WMS + '&LAYERS=ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES&BBOX=%s,%s,%s,%s&WIDTH=%d&HEIGHT=%d&FORMAT=image/geotiff' % (D['x0'], D['y0'], D['x1'], D['y1'], w, h)
    assert curl(u, f)
    with rasterio.open(f) as s:
        z = s.read(1).astype(np.float32)
    assert z.shape == (h, w), z.shape
    z[z < 2] = 11.0  # quelques trous (valeurs négatives) sur la Loire : niveau de l'eau
    print('MNT', z.shape, z.min(), z.max(), z.mean())
    np.save(dst, z)


def clichés(m):
    c = CFG['missions'][m]
    lo0, la0 = T2154.transform(ZX0 - 300, ZY0 - 300); lo1, la1 = T2154.transform(ZX1 + 300, ZY1 + 300)
    u = ("https://data.geopf.fr/wfs/ows?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=pva:image"
         "&OUTPUTFORMAT=application/json&COUNT=5000&CQL_FILTER=dataset_identifier='%s'%%20AND%%20BBOX(geom,%f,%f,%f,%f,'EPSG:4326')"
         % (c['ds'], lo0, la0, lo1, la1))
    f = os.path.join(mdir(m), 'wfs.json')
    assert curl(u, f, minsize=100)
    out = {}
    for ft in json.load(open(f))['features']:
        p = ft['properties']
        if p['date_cliche'][:10] not in c['dates']:
            continue
        xy = np.array(ft['geometry']['coordinates'][0])[:8]
        x, y = T3857.transform(xy[:, 0], xy[:, 1])
        if x.max() < ZX0 or x.min() > ZX1 or y.max() < ZY0 or y.min() > ZY1:
            continue
        out[p['numero_image']] = dict(id=p['image_identifier'], date=p['date_cliche'][:10], c=np.c_[x, y].tolist(), o=p['orientation'])
    json.dump(out, open(os.path.join(mdir(m), 'cliches.json'), 'w'))
    print(m, len(out), 'clichés', sorted(out))
    return out


def scans(m, cl):
    ds = CFG['missions'][m]['ds']; os.makedirs(os.path.join(mdir(m), 'src'), exist_ok=True)
    jobs = [('https://data.geopf.fr/chunk/telechargement/download/pva/%s/%s.tif' % (ds, v['id']),
             os.path.join(mdir(m), 'src', '%s.tif' % n)) for n, v in cl.items()]
    def un(a):
        for k in range(4):
            if curl(*a, minsize=10**6) and cv2.imread(a[1], cv2.IMREAD_REDUCED_GRAYSCALE_8) is not None:
                return True
            print('scan illisible, nouvel essai', a[1], flush=True)
            if os.path.exists(a[1]):
                os.remove(a[1])
        return False
    with ThreadPoolExecutor(3) as ex:
        ok = list(ex.map(un, jobs))
    print('scans', sum(ok), '/', len(ok))


def reference(m):
    lay = CFG['missions'][m]['ref']; dst = os.path.join(mdir(m), 'ref.npy')
    if os.path.exists(dst):
        return
    td = os.path.join(mdir(m), 'ref'); os.makedirs(td, exist_ok=True)
    W = int((RX1 - RX0) / RR); H = int((RY1 - RY0) / RR); ts = 1000; ref = np.zeros((H, W), np.uint8); jobs = []
    for i in range(0, W, ts):
        for j in range(0, H, ts):
            w = min(ts, W - i); h = min(ts, H - j)
            bb = (RX0 + i * RR, RY1 - (j + h) * RR, RX0 + (i + w) * RR, RY1 - j * RR)
            jobs.append((i, j, w, h, WMS + '&LAYERS=%s&BBOX=%f,%f,%f,%f&WIDTH=%d&HEIGHT=%d&FORMAT=image/png' % ((lay,) + bb + (w, h)), os.path.join(td, '%d_%d.png' % (i, j))))
    def un(a):
        for k in range(4):
            if curl(a[4], a[5], minsize=200) and cv2.imread(a[5], cv2.IMREAD_UNCHANGED) is not None:
                return
            if os.path.exists(a[5]):
                os.remove(a[5])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(un, jobs))
    for i, j, w, h, u, f in jobs:
        im = cv2.imread(f, cv2.IMREAD_UNCHANGED)
        if im is None:
            print('manque', f); continue
        g = cv2.cvtColor(im[:, :, :3], cv2.COLOR_BGR2GRAY) if im.ndim == 3 else im
        if im.ndim == 3 and im.shape[2] == 4:
            g = np.where(im[:, :, 3] > 0, np.maximum(g, 1), 0)
        ref[j:j + h, i:i + w] = g
    np.save(dst, ref)
    cv2.imwrite(os.path.join(mdir(m), 'ref_apercu.jpg'), cv2.resize(ref, None, fx=0.1, fy=0.1, interpolation=cv2.INTER_AREA))
    print('référence', lay, ref.shape, (ref > 0).mean())


if __name__ == '__main__':
    os.makedirs(DATA, exist_ok=True)
    mnt()
    for m in sys.argv[1:]:
        cl = clichés(m); scans(m, cl); reference(m)
