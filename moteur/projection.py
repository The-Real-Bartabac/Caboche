"""Projette une photo sur une tete GNM : peau, yeux, bouche, export GLB et apercu."""
import json
import struct
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage, sparse
from scipy.sparse.linalg import splu

PEAU = [1, 10, 14, 7, 8]  # peau, nez, cou, oreilles
GARDE = PEAU + [2, 3, 4, 5, 11, 12, 13]  # + sourcils, yeux, bouche, levres


def raster(xy, z, tris, w, h, profondeur=True):
    """Triangle et coordonnees barycentriques de chaque pixel. z petit = devant."""
    ident = np.full((h, w), -1, np.int32)
    bary = np.zeros((h, w, 3), np.float32)
    prof = np.full((h, w), np.inf, np.float64)
    P, Z = xy[tris], (z[tris] if profondeur else None)
    lo = np.ceil(P.min(1) - 0.5).astype(int)
    hi = np.floor(P.max(1) - 0.5).astype(int)
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, [w - 1, h - 1])
    aire = (P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1]) - (P[:, 2, 0] - P[:, 0, 0]) * (P[:, 1, 1] - P[:, 0, 1])
    T = np.where((hi >= lo).all(1) & (np.abs(aire) > 1e-12))[0]
    # Par paquets : tous les pixels des rectangles englobants d'un coup, puis on garde ceux qui sont dans le triangle.
    n = (hi[T] - lo[T] + 1).prod(1)
    paquet = np.cumsum(n) // 1500000
    for k in np.unique(paquet):
        q = paquet == k
        Tk, nk = T[q], n[q]
        t = np.repeat(Tk, nk)
        rang = np.arange(len(t)) - np.repeat(np.cumsum(nk) - nk, nk)
        large = np.repeat(hi[Tk, 0] - lo[Tk, 0] + 1, nk)
        x, y = lo[t, 0] + rang % large, lo[t, 1] + rang // large
        X, Y = x + 0.5, y + 0.5
        (ax, ay), (bx, by), (cx, cy) = P[t, 0].T, P[t, 1].T, P[t, 2].T
        b = ((X - ax) * (cy - ay) - (cx - ax) * (Y - ay)) / aire[t]
        c = ((bx - ax) * (Y - ay) - (X - ax) * (by - ay)) / aire[t]
        a = 1 - b - c
        ok = np.where((a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6))[0]
        t, y, x, a, b, c = t[ok], y[ok], x[ok], a[ok], b[ok], c[ok]
        if profondeur:
            d = 1 / (a / Z[t, 0] + b / Z[t, 1] + c / Z[t, 2])
            devant = np.where(d < prof[y, x])[0]
            # Le plus proche est ecrit en dernier, donc il reste.
            devant = devant[::-1][np.argsort(-d[devant][::-1], kind="stable")]
            t, y, x, a, b, c = t[devant], y[devant], x[devant], a[devant], b[devant], c[devant]
            prof[y, x] = d[devant]
        ident[y, x] = t
        bary[y, x] = np.stack([a, b, c], -1)
    return ident, bary, prof


def normales(v, tris):
    n = np.cross(v[tris[:, 1]] - v[tris[:, 0]], v[tris[:, 2]] - v[tris[:, 0]])
    out = np.zeros_like(v)
    for k in range(3):
        np.add.at(out, tris[:, k], n)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


