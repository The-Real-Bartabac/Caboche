"""Photo -> tete 3D : calage avec GNM (Google), puis projection de la photo."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
MODELES = RACINE / "modeles"
os.environ.setdefault("JAX_PLATFORMS", "cpu")
ANALYSE = {
    "resnet18_v2.onnx": "e2be78c67f667d59d2ab4a21071b00954824c4c3b329dd92593afd319dd70a16",
    "segformer_b0.onnx": "4054872cbc2e7a3c3c7249ecc5339ea3ee0781df20bf6a9210ba2cd26d42c04a",
}


def dis(*a):
    print(time.strftime("[%H:%M:%S]"), *a, flush=True)


def prepare():
    """Google GNM (code) et modeles d'analyse du visage."""
    src = ICI / "gnm_source"
    if not (src / "gnm" / "prediction").is_dir():
        with zipfile.ZipFile(ICI / "gnm_source.zip") as z:
            z.extractall(src)
    sys.path.insert(0, str(src))
    MODELES.mkdir(exist_ok=True)
    for nom, somme in ANALYSE.items():
        p = MODELES / nom
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == somme:
            continue
        dis("Telechargement", nom)
        tmp = p.with_suffix(".part")
        with urllib.request.urlopen("https://github.com/yakhyo/face-parsing/releases/download/weights/" + nom, timeout=60) as r, tmp.open("wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != somme:
            tmp.unlink()
            raise RuntimeError("Fichier abime : " + nom + ". Relance.")
        tmp.replace(p)


def plein_regime():
    """Windows relegue les fenetres d'arriere-plan sur les coeurs lents ; ici c'est le navigateur qui est devant."""
    if os.name != "nt":
        return
    import ctypes

    class Bride(ctypes.Structure):
        _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]

    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        moi, b = k.GetCurrentProcess(), Bride(1, 1, 0)
        k.SetProcessInformation(moi, 4, ctypes.byref(b), ctypes.sizeof(b))
        k.SetPriorityClass(moi, 0x8000)
    except Exception as e:
        dis("Reglage de vitesse refuse par Windows :", e)


def compteur(fini):
    """Affiche la taille telechargee, pour ne pas laisser l'ecran muet."""
    avant = None
    while not fini.wait(10):
        try:
            n = sum(f.stat().st_size for f in MODELES.rglob("*") if f.is_file()) // 10**6
        except OSError:
            continue
        if avant is not None and n != avant:
            dis("  modeles sur le disque : %d Mo" % n)
        avant = n


