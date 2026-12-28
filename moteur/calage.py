"""Cale une seule tete GNM sur une ou plusieurs photos de la meme personne.

Chaque photo garde sa pose, son expression et son objectif ; la forme du crane et du visage est commune.
"""
import numpy as np
from scipy.spatial.transform import Rotation

BRUIT = 0.0035  # erreur normale d'un repere, en part de la taille du visage
ROBUSTE = 2.0


class Modele:
    def __init__(self, npz, indices=None):
        z = np.load(npz)
        n = len(z["template_vertex_positions"])
        i = slice(None) if indices is None else np.asarray(indices)
        self.v = z["template_vertex_positions"][i].astype(float)
        self.B = z["vertex_identity_basis"][:, i].astype(float)
        self.E = z["expression_basis"][:, i].astype(float)
        self.J = z["template_joint_positions"].astype(float)
        self.JB = z["joint_identity_basis"].astype(float)
        self.S = z["skinning_weights"][:, i].astype(float)
        self.C = z["pose_correctives_regressor"].reshape(-1, n, 3)[:, i].astype(float)
        self.parents = z["joint_parent_indices"].astype(int)
        self.noms = [str(s) for s in z["identity_names"]]
        self.expr = [str(s) for s in z["expression_names"]]
        self.visage = (z["vertex_groups"][[str(s) for s in z["vertex_group_names"]].index("hockey_mask")] > 0.5)[i]

    def pose(self, ident, expr, rot, tr):
        J = self.J + np.tensordot(ident, self.JB, 1)
        L = Rotation.from_rotvec(rot).as_matrix()
        R, t = [], []
        for j, p in enumerate(self.parents):
            if p < 0 or p == j:
                R.append(L[j])
                t.append(J[j])
            else:
                R.append(R[p] @ L[j])
                t.append(t[p] + R[p] @ (J[j] - J[p]))
        R = np.stack(R)
        c = np.stack([t[j] - R[j] @ J[j] for j in range(len(R))])
        x = self.v + np.tensordot(ident, self.B, 1) + np.tensordot(expr, self.E, 1) + np.tensordot((L - np.eye(3)).ravel(), self.C, 1)
        A = np.tensordot(self.S.T, R, 1)
        return np.einsum("vab,vb->va", A, x) + self.S.T @ c + tr, A


    def decale(self, rot):
        """Effet de chaque composante de forme sur la translation des articulations."""
        L = Rotation.from_rotvec(rot).as_matrix()
        R, t = [], []
        for j, p in enumerate(self.parents):
            J = self.JB[:, j]
            if p < 0 or p == j:
                R.append(L[j])
                t.append(J)
            else:
                R.append(R[p] @ L[j])
                t.append(t[p] + (J - self.JB[:, p]) @ R[p].T)
        return np.stack([t[j] - self.JB[:, j] @ R[j].T for j in range(len(R))], 1)


class Vue:
    def __init__(self, points, poids, taille, focale=None):
        """focale en part du plus grand cote de l'image ; None = inconnue."""
        self.p = np.asarray(points, float)
        self.w = np.sqrt(np.clip(np.asarray(poids, float), 0, None))
        self.w0 = self.w
        self.c = np.array(taille, float) / 2
        self.connue = focale is not None
        self.f0 = (focale or 2.4) * max(taille)
        self.etendue = np.linalg.norm(np.ptp(self.p[self.w > 0], axis=0))

    def K(self):
        f = self.f0 * np.exp(self.zoom)
        return np.array([[f, 0, self.c[0]], [0, f, self.c[1]], [0, 0, 1]])

    def pixels(self, x):
        return x[:, :2] / x[:, 2:] * self.f0 * np.exp(self.zoom) + self.c


def depart(m, vue):
    """Pose rigide de depart, en essayant plusieurs orientations."""
    import cv2

    K = np.array([[vue.f0, 0, vue.c[0]], [0, vue.f0, vue.c[1]], [0, 0, 1.0]])
    bon = vue.w > 0.3 * np.median(vue.w[vue.w > 0])
    mieux = None
    for lacet in (0, 45, -45, 85, -85, 135, -135, 180):
        R0 = Rotation.from_euler("x", 180, degrees=True) * Rotation.from_euler("y", lacet, degrees=True)
        r = R0.as_rotvec().reshape(3, 1).copy()
        x = m.v @ R0.as_matrix().T
        ech = np.linalg.norm(np.ptp(x[:, :2], axis=0)) * vue.f0 / vue.etendue
        q = np.r_[((vue.p.mean(0) - vue.c) / vue.f0 * ech), ech]
        t = (q - x.mean(0)).reshape(3, 1)
        ok, r, t = cv2.solvePnP(m.v[bon], vue.p[bon], K, None, r, t, True, cv2.SOLVEPNP_ITERATIVE)
        if not ok or not np.isfinite(t).all():
            continue
        q = m.v @ cv2.Rodrigues(r)[0].T + t.ravel()
        if q[:, 2].min() <= 0:
            continue
        e = np.median(np.linalg.norm((q[:, :2] / q[:, 2:] * vue.f0 + vue.c - vue.p)[bon], axis=1))
        if mieux is None or e < mieux[0]:
            mieux = (e, r.ravel(), t.ravel())
    _, r, t = mieux
    vue.rot = np.zeros((len(m.parents), 3))
    vue.rot[0] = r
    R = Rotation.from_rotvec(r).as_matrix()
    vue.tr = t + R @ m.J[0] - m.J[0]
    vue.expr = np.zeros(len(m.E))
    vue.zoom = 0.0
    vue.dos = bool(R[2, 2] > 0.35)
    return vue.dos


