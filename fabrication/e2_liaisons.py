# Étape 2 : points de liaison entre clichés qui se recouvrent (SIFT sur des versions réduites).
#   python3 e2_liaisons.py 1976
import sys, pickle
from multiprocessing import Pool
from commun import *

M = sys.argv[1]; C = CFG['missions'][M]; S = C['s']; MD = mdir(M)
CL = {int(k): v for k, v in json.load(open(os.path.join(MD, 'cliches.json'))).items()}
cv2.setNumThreads(1)


def reduit(n):
    f = os.path.join(MD, 'small', '%d.png' % n)
    if not os.path.exists(f):
        os.makedirs(os.path.join(MD, 'small'), exist_ok=True)
        im = gris(scan(M, n, C['couleur']))
        cv2.imwrite(f, cv2.resize(im, None, fx=1 / S, fy=1 / S, interpolation=cv2.INTER_AREA))
    return cv2.imread(f, 0)


def cadre(im):
    """Cadre de la photo dans l'image réduite : (x0, x1, y0, y1). On cherche la zone claire entourée de noir."""
    h, w = im.shape; b = cv2.blur(im, (9, 9))
    col = np.percentile(b[h // 4:3 * h // 4], 70, axis=0); row = np.percentile(b[:, w // 4:3 * w // 4], 70, axis=1)
    def bords(v):
        s = np.median(v[len(v) // 4:3 * len(v) // 4]); ok = np.where(v > 0.45 * s)[0]
        return ok[0], ok[-1]
    return (*bords(col), *bords(row))


def feat(n):
    im = reduit(n); x0, x1, y0, y1 = cadre(im); m = np.zeros_like(im); mg = 30
    m[y0 + mg:y1 - mg, x0 + mg:x1 - mg] = 255
    cl = cv2.createCLAHE(2.0, (8, 8)).apply(im)
    k, d = cv2.SIFT_create(nfeatures=30000, contrastThreshold=0.015).detectAndCompute(cl, m)
    return n, np.float32([p.pt for p in k]) * S, d, [x0 * S, x1 * S, y0 * S, y1 * S]


def recouvrement(a, b):
    A = cv2.convexHull(np.float32(CL[a]['c']) - np.float32([408000, 6707000])); B = cv2.convexHull(np.float32(CL[b]['c']) - np.float32([408000, 6707000]))
    r, _ = cv2.intersectConvexConvex(A, B)
    return r / min(cv2.contourArea(A), cv2.contourArea(B))


F = {}


def apparier(ab):
    a, b = ab; fl = cv2.FlannBasedMatcher(dict(algorithm=1, trees=6), dict(checks=64))
    mm = [x for x, y in fl.knnMatch(F[a][1], F[b][1], k=2) if x.distance < 0.75 * y.distance]
    if len(mm) < 30:
        return ab, None
    ia = np.array([x.queryIdx for x in mm]); ib = np.array([x.trainIdx for x in mm])
    Fm, ok = cv2.findFundamentalMat(F[a][0][ia], F[b][0][ib], cv2.USAC_MAGSAC, 1.5 * S, 0.999, 20000)
    if ok is None:
        return ab, None
    ok = ok.ravel() > 0
    return ab, (ia[ok], ib[ok])


if __name__ == '__main__':
    ns = sorted(n for n in CL if os.path.exists(os.path.join(MD, 'src', '%d.tif' % n)))
    with Pool(4) as p:
        for n, pt, d, fr in p.imap_unordered(feat, ns):
            F[n] = (pt, d, fr); print(n, len(pt), 'cadre', [int(v) for v in fr], flush=True)
    pairs = [(a, b) for i, a in enumerate(ns) for b in ns[i + 1:] if recouvrement(a, b) > 0.06]
    print('paires', len(pairs), flush=True)
    T = dict(pts={n: F[n][0] for n in ns}, fr={n: F[n][2] for n in ns}, pairs={})
    with Pool(4) as p:
        for ab, r in p.imap_unordered(apparier, pairs):
            if r is not None and len(r[0]) >= 25:
                T['pairs'][ab] = r
            print(ab, None if r is None else len(r[0]), flush=True)
    pickle.dump(T, open(os.path.join(MD, 'ties.pkl'), 'wb'))
    print('ok', len(T['pairs']), 'paires', sum(len(v[0]) for v in T['pairs'].values()), 'points')
