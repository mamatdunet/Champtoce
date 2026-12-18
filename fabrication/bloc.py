# Le bloc d'une mission : géométrie des clichés, compensation par faisceaux, redressement.
# Adapté de la chaîne de La Ferrière (mission 1985), rendu indépendant de la mission.
import sys, pickle, time
from scipy.sparse import coo_matrix, csr_matrix, diags, bsr_matrix
from scipy.optimize._numdiff import approx_derivative, group_columns
from commun import *

M = os.environ.get('MISSION') or sys.argv[1]
C = CFG['missions'][M]; S = C['s']; MD = mdir(M)
CL = {int(k): v for k, v in json.load(open(os.path.join(MD, 'cliches.json'))).items()}
T = pickle.load(open(os.path.join(MD, 'ties.pkl'), 'rb'))
NAMES = sorted(T['pts']); IDX = {n: i for i, n in enumerate(NAMES)}; NC = len(NAMES)
FR = {n: np.array(T['fr'][n], float) for n in NAMES}
if C.get('cadre_median'):
    # cadres mal détectés (repères noirs dans la photo) : le même cadre pour tous les clichés
    _m = np.median(np.array(list(FR.values())), 0); FR = {n: _m.copy() for n in NAMES}; T['fr'] = {n: _m.tolist() for n in NAMES}
CEN = {n: np.array([(FR[n][0] + FR[n][1]) / 2, (FR[n][2] + FR[n][3]) / 2]) for n in NAMES}
HW = {n: (FR[n][1] - FR[n][0]) / 2 for n in NAMES}; HH = {n: (FR[n][3] - FR[n][2]) / 2 for n in NAMES}
PTS = {n: T['pts'][n] - CEN[n] for n in NAMES}
LARG = float(np.median([2 * max(HW[n], HH[n]) for n in NAMES]))
FPX = C['focale'] / C['format'] * LARG
ORG = np.array([(ZX0 + ZX1) / 2, (ZY0 + ZY1) / 2, 0.])
K = np.array([[FPX, 0, 0], [0, FPX, 0], [0, 0, 1.]])
cv2.setNumThreads(1)


def coins(n):
    return np.array([[-HW[n], -HH[n]], [HW[n], -HH[n]], [HW[n], HH[n]], [-HW[n], HH[n]]])


def coins_sol(n, k):
    """Sommets 6,0,2,4 de l'emprise WFS (coins), décalés de k quarts de tour."""
    c = np.array(CL[n]['c'])[[6, 0, 2, 4]]
    return np.roll(c, k, axis=0) - ORG[:2]


def bloc_affine(rot, ws=1.0, iters=8, hub=6.0, verbose=True):
    """Une transformation affine par cliché (px centrés -> sol), ajustée sur les liaisons, retenue par les emprises WFS."""
    rows = [(IDX[a], PTS[a][ia], IDX[b], PTS[b][ib]) for (a, b), (ia, ib) in T['pairs'].items()]
    I = np.concatenate([np.full(len(r[1]), r[0]) for r in rows]); J = np.concatenate([np.full(len(r[1]), r[2]) for r in rows])
    P = np.concatenate([r[1] for r in rows]) / 1000.; Q = np.concatenate([r[3] for r in rows]) / 1000.; n = len(I); w = np.ones(n)
    for it in range(iters):
        sols = []
        for d in range(2):
            r = np.r_[np.repeat(np.arange(n), 3), np.repeat(np.arange(n), 3)]
            c = np.r_[(I[:, None] * 3 + np.arange(3)).ravel(), (J[:, None] * 3 + np.arange(3)).ravel()]
            v = np.r_[(np.c_[P, np.ones(n)] * w[:, None]).ravel(), (-np.c_[Q, np.ones(n)] * w[:, None]).ravel()]
            pr = []; pc = []; pv = []; prhs = []; k = n
            for nm in NAMES:
                i = IDX[nm]; dst = coins_sol(nm, rot[i]); cn = coins(nm)
                for q in range(4):
                    pr += [k] * 3; pc += [i * 3, i * 3 + 1, i * 3 + 2]; pv += [cn[q, 0] / 1000 * ws, cn[q, 1] / 1000 * ws, ws]; prhs.append(dst[q, d] * ws); k += 1
            rhs = np.r_[np.zeros(n), prhs]
            A = coo_matrix((np.r_[v, pv], (np.r_[r, pr], np.r_[c, pc])), shape=(k, NC * 3)).tocsr()
            sols.append(np.linalg.solve((A.T @ A).toarray() + 1e-9 * np.eye(NC * 3), A.T @ rhs).reshape(NC, 3))
        sol = np.stack(sols, 1)
        gp = np.einsum('nij,nj->ni', sol[I], np.c_[P, np.ones(n)]); gq = np.einsum('nij,nj->ni', sol[J], np.c_[Q, np.ones(n)])
        e = np.linalg.norm(gp - gq, axis=1); w = np.where(e > hub, np.sqrt(hub / e), 1.0)
    if verbose:
        print(' affine: écart médian %.2f m, p90 %.2f m' % (np.median(e), np.percentile(e, 90)), flush=True)
    sol[:, :, :2] /= 1000
    # écart à l'emprise par cliché
    emp = np.array([np.median(np.linalg.norm(coins(nm) @ sol[IDX[nm]][:, :2].T + sol[IDX[nm]][:, 2] - coins_sol(nm, rot[IDX[nm]]), axis=1)) for nm in NAMES])
    return sol, float(np.median(e)), emp


