# Étape 5 : rendu de la mosaïque à pleine résolution, directement en tuiles, puis pyramide.
# Chaque pixel est pris dans le cliché où il est le plus près du centre, avec un fondu de 2 m aux raccords.
#   python3 e5_tuiles.py 1976            (OUT=../tiles par défaut)
import os, sys, functools
os.environ.setdefault('MISSION', sys.argv[1])
from bloc import *

B = pickle.load(open(os.path.join(MD, 'ba.pkl'), 'rb')); CAMS = B['cams']; RD = pickle.load(open(os.path.join(MD, 'radio.pkl'), 'rb'))
OUT = os.path.join(os.environ.get('OUT', os.path.join(os.path.dirname(ICI), 'tiles')), M); QJ = int(os.environ.get('QJ', '86'))
TS = G['ts']; NZ = C['zmax']; RES = G['res'] * 2 ** (G['nz'] - NZ)
X0, Y1 = ZX0, ZY1; NT = int(np.ceil((ZX1 - ZX0) / (RES * TS)))
NCH = 3 if C['couleur'] else 1
USE = [i for i in range(NC) if B['cnt'][i] >= 8]
GSD = B['gsd']; BAND = 2.0 / GSD; MARGIN = int(40 * S)
ROT = [cv2.Rodrigues(c[:3])[0] for c in CAMS]; FOOT = [footprint(n, CAMS[i]) for i, n in enumerate(NAMES)]


def proj(i, Pw):
    d = (Pw - CAMS[i, 3:6]) @ ROT[i].T
    return FPX * d[:, 0] / d[:, 2], FPX * d[:, 1] / d[:, 2]


def maps(i, bx, by):
    step = 8; g = TS // step + 2
    GX, GY = np.meshgrid(X0 + (bx + np.arange(g) * step + 0.5) * RES, Y1 - (by + np.arange(g) * step + 0.5) * RES); Zg = demz(GX.ravel(), GY.ravel())
    u, v = proj(i, np.c_[GX.ravel() - ORG[0], GY.ravel() - ORG[1], Zg]); Mx = np.float32([[step, 0, 0], [0, step, 0]])
    return (cv2.warpAffine(u.reshape(g, g).astype(np.float32), Mx, (TS, TS), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE),
            cv2.warpAffine(v.reshape(g, g).astype(np.float32), Mx, (TS, TS), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))


@functools.lru_cache(maxsize=6)
def load(i):
    return scan(M, NAMES[i], C['couleur'])


def flat(i, u, v):
    co = RD['ff'][RD['grp'][i]]; n = NAMES[i]; a = u / HW[n]; b = v / HH[n]; r = a * a + b * b
    return co[0] + co[1] * a + co[2] * b + co[3] * a * a + co[4] * a * b + co[5] * b * b + co[6] * r * r


def render(bx, by, lut=None):
    bb = (X0 + bx * RES, Y1 - (by + TS) * RES, X0 + (bx + TS) * RES, Y1 - by * RES); L = []
    for i in USE:
        f = FOOT[i]
        if not (f[:, 0].max() > bb[0] and f[:, 0].min() < bb[2] and f[:, 1].max() > bb[1] and f[:, 1].min() < bb[3]):
            continue
        mx, my = maps(i, bx, by); n = NAMES[i]
        valid = (np.abs(mx) < HW[n] - MARGIN) & (np.abs(my) < HH[n] - MARGIN)
        if valid.any():
            L.append((i, mx, my, valid, np.hypot(mx / HW[n], my / HH[n]) * max(HW[n], HH[n])))
    if not L:
        return None, None
    ndmin = np.full((TS, TS), 1e9, np.float32)
    for i, mx, my, valid, nd in L:
        ndmin = np.where(valid, np.minimum(ndmin, nd), ndmin)
    acc = np.zeros((TS, TS, NCH), np.float32); ws = np.zeros((TS, TS), np.float32)
    for i, mx, my, valid, nd in L:
        wt = np.clip(1 - (nd - ndmin) / BAND, 0, 1) * valid
        if wt.max() <= 0:
            continue
        c = CEN[NAMES[i]]
        o = cv2.remap(load(i), mx + np.float32(c[0]), my + np.float32(c[1]), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32).reshape(TS, TS, NCH)
        fl = np.clip(flat(i, mx, my), 0.5, 2.0)
        for ch in range(NCH):
            acc[:, :, ch] += wt * o[:, :, ch] * (RD['gain'][ch][i] / fl)
        ws += wt
    gx = X0 + (bx + np.arange(TS) + 0.5) * RES; gy = Y1 - (by + np.arange(TS) + 0.5) * RES
    cov = (ws > 0) & ((gx >= ZX0) & (gx <= ZX1))[None, :] & ((gy >= ZY0) & (gy <= ZY1))[:, None]
    if not cov.any():
        return None, None
    v = acc / np.maximum(ws, 1e-6)[:, :, None]
    if lut is not None:
        lo, hi, gam = np.array(lut[0]), np.array(lut[1]), lut[2]
        v = 255 * np.clip((v - lo) / (hi - lo), 0, 1) ** gam
    out = np.clip(v + 0.5, 1, 255).astype(np.uint8); out[~cov] = 0
    return (out[:, :, 0] if NCH == 1 else out), cov