def lisse(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def lineaire(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


SESSIONS = {}


def session(chemin):
    """Un modele d'analyse, charge une seule fois."""
    import onnxruntime as ort

    if chemin not in SESSIONS:
        SESSIONS[chemin] = ort.InferenceSession(chemin, providers=["CPUExecutionProvider"])
    return SESSIONS[chemin]


def analyse(rgb, points, dossier):
    """Classes du visage (peau, cheveux, yeux...) par vote de deux modeles, image normale et miroir."""
    c = (points.max(0) + points.min(0)) / 2
    cote = np.ptp(points, axis=0).max() * 1.6
    n = 1024
    M = np.array([[n / cote, 0, n / 2 - c[0] * n / cote], [0, n / cote, n / 2 - c[1] * n / cote]])
    coupe = cv2.warpAffine(rgb, M, (n, n), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    total = np.zeros((n, n, 19), np.float32)
    miroir = np.arange(19)
    miroir[[2, 3, 4, 5, 7, 8]] = [3, 2, 5, 4, 8, 7]
    for nom in ("resnet18_v2.onnx", "segformer_b0.onnx"):
        s = session(str(Path(dossier) / nom))
        for sens in (1, -1):
            x = cv2.resize(coupe[:, ::sens].copy(), (512, 512), interpolation=cv2.INTER_AREA).astype("f") / 255
            x = (x - np.array([0.485, 0.456, 0.406], "f")) / np.array([0.229, 0.224, 0.225], "f")
            y = s.run([s.get_outputs()[0].name], {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None].copy()})[0][0]
            y = y - y.max(0)
            y = np.exp(y) / np.exp(y).sum(0)
            y = cv2.resize(y.transpose(1, 2, 0), (n, n), interpolation=cv2.INTER_LINEAR)
            total += y[:, ::sens][:, :, miroir] if sens < 0 else y
    classe = total.argmax(2).astype("u1")
    return cv2.warpAffine(classe, M, rgb.shape[1::-1], flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)


def harmoniques(n):
    x, y, z = n.T
    return np.stack([np.ones_like(x), x, y, z, x * y, x * z, y * z, x * x - y * y, 3 * z * z - 1], 1)


def lire(img, uv):
    return cv2.remap(img, uv[..., 0].astype("f") - 0.5, uv[..., 1].astype("f") - 0.5, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def lire_points(img, uv):
    out = lire(img, uv[None])[0]
    return out.reshape(len(uv)) if img.ndim == 2 else out


def remplis(tex, masque):
    i = ndimage.distance_transform_edt(~masque, return_distances=False, return_indices=True)
    return tex[i[0], i[1]]


class Tete:
    def __init__(self, npz):
        d = np.load(npz)
        self.tris = d["triangles"].astype(int)
        self.uvs = d["triangle_uvs"].astype(np.float64)
        noms = [str(s) for s in d["vertex_group_names"]]
        self.signe = None
        self.miroir = d["mirror_indices"].astype(int)
        self.crane = d["template_vertex_positions"][:, 1] > 0.17
        X = self.modele = d["template_vertex_positions"]
        # Part de ciel visible par chaque point : sombre dans les narines, entre les levres, dans l'oreille.
        self.ouvert = np.load(Path(__file__).with_name("ombrage.npz"))["ouvert"].astype(np.float64)
        self.g = {n: d["vertex_groups"][i] > 0.5 for i, n in enumerate(noms)}
        self.fosses = self.g["skin"] & ~self.g["skin_exterior"] & ~self.g["mouth_sock"] & ~self.g["eye_sockets"]
        zones = np.logical_or.reduce([v for n, v in self.g.items() if n.endswith("_region")] + [self.g["ears"], self.g["hockey_mask"]])
        self.cuir = self.g["skin_exterior"] & ~zones & (X[:, 1] > 0.262) & ((X[:, 2] < 0.085) | (X[:, 1] > 0.33))

    def faces(self, *groupes):
        ok = np.logical_and.reduce([self.g[n] for n in groupes])
        return ok[self.tris].all(1)


def analyse_dos(tete, rgb, cam, K):
    """De dos, pas de visage a analyser : la tete est la ou le modele la place, hors couleur du fond."""
    h, w = rgb.shape[:2]
    pix = cam[:, :2] / cam[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
    dedans = np.isfinite(raster(pix, cam[:, 2], tete.tris, w, h)[2])
    lab = cv2.cvtColor(cv2.GaussianBlur(rgb, (0, 0), 1.5), cv2.COLOR_RGB2LAB).astype("f")
    haut = lab[: max(4, h // 50)].reshape(-1, 3)
    fond = np.linalg.norm(lab - np.median(haut, 0), axis=2) < 9 if haut.std(0).max() < 8 else np.zeros((h, w), bool)
    # Le fond vient du bord de l'image ; une zone de meme teinte au milieu du crane n'en est pas.
    zones, _ = ndimage.label(fond)
    bord = np.unique(np.r_[zones[0], zones[:, 0], zones[:, -1]])
    return np.where(dedans & ~np.isin(zones, bord[bord > 0]), 1, 0).astype("u1")


def etudie(tete, rgb, classe, cam, K, relief, dos=False):
    """Pour une photo : visibilite, eclairage et couleur de peau sur le maillage."""
    h, w = rgb.shape[:2]
    pix = cam[:, :2] / cam[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
    T = tete.tris[tete.faces("skin")]
    N = normales(cam, T)
    if tete.signe is None:
        nez = tete.g["nose_region"] & tete.g["skin_exterior"]
        tete.signe = -1.0 if (N[nez] * -cam[nez]).sum() < 0 else 1.0
    N = N * tete.signe
    _, _, prof = raster(pix, cam[:, 2], tete.tris, w, h)
    photo = lineaire(rgb.astype(np.float32) / 255).astype("f")
    # Echelle : pixels par rapport a un visage de 800 pixels.
    px = np.ptp(pix[tete.g["hockey_mask"]], axis=0).max() / 800
    # Crane rase : ce qui est pris pour des cheveux ne depasse pas de la tete, c'est donc de la peau.
    chev = classe == 17
    if chev.any():
        tete_pleine = cv2.dilate(np.isfinite(prof).astype("u1"), np.ones((3, 3), "u1"), iterations=int(12 * px) + 1) > 0
        if (chev & ~tete_pleine).sum() < 0.05 * chev.sum() and chev.sum() < 0.5 * (classe == 1).sum():
            classe[chev] = 1
    rase = not (classe == 17).any()
    interdit = np.isin(classe, [0, 6, 9, 15, 16, 17, 18])
    recul = ndimage.distance_transform_edt(~interdit)
    # Pres des cheveux, on recule davantage : leur reflet colore le bord du front.
    cheveux = ndimage.distance_transform_edt(classe != 17) if (classe == 17).any() else recul + 1e6
    fiable = (lisse(recul, 4 * px, 22 * px) * lisse(cheveux, 9 * px, 60 * px) * np.isin(classe, GARDE)).astype("f")

    prof = np.where(np.isfinite(prof), prof, 9).astype("f")

    def confiance(uv, q, n):
        ok = (uv[..., 0] > 1) & (uv[..., 1] > 1) & (uv[..., 0] < w - 2) & (uv[..., 1] < h - 2)
        z = cv2.remap(prof, uv[None, :, 0].astype("f") - 0.5, uv[None, :, 1].astype("f") - 0.5, cv2.INTER_LINEAR).reshape(-1)
        vis = 1 - lisse(q[..., 2] - z, 0.002, 0.006)
        cos = np.clip(-(n * q).sum(-1) / np.maximum(np.linalg.norm(q, axis=-1), 1e-9), 0, 1)
        c = ok * vis * lisse(cos, 0.10, 0.38) * lire_points(fiable, uv).clip(0, 1)
        return c, c * cos**4

    dehors = tete.g["skin_exterior"]
    cv, _ = confiance(pix, cam, N)
    cv = cv * dehors
    cl = classe[np.clip(pix[:, 1].astype(int), 0, h - 1), np.clip(pix[:, 0].astype(int), 0, w - 1)]
    s_peau = cv2.erode(np.isin(classe, PEAU).astype("f"), np.ones((3, 3), "u1"), iterations=int(3 * px) + 1)
    # Moyenne locale de la peau seule ; sous les levres, yeux et sourcils on elargit la fenetre.
    large = None
    for sig in (90, 45, 24, 13):
        z = cv2.GaussianBlur(np.dstack([photo * s_peau[:, :, None], s_peau]).astype("f"), (0, 0), sig * px)
        d = z[:, :, 3:]
        z = z[:, :, :3] / np.maximum(d, 1e-4)
        a_ = lisse(d, 0.25, 0.6)
        large = z if large is None else large * (1 - a_) + z * a_
    traits = cv2.dilate(np.isin(classe, [2, 3, 4, 5, 11, 12, 13]).astype("f"), np.ones((3, 3), "u1"), iterations=int(4 * px) + 1)
    traits = cv2.GaussianBlur(traits, (0, 0), max(1, 5 * px))
    base = lire_points(large.astype("f"), pix).clip(2e-3, None)
    poids = cv * np.isin(cl, PEAU)
    # Eclairage : harmoniques spheriques d'ordre 2 sur la luminance de la peau.
    y = np.log(base @ [0.2126, 0.7152, 0.0722])
    H = harmoniques(N)
    c, r = np.zeros(9), np.ones(len(y))
    for _ in range(8):
        W = poids * r * (~tete.cuir | dos) + 1e-9
        c = np.linalg.solve((H * W[:, None]).T @ H + np.diag([0] + [0.02 * W.sum()] * 8), (H * W[:, None]).T @ y)
        r = 1 / np.maximum(1, np.abs(y - H @ c) / 0.12)
    moyen = (W * (H @ c)).sum() / W.sum()

    def ombre(n):
        s = harmoniques(n.reshape(-1, 3)) @ c - moyen
        return np.exp(-relief * np.clip(s, -1.2, 0.7)).reshape(n.shape[:-1])

    cible = base * ombre(N)[:, None]
    ok = (poids > 0.5) & (~tete.cuir | dos)
    med = np.array([np.median(cible[ok][:, k]) for k in range(3)]) if ok.sum() > 30 else None
    return dict(photo=photo, large=large.astype("f"), rase=rase, dos=dos, traits=traits.astype("f"), confiance=confiance, ombre=ombre, cible=cible, poids=poids, med=med, N=N, cam=cam, pix=pix, K=K, visage=cv)


def par_blocs(img, uv):
    return np.concatenate([lire_points(img, u) for u in np.array_split(uv, len(uv) // 30000 + 1)])


def peau_vraie(log, source, taille, pas=40, cote=112, mini=32, bord=9):
    """Recouvre tout le depliage de vrais morceaux de peau (pores, taches), sans couleur ni couture."""
    alea = np.random.default_rng(7)
    source = cv2.erode(source.astype("u1"), np.ones((bord, bord), "u1"))
    d = source.astype("f")
    flou = cv2.GaussianBlur(log * d[:, :, None], (0, 0), 9) / np.maximum(cv2.GaussianBlur(d, (0, 0), 9), 1e-3)[:, :, None]
    detail = (log - flou) * d[:, :, None]
    detail = np.clip(detail, -0.35, 0.35)
    # Morceaux entierement dans la peau propre ; on les reduit si la zone est petite.
    while True:
        plein = cv2.boxFilter(d, -1, (cote, cote), normalize=True) > 0.995
        r = cote // 2 + 1
        plein[:r], plein[-r:], plein[:, :r], plein[:, -r:] = False, False, False, False
        Y, X = np.where(plein)
        if len(Y) > 400 or cote <= mini:
            break
        cote, pas = int(cote * 0.75), max(mini // 3, int(pas * 0.75))
    if not len(Y):
        return np.zeros((taille, taille, 3), "f")
    f = np.hanning(cote + 2)[1:-1].astype("f")
    f = np.outer(f, f)
    M = taille + 2 * cote
    out, pp = np.zeros((M, M, 3), "f"), np.zeros((M, M), "f")
    for y in range(0, M - cote, pas):
        for x in range(0, M - cote, pas):
            k = alea.integers(len(Y))
            y0, x0 = Y[k] - cote // 2, X[k] - cote // 2
            p = np.rot90(detail[y0 : y0 + cote, x0 : x0 + cote], alea.integers(4))
            if alea.random() < 0.5:
                p = p[:, ::-1]
            yy, xx = y + alea.integers(-6, 7) + 6, x + alea.integers(-6, 7) + 6
            q = np.s_[yy : yy + cote, xx : xx + cote]
            if out[q].shape[:2] != (cote, cote):
                continue
            # Poids tres pointus : un seul morceau domine, le detail reste net.
            g = f**4
            out[q] += p * g[:, :, None]
            pp[q] += g**2
    out = out / np.sqrt(np.maximum(pp, 1e-8))[:, :, None]
    return out[cote : cote + taille, cote : cote + taille]


def remets(x, m, taille):
    y = np.zeros((taille, taille), "f")
    y[m] = x
    return y


def texture_peau(tete, vues, taille=2048):
    """Fond les photos en une seule texture. La premiere vue est la principale."""
    f = tete.faces("skin")
    T, U = tete.tris[f], tete.uvs[f]
    med = vues[0]["med"]
    if med is None:
        raise RuntimeError("Pas assez de peau visible sur la photo principale.")
    vues = [v for v in vues if v["med"] is not None]
    num, den = 0, 0
    for v in vues:
        v["gain"] = np.clip(med / v["med"], 0.4, 2.5)
        if v["dos"]:
            # On accorde cheveux ras contre cheveux ras, et a defaut les zones vues aussi de cote.
            la, ici_ = tete.cuir & (den > 0.2), tete.cuir & (v["poids"] > 0.3)
            commun = (v["poids"] > 0.05) & (den > 0.05)
            if min(la.sum(), ici_.sum()) > 100:
                ecart = np.median(num[la] / den[la, None], 0) - np.median(np.log(v["cible"][ici_]), 0)
            else:
                ecart = np.median(num[commun] / den[commun, None] - np.log(v["cible"][commun]), 0) if commun.sum() > 40 else np.log(v["gain"])
            v["gain"] = np.clip(np.exp(ecart), 0.4, 2.5)
        cible = v["cible"] * v["gain"]
        ecart = np.abs(np.log(cible / med)).max(1)
        # Cheveux ras : plus sombres que la peau, mais c'est voulu.
        garde = (tete.cuir | v["dos"]) & v["rase"]
        fort = v["poids"] * np.where(garde, 1, 1 - lisse(ecart, 0.25, 0.45))
        num, den = num + fort[:, None] * np.log(cible), den + fort
    # Couleur de fond : prolonge la peau visible sur tout le maillage, sans couture.
    n = len(num)
    a, b = np.r_[T[:, 0], T[:, 1], T[:, 2]], np.r_[T[:, 1], T[:, 2], T[:, 0]]
    A = sparse.coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), (n, n)).tocsr()
    A.data[:] = 1
    L = sparse.diags(np.asarray(A.sum(1)).ravel()) - A
    # Le rappel vers la couleur moyenne ; presque nul sur un crane rase, ou la teinte des cotes se prolonge.
    rappel = np.where(tete.cuir & any(v["rase"] for v in vues), 1e-6, 2e-4)
    S = splu((L + sparse.diags(den * 0.6 + rappel)).tocsc())
    fond = np.exp(np.stack([S.solve(0.6 * num[:, k] + rappel * np.log(med[k])) for k in range(3)], 1))
    fond[tete.g["mouth_sock"]] = [0.10, 0.018, 0.016]

    uvp = U.reshape(-1, 2) * [taille, -taille] + [0, taille]
    ident, bary, _ = raster(uvp, None, np.arange(len(uvp)).reshape(-1, 3), taille, taille, False)
    m = ident >= 0
    tri, bc = T[ident[m]], bary[m]

    def interp(x):
        return np.einsum("nk,nkc->nc", bc, x[tri])

    def adoucis(c, s=3):
        P = np.zeros((taille, taille), "f")
        P[m] = c
        return np.minimum(c, (cv2.GaussianBlur(P, (0, 0), s) / np.maximum(cv2.GaussianBlur(m.astype("f"), (0, 0), s), 1e-3))[m])

    fuv = interp(fond)
    dehors = interp(tete.g["skin_exterior"][:, None].astype(float))[:, 0]
    cuir = interp((tete.cuir & any(v["rase"] for v in vues))[:, None].astype(float))[:, 0]
    somme, total, couvre = 0, 0, np.zeros(len(fuv))
    traits_max, note_max = np.zeros(len(fuv)), np.zeros(len(fuv))
    for v in vues:
        q, nn = interp(v["cam"]), interp(v["N"])
        nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
        K = v["K"]
        uv = q[:, :2] / q[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
        blocs = np.array_split(np.arange(len(uv)), len(uv) // 30000 + 1)
        c, note = (np.concatenate(x) for x in zip(*(v["confiance"](uv[i], q[i], nn[i]) for i in blocs)))
        c = adoucis(c * dehors)
        note = adoucis(note * dehors)
        o = v["ombre"](nn)[:, None] * v["gain"]
        peau = par_blocs(v["photo"], uv).clip(0, 1) * o
        doux = par_blocs(v["large"], uv).clip(1e-3, None) * o
        # Reflets et ombres dures : on ramene les basses frequences vers le fond, en gardant le grain.
        rap = np.log(fuv / doux)
        trait = par_blocs(v["traits"], uv).clip(0, 1)
        k = lisse(np.abs(rap).max(1), 0.0, 0.6) * 0.7 * (1 - 0.35 * trait)
        k = np.maximum(k, cuir * 0.92 * lisse(np.abs(rap).max(1), 0.0, 0.35))
        clair = lisse((-rap).mean(1), 0.1, 0.6) * (1 - trait)
        peau = peau * np.exp(rap * k[:, None])
        peau = fuv + (peau - fuv) * (1 - 0.5 * clair[:, None])
        traits_max = np.maximum(traits_max, trait * (c > 0.02))
        note_max = np.maximum(note_max, note * (1 - clair))
        note = note**2 + 1e-9
        somme, total = somme + peau * note[:, None], total + note
        couvre = np.maximum(couvre, c)
    vrai = somme / total[:, None]
    # Peau non photographiee : la couleur suit le maillage, le detail est preleve sur la vraie peau.
    trait_uv, sur = np.zeros((taille, taille), "f"), np.zeros((taille, taille), "f")
    trait_uv[m] = traits_max
    lisses = np.logical_or.reduce([tete.g[c + z + "_region"] for c in ("left_", "right_") for z in ("cheek", "zygomatic", "infraorbital", "parotid", "temple")] + [tete.g["forehead_region"]])
    ras = np.zeros((taille, taille), "f")
    ras[m] = note_max * (cuir > 0.99)
    note_max = note_max * interp(lisses[:, None].astype(float))[:, 0]
    sur[m] = note_max
    log = np.zeros((taille, taille, 3), "f")
    log[m] = np.log(np.maximum(vrai, 1e-3))
    grain = peau_vraie(log, (sur > 0.35) & (trait_uv < 0.02), taille)
    if ((ras > 0.12) & (trait_uv < 0.02)).mean() > 0.02:
        # Assez de cheveux ras visibles : on les prolonge derriere la tete.
        grain = grain + (peau_vraie(log, (ras > 0.12) & (trait_uv < 0.02), taille) - grain) * remets(cuir, m, taille)[:, :, None]
    # Zone cachee d'un cote mais visible de l'autre (meche, oreille) : on prend son reflet.
    uv_som = np.zeros((n, 2))
    uv_som[T.ravel()] = uvp
    rm = uv_som[tete.miroir[tri]]
    uvm = np.einsum("nk,nkc->nc", bc, rm)
    # Un triangle reflete qui enjambe une couture du depliage n'est pas utilisable.
    sain = np.ptp(rm, axis=1).max(1) < 60
    rapport, vu = np.zeros((taille, taille, 3), "f"), np.zeros((taille, taille), "f")
    rapport[m] = np.log(np.maximum(vrai, 1e-3) / fuv)
    vu[m] = couvre
    cm = lisse(par_blocs(vu, uvm).clip(0, 1), 0.35, 0.95) * sain * dehors
    cm = adoucis(cm, 6)
    reflet = fuv * np.exp(par_blocs(rapport, uvm).clip(-3, 1.5))
    reste = cm[:, None] * reflet + (1 - cm[:, None]) * fuv * np.exp(grain[m])
    tex = np.zeros((taille, taille, 3), "f")
    ciel = interp(tete.ouvert[:, None])[:, 0]
    levres = interp((tete.g["upper_lip"] | tete.g["lower_lip"] | tete.g["mouth_sock"])[:, None].astype(float))[:, 0].clip(0, 1)
    fosses = interp(tete.fosses[:, None].astype(float))[:, 0]
    bouche = (1 - levres * 0.8 * (1 - lisse(ciel, 0.0, 0.60)))[:, None]
    creux = 0.10 + 0.90 * lisse(ciel, 0.12, 0.55)
    reste = reste * creux[:, None]
    # Narines : l'interieur reste sombre meme si une photo en a apercu un bord.
    # Interieur des narines : une muqueuse, comme les levres. Meme teinte et meme grain, de plus en plus sombre au fond.
    modele_levre = (levres > 0.99) & (couvre > 0.8) & (ciel > 0.5)
    muqueuse = np.tile(fuv.mean(0) * [0.75, 0.42, 0.40], (len(fuv), 1))
    if modele_levre.sum() > 2000:
        muqueuse[:] = np.median(vrai[modele_levre], 0)
        # Bord interne des levres, invisible sur les photos : couleur de levre et non de peau.
        reste = reste * (1 - levres[:, None]) + muqueuse * levres[:, None]
        zone = remets(fosses, m, taille) > 0
        yy, xx = np.where(zone)
        cadre = max(np.ptp(yy), np.ptp(xx)) + 1
        if cadre < taille // 2:
            y0, x0 = min(yy.min(), taille - cadre), min(xx.min(), taille - cadre)
            g_levre = np.zeros((taille, taille, 3), "f")
            g_levre[y0 : y0 + cadre, x0 : x0 + cadre] = peau_vraie(log, remets(modele_levre, m, taille) > 0.5, cadre, 14, 44, 12, 3)
            muqueuse *= np.exp(g_levre[m])
    muqueuse *= (0.06 + 0.70 * lisse(ciel, 0.20, 0.75))[:, None]
    dans_nez = lisse(fosses, 0.0, 0.7)[:, None]
    vrai, reste = (x * bouche * (1 - dans_nez) + muqueuse * dans_nez for x in (vrai, reste))
    tex[m] = couvre[:, None] * vrai + (1 - couvre[:, None]) * reste
    tex = remplis(tex, m)
    return borde_yeux(tete, (srgb(tex) * 255 + 0.5).astype("u1")), float((couvre > 0.5)[dehors > 0.5].mean())


def trouve_iris(rgb, oeil, c0, r0):
    """Cercle de l'iris dans la photo : la ou l'on passe du sombre au clair, en ne regardant que l'oeil ouvert."""
    lum = cv2.GaussianBlur(rgb, (0, 0), max(0.6, r0 * 0.05)).astype("f").mean(2)
    ang = np.radians(np.r_[np.arange(-35, 81, 5), np.arange(100, 216, 5)])  # les cotes et le bas, pas la paupiere du haut
    d = np.stack([np.cos(ang), np.sin(ang)], 1)
    pas = np.linspace(-0.35, 0.35, 15) * r0
    cx, cy = (x.ravel() for x in np.meshgrid(c0[0] + pas, c0[1] + pas))
    mieux = (0, None, None)
    for ray in np.linspace(0.8, 1.35, 23) * r0:
        def lit(img, k):
            return cv2.remap(img, (cx[:, None] + ray * k * d[:, 0]).astype("f") - 0.5, (cy[:, None] + ray * k * d[:, 1]).astype("f") - 0.5, cv2.INTER_LINEAR)
        vu = (lit(oeil, 1.12) > 0.5) & (lit(oeil, 0.88) > 0.5)
        n = np.minimum(vu[:, ang < np.pi / 2].sum(1), vu[:, ang > np.pi / 2].sum(1))
        saut = np.clip(lit(lum, 1.12) - lit(lum, 0.88), -20, 80)
        note = np.where(n >= 4, (saut * vu).sum(1) / np.maximum(vu.sum(1), 1), 0)
        i = note.argmax()
        if note[i] > mieux[0]:
            mieux = (note[i], np.array([cx[i], cy[i]]), ray)
    return (c0, r0) if mieux[0] < 8 else mieux[1:]


def texture_oeil(tete, cote, rgb, classe, pose, cam, pix, K, taille=512):
    g = tete.g
    oeil = g[cote] & g["eye_interiors"]
    centre = pose[g[cote] & g["scleras"]].mean(0) if (g[cote] & g["scleras"]).any() else pose[oeil].mean(0)
    # Centre de la sphere par moindres carres.
    p = pose[g[cote] & g["scleras"]] if (g[cote] & g["scleras"]).sum() > 20 else pose[oeil]
    s = np.linalg.lstsq(np.c_[2 * p, np.ones(len(p))], (p**2).sum(1), rcond=None)[0]
    if np.linalg.norm(s[:3] - centre) < 0.02:
        centre = s[:3]
    axe = pose[oeil & g["pupils"]].mean(0) - centre
    axe /= np.linalg.norm(axe)

    def angle(x):
        x = x - centre
        return np.arccos(np.clip((x @ axe) / np.maximum(np.linalg.norm(x, axis=-1), 1e-9), -1, 1))

    iris = np.percentile(angle(pose[oeil & g["irises"]]), 98)
    pupille = np.percentile(angle(pose[oeil & g["pupils"]]), 95)
    # Couleur de l'iris : mediane de la photo dans la zone "oeil", en ecartant pupille et reflets.
    ip = pix[oeil & g["pupils"]].mean(0)
    rp = np.linalg.norm(pix[oeil & g["irises"]] - ip, axis=1).max()
    Y, X = np.mgrid[: rgb.shape[0], : rgb.shape[1]]
    zone = np.isin(classe, [4, 5]) & (np.hypot(X - ip[0], Y - ip[1]) < rp * 0.95)
    teinte = np.array([92, 66, 44.0])
    if zone.sum() > 60:
        px = rgb[zone].astype(float)
        lum = px.mean(1)
        a, b = np.percentile(lum, [35, 75])
        teinte = np.median(px[(lum >= a) & (lum <= b)], 0)
    # Teinte du blanc de l'oeil : pixels clairs et peu satures autour de l'iris.
    autour = np.isin(classe, [4, 5]) & (np.hypot(X - ip[0], Y - ip[1]) < rp * 2.6) & (np.hypot(X - ip[0], Y - ip[1]) > rp * 1.05)
    blanc0 = np.array([205, 190, 184.0])
    if autour.sum() > 60:
        px = rgb[autour].astype(float)
        blanc0 = np.median(px[px.mean(1) >= np.percentile(px.mean(1), 60)], 0).clip(120, 225)
    f = tete.faces(cote, "eye_interiors")
    T, U = tete.tris[f], tete.uvs[f]
    uvp = U.reshape(-1, 2) * [taille, -taille] + [0, taille]
    ident, bary, _ = raster(uvp, None, np.arange(len(uvp)).reshape(-1, 3), taille, taille, False)
    m = ident >= 0
    x = np.einsum("nk,nkc->nc", bary[m], pose[T[ident[m]]])
    t = angle(x)
    e1 = np.cross(axe, [0, 1, 0])
    e1 /= np.linalg.norm(e1)
    phi = np.arctan2((x - centre) @ np.cross(axe, e1), (x - centre) @ e1)
    rayon = t / iris
    alea = np.random.default_rng(3)
    fibres = sum(alea.normal() / (1 + k / 25) * np.sin(k * phi + alea.uniform(0, 6.28)) for k in range(7, 90, 3))
    fibres = fibres / fibres.std()
    blanc = blanc0 * (1 - np.outer(lisse(t, iris * 1.6, 1.5), [0.12, 0.38, 0.38]))
    col_iris = teinte * (1.12 + 0.12 * fibres)[:, None] * (1 - 0.55 * lisse(rayon, 0.78, 1.0))[:, None]
    k = lisse(rayon, 0.94, 1.06)[:, None]
    col = col_iris * (1 - k) + blanc * k
    k = (1 - lisse(t, pupille * 0.92, pupille * 1.08))[:, None]
    col = col * (1 - k) + 8 * k
    # La partie visible de l'oeil vient directement de la photo.
    if zone.sum() > 60:
        ouvert = cv2.GaussianBlur(cv2.erode(np.isin(classe, [4, 5]).astype("f"), np.ones((3, 3), "u1"), iterations=max(1, int(rp * 0.05))), (0, 0), max(1.0, rp * 0.06))
        qc = np.einsum("nk,nkc->nc", bary[m], cam[T[ident[m]]])
        uvo = qc[:, :2] / qc[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
        n = x - centre
        cc = np.linalg.lstsq(np.c_[2 * cam[oeil], np.ones(oeil.sum())], (cam[oeil] ** 2).sum(1), rcond=None)[0][:3]
        n = (qc - cc) / np.maximum(np.linalg.norm(qc - cc, axis=1, keepdims=True), 1e-9)
        face = -(n * qc).sum(1) / np.linalg.norm(qc, axis=1)
        # L'iris de la photo est recentre et mis a la taille de celui du modele, sinon on verrait les deux bords.
        masque = np.isin(classe, [4, 5]).astype("f")
        ci, ri = trouve_iris(rgb, masque, ip, rp)
        v = uvo - ip
        dist = np.maximum(np.linalg.norm(v, axis=1), 1e-6)
        dirn = v / dist[:, None]
        # Distance vue de la camera, pour garder la vraie taille de la pupille et du reflet.
        lisiere = np.abs(rayon - 1) < 0.04
        frac = np.clip(dist / (np.median(dist[lisiere]) if lisiere.sum() > 20 else rp), 0, 1)
        bord = frac * ri
        # Hors de l'iris, le decalage s'efface peu a peu vers les coins de l'oeil.
        reste = 1 - lisse(rayon, 1.0, 2.4)
        dehors = rayon > 1
        rp_ici = dist / np.maximum(rayon, 1e-6)
        src = ci + dirn * bord[:, None]
        src[dehors] = uvo[dehors] + ((ci + dirn * ri) - (ip + dirn * rp_ici[:, None]))[dehors] * reste[dehors, None]
        photo = rgb.astype("f")

        def prend(img, u):
            return np.concatenate([lire_points(img, q) for q in np.array_split(u, len(u) // 30000 + 1)])

        droit = lisse(face, 0.3, 0.6)
        haut = lisse(-dirn[:, 1] * frac, 0.08, 0.38)
        # Dessus de l'iris, cache ou ombre par la paupiere : on y met le bas du meme iris, retourne.
        bas = np.where(dehors[:, None], src, ci + dirn * [1, -1] * bord[:, None])
        k2 = prend(ouvert, bas).clip(0, 1) * droit * ~dehors
        fin = (1 + 0.05 * fibres * lisse(rayon, 0.35, 0.5) * (1 - lisse(rayon, 0.85, 0.95)))[:, None]
        vrai, dessous = prend(photo, src).clip(0, 255) * fin, prend(photo, bas).clip(0, 255) * fin
        # Le reflet de la lumiere, lui, reste ou il est.
        reflet = lisse(vrai.mean(1) - dessous.mean(1), 18, 55)
        k1 = prend(ouvert, src).clip(0, 1) * droit * (1 - haut * ~dehors * (1 - reflet))
        # Blanc de l'oeil : l'ombre des cils n'a pas a etre peinte dessus.
        sombre = lisse(0.92 - vrai.mean(1) / blanc0.mean(), 0.0, 0.25) * lisse(rayon, 1.03, 1.12) * dehors
        vrai = vrai * (1 - sombre[:, None]) + blanc * 0.88 * sombre[:, None]
        col = col * (1 - k2[:, None]) + dessous * k2[:, None]
        col = col * (1 - k1[:, None]) + vrai * k1[:, None]
    tex = np.zeros((taille, taille, 3), "f")
    tex[m] = col
    return blanc_uni(tete, cote, remplis(tex, m).clip(0, 255).astype("u1")), teinte


def blanc_uni(tete, cote, tex, deja_ombre=False):
    """Blanc de l'oeil d'un seul tenant, et iris sans l'ombre des cils.

    La photo ne montre le blanc qu'entre les paupieres : colle tel quel, il dessine un oeil dans l'oeil des que la
    paupiere 3D s'ouvre autrement. On n'en garde que la couleur. deja_ombre : texture d'une tete faite avant."""
    n = len(tex)
    f = tete.faces(cote, "eye_interiors")
    T, U = tete.tris[f], tete.uvs[f] * [n, -n] + [0, n]
    c = U[tete.g["pupils"][T]].mean(0)
    ri = np.percentile(np.linalg.norm(U[tete.g["irises"][T]] - c, axis=1), 98)
    Y, X = np.mgrid[:n, :n].astype("f") + 0.5
    dx, dy = (X - c[0]) / ri, (Y - c[1]) / ri
    r = np.hypot(dx, dy)
    src = tex.astype("f")
    if deja_ombre:
        src = src / (1 - 0.42 * lisse(-dy, 0.30, 1.05))[..., None]

    # L'iris, dont le bord s'arrete avant le blanc de la photo ; et le meme, dont le haut est refait avec le bas.
    # Le bas utilisable commence 16 degres sous l'horizontale : au-dessus, les cils portent encore ombre.
    k = np.minimum(1, 0.94 / np.maximum(r, 1e-6)) * ri

    def iris(x, y):
        return cv2.remap(src, (c[0] + x * k - 0.5).astype("f"), (c[1] + y * k - 0.5).astype("f"), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    phi, seuil = np.arctan2(dy, np.abs(dx)), np.radians(16)
    replie = np.where(phi < seuil, seuil + (seuil - phi) * (np.pi / 2 - seuil) / (np.pi / 2 + seuil), phi)
    droit, bas = iris(dx, dy), iris(np.where(dx < 0, -1, 1) * r * np.cos(replie), r * np.sin(replie))
    ecart = cv2.GaussianBlur(bas.mean(2) - droit.mean(2), (0, 0), ri * 0.03)
    ombre = cv2.dilate(lisse(ecart, 3, 12).astype("f"), np.ones((3, 3), "u1"), iterations=max(1, int(ri * 0.05)))
    ombre = cv2.GaussianBlur(ombre, (0, 0), ri * 0.04) * lisse(seuil - phi, 0.0, 0.1) * lisse(r, 0.30, 0.42)
    oeil = droit + (bas - droit) * ombre[..., None]

    # Couleur du blanc : la partie claire de ce que montre la photo, a cote et sous l'iris.
    px = src[(r > 1.12) & (r < 1.7) & (dy > 0.0) & (dy < 0.6)]
    lum = px.mean(1)
    ton = np.median(px[(lum > np.percentile(lum, 70)) & (lum < np.percentile(lum, 97))], 0)
    ton = ton.mean() + (ton - ton.mean()) * 0.8
    blanc = ton * (1 - lisse(r, 1.25, 2.7)[..., None] * [0.10, 0.24, 0.24])
    # Marbrure tres legere et petits vaisseaux, qui partent des deux coins et s'effacent avant l'iris.
    alea = np.random.default_rng(5 if cote == "left_eye" else 6)
    marbre = cv2.GaussianBlur(alea.normal(size=(n, n)).astype("f"), (0, 0), ri * 0.10)
    blanc = blanc * (1 + 0.012 * marbre / marbre.std())[..., None]
    veines = np.zeros((n, n), "f")
    for _ in range(18):
        coin = alea.choice([-1, 1])
        p, cap = np.array([coin * alea.uniform(1.9, 2.6), alea.normal() * 0.55]), alea.normal() * 0.35
        trait, fin = [], alea.uniform(1.15, 1.6)
        while abs(p[0]) > fin and len(trait) < 60:
            trait.append(p.copy())
            cap = 0.85 * cap + alea.normal() * 0.28
            p = p + 0.05 * np.array([-coin * np.cos(cap), np.sin(cap)])
        if len(trait) > 3:
            q = np.zeros((n, n), "u1")
            cv2.polylines(q, [np.round((np.array(trait) * ri + c) * 16).astype(int)], False, 255, 1, cv2.LINE_AA, 4)
            veines = np.maximum(veines, q / 255.0 * alea.uniform(0.35, 1))
    veines = cv2.GaussianBlur(veines.astype("f"), (0, 0), ri * 0.009) * lisse(r, 1.12, 1.9)
    blanc = blanc * (1 - veines[..., None] * [0.05, 0.24, 0.22])

    k = lisse(r, 0.93, 1.09)[..., None]
    out = oeil * (1 - k) + blanc * k
    # Ombre douce de la paupiere, sans bord visible.
    out = out * (1 - 0.36 * lisse(-dy, 0.15, 1.5))[..., None]
    return (out + 0.5).clip(0, 255).astype(tex.dtype)


VERSION_CREUX = 4


def borde_yeux(tete, tex, fond=0.7):
    """Aucun creux noir : l'orbite prolonge la peau de la paupiere, l'interieur de la bouche prend le rouge des levres.

    fond=1 pour la carte d'ombre, qu'on eclaircit aux memes endroits."""
    t, carte = tex.shape[0], fond >= 1
    ech = t / 2048
    f = tete.faces("skin")
    levre = tete.g["upper_lip"] | tete.g["lower_lip"]
    f &= (tete.g["eye_sockets"] | levre | tete.g["mouth_sock"])[tete.tris].any(1)
    T, uvp = tete.tris[f], tete.uvs[f].reshape(-1, 2) * [t, -t] + [0, t]
    ident, bary, _ = raster(uvp, None, np.arange(len(uvp)).reshape(-1, 3), t, t, False)
    m = ident >= 0

    def carte_de(v):
        s = np.zeros((t, t), "f")
        s[m] = (bary[m] * v[T[ident[m]]]).sum(1)
        return s

    out = tex.astype("f")
    # --- yeux ---
    trou = ndimage.binary_fill_holes(ndimage.binary_dilation(carte_de(tete.g["eye_sockets"].astype("f")) > 0.5, iterations=max(1, round(ech))))
    for c in ndimage.find_objects(ndimage.label(trou)[0]):
        k = int(40 * ech)
        c = tuple(slice(max(0, x.start - k), min(t, x.stop + k)) for x in c)
        z, a = trou[c], out[c].copy()
        d, i = ndimage.distance_transform_edt(z, return_indices=True)
        dehors = ndimage.distance_transform_edt(~z)
        # Couleur de la paupiere : un anneau autour de l'oeil, sans les cils ni leur ombre.
        gris = a.mean(2)
        anneau = (dehors > 2 * ech) & (dehors < 20 * ech)
        local = cv2.GaussianBlur(gris * anneau, (0, 0), 10 * ech) / np.maximum(cv2.GaussianBlur(anneau.astype("f"), (0, 0), 10 * ech), 1e-4)
        clair = (anneau & (gris > local * 0.98)).astype("f")
        peau = cv2.GaussianBlur(a * clair[..., None], (0, 0), 8 * ech) / np.maximum(cv2.GaussianBlur(clair, (0, 0), 8 * ech), 1e-4)[..., None]
        p = cv2.GaussianBlur(peau[i[0], i[1]], (0, 0), 2 * ech)
        p = np.maximum(p, 215) if carte else p * (1 - (1 - fond) * lisse(d, 14 * ech, 40 * ech))[..., None]
        # Le lisere sombre juste au bord est rapproche de la peau, les cils plus loin restent.
        w = np.where(z, 1, 0.88 * (1 - lisse(dehors, 3 * ech, 13 * ech)) * lisse(peau.mean(2) - gris, 4, 30))[..., None]
        out[c] = a * (1 - w) + p * w
    # --- bouche ---
    ciel, sur_levre, sac = carte_de(tete.ouvert), carte_de(levre.astype("f")), carte_de(tete.g["mouth_sock"].astype("f"))
    vraie = (sur_levre > 0.99) & (ciel > 0.6)
    if vraie.any():
        rouge = np.median(out[vraie], 0)
        y, x = np.where(vraie)
        k = int(12 * ech)
        c = (slice(max(0, y.min() - k), y.max() + k), slice(max(0, x.min() - k), x.max() + k))
        v = vraie[c].astype("f")
        # Le bord interne prolonge la levre d'a cote, celle du haut comme celle du bas.
        moyen = cv2.GaussianBlur(out[c] * v[..., None], (0, 0), 7 * ech) / np.maximum(cv2.GaussianBlur(v, (0, 0), 7 * ech), 1e-4)[..., None]
        i = ndimage.distance_transform_edt(~vraie[c], return_distances=False, return_indices=True)
        p = cv2.GaussianBlur(moyen[i[0], i[1]], (0, 0), 2 * ech)
        w = (cv2.GaussianBlur(ndimage.binary_closing(sur_levre[c] > 0.9, iterations=max(2, round(4 * ech))).astype("f"), (0, 0), ech) * (1 - lisse(ciel[c], 0.25, 0.62)))[..., None]
        p = np.maximum(p, 215) if carte else p * (0.94 + 0.06 * lisse(ciel[c], 0.0, 0.4))[..., None]
        out[c] = out[c] * (1 - w) + p * w
        # Le fond de la bouche est un morceau a part : meme rouge, un peu plus sombre en s'enfoncant.
        dedans = m & ((sac > 0.02) | ((sur_levre > 0.02) & (ciel < 0.3)))
        dedans[c] = False
        fonce = 0.98 - 0.20 * lisse(sac, 0.2, 1.0)
        plein = np.full((t, t, 3), 200, "f") if carte else rouge * fonce[..., None]
        large = ndimage.binary_dilation(dedans, iterations=max(2, round(3 * ech))) & ~ndimage.binary_dilation(m & ~dedans, iterations=1)
        q = remplis(plein, dedans) if dedans.any() else plein
        out[large | dedans] = q[large | dedans]
    return (out + 0.5).clip(0, 255).astype(tex.dtype)


def lis_glb(b):
    """Description et images (RGB) d'un .glb de Caboche."""
    n = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20 : 20 + n])
    images = {}
    for i in j["images"]:
        v = j["bufferViews"][i["bufferView"]]
        o = 28 + n + v.get("byteOffset", 0)
        images[i.get("name")] = cv2.imdecode(np.frombuffer(b[o : o + v["byteLength"]], "u1"), 1)[:, :, ::-1]
    return j, images


def refais_glb(b, tete, v, formes=None):
    """Un .glb fait par une version plus ancienne, avec les retouches et les expressions d'aujourd'hui."""
    j, im = lis_glb(b)
    vu = j["asset"].get("extras", {}).get("yeux", 0)
    peau, ombre = im["peau"], im.get("ombre")
    if vu < 2:
        peau = borde_yeux(tete, peau.copy(), 0.7)
        ombre = None if ombre is None else borde_yeux(tete, ombre.copy(), 1.0)
    yeux = [im["oeil_gauche"], im["oeil_droit"]]
    if vu < 3:
        yeux = [blanc_uni(tete, c, x, True) for c, x in zip(("left_eye", "right_eye"), yeux)]
    oriente(tete, v)
    return ecris_glb(None, v, tete, parties(tete, peau, *yeux), ombre, formes)


def oriente(tete, v):
    """Sens des triangles : le nez doit regarder devant."""
    if tete.signe is None:
        nez = tete.g["nose_region"] & tete.g["skin_exterior"]
        tete.signe = 1.0 if normales(v, tete.tris)[nez][:, 2].sum() > 0 else -1.0


def dans_la_bouche(tete, f, couleur, fond, taille=512):
    """Dents, langue, gencives : une couleur qui s'assombrit vers le fond, ou la lumiere n'entre pas."""
    T, uvp = tete.tris[f], tete.uvs[f].reshape(-1, 2) * [taille, -taille] + [0, taille]
    ident, bary, _ = raster(uvp, None, np.arange(len(uvp)).reshape(-1, 3), taille, taille, False)
    m = ident >= 0
    z = tete.modele[:, 2]
    recul = z[tete.g["teeth"]].max() - (bary[m] * z[T[ident[m]]]).sum(1)
    out = np.zeros((taille, taille, 3), "f")
    out[m] = np.array(couleur) * (1 - np.outer(lisse(recul, 0.006, 0.046), 1 - np.array(fond)))
    return (remplis(out, m) + 0.5).clip(0, 255).astype("u1")


def parties(tete, tex_peau, oeil_g, oeil_d):
    out = [("peau", tete.faces("skin"), tex_peau, 0.55), ("oeil_gauche", tete.faces("left_eye", "eye_interiors"), oeil_g, 0.3), ("oeil_droit", tete.faces("right_eye", "eye_interiors"), oeil_d, 0.3)]
    dents = (tete.faces("upper_teeth_and_gums") | tete.faces("lower_teeth_and_gums")) & ~tete.faces("gums")
    for nom, f, couleur, fond, rug in (("gencives", tete.faces("gums"), [138, 66, 64], [0.62, 0.5, 0.5], 0.5), ("langue", tete.faces("tongue"), [158, 84, 82], [0.62, 0.5, 0.5], 0.6), ("dents", dents, [214, 204, 188], [0.56, 0.45, 0.41], 0.35)):
        if f.any():
            out.append((nom, f, dans_la_bouche(tete, f, couleur, fond), rug))
    return [p for p in out if p[1].any()]


def carte_ombre(tete, taille=1024):
    """Ou la lumiere ambiante n'entre pas : bord des paupieres, narines, levres. Evite les reflets dans les creux."""
    f = tete.faces("skin")
    T, uvp = tete.tris[f], tete.uvs[f].reshape(-1, 2) * [taille, -taille] + [0, taille]
    ident, bary, _ = raster(uvp, None, np.arange(len(uvp)).reshape(-1, 3), taille, taille, False)
    m = ident >= 0
    o = np.zeros((taille, taille, 3), "f")
    o[m] = lisse((bary[m] * tete.ouvert[T[ident[m]]]).sum(1), 0.05, 0.60)[:, None]
    return borde_yeux(tete, (remplis(o, m).clip(0, 1) * 255 + 0.5).astype("u1"), 1.0)


def ecris_glb(chemin, v, tete, morceaux, ombre=None, formes=None):
    bin_, vues, acc, images, mats, prims = bytearray(), [], [], [], [], []

    def ajoute(b, cible=None):
        while len(bin_) % 4:
            bin_.append(0)
        vues.append(dict(buffer=0, byteOffset=len(bin_), byteLength=len(b), **({"target": cible} if cible else {})))
        bin_.extend(b)
        return len(vues) - 1

    N = normales(v, tete.tris) * tete.signe
    # Expressions : pour chacune, de combien bouge chaque point (et sa normale).
    formes = formes or {}
    ecarts = [(d, normales(v + d, tete.tris) * tete.signe - N) for d in formes.values()]
    for nom, f, tex, rug in morceaux:
        T, U = tete.tris[f].reshape(-1), tete.uvs[f].reshape(-1, 2)
        cle, prem, inv = np.unique(np.c_[T, np.round(U * 1e6)].astype(np.int64), axis=0, return_index=True, return_inverse=True)
        inv = inv.ravel()
        i, uv = T[prem], U[prem].copy()
        uv[:, 1] = 1 - uv[:, 1]
        attr = {}
        for k, x in (("POSITION", v[i]), ("NORMAL", N[i]), ("TEXCOORD_0", uv)):
            x = x.astype("<f4")
            a = dict(bufferView=ajoute(x.tobytes(), 34962), componentType=5126, count=len(x), type="VEC%d" % x.shape[1])
            if k == "POSITION":
                a.update(min=x.min(0).tolist(), max=x.max(0).tolist())
            acc.append(a)
            attr[k] = len(acc) - 1
        cibles = []
        for dv, dn in ecarts:
            c = {}
            for k, x in (("POSITION", dv[i]), ("NORMAL", dn[i])):
                x = x.astype("<f4")
                acc.append(dict(bufferView=ajoute(x.tobytes(), 34962), componentType=5126, count=len(x), type="VEC3", **(dict(min=x.min(0).tolist(), max=x.max(0).tolist()) if k == "POSITION" else {})))
                c[k] = len(acc) - 1
            cibles.append(c)
        acc.append(dict(bufferView=ajoute(inv.astype("<u4").tobytes(), 34963), componentType=5125, count=len(inv), type="SCALAR"))
        png = cv2.imencode(".png", tex[:, :, ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 6 if chemin else 1])[1].tobytes()
        images.append(dict(bufferView=ajoute(png), mimeType="image/png", name=nom))
        mats.append(dict(name=nom, pbrMetallicRoughness=dict(baseColorTexture=dict(index=len(images) - 1), metallicFactor=0, roughnessFactor=rug)))
        if nom.startswith("oeil"):
            # Le reflet est deja dans la photo : sans ca, l'iris en creux renvoie un voile gris.
            mats[-1]["extensions"] = dict(KHR_materials_specular=dict(specularFactor=0.2))
        if nom == "peau" and ombre is not None:
            images.append(dict(bufferView=ajoute(cv2.imencode(".png", ombre)[1].tobytes()), mimeType="image/png", name="ombre"))
            mats[-1]["occlusionTexture"] = dict(index=len(images) - 1)
        prims.append(dict(attributes=attr, indices=len(acc) - 1, material=len(mats) - 1, **(dict(targets=cibles) if cibles else {})))
    while len(bin_) % 4:
        bin_.append(0)
    g = dict(asset=dict(version="2.0", generator="Caboche (GNM + projection photo)", extras=dict(yeux=VERSION_CREUX)), extensionsUsed=["KHR_materials_specular"], scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, name="tete")], meshes=[dict(primitives=prims, **(dict(weights=[0] * len(formes), extras=dict(targetNames=list(formes))) if formes else {}))], buffers=[dict(byteLength=len(bin_))], bufferViews=vues, accessors=acc, images=images, materials=mats, samplers=[{}], textures=[dict(source=k, sampler=0) for k in range(len(images))])
    j = json.dumps(g).encode()
    j += b" " * (-len(j) % 4)
    b = (struct.pack("<4sII", b"glTF", 2, 28 + len(j) + len(bin_)) + struct.pack("<I4s", len(j), b"JSON") + j + struct.pack("<I4s", len(bin_), b"BIN\0") + bytes(bin_))
    if chemin is None:
        return b
    Path(chemin).write_bytes(b)


def rendu(cam, tete, morceaux, K, ss, fond=(38, 42, 50)):
    """Petit rendu logiciel pour l'apercu."""
    pix = cam[:, :2] / cam[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
    N = normales(cam, tete.tris) * tete.signe
    quoi = np.full(len(tete.tris), -1)
    for k, p in enumerate(morceaux):
        quoi[p[1]] = k
    ok = np.where(quoi >= 0)[0]
    ident, bary, _ = raster(pix, cam[:, 2], tete.tris[ok], ss, ss)
    m = ident >= 0
    tri = tete.tris[ok][ident[m]]
    b = bary[m] / cam[tri, 2]
    b /= b.sum(1, keepdims=True)
    uv = np.einsum("nk,nkc->nc", b, tete.uvs[ok][ident[m]])
    n = np.einsum("nk,nkc->nc", b, N[tri])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    q = quoi[ok][ident[m]]
    col = np.zeros((m.sum(), 3))
    for k, p in enumerate(morceaux):
        s = q == k
        if s.any():
            hh, ww = p[2].shape[:2]
            col[s] = par_blocs(p[2], uv[s] * [ww, -hh] + [0, hh])
    lum = 0.66 + 0.34 * np.clip(n @ np.array([-0.3, -0.4, -0.87]), 0, 1) + 0.12 * np.clip(n @ np.array([0.7, -0.1, -0.7]), 0, 1)
    img = np.full((ss, ss, 3), fond, float)
    img[m] = srgb(lineaire(col / 255) * lum[:, None]) * 255
    return img.clip(0, 255).astype("u1")


def vue_photo(tete, rgb, cam, K, morceaux, n):
    """La photo recadree, et la tete 3D vue exactement du meme endroit."""
    pix = cam[:, :2] / cam[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
    haut = pix[tete.crane]
    cote = np.ptp(haut, axis=0).max() * 1.25
    c = (haut.max(0) + haut.min(0)) / 2 + [0, 0.05 * cote]
    M = np.array([[n / cote, 0, n / 2 - c[0] * n / cote], [0, n / cote, n / 2 - c[1] * n / cote]])
    a = cv2.warpAffine(rgb, M, (n, n), flags=cv2.INTER_AREA, borderValue=(38, 42, 50))
    K2 = np.array([[K[0, 0] * n / cote, 0, (K[0, 2] - c[0]) * n / cote + n / 2], [0, K[1, 1] * n / cote, (K[1, 2] - c[1]) * n / cote + n / 2], [0, 0, 1]])
    return a, rendu(cam, tete, morceaux, K2, n)


def fabrique(tete, photos, export, neutre, dossier_onnx, sortie, taille=2048, relief=0.75, dit=lambda quoi: None, formes=None):
    """photos : liste de (image, sommets dans le repere camera, K, vue de dos), la principale en premier."""
    sortie = Path(sortie)
    vues = []
    photos = sorted(photos, key=lambda p: p[3])  # les vues de dos a la fin
    for i, (rgb, cam, K, dos) in enumerate(photos):
        dit("Lecture de la photo %d sur %d" % (i + 1, len(photos)))
        pix = cam[:, :2] / cam[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
        if dos and not all(v["rase"] for v in vues):
            dit("Vue de dos ignorée : la tête n'est pas rasée")
            continue
        classe = analyse_dos(tete, rgb, cam, K) if dos else analyse(rgb, pix[tete.g["hockey_mask"]], dossier_onnx)
        v = etudie(tete, rgb, classe, cam, K, relief, dos)
        v.update(rgb=rgb, classe=classe)
        vues.append(v)
    p = vues[0]
    dit("Assemblage de la peau")
    peau, couverture = texture_peau(tete, vues, taille)
    g, tg = texture_oeil(tete, "left_eye", p["rgb"], p["classe"], p["cam"], p["cam"], p["pix"], p["K"])
    d, td = texture_oeil(tete, "right_eye", p["rgb"], p["classe"], p["cam"], p["cam"], p["pix"], p["K"])
    morceaux = parties(tete, peau, g, d)
    dit("Écriture des fichiers")
    ombre = carte_ombre(tete)
    ecris_glb(sortie / "tete.glb", export, tete, morceaux, ombre, formes)
    ecris_glb(sortie / "tete_neutre.glb", neutre, tete, morceaux, ombre)
    cv2.imwrite(str(sortie / "tete_peau.png"), peau[:, :, ::-1])
    dit("Dessin de l'aperçu")
    n = 700
    rang = list(vue_photo(tete, p["rgb"], p["cam"], p["K"], morceaux, n))
    # Puis la tete seule, vue de loin comme avec un teleobjectif.
    milieu = (export[tete.g["skin_exterior"]].max(0) + export[tete.g["skin_exterior"]].min(0)) / 2
    f = 12.0 * n / 0.36
    for a in (40, -40, 90):
        R = np.diag([1.0, -1, -1]) @ cv2.Rodrigues(np.array([0, np.radians(a), 0]))[0]
        rang.append(rendu((export - milieu) @ R.T + [0, 0, 12.0], tete, morceaux, np.array([[f, 0, n / 2], [0, f, n / 2], [0, 0, 1]]), n))
    lignes = [np.hstack(rang)]
    if len(vues) > 1:
        autres = [x for v in vues[1:] for x in vue_photo(tete, v["rgb"], v["cam"], v["K"], morceaux, n)]
        for i in range(0, len(autres), 4):
            r = autres[i : i + 4]
            lignes.append(np.hstack(r + [np.full((n, n * (5 - len(r)), 3), (38, 42, 50), "u1")]))
    cv2.imwrite(str(sortie / "apercu.jpg"), np.vstack(lignes)[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 94])
    return dict(couverture=couverture, iris=[tg.tolist(), td.tolist()])