def cam_depuis_sol(n, A):
    g = np.stack(np.meshgrid(np.linspace(-HW[n], HW[n], 5), np.linspace(-HH[n], HH[n], 5)), -1).reshape(-1, 2)
    gr = g @ A[:, :2].T + A[:, 2] + ORG[:2]
    z = np.full(len(gr), float(demz(gr[:, 0], gr[:, 1]).mean()))
    ok, rv, tv = cv2.solvePnP(np.c_[gr - ORG[:2], z], g.copy(), K, None, flags=cv2.SOLVEPNP_ITERATIVE)
    Rm = cv2.Rodrigues(rv)[0]; Cc = -Rm.T @ tv.ravel(); assert Cc[2] > 300, Cc
    return np.r_[rv.ravel(), Cc]


def project(cam, X):
    th = np.linalg.norm(cam[:, :3], axis=1, keepdims=True) + 1e-12; k = cam[:, :3] / th; d = X - cam[:, 3:6]; c = np.cos(th); s = np.sin(th)
    xr = d * c + np.cross(k, d) * s + k * (np.sum(k * d, 1, keepdims=True)) * (1 - c)
    return np.c_[FPX * xr[:, 0] / xr[:, 2], FPX * xr[:, 1] / xr[:, 2]]


def ground(cam, uv, it=4):
    Rm = cv2.Rodrigues(cam[:3])[0]; ray = (np.c_[uv / FPX, np.ones(len(uv))]) @ Rm; z = np.full(len(uv), 30.0)
    for _ in range(it):
        s = (z - cam[5]) / ray[:, 2]; P = cam[3:5] + s[:, None] * ray[:, :2] + ORG[:2]; z = demz(P[:, 0], P[:, 1])
    return P


def footprint(n, cam):
    return ground(cam, coins(n))


def build_tracks(maxper=150, seed=0):
    rng = np.random.default_rng(seed); par = {}
    def find(x):
        while par.setdefault(x, x) != x:
            par[x] = par[par[x]]; x = par[x]
        return x
    for (a, b), (ia, ib) in T['pairs'].items():
        sel = rng.permutation(len(ia))[:maxper]
        for i, j in zip(ia[sel], ib[sel]):
            par[find((a, int(i)))] = find((b, int(j)))
    tr = {}
    for x in list(par):
        tr.setdefault(find(x), []).append(x)
    return [t for t in tr.values() if len(set(x[0] for x in t)) == len(t) and len(t) >= 2]