def path(z, x, y):
    return '%s/%d/%d/%d' % (OUT, z, x, y)


def save(z, x, y, img, cov):
    os.makedirs('%s/%d/%d' % (OUT, z, x), exist_ok=True)
    if cov.all():
        cv2.imwrite(path(z, x, y) + '.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, QJ]); return 0
    bgr = cv2.merge([img] * 3) if img.ndim == 2 else img
    cv2.imwrite(path(z, x, y) + '.webp', np.dstack([bgr, (cov * 255).astype(np.uint8)]), [cv2.IMWRITE_WEBP_QUALITY, QJ]); return 1


LUT = None


def job(b):
    o, c = render(b[0] * TS, b[1] * TS, LUT)
    if o is None:
        return b, None
    return b, save(NZ, b[0], b[1], o, c)


def niveaux():
    """Étalement des niveaux : 0,3 % et 99,7 % de la zone (canal par canal), calculés sur un rendu réduit."""
    global RES, TS
    r0, t0 = RES, TS; RES = (ZX1 - ZX0) / 1024; TS = 1024
    o, c = render(0, 0)
    RES, TS = r0, t0
    v = o.reshape(-1, NCH)[c.ravel()].astype(np.float32)
    lo = np.percentile(v, 0.3, axis=0); hi = np.percentile(v, 99.7, axis=0)
    if NCH == 3:   # même étendue pour les trois canaux autour de leur propre point gris
        lo = np.percentile(v, 0.5, axis=0); hi = np.percentile(v, 99.5, axis=0)
    print('niveaux', lo.tolist(), hi.tolist())
    cv2.imwrite(os.path.join(MD, 'mosaique_apercu.jpg'), o)
    return [lo.tolist(), hi.tolist(), float(C.get('gamma', 1.0))]


if __name__ == '__main__':
    from multiprocessing import Pool
    LUT = niveaux()
    bl = [(x, y) for x in range(NT) for y in range(NT)]
    IDXT = {}
    with Pool(4) as p:
        for k, (b, r) in enumerate(p.imap(job, bl)):
            if r is not None:
                IDXT['%d/%d/%d' % (NZ, b[0], b[1])] = r
            print(k, b, r, flush=True)

    def read(z, x, y):
        k = '%d/%d/%d' % (z, x, y)
        if IDXT[k] == 0:
            im = cv2.imread(path(z, x, y) + '.jpg', cv2.IMREAD_UNCHANGED); return im, np.full((TS, TS), 255, np.uint8)
        im = cv2.imread(path(z, x, y) + '.webp', cv2.IMREAD_UNCHANGED)
        return (im[:, :, 0] if NCH == 1 else im[:, :, :3]), im[:, :, 3]
    for z in range(NZ - 1, -1, -1):
        kids = [tuple(map(int, k.split('/')[1:])) for k in list(IDXT) if k.startswith('%d/' % (z + 1))]
        for px, py in sorted({(x // 2, y // 2) for x, y in kids}):
            g = np.zeros((2 * TS, 2 * TS, NCH), np.uint8); a = np.zeros((2 * TS, 2 * TS), np.uint8)
            for dx in (0, 1):
                for dy in (0, 1):
                    if '%d/%d/%d' % (z + 1, 2 * px + dx, 2 * py + dy) in IDXT:
                        im, al = read(z + 1, 2 * px + dx, 2 * py + dy)
                        g[dy * TS:(dy + 1) * TS, dx * TS:(dx + 1) * TS] = im.reshape(TS, TS, NCH); a[dy * TS:(dy + 1) * TS, dx * TS:(dx + 1) * TS] = al
            m = (a > 0).astype(np.float32)
            gf = cv2.resize(g.astype(np.float32) * m[:, :, None], (TS, TS), interpolation=cv2.INTER_AREA).reshape(TS, TS, NCH)
            af = cv2.resize(m, (TS, TS), interpolation=cv2.INTER_AREA); cov = af > 0.5
            if not cov.any():
                continue
            img = np.zeros((TS, TS, NCH), np.uint8); img[cov] = np.clip(gf[cov] / af[cov][:, None] + 0.5, 1, 255)
            IDXT['%d/%d/%d' % (z, px, py)] = save(z, px, py, img[:, :, 0] if NCH == 1 else img, cov)
    json.dump(IDXT, open(OUT + '/index.json', 'w'), separators=(',', ':'))
    print('tuiles', len(IDXT))
