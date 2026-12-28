"""Active la carte graphique : installe les deux fichiers de Microsoft que le moteur de Google ne fournit pas."""
import hashlib
import importlib.util
import io
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import tete

SOURCE = "https://github.com/microsoft/DirectXShaderCompiler/releases/download/v1.9.2609/dxc_2026_09_29.zip"
FICHIERS = ("dxcompiler.dll", "dxil.dll")


def signe_par_microsoft(p):
    """Windows verifie la signature numerique du fichier."""
    c = "$s = Get-AuthenticodeSignature -LiteralPath $env:A_VERIFIER; if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -like '*O=Microsoft Corporation*') { exit 0 } else { Write-Output $s.Status; exit 1 }"
    import os

    r = subprocess.run(["powershell", "-NoProfile", "-Command", c], env=dict(os.environ, A_VERIFIER=str(p)), capture_output=True, text=True)
    return r.returncode == 0, r.stdout.strip()


def main():
    cible = Path(importlib.util.find_spec("ai_edge_litert").origin).parent
    if all((cible / f).is_file() for f in FICHIERS):
        tete.dis("Les fichiers de Microsoft sont deja la.")
    else:
        tete.dis("Telechargement chez Microsoft :", SOURCE)
        with urllib.request.urlopen(SOURCE, timeout=60) as r:
            b = r.read()
        tete.dis("  %.1f Mo, empreinte %s" % (len(b) / 1e6, hashlib.sha256(b).hexdigest()))
        with zipfile.ZipFile(io.BytesIO(b)) as z, tempfile.TemporaryDirectory() as d:
            for f in FICHIERS:
                noms = [n for n in z.namelist() if n.replace("\\", "/").lower().endswith("bin/x64/" + f)]
                if len(noms) != 1:
                    raise SystemExit("%s introuvable dans l'archive." % f)
                (Path(d) / f).write_bytes(z.read(noms[0]))
                ok, etat = signe_par_microsoft(Path(d) / f)
                if not ok:
                    raise SystemExit("La signature Microsoft de %s n'est pas valide (%s). Rien n'est installe." % (f, etat))
                tete.dis("  %s : signature Microsoft valide" % f)
            for f in FICHIERS:
                (cible / f).write_bytes((Path(d) / f).read_bytes())
        tete.dis("Installes dans", cible)
    (tete.MODELES / "carte_graphique.json").unlink(missing_ok=True)
    tete.prepare()
    if tete.carte_utilisable():
        tete.dis("C'EST BON : les prochaines tetes passeront par la carte graphique. / ALL GOOD: the graphics card will be used.")
    else:
        tete.dis("La carte ne convient pas, le processeur continue de faire le travail. / This card can't be used, the processor will do the work.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