def cale(m, vues, tours=30, dit=print):
    """Gauss-Newton robuste sur toutes les photos a la fois."""
    for v in vues:
        depart(m, v)
        # Vue de dos : les reperes du visage sont devines a travers le crane, ils comptent peu.
        v.w = v.w0 * np.where(m.visage & v.dos, 0.2, 1)
    ident = np.zeros(len(m.B))
    ni, ne, nj = len(m.B), len(m.E), 3 * len(m.parents)
    # Forme et expression restent dans la norme humaine (ecart-type 1).
    pi = np.where([n.startswith("teeth") for n in m.noms], 1e4, 1.0)
    pe = np.full(ne, 4.0)
    pr = np.r_[np.full(3, 1e-6), np.full(3, 1 / 0.2**2), np.full(nj - 6, 1 / 0.25**2)]
    np_ = ne + nj + 3 + 1

    def cout(ident, etats):
        s = pi @ ident**2
        for v, (e, r, t, z) in zip(vues, etats):
            v.zoom = z
            x, _ = m.pose(ident, e, r, t)
            d = np.linalg.norm(v.pixels(x) - v.p, axis=1) / (BRUIT * v.etendue)
            s += (v.w**2 * 2 * ROBUSTE**2 * (np.sqrt(1 + (d / ROBUSTE) ** 2) - 1)).sum()
            s += pe @ e**2 + pr @ r.ravel() ** 2 + z**2 / v.sz**2
        return s

    for v in vues:
        v.sz = 0.02 if v.connue else 0.05
    etats = [(v.expr, v.rot, v.tr, v.zoom) for v in vues]
    actuel = cout(ident, etats)
    for tour in range(tours):
        n = ni + np_ * len(vues)
        H, g = np.zeros((n, n)), np.zeros(n)
        H[range(ni), range(ni)] = pi
        g[:ni] = -pi * ident
        for k, (v, (e, r, t, z)) in enumerate(zip(vues, etats)):
            v.zoom = z
            x, A = m.pose(ident, e, r, t)
            f = v.f0 * np.exp(z)
            D = np.zeros((len(x), 2, 3))
            D[:, 0, 0] = D[:, 1, 1] = f / x[:, 2]
            D[:, :, 2] = -f * x[:, :2] / x[:, 2:] ** 2
            DA = np.einsum("vab,vbc->vac", D, A)
            u = v.pixels(x)
            Ji = np.einsum("vab,ivb->via", DA, m.B)
            # Changer la forme deplace aussi les articulations.
            Ji += np.einsum("vab,ivb->via", D, np.einsum("jv,ijb->ivb", m.S, m.decale(r)))
            Je = np.einsum("vab,ivb->via", DA, m.E)
            Jr = []
            for j in range(nj):
                r2 = r.copy().ravel()
                r2[j] += 1e-5
                Jr.append((v.pixels(m.pose(ident, e, r2.reshape(-1, 3), t)[0]) - u) / 1e-5)
            Jp = np.concatenate([Je, np.stack(Jr, 1), D.transpose(0, 2, 1), (u - v.c)[:, None]], 1)
            s = 1 / (BRUIT * v.etendue)
            d = (v.p - u) * s
            w = v.w * (1 + (np.linalg.norm(d, axis=1) / ROBUSTE) ** 2) ** -0.25
            Jt = (np.concatenate([Ji, Jp], 1) * (s * w)[:, None, None]).transpose(0, 2, 1).reshape(-1, ni + np_)
            y = (d * w[:, None]).ravel()
            a = np.r_[np.arange(ni), ni + k * np_ + np.arange(np_)]
            H[np.ix_(a, a)] += Jt.T @ Jt
            g[a] += Jt.T @ y
            pp = np.r_[pe, pr, np.full(3, 1e-6), 1 / v.sz**2]
            b = a[ni:]
            H[b, b] += pp
            g[b] -= pp * np.r_[e, r.ravel(), 0 * t, z]
        dx = np.linalg.solve(H, g)
        for pas in (1, 0.5, 0.25, 0.1, 0.03):
            i2 = ident + pas * dx[:ni]
            e2 = []
            for k, (e, r, t, z) in enumerate(etats):
                q = pas * dx[ni + k * np_ : ni + (k + 1) * np_]
                e2.append((e + q[:ne], r + q[ne : ne + nj].reshape(-1, 3), t + q[ne + nj : -1], z + q[-1]))
            c = cout(i2, e2)
            if c < actuel:
                break
        else:
            break
        fini = actuel - c < 1e-5 * actuel
        ident, etats, actuel = i2, e2, c
        if fini:
            break
    for v, (e, r, t, z) in zip(vues, etats):
        v.expr, v.rot, v.tr, v.zoom = e, r, t, z
        x, _ = m.pose(ident, e, r, t)
        ok = v.w > 0
        v.ecart = float(np.median(np.linalg.norm(v.pixels(x) - v.p, axis=1)[ok]))
        v.distance = float(x[:, 2].mean())
        R = Rotation.from_rotvec(r[0]) * Rotation.from_rotvec(r[1])
        nez = R.apply([0, 0, 1])
        v.lacet = float(np.degrees(np.arctan2(nez[0], -nez[2])))
    return ident
