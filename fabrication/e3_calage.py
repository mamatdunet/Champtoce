# Étape 3 : bloc affine, caméras, compensation par faisceaux, puis calage sur l'orthophoto
# de référence de la même époque (comparaison des contours bloc par bloc), en trois passes.
#   python3 e3_calage.py 1976
import os, sys
os.environ.setdefault('MISSION', sys.argv[1])
from bloc import *
from scipy.spatial import cKDTree

REF = np.load(os.path.join(MD, 'ref.npy')); _REFS = {}


def filt(m, minscore=0.25, ratio=1.2, k=8, tol=6.0):
    g = m[(m[:, 4] > minscore) & (m[:, 4] > ratio * m[:, 5])]
    for _ in range(3):
        if len(g) < k + 2:
            return g[:0]
        d, ii = cKDTree(g[:, :2]).query(g[:, :2], k=k + 1)
        g = g[np.linalg.norm(g[:, 2:4] - np.median(g[ii[:, 1:], 2:4], axis=1), axis=1) < tol]
    return g


def ref_crop(mn, mx, shape):
    """La référence sur la boîte (mn, mx), rééchantillonnée à la taille shape (zéro hors référence)."""
    H, W = REF.shape; h, w = shape; res = (mx[0] - mn[0]) / w
    cx = (mn[0] - RX0) / RR + (np.arange(w) + 0.5) * res / RR - 0.5; cy = (RY1 - mx[1]) / RR + (np.arange(h) + 0.5) * res / RR - 0.5
    mx_, my_ = np.meshgrid(cx.astype(np.float32), cy.astype(np.float32))
    interp = cv2.INTER_AREA if res > RR else cv2.INTER_LINEAR
    if res > RR * 1.5:
        f = RR / res
        if f not in _REFS:
            _REFS[f] = cv2.resize(REF, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        return cv2.remap(_REFS[f], np.float32(mx_ * f + (f - 1) * 0.5), np.float32(my_ * f + (f - 1) * 0.5), cv2.INTER_LINEAR, borderValue=0)
    return cv2.remap(REF, mx_, my_, cv2.INTER_LINEAR, borderValue=0)


_FULL = {}


def full(n):
    if n not in _FULL:
        _FULL.clear(); _FULL[n] = gris(scan(M, n, C['couleur']))
    return _FULL[n]


def collect(cams, res, Sr, Tt, step, minscore=0.3, use_full=False, tol=6.0):
    gcps = []; stats = []
    for i, n in enumerate(NAMES):
        f = footprint(n, cams[i])
        mn = np.maximum(np.floor(f.min(0) / 10) * 10, [RX0, RY0]); mx = np.minimum(np.ceil(f.max(0) / 10) * 10, [RX1, RY1])
        if (mx - mn).min() < 2 * (Tt + Sr) * res + 50:
            stats.append((n, -1)); continue
        if use_full:
            o, valid, nd = ortho(n, cams[i], (mn[0], mn[1], mx[0], mx[1]), res, img=full(n), scale=1.0)
        else:
            o, valid, nd = ortho(n, cams[i], (mn[0], mn[1], mx[0], mx[1]), res)
        rc = ref_crop(mn, mx, o.shape)
        v = (valid & (cv2.erode((rc > 0).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0)).astype(np.float32)
        m = blockmatch(o, rc, v, step, Tt, Sr)
        if len(m) == 0:
            stats.append((n, 0)); continue
        m = m[(np.abs(m[:, 2]) < Sr - 2) & (np.abs(m[:, 3]) < Sr - 2)]
        g = filt(m, minscore=minscore, tol=tol)
        for x, y, dx, dy, s, s2 in g:
            GX = mn[0] + (x + 0.5) * res; GY = mx[1] - (y + 0.5) * res
            px = project(cams[i][None], np.array([[GX - ORG[0], GY - ORG[1], float(demz(GX, GY))]]))[0]
            TX = GX + dx * res; TY = GY - dy * res
            gcps.append((n, px, np.array([TX, TY, float(demz(TX, TY))]), dx * res, -dy * res))
        stats.append((n, len(g)))
    d = np.array([[g[3], g[4]] for g in gcps]) if gcps else np.zeros((1, 2))
    print(' appuis par cliché', stats, flush=True)
    print(' appuis', len(gcps), 'décalage médian (m)', np.round(np.median(d, 0), 2), 'p90', round(float(np.percentile(np.linalg.norm(d, axis=1), 90)), 2), flush=True)
    return gcps


def recalage_global(sol):
    """Rotation, échelle et translation d'ensemble du bloc, cherchées contre la référence (contours à 8 puis 4 m)."""
    cams = np.array([cam_depuis_sol(n, sol[IDX[n]]) for n in NAMES])
    best = None
    for res, angs, scs, srch in ((8.0, np.arange(-40, 41, 1.0), np.arange(0.92, 1.081, 0.02), None), (4.0, None, None, 12)):
        D_ = apercu(cams, None, res).astype(np.float32); Rf = cv2.resize(REF, D_.shape[::-1], interpolation=cv2.INTER_AREA)
        fd = feat(D_); fr = feat(Rf); h, w = fd.shape; c = (w / 2, h / 2); m = int(min(h, w) * 0.22)
        if best is not None:
            a0, s0 = best[1], best[2]; angs = np.arange(a0 - 1.5, a0 + 1.51, 0.25); scs = np.arange(s0 - 0.02, s0 + 0.021, 0.005)
        best = None
        for a in angs:
            for sc in scs:
                Mx = cv2.getRotationMatrix2D(c, a, sc); wd = cv2.warpAffine(fd, Mx, (w, h)); wm = cv2.warpAffine((D_ > 0).astype(np.float32), Mx, (w, h))
                t = wd[m:h - m, m:w - m]
                if wm[m:h - m, m:w - m].mean() < 0.9:
                    continue
                r = cv2.matchTemplate(fr, t, cv2.TM_CCOEFF_NORMED); _, mx_, _, loc = cv2.minMaxLoc(r)
                if best is None or mx_ > best[0]:
                    best = (mx_, a, sc, loc[0] - m, loc[1] - m, Mx, res)
        print(' recalage global à %g m : angle %.2f°, échelle %.3f, décalage %d, %d px, score %.3f' % (res, best[1], best[2], best[3], best[4], best[0]), flush=True)
    sc_, a_, sc2, tx, ty, Mx, res = best
    Mp = np.vstack([Mx, [0, 0, 1]]); Mp[0, 2] += tx; Mp[1, 2] += ty
    P = np.array([[res, 0, RX0 + 0.5 * res], [0, -res, RY1 - 0.5 * res], [0, 0, 1]])
    H = P @ Mp @ np.linalg.inv(P)
    new = sol.copy()
    for i in range(NC):
        A3 = np.vstack([sol[i], [0, 0, 1]]); A3[:2, 2] += ORG[:2]
        B3 = H @ A3; B3[:2, 2] -= ORG[:2]; new[i] = B3[:2]
    return new


def apercu(cams, nom, res=2.0):
    """Mosaïque grossière (plus proche du centre) sur la zone, pour contrôle visuel."""
    W = int((RX1 - RX0) / res); H = int((RY1 - RY0) / res); acc = np.zeros((H, W), np.uint8); best = np.full((H, W), 1e9, np.float32)
    for i, n in enumerate(NAMES):
        o, valid, nd = ortho(n, cams[i], (RX0, RY0, RX1, RY1), res)
        upd = valid & (nd < best); acc[upd] = o[upd]; best[upd] = nd[upd]
    if nom:
        rf = cv2.resize(REF, (W, H), interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(MD, nom), np.concatenate([acc, rf], 1))
    return acc


if __name__ == '__main__':
    # 1. orientation des emprises WFS : quel sommet correspond à quel coin du cliché
    best = None
    for k in range(4):
        rot = np.full(NC, k); sol, e, emp = bloc_affine(rot, verbose=False)
        print('quart de tour', k, 'liaisons %.1f m' % e, 'emprise %.0f m' % np.median(emp))
        if best is None or e + np.median(emp) * 0.01 < best[0]:
            best = (e + np.median(emp) * 0.01, rot)
    rot = best[1]
    for it in range(2):
        for i in range(NC):
            cur = bloc_affine(rot, verbose=False)
            for k in range(4):
                if k == rot[i]:
                    continue
                r2 = rot.copy(); r2[i] = k; s2 = bloc_affine(r2, verbose=False)
                if s2[1] + 0.01 * np.median(s2[2]) < cur[1] + 0.01 * np.median(cur[2]) - 0.05:
                    rot = r2; cur = s2; print(' cliché', NAMES[i], 'tourné de', k, flush=True)
    sol, e, emp = bloc_affine(rot)
    print('rotations', rot.tolist(), 'écart aux emprises WFS (m)', np.round(emp).astype(int).tolist())
    print('échelle m/px', np.round(np.sqrt(np.abs(np.linalg.det(sol[:, :, :2]))), 3).tolist())
    if C.get('recalage_global'):
        sol = recalage_global(sol)
    # caméras déduites du bloc affine ; pas de compensation libre ici : sans appuis, rien n'empêcherait le bloc de tourner
    cams = np.array([cam_depuis_sol(n, sol[IDX[n]]) for n in NAMES])
    print('hauteurs de vol', np.round(cams[:, 5] - 30).astype(int).tolist())
    apercu(cams, 'apercu0.jpg')
    gsd = float(np.median(cams[:, 5])) / FPX
    print('pixel sol des scans ~ %.2f m' % gsd, flush=True)
    # 2. calage : trois passes, de plus en plus fines
    passes = [dict(res=2.0, Sr=80, Tt=60, step=40, tol=8.0), dict(res=1.0, Sr=24, Tt=80, step=60, tol=4.0),
              dict(res=max(0.5, gsd * 1.5), Sr=12, Tt=100, step=80, tol=3.0, use_full=True)]
    for k, ps in enumerate(passes):
        G = collect(cams, **ps)
        cnt = np.bincount([IDX[g[0]] for g in G], minlength=NC)
        zw_ = np.where(cnt >= 15, 0.02, 2.0)
        out = run(cams, gcps=[(a, b, c) for a, b, c, _, _ in G], zprior=cams[:, 5], zpw=zw_, stages=((20., 25), (3., 40)), gcp_w=0.3, gcp_hub=20.)
        cams = out['cams']
        print(' passe', k, 'écart appuis (m): médiane %.2f p90 %.2f' % (np.median(out['gcp_err']) * gsd, np.percentile(out['gcp_err'], 90) * gsd))
        print(' hauteurs', np.round(cams[:, 5] - 30).astype(int).tolist(), flush=True)
    out['cnt'] = cnt; out['gcps'] = G; out['gsd'] = gsd; out['rot'] = rot
    pickle.dump(out, open(os.path.join(MD, 'ba.pkl'), 'wb'))
    apercu(cams, 'apercu1.jpg')
    print('fini')
