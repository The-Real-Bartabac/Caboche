"""Interface locale : une page dans le navigateur, servie par ce PC pour ce PC seulement."""
import base64
import io
import json
import os
import queue
import re
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import tete

ICI = Path(__file__).resolve().parent
PAGE = ICI / "page"
PORTS = range(8765, 8775)
POIDS_MAX = 300 << 20
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png", ".glb": "model/gltf-binary"}
FICHIERS = ("apercu.jpg", "tete.glb", "tete_neutre.glb", "tete_peau.png")
ETAPES = ("decoupe", "visages", "forme", "peau")


class Arret(Exception):
    pass


class Atelier:
    """Le modele charge une fois, et un travail a la fois."""

    def __init__(self):
        self.verrou = threading.RLock()
        self.file = queue.Queue()
        self.modele = None
        self.moteur = dict(etat="chargement", erreur=None)
        self.travail = None
        self.stop = False
        self.formes = {}
        self.images = {}
        self.vignettes = {}
        self.base = None
        self.tete = None
        threading.Thread(target=self.boucle, daemon=True).start()

    # --- fil de travail ---
    def boucle(self):
        try:
            tete.prepare()
            self.prepare_argile()
            self.modele = tete.charge()
            self.moteur = dict(etat="pret", erreur=None, carte=getattr(self.modele, "sur_carte", None))
            tete.dis("Interface prete. / Ready.")
        except Exception as e:
            traceback.print_exc()
            self.moteur = dict(etat="panne", erreur=str(e) or type(e).__name__)
            return
        while True:
            nom, photos = self.file.get()
            try:
                if self.stop:
                    raise Arret
                if not tete.une_tete(nom, photos, self.modele, 0.75, 2048, self.suivi, ouvre=False):
                    self.echec("Aucun visage trouvé. Essaie avec des photos plus nettes, où le visage est entier et pas trop de profil.")
            except Arret:
                tete.dis("Arrete a la demande.")
                with self.verrou:
                    self.travail.update(etat="arrete")
            except Exception as e:
                traceback.print_exc()
                self.echec("Le programme a planté : %s. Ouvre un ticket sur GitHub avec la fin de journal.txt." % (str(e) or type(e).__name__))

    def echec(self, texte):
        with self.verrou:
            self.travail.update(etat="echec", erreur=texte)

    def prepare_argile(self):
        import numpy as np
        import projection

        npz = next((tete.MODELES / "google").rglob("gnm_head.npz"), None)
        if npz is None:
            return
        t = self.tete = projection.Tete(npz)
        f = t.faces("skin") | t.faces("left_eye", "eye_interiors") | t.faces("right_eye", "eye_interiors")
        with np.load(npz) as d:
            self.base = (d["template_vertex_positions"].astype("<f4").tobytes(), t.tris[f].astype("<u4").tobytes())

    def etape(self, cle, **k):
        """Passe a cette etape : les precedentes sont finies."""
        with self.verrou:
            for c in ETAPES:
                e = self.travail["etapes"][c]
                if c == cle:
                    if e["debut"] is None:
                        e["debut"] = time.time()
                    e.update(k)
                    return
                if e["fin"] is None:
                    e["fin"] = time.time()
                    e["debut"] = e["debut"] or e["fin"]

    def suivi(self, evenement, **k):
        if self.stop and evenement != "fini":
            raise Arret
        T = self.travail
        with self.verrou:
            if evenement == "decoupe":
                T["tetes"] = [dict(titre=x, etat="attente", l=im.shape[1], h=im.shape[0]) for x, im in zip(k["titres"], k["images"])]
                self.images = {(T["id"], i): im for i, im in enumerate(k["images"])}
                self.etape("visages")
            elif evenement == "cherche":
                T["tetes"][k["tete"]]["etat"] = "cherche"
            elif evenement == "visage":
                p = k["points"]
                T["tetes"][k["tete"]].update(etat="perdue" if p is None else "trouvee", points=None if p is None else [[round(float(a), 4), round(float(b), 4)] for a, b in p])
            elif evenement in ("ebauche", "forme"):
                T["forme"] += 1
                self.formes = {(T["id"], T["forme"]): k["sommets"].astype("<f4").tobytes()}
                if evenement == "forme":
                    self.etape("peau")
            elif evenement == "calage":
                self.etape("forme")
            elif evenement == "ecartee":
                T["tetes"][k["tete"]]["etat"] = "ecartee"
            elif evenement == "mesure":
                T["tetes"][k["tete"]].update(angle=k["angle"], ecart=round(k["ecart"], 1))
            elif evenement == "peau":
                T["etapes"]["peau"]["detail"] = k["quoi"]
            elif evenement == "fini":
                T["etapes"]["peau"]["fin"] = time.time()
                T.update(etat="fini", resultat=k["sortie"].name, couverture=round(100 * k["couverture"]))

    # --- demandes de la page ---
    def occupe(self):
        return self.travail is not None and self.travail["etat"] == "cours"

    def cree(self, nom, fichiers):
        from PIL import Image

        if not fichiers:
            raise ValueError("Ajoute au moins une image.")
        if len(fichiers) > 8:
            raise ValueError("8 images au maximum.")
        lus = []
        for f in fichiers:
            b = base64.b64decode(f["contenu"])
            try:
                with Image.open(io.BytesIO(b)) as im:
                    ext = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp", "MPO": ".jpg"}[im.format]
                    im.verify()
            except Exception:
                raise ValueError("« %s » n'est pas une image PNG, JPG ou WebP lisible." % str(f.get("nom", ""))[:80])
            lus.append((propre(Path(str(f.get("nom", ""))).stem) or "photo", ext, b))
        nom = propre(nom) or lus[0][0]
        with self.verrou:
            if self.occupe():
                raise ValueError("Une tête est déjà en cours.")
            noms, vus = [], set()
            for i, (base, ext, _) in enumerate(lus):
                n = base + ext
                if n.lower() in vus:
                    n = "%s %d%s" % (base, i + 1, ext)
                vus.add(n.lower())
                noms.append(n)
            # Meme nom et memes images : on reprend le dossier. Sinon on n'ecrase rien.
            k = 1
            while True:
                d = tete.RACINE / "photos" / (nom if k == 1 else "%s-%d" % (nom, k))
                if not d.exists():
                    break
                if d.is_dir() and sorted(p.name for p in d.iterdir()) == sorted(noms) and all((d / n).read_bytes() == x[2] for n, x in zip(noms, lus)):
                    break
                k += 1
            d.mkdir(parents=True, exist_ok=True)
            for n, x in zip(noms, lus):
                if not (d / n).exists():
                    (d / n).write_bytes(x[2])
            self.stop = False
            self.travail = dict(id=str(time.time_ns()), nom=d.name, etat="cours", debut=time.time(), erreur=None, tetes=[], forme=0, resultat=None, couverture=None,
                                etapes={c: dict(debut=None, fin=None, detail=None) for c in ETAPES})
            if self.moteur["etat"] == "pret":
                self.travail["etapes"]["decoupe"]["debut"] = time.time()
            self.file.put((d.name, [d / n for n in noms]))

    def etat(self):
        with self.verrou:
            if self.occupe() and self.moteur["etat"] == "panne":
                self.echec("Le moteur n'a pas démarré : %s" % self.moteur["erreur"])
            return dict(caboche=1, heure=time.time(), moteur=self.moteur, argile=self.base is not None, travail=self.travail)

    def resultats(self):
        d = tete.RACINE / "resultats"
        if not d.is_dir():
            return []
        r = [(p.stat().st_mtime, p.name) for p in d.iterdir() if (p / "tete.glb").is_file() and (p / "apercu.jpg").is_file()]
        return [dict(nom=n, date=t) for t, n in sorted(r, reverse=True)]

    def dossier(self, nom):
        """Uniquement un vrai dossier de resultats : le nom ne sert jamais de chemin."""
        for p in (tete.RACINE / "resultats").iterdir():
            if p.name == nom and p.is_dir():
                return p
        raise FileNotFoundError

    def vignette(self, nom):
        import cv2
        import numpy as np

        p = self.dossier(nom) / "apercu.jpg"
        cle = (nom, p.stat().st_mtime)
        if cle not in self.vignettes:
            a = cv2.imdecode(np.fromfile(p, "u1"), 1)
            v = cv2.resize(a[:700, 700:1400], (200, 200), interpolation=cv2.INTER_AREA)
            self.vignettes[cle] = cv2.imencode(".jpg", v, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
        return self.vignettes[cle]


def propre(nom):
    nom = re.sub(r"[^\w .\-]", " ", str(nom))
    nom = re.sub(r"\s+", " ", nom).strip(" .")[:60].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", nom):
        nom = "tete " + nom
    return nom


class Reponse(BaseHTTPRequestHandler):
    atelier = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def envoie(self, b, genre="application/json", code=200, garde=False):
        if not isinstance(b, bytes):
            b = json.dumps(b).encode()
        self.send_response(code)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "max-age=86400" if garde else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(b)

    def chez_nous(self):
        # Un site web ouvert a cote ne doit pas pouvoir parler a ce serveur.
        hote = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return hote in ("127.0.0.1", "localhost")

    def do_GET(self):
        try:
            if not self.chez_nous():
                return self.envoie(dict(erreur="refus"), code=403)
            A = self.atelier
            c = [unquote(x) for x in self.path.split("?")[0].strip("/").split("/")]
            if c == [""]:
                return self.envoie((PAGE / "index.html").read_bytes(), TYPES[".html"])
            if c[0] == "page" and len(c) == 2 and c[1] in ("app.js", "style.css"):
                return self.envoie((PAGE / c[1]).read_bytes(), TYPES[Path(c[1]).suffix])
            if c == ["etat"]:
                return self.envoie(A.etat())
            if c == ["resultats"]:
                return self.envoie(A.resultats())
            if c[0] == "argile" and len(c) == 2 and A.base:
                return self.envoie(A.base[dict(sommets=0, faces=1)[c[1]]], "application/octet-stream")
            if c[0] == "forme" and len(c) == 3:
                return self.envoie(A.formes[(c[1], int(c[2]))], "application/octet-stream")
            if c[0] == "tete" and len(c) == 3:
                import cv2

                im = A.images[(c[1], int(c[2]))]
                e = min(1, 640 / im.shape[0])
                im = cv2.resize(im, None, fx=e, fy=e, interpolation=cv2.INTER_AREA)
                return self.envoie(cv2.imencode(".jpg", im[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes(), TYPES[".jpg"], garde=True)
            if c[0] == "resultat" and len(c) == 3:
                if c[2] == "vignette.jpg":
                    return self.envoie(A.vignette(c[1]), TYPES[".jpg"])
                if c[2] in ("tete.glb", "tete_neutre.glb") and A.tete is not None:
                    return self.envoie(tete.remet_a_jour(A.dossier(c[1]), c[2], A.tete), TYPES[".glb"])
                if c[2] in FICHIERS:
                    return self.envoie((A.dossier(c[1]) / c[2]).read_bytes(), TYPES[Path(c[2]).suffix])
            self.envoie(dict(erreur="introuvable"), code=404)
        except (KeyError, ValueError, FileNotFoundError):
            self.envoie(dict(erreur="introuvable"), code=404)
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def do_POST(self):
        try:
            # L'en-tete maison oblige un autre site a demander la permission, qu'il n'aura pas.
            n = int(self.headers.get("Content-Length") or 0)
            if not self.chez_nous() or self.headers.get("X-Caboche") != "1" or not 0 <= n <= POIDS_MAX:
                self.close_connection = True
                return self.envoie(dict(erreur="Images trop lourdes (300 Mo au maximum)." if n > POIDS_MAX else "refus"), code=403)
            d = json.loads(self.rfile.read(n) or b"{}")
            A = self.atelier
            if self.path == "/creer":
                A.cree(d.get("nom", ""), d.get("fichiers", []))
            elif self.path == "/arreter":
                A.stop = True
            elif self.path == "/ouvrir":
                p = A.dossier(d.get("nom"))
                if os.name == "nt":
                    os.startfile(p)
            else:
                return self.envoie(dict(erreur="introuvable"), code=404)
            self.envoie(dict(ok=1))
        except ValueError as e:
            self.envoie(dict(erreur=str(e)), code=400)
        except FileNotFoundError:
            self.envoie(dict(erreur="Ce dossier n'existe plus."), code=404)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except OSError as e:
            traceback.print_exc()
            self.envoie(dict(erreur="Écriture impossible : %s" % e), code=500)


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    # Sous Windows, la reutilisation laisserait deux programmes sur le meme port.
    allow_reuse_address = os.name != "nt"

    def handle_error(self, *a):
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(*a)


def deja_ouverte(port):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d/etat" % port, timeout=1) as r:
            return json.load(r).get("caboche") == 1
    except Exception:
        return False


def main():
    navigateur = "--sans-navigateur" not in sys.argv
    for port in PORTS:
        if deja_ouverte(port):
            tete.dis("L'interface tourne deja. / Already running.")
            if navigateur:
                webbrowser.open("http://127.0.0.1:%d/" % port)
            return
        try:
            s = Serveur(("127.0.0.1", port), Reponse)
            break
        except OSError:
            continue
    else:
        raise SystemExit("Aucun port libre entre 8765 et 8774.")
    tete.plein_regime()
    Reponse.atelier = Atelier()
    adresse = "http://127.0.0.1:%d/" % port
    tete.dis("Interface : " + adresse)
    tete.dis("GARDE CETTE FENETRE OUVERTE, la fermer arrete tout. / KEEP THIS WINDOW OPEN, closing it stops everything.")
    if navigateur:
        webbrowser.open(adresse)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
