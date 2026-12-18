# Étape 4 : vignettage (par sens de vol) et gain de chaque cliché, canal par canal pour la couleur.
#   python3 e4_radio.py 1976
import os, sys
os.environ.setdefault('MISSION', sys.argv[1])
from bloc import *

B = pickle.load(open(os.path.join(MD, 'ba.pkl'), 'rb')); cams = B['cams']
NCH = 3 if C['couleur'] else 1


def cap(c):
    Rm = cv2.Rodrigues(c[:3])[0]
    return np.degrees(np.arctan2(Rm[0, 1], Rm[0, 0]))


hd = np.array([cap(c) for c in cams]); d = np.abs(hd - hd[0]) % 360
grp = ((d > 90) & (d < 270)).astype(int)
print('sens de vol', grp.tolist())
SZ = 256


def tiny(n):
    im = scan(M, n, C['couleur']); c = CEN[n]
    x0, x1 = int(c[0] - HW[n]), int(c[0] + HW[n]); y0, y1 = int(c[1] - HH[n]), int(c[1] + HH[n])
    t = cv2.resize(im[max(y0, 0):y1, max(x0, 0):x1], (SZ, SZ), interpolation=cv2.INTER_AREA).astype(np.float32)
    return t.reshape(SZ, SZ, -1)


TI = {n: tiny(n) for n in NAMES}
yy, xx = np.mgrid[0:SZ, 0:SZ]; fx = (xx - SZ / 2 + 0.5) / (SZ / 2); fy = (yy - SZ / 2 + 0.5) / (SZ / 2); r2 = fx * fx + fy * fy
BAS = np.stack([np.ones_like(fx), fx, fy, fx * fx, fx * fy, fy * fy, r2 * r2], -1)
msk = (np.abs(fx) < 0.92) & (np.abs(fy) < 0.92)
ff = []
for g in (0, 1):
    L = [TI[n].mean(2) for i, n in enumerate(NAMES) if grp[i] == g]
    if not L:
        ff.append([1, 0, 0, 0, 0, 0, 0]); continue
    med = np.median(np.stack([l / np.median(l[msk]) for l in L]), 0)
    co = np.linalg.lstsq(BAS[msk], med[msk], rcond=None)[0]; co /= co[0]; ff.append(co.tolist())
    print('groupe', g, len(L), 'bords/centre', round(float((BAS @ co)[msk].min()), 2), round(float((BAS @ co)[msk].max()), 2))


def flat(n, u, v):
    co = np.array(ff[grp[IDX[n]]]); a = u / HW[n]; b = v / HH[n]; r = a * a + b * b
    return co[0] + co[1] * a + co[2] * b + co[3] * a * a + co[4] * a * b + co[5] * b * b + co[6] * r * r


def val(n, uv, ch):
    t = cv2.blur(TI[n][:, :, ch], (3, 3))
    x = np.clip((uv[:, 0] / HW[n] + 1) * SZ / 2, 0, SZ - 1).astype(int); y = np.clip((uv[:, 1] / HH[n] + 1) * SZ / 2, 0, SZ - 1).astype(int)
    return t[y, x] / flat(n, uv[:, 0], uv[:, 1])


gains = []
for ch in range(NCH):
    rows = []; rhs = []
    for (a, b), (ia, ib) in T['pairs'].items():
        va = val(a, PTS[a][ia], ch); vb = val(b, PTS[b][ib], ch); ok = (va > 15) & (vb > 15) & (va < 240) & (vb < 240)
        if ok.sum() < 30:
            continue
        r = np.zeros(NC); r[IDX[a]] = 1; r[IDX[b]] = -1; rows.append(r); rhs.append(-np.median(np.log(va[ok] / vb[ok])))
    A = np.array(rows + [np.ones(NC) * 0.1]); bb = np.array(rhs + [0])
    gains.append(np.exp(np.linalg.lstsq(A, bb, rcond=None)[0]).tolist())
    print('gains canal', ch, np.round(gains[-1], 2).tolist())
pickle.dump(dict(ff=ff, grp=grp.tolist(), gain=gains), open(os.path.join(MD, 'radio.pkl'), 'wb'))