def run(cam0, gcps=None, zprior=None, zpw=0.5, gcp_w=0.3, gcp_hub=30.0, zw=0.3, huber=3.0, stages=None, verbose=1):
    """Compensation par faisceaux (Levenberg-Marquardt, complément de Schur)."""
    t0 = time.time()
    cams = cam0.copy(); tracks = build_tracks(); ci = []; pi = []; uv = []
    for t, tr in enumerate(tracks):
        for (n, k) in tr:
            ci.append(IDX[n]); pi.append(t); uv.append(PTS[n][k])
    ci = np.array(ci); pi = np.array(pi); uv = np.array(uv, float); nt = len(tracks); nc = NC
    X = np.zeros((nt, 3)); cnt = np.zeros(nt)
    for c in range(nc):
        m = ci == c
        if m.any():
            g = ground(cams[c], uv[m]); X[pi[m], :2] += g - ORG[:2]; cnt[pi[m]] += 1
    X[:, :2] /= cnt[:, None]; X[:, 2] = demz(X[:, 0] + ORG[0], X[:, 1] + ORG[1])
    ng = 0
    if gcps:
        g_ci = np.array([IDX[g[0]] for g in gcps]); g_uv = np.array([g[1] for g in gcps], float); g_X = np.array([g[2] for g in gcps], float) - ORG; ng = len(gcps)
    zp = cams[:, 5].copy() if zprior is None else zprior
    zpw = np.broadcast_to(np.asarray(zpw, float), (nc,))
    def fun(p):
        cm = p[:nc * 6].reshape(nc, 6); Xp = p[nc * 6:].reshape(nt, 3)
        r = [(project(cm[ci], Xp[pi]) - uv).ravel()]
        if ng:
            r.append(((project(cm[g_ci], g_X) - g_uv) * gcp_w).ravel())
        r.append((cm[:, 5] - zp) * zpw)
        r.append((Xp[:, 2] - demz(Xp[:, 0] + ORG[0], Xp[:, 1] + ORG[1])) * zw)
        return np.concatenate(r)
    nti = len(ci) * 2; m = nti + ng * 2 + nc + nt
    o = np.arange(len(ci)); rr = []; cc = []
    for s in range(6):
        rr += [2 * o, 2 * o + 1]; cc += [ci * 6 + s, ci * 6 + s]
    for s in range(3):
        rr += [2 * o, 2 * o + 1]; cc += [nc * 6 + pi * 3 + s] * 2
    if ng:
        o = np.arange(ng)
        for s in range(6):
            rr += [nti + 2 * o, nti + 2 * o + 1]; cc += [g_ci * 6 + s] * 2
    rr.append(nti + ng * 2 + np.arange(nc)); cc.append(np.arange(nc) * 6 + 5)
    o = np.arange(nt)
    for s in range(3):
        rr.append(nti + ng * 2 + nc + o); cc.append(nc * 6 + o * 3 + s)
    rr = np.concatenate(rr); cc = np.concatenate(cc)
    As = csr_matrix((np.ones(len(rr), int), (rr, cc)), shape=(m, nc * 6 + nt * 3)); groups = group_columns(As)
    def wts(r, fs):
        w = np.ones_like(r); e = np.abs(r[:nti]); w[:nti] = np.where(e > fs, np.sqrt(fs / np.maximum(e, 1e-9)), 1.0)
        if ng:
            fg = gcp_hub * gcp_w; e = np.abs(r[nti:nti + 2 * ng]); w[nti:nti + 2 * ng] = np.where(e > fg, np.sqrt(fg / np.maximum(e, 1e-9)), 1.0)
        fz = 5.0 * zw; e = np.abs(r[-nt:]); w[-nt:] = np.where(e > fz, np.sqrt(fz / np.maximum(e, 1e-9)), 1.0)
        return w
    p = np.r_[cams.ravel(), X.ravel()]; lam = 1e-3
    r = fun(p); e_ = np.linalg.norm(r[:nti].reshape(-1, 2), axis=1)
    if verbose:
        print(' traces', nt, 'obs', len(ci), 'appuis', ng, 'départ: médiane', round(float(np.median(e_)), 1), 'p90', round(float(np.percentile(e_, 90)), 1), flush=True)
    for fs, nit in (stages or ((300., 25), (40., 25), (huber, 50))):
        r = fun(p); w = wts(r, fs); cost = np.sum((w * r) ** 2)
        for it in range(nit):
            J = csr_matrix(approx_derivative(fun, p, rel_step=1e-6, f0=r, sparsity=(As, groups)))
            Jw = (diags(w) @ J).tocsc(); Jc = Jw[:, :nc * 6]; Jp = Jw[:, nc * 6:]; rw = w * r
            gc = Jc.T @ rw; gp = Jp.T @ rw; Hcc = (Jc.T @ Jc).toarray(); Hcp = (Jc.T @ Jp).tocsr(); Hpp = (Jp.T @ Jp).tocsr()
            B = np.zeros((nt, 3, 3))
            for i_ in range(3):
                for j_ in range(3):
                    B[:, i_, j_] = np.asarray(Hpp[np.arange(nt) * 3 + i_, np.arange(nt) * 3 + j_]).ravel()
            ok_ = False
            for _ in range(8):
                Bl = B.copy(); ii = np.arange(3); Bl[:, ii, ii] = Bl[:, ii, ii] * (1 + lam) + 1e-9
                Bis = bsr_matrix((np.linalg.inv(Bl), np.arange(nt), np.arange(nt + 1)), shape=(nt * 3, nt * 3)).tocsr()
                T_ = Hcp @ Bis; Sm = Hcc + np.diag(lam * Hcc.diagonal() + 1e-9) - (T_ @ Hcp.T).toarray()
                dc = np.linalg.solve(Sm, -gc + T_ @ gp); dp = Bis @ (-gp - Hcp.T @ dc)
                pn = p + np.r_[dc, dp]; rn = fun(pn); cn = np.sum((w * rn) ** 2)
                if np.isfinite(cn) and cn < cost:
                    lam = max(lam / 5, 1e-7); ok_ = True; break
                lam *= 8
            if not ok_:
                break
            dec = (cost - cn) / cost; p = pn; r = rn; w = wts(r, fs); cost = np.sum((w * r) ** 2)
            if dec < 1e-5:
                break
        e_ = np.linalg.norm(r[:nti].reshape(-1, 2), axis=1)
        if verbose:
            print(' étape', fs, 'it', it, 'médiane', round(float(np.median(e_)), 2), 'p90', round(float(np.percentile(e_, 90)), 2), round(time.time() - t0), 's', flush=True)
    cm = p[:nc * 6].reshape(nc, 6); Xp = p[nc * 6:].reshape(nt, 3)
    eg = np.linalg.norm(r[nti:nti + 2 * ng].reshape(-1, 2), axis=1) / gcp_w if ng else None
    if ng and verbose:
        print(' appuis px: médiane', round(float(np.median(eg)), 1), 'p90', round(float(np.percentile(eg, 90)), 1), flush=True)
    return dict(cams=cm, X=Xp + ORG, ci=ci, pi=pi, uv=uv, tie_err=e_, gcp_err=eg)