def ouvre_modele(carte):
    """Le modele de reperes, sur la carte graphique ou sur le processeur."""
    from gnm.prediction.models import catalog
    from gnm.prediction.predictors import landmarks
    from gnm.prediction.predictors.backends import tflite
    from gnm.shape import gnm_numpy

    if carte:
        o = tflite.TFLiteOptions(accelerator="gpu")
    else:
        # Sans consigne, le moteur n'utilise pas tous les coeurs.
        o = tflite.TFLiteOptions(num_threads=max(1, min(8, (os.cpu_count() or 4) // 2)))
    return landmarks.LandmarkModel.from_remote(version=gnm_numpy.GNMMajorVersion.V4, variant=gnm_numpy.GNMVariant.HEAD, preset=catalog.LandmarkModelPreset.VIT_LARGE, cache_dir=MODELES / "google", backend_options=o)


def essai_carte():
    """Lance dans un programme a part : la carte donne-t-elle les memes points que le processeur ?"""
    import cv2
    import numpy as np

    with np.load(ICI / "temoin.npz") as z:
        rgb, attendu = cv2.imdecode(z["png"], 1)[:, :, ::-1].copy(), z["points"]
    m = ouvre_modele(True)
    r = reperes(m, rgb)
    if r is None:
        raise SystemExit("la carte ne trouve pas le visage temoin")
    t = time.time()
    r = reperes(m, rgb)
    t = time.time() - t
    d = np.linalg.norm(r[0] - attendu, axis=1) / np.linalg.norm(np.ptp(attendu, axis=0))
    dis("  Ecart avec le processeur : %.3f %% en median, %.3f %% au pire ; %.1f s par tete" % (100 * np.median(d), 100 * d.max(), t))
    if np.median(d) > 0.002 or np.percentile(d, 99) > 0.02:
        raise SystemExit("la carte ne donne pas les bons points")


def carte_utilisable():
    """Essaie la carte une fois, note le verdict. En cas d'echec, reessaie aux lancements suivants (3 fois au plus)."""
    import importlib.metadata

    note = MODELES / "carte_graphique.json"
    version = importlib.metadata.version("ai-edge-litert")
    try:
        d = json.loads(note.read_text(encoding="utf-8"))
        if d["version"] != version:
            raise ValueError
    except Exception:
        d = dict(version=version, bonne=False, echecs=0)
    if d["bonne"] or d["echecs"] >= 3:
        return d["bonne"]
    dis("Premier essai de la carte graphique, une minute ou deux... / First test of the graphics card, a minute or two...")
    try:
        # A part : si le pilote plante, seul cet essai s'arrete.
        p = subprocess.run([sys.executable, "-u", str(ICI / "tete.py"), "--essai-carte"], timeout=300)
        d["bonne"] = p.returncode == 0
    except subprocess.TimeoutExpired:
        dis("  Trop long.")
    d["echecs"] += not d["bonne"]
    note.write_text(json.dumps(d), encoding="utf-8")
    dis("  Carte graphique validee." if d["bonne"] else "  Carte graphique ecartee, on reste sur le processeur.")
    return d["bonne"]


class Reperage:
    """Le modele de reperes ; si la carte lache en route, on continue sur le processeur."""

    def __init__(self):
        self.sur_carte = False
        self.modele = None
        if carte_utilisable():
            try:
                self.modele = ouvre_modele(True)
                self.sur_carte = True
            except Exception as e:
                dis("  La carte ne repond pas (memoire pleine ?), on passe au processeur :", str(e)[:200])
        if self.modele is None:
            self.modele = ouvre_modele(False)
        dis("Reperage sur", "la carte graphique" if self.sur_carte else "le processeur")

    @property
    def decoder(self):
        return self.modele.decoder

    def reperes(self, rgb):
        try:
            return reperes(self.modele, rgb)
        except Exception as e:
            if not self.sur_carte:
                raise
            dis("  La carte a lache, on continue sur le processeur :", str(e)[:200])
            self.modele, self.sur_carte = None, False
            self.modele = ouvre_modele(False)
            return reperes(self.modele, rgb)


def charge():
    """Charge (et telecharge la premiere fois) les deux modeles de Google."""
    from gnm.shape import gnm_numpy

    cache = MODELES / "google"
    dis("Modele de tete GNM (54 Mo la premiere fois)")
    if not list(cache.rglob("gnm_head.npz")):
        gnm_numpy.GNM.from_remote(version=gnm_numpy.GNMMajorVersion.V4, variant=gnm_numpy.GNMVariant.HEAD, cache_dir=cache)
    dis("Modele de reperes / Landmark model (1,6 Go / GB la premiere fois / the first time)")
    if not list((cache / "v4_0" / "landmarks").rglob("model.tflite")):
        ouvre_modele(False)
    return Reperage()


def reperes(modele, rgb):
    """729 points du visage, avec leur precision. Essaie aussi sans detection prealable pour les profils."""
    import numpy as np
    from gnm.prediction.predictors.detectors import iterative_detector

    boites = iterative_detector.IterativeDetector(model=modele).predict_from_image(rgb)
    if not boites:
        return None
    p = modele.predict_from_image(rgb, roi=modele.roi_from_box(boites[0]))
    xy = np.asarray(p.image_coordinates[0], float)
    if not np.isfinite(xy).all():
        return None
    s = np.ones(len(xy))
    if p.image_sigmas is not None:
        s = np.sqrt((np.asarray(p.image_sigmas[0], float) ** 2).reshape(len(xy), -1).mean(1))
    w = np.median(s) / np.maximum(s, 1e-3)
    return xy, np.clip(w**2, 0.01, 3)


def reperes_gardes(modele, rgb):
    """Memes reperes, gardes sur le disque : une photo deja vue n'est pas recalculee."""
    import numpy as np

    d = MODELES / "reperes_photos"
    p = d / (hashlib.sha256(str(rgb.shape).encode() + rgb.tobytes()).hexdigest()[:32] + ".npz")
    if p.is_file():
        try:
            with np.load(p) as z:
                return z["xy"], z["poids"]
        except Exception:
            pass
    r = modele.reperes(rgb)
    if r is not None:
        d.mkdir(parents=True, exist_ok=True)
        np.savez(p, xy=r[0], poids=r[1])
    return r


def decoupe(rgb):
    """Une planche (plusieurs fois la meme personne cote a cote) -> une image par tete. Sinon l'image telle quelle."""
    import cv2
    import numpy as np

    h, w = rgb.shape[:2]
    if w < 1.25 * h:
        return [rgb]
    e = 400 / h
    p = cv2.GaussianBlur(cv2.resize(rgb, (round(w * e), 400), interpolation=cv2.INTER_AREA), (0, 0), 1.5)
    lab = cv2.cvtColor(p, cv2.COLOR_RGB2LAB).astype(float)
    # Le fond se lit en haut de chaque colonne ; les tetes sont ce qui en differe dans la moitie haute.
    fond = np.median(lab[4:16], axis=0)
    plein = (np.linalg.norm(lab[:220] - fond, axis=2) > 14).sum(0) > 12
    bords = np.flatnonzero(np.diff(np.r_[0, plein.astype(int), 0]))
    morceaux = [(a, b) for a, b in zip(bords[::2], bords[1::2]) if b - a > 0.2 * 400]
    larges = [b - a for a, b in morceaux]
    if not 2 <= len(morceaux) <= 8 or max(larges) > 2 * min(larges):
        return [rgb]
    traits = [0] + [round((a[1] + b[0]) / 2 / e) for a, b in zip(morceaux, morceaux[1:])] + [w]
    # Une ligne de separation nette pres du milieu : on coupe dessus.
    saut = np.abs(np.diff(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)[: h // 4].astype(float), axis=1)).mean(0)
    for i in range(1, len(traits) - 1):
        a, b = round(morceaux[i - 1][1] / e) + 4, round(morceaux[i][0] / e) - 4
        if b - a > 8:
            zone = saut[a:b]
            if zone.max() > 4 * np.median(zone) + 0.5:
                traits[i] = a + int(zone.argmax()) + 1
    return [rgb[:, a:b].copy() for a, b in zip(traits, traits[1:])]


def focale(im):
    """Focale en part du grand cote, lue dans la photo si l'appareil l'a notee."""
    try:
        e = im.getexif().get_ifd(0x8769)
        f = float(e.get(0xA405) or 0)
    except Exception:
        f = 0
    return f / 36 if 10 < f < 400 else None


# Celles-ci remplacent l'expression de la photo ; les autres (parole, clignement) s'ajoutent a n'importe laquelle.
ENTIERES = ("Joie", "Surprise", "Degout", "Souffler", "Gauche")


def expressions(complet, ident, export, neutre):
    """De combien bouge chaque point pour chaque expression (tirees du generateur de Google)."""
    import numpy as np

    formes = {"Repos": neutre - export}
    with np.load(ICI / "expressions.npz") as z:
        for k in z.files:
            formes[k] = complet.pose(ident, z[k].astype(float), np.zeros((len(complet.parents), 3)), np.zeros(3))[0] - (export if k in ENTIERES else neutre)
    return formes


def remet_a_jour(dossier, fichier, tete, _garde={}):
    """Le .glb d'un resultat, tel que la version d'aujourd'hui l'ecrirait. Le fichier ne change pas."""
    import calage
    import numpy as np
    import projection

    p = dossier / fichier
    cle = (str(p), p.stat().st_mtime)
    if cle in _garde:
        return _garde[cle]
    b = p.read_bytes()
    j = json.loads(b[20 : 20 + int.from_bytes(b[12:16], "little")])
    if j["asset"].get("extras", {}).get("yeux", 0) < projection.VERSION_CREUX:
        with np.load(dossier / "calage.npz") as z:
            ident, export, neutre = z["identite"], z["photo"].astype(float), z["neutre"].astype(float)
        if fichier == "tete.glb":
            complet = calage.Modele(next((MODELES / "google").rglob("gnm_head.npz")))
            b = projection.refais_glb(b, tete, export, expressions(complet, ident, export, neutre))
        else:
            b = projection.refais_glb(b, tete, neutre)
        while len(_garde) > 3:
            _garde.pop(next(iter(_garde)))
        _garde[cle] = b
    return b


def une_tete(nom, photos, modele, relief, texture, suivi=None, ouvre=True):
    """suivi(evenement, **infos) : appele a chaque avancee, pour l'interface. Une exception y arrete le travail."""
    import copy

    import calage
    import numpy as np
    import projection
    from PIL import Image, ImageOps

    signale = suivi or (lambda *a, **k: None)
    t = time.time()
    dis("=== %s : %d photo(s)" % (nom, len(photos)))
    npz = next((MODELES / "google").rglob("gnm_head.npz"))
    indices = modele.decoder.metadata.landmark_indices
    pieces = []
    for p in photos[:8]:
        brut = Image.open(p)
        f = focale(brut)
        im = ImageOps.exif_transpose(brut).convert("RGB")
        bouts = decoupe(np.asarray(im))
        if len(bouts) > 1:
            dis("  %s : planche de %d tetes, je la decoupe" % (p.name, len(bouts)))
            f = None
        for j, bout in enumerate(bouts):
            im = Image.fromarray(bout)
            im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            pieces.append((p.name if len(bouts) == 1 else "%s, tete %d" % (p.name, j + 1), np.asarray(im).copy(), f))
    signale("decoupe", images=[x[1] for x in pieces], titres=[x[0] for x in pieces])

    complet = calage.Modele(npz)
    m = calage.Modele(npz, indices)

    def tete_droite(ident, v, repos=False):
        droit = np.zeros_like(v.rot)
        if not repos:
            droit[2:] = v.rot[2:]
        return complet.pose(ident, (0 if repos else 1) * v.expr, droit, np.zeros(3))[0]

    vues, images, noms, rangs = [], [], [], []
    for i, (titre, rgb, f) in enumerate(pieces):
        signale("cherche", tete=i)
        debut = time.time()
        r = reperes_gardes(modele, rgb)
        if r is None:
            dis("  %s : visage introuvable, image ignoree" % titre)
            signale("visage", tete=i, points=None)
            continue
        vues.append(calage.Vue(*r, rgb.shape[1::-1], f))
        images.append(rgb)
        noms.append(titre)
        rangs.append(i)
        dis("  %s : visage trouve en %.1f s%s" % (titre, time.time() - debut, "" if f is None else ", objectif lu dans la photo"))
        signale("visage", tete=i, points=r[0] / rgb.shape[1::-1])
        if suivi and i < len(pieces) - 1 and time.time() - debut > 3:
            # Premiere ebauche avec les visages deja trouves, pour la montrer tout de suite.
            essai = copy.deepcopy(vues)
            signale("ebauche", sommets=tete_droite(calage.cale(m, essai), min(essai, key=lambda v: abs(v.lacet)), True))
    if vues and all(calage.depart(m, v) for v in vues):
        dis("Il faut au moins une vue du visage.")
        return False
    if not vues:
        dis("Aucun visage utilisable.")
        return False
    signale("calage")
    while True:
        ident = calage.cale(m, vues)
        parts = [v.ecart / v.etendue for v in vues]
        pire = int(np.argmax(parts))
        if len(vues) == 1 or parts[pire] < 0.012:
            break
        dis("  %s ne colle pas avec les autres, photo ignoree" % noms[pire])
        signale("ecartee", tete=rangs[pire])
        for x in (vues, images, noms, rangs):
            x.pop(pire)
    ordre = sorted(range(len(vues)), key=lambda k: abs(vues[k].lacet))
    for k in ordre:
        v = vues[k]
        dis("  %s : tournee de %d degres, prise a %.1f m, ecart %.1f pixels" % (noms[k], round(v.lacet), v.distance, v.ecart))
        signale("mesure", tete=rangs[k], angle=round(v.lacet), distance=float(v.distance), ecart=float(v.ecart))
    v = vues[ordre[0]]
    export, neutre = tete_droite(ident, v), tete_droite(ident, v, True)
    signale("forme", sommets=export)
    tete = projection.Tete(npz)
    n = 1
    while (RACINE / "resultats" / ("%s %d" % (nom, n))).exists():
        n += 1
    sortie = RACINE / "resultats" / ("%s %d" % (nom, n))
    sortie.mkdir(parents=True)
    lot = [(images[k], complet.pose(ident, vues[k].expr, vues[k].rot, vues[k].tr)[0], vues[k].K(), bool(vues[k].dos)) for k in ordre]
    np.savez_compressed(sortie / "calage.npz", identite=ident, expression=v.expr, neutre=neutre, photo=export,
                        noms=np.array([noms[k] for k in ordre]), K=np.stack([x[2] for x in lot]), cameras=np.stack([x[1] for x in lot]))
    formes = expressions(complet, ident, export, neutre)
    dis("  Pose de la photo sur la tete...")
    infos = projection.fabrique(tete, lot, export, neutre, MODELES, sortie, texture, relief, lambda quoi: signale("peau", quoi=quoi), formes)
    dis("  Peau venant des photos : %d %%" % (100 * infos["couverture"]))
    dis("  Termine en %d s : %s" % (time.time() - t, sortie))
    signale("fini", sortie=sortie, couverture=infos["couverture"])
    if ouvre and os.name == "nt":
        os.startfile(sortie / "apercu.jpg")
        os.startfile(sortie)
    return sortie


def main():
    a = argparse.ArgumentParser()
    a.add_argument("photos", nargs="*", help="Plusieurs photos = la meme personne")
    a.add_argument("--preparer", action="store_true")
    a.add_argument("--essai-carte", action="store_true")
    a.add_argument("--relief", type=float, default=0.75, help="Part des ombres retirees (0 a 1)")
    a.add_argument("--texture", type=int, default=2048)
    o = a.parse_args()
    if o.essai_carte:
        prepare()
        return essai_carte()
    lots = []
    if not o.preparer:
        def bonnes(d):
            return sorted(p for p in d.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))

        donnees = [Path(p) for p in o.photos]
        dossiers = [p for p in donnees if p.is_dir()]
        seules = [p for p in donnees if p.is_file()]
        if seules:
            lots.append((seules[0].stem, seules))
        if not donnees:
            base = RACINE / "photos"
            lots += [(p.stem, [p]) for p in bonnes(base)]
            dossiers = sorted(p for p in base.iterdir() if p.is_dir())
        lots += [(d.name, bonnes(d)) for d in dossiers if bonnes(d)]
        if not lots:
            raise SystemExit("Aucune photo. Mets-en une dans le dossier 'photos'.")
    plein_regime()
    prepare()
    fini = threading.Event()
    threading.Thread(target=compteur, args=(fini,), daemon=True).start()
    modele = charge()
    fini.set()
    if o.preparer:
        dis("TOUT EST PRET / ALL SET")
        return
    if not all([une_tete(n, p, modele, o.relief, o.texture) for n, p in lots]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
