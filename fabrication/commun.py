# Réglages et outils communs à toutes les missions.
import os, json, time, subprocess
import numpy as np, cv2

ICI = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ICI, 'missions.json')))
DATA = os.environ.get('DATA', '/tmp/champtoce')
Z = CFG['zone']; D = CFG['dem']; G = CFG['grille']
ZX0, ZY0, ZX1, ZY1 = Z['x0'], Z['y0'], Z['x1'], Z['y1']
# référence : la zone et 1 km autour
RX0, RY0, RX1, RY1 = ZX0 - 1000, ZY0 - 1000, ZX1 + 1000, ZY1 + 1000
RR = 0.5
WMS = 'https://data.geopf.fr/wms-r/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&STYLES=&CRS=EPSG:2154'


def curl(url, dst, tries=4, minsize=1000):
    if os.path.exists(dst) and os.path.getsize(dst) > minsize:
        return True
    for k in range(tries):
        subprocess.run(['curl', '-s', '-m', '600', '-o', dst + '.part', url])
        if os.path.exists(dst + '.part') and os.path.getsize(dst + '.part') > minsize:
            os.replace(dst + '.part', dst)
            return True
        time.sleep(3 * (k + 1))
    return False


def mdir(m):
    d = os.path.join(DATA, m)
    os.makedirs(d, exist_ok=True)
    return d


_DEM = None


def dem():
    global _DEM
    if _DEM is None:
        _DEM = np.load(os.path.join(DATA, 'dem.npy'))
    return _DEM


def demz(X, Y):
    E = dem(); h, w = E.shape; r_ = D['res']
    X = np.asarray(X, float); Y = np.asarray(Y, float)
    r = np.clip((D['y1'] - Y) / r_ - 0.5, 0, h - 1.001); c = np.clip((X - D['x0']) / r_ - 0.5, 0, w - 1.001)
    r0 = r.astype(int); c0 = c.astype(int); fr = r - r0; fc = c - c0
    return (E[r0, c0] * (1 - fr) * (1 - fc) + E[r0, c0 + 1] * (1 - fr) * fc
            + E[r0 + 1, c0] * fr * (1 - fc) + E[r0 + 1, c0 + 1] * fr * fc)


def scan(m, n, couleur=False):
    p = os.path.join(DATA, m, 'src', '%d.tif' % n)
    return cv2.imread(p, cv2.IMREAD_COLOR if couleur else cv2.IMREAD_GRAYSCALE)


def gris(im):
    return im if im.ndim == 2 else cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