def small(n):
    return cv2.imread(os.path.join(MD, 'small', '%d.png' % n), 0)


def ortho(n, cam, bbox, res, img=None, scale=None, interp=cv2.INTER_LINEAR, margin=None):
    """Redresse le cliché n sur bbox (L93) à la résolution res. Renvoie image, masque valide, distance au centre (px)."""
    scale = 1 / S if scale is None else scale; margin = 60 * S if margin is None else margin
    x0, y0, x1, y1 = bbox; Wd = int(round((x1 - x0) / res)); Hd = int(round((y1 - y0) / res)); step = 8; gw = Wd // step + 2; gh = Hd // step + 2
    GX, GY = np.meshgrid(x0 + (np.arange(gw) * step + 0.5) * res, y1 - (np.arange(gh) * step + 0.5) * res); Zg = demz(GX.ravel(), GY.ravel())
    uv = project(np.tile(cam, (GX.size, 1)), np.c_[GX.ravel() - ORG[0], GY.ravel() - ORG[1], Zg]).reshape(gh, gw, 2).astype(np.float32)
    Mx = np.float32([[step, 0, 0], [0, step, 0]])
    mx = cv2.warpAffine(uv[:, :, 0], Mx, (Wd, Hd), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    my = cv2.warpAffine(uv[:, :, 1], Mx, (Wd, Hd), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    valid = (np.abs(mx) < HW[n] - margin) & (np.abs(my) < HH[n] - margin); nd = np.hypot(mx, my)
    if img is None:
        img = small(n)
    o = cv2.remap(img, ((mx + CEN[n][0]) * scale + (scale - 1) * 0.5).astype(np.float32), ((my + CEN[n][1]) * scale + (scale - 1) * 0.5).astype(np.float32), interp, borderMode=cv2.BORDER_CONSTANT)
    return o, valid, nd


def feat(im):
    im = cv2.GaussianBlur(im.astype(np.float32), (0, 0), 1.5); gx = cv2.Sobel(im, cv2.CV_32F, 1, 0); gy = cv2.Sobel(im, cv2.CV_32F, 0, 1)
    g = np.sqrt(gx * gx + gy * gy)
    return np.clip(g / (cv2.GaussianBlur(g, (0, 0), 40) + 5.0), 0, 4)


def blockmatch(dr, rf, valid, step, Tt, Sr):
    """Compare les contours de dr et rf par blocs ; renvoie (x, y, dx, dy, score, 2e pic)."""
    fd = feat(dr); fr = feat(rf); H, Wd = dr.shape; out = []
    for y in range(Tt + Sr, H - Tt - Sr, step):
        for x in range(Tt + Sr, Wd - Tt - Sr, step):
            if valid[y - Tt:y + Tt, x - Tt:x + Tt].mean() < 0.98:
                continue
            t = fd[y - Tt:y + Tt, x - Tt:x + Tt]
            if t.std() < 0.15:
                continue
            r = cv2.matchTemplate(fr[y - Tt - Sr:y + Tt + Sr, x - Tt - Sr:x + Tt + Sr], t, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(r)
            r2 = r.copy(); cv2.circle(r2, loc, 12, -1, -1); lx, ly = loc; dx = dy = 0.0
            if 0 < lx < r.shape[1] - 1 and 0 < ly < r.shape[0] - 1:
                a, b, c = r[ly, lx - 1], r[ly, lx], r[ly, lx + 1]; dx = 0.5 * (a - c) / (a - 2 * b + c + 1e-9)
                a, b, c = r[ly - 1, lx], r[ly, lx], r[ly + 1, lx]; dy = 0.5 * (a - c) / (a - 2 * b + c + 1e-9)
            out.append((x, y, lx + dx - Sr, ly + dy - Sr, mx, r2.max()))
    return np.array(out)
