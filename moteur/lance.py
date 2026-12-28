"""Lance tete.py (ou l'interface avec --interface) en copiant tout ce qui s'affiche dans journal.txt."""
import subprocess
import sys
import time
from pathlib import Path

quoi = sys.argv[1:]
script = "tete.py"
if quoi[:1] == ["--interface"]:
    script, quoi = "interface.py", quoi[1:]
elif quoi[:1] == ["--carte"]:
    script, quoi = "carte.py", quoi[1:]
ici = Path(__file__).resolve().parent
with (ici.parent / "journal.txt").open("a", encoding="utf-8", errors="replace") as j:
    j.write(time.strftime("\n=== %d/%m/%Y %H:%M:%S === ") + " ".join(sys.argv[1:]) + "\n")
    j.flush()
    p = subprocess.Popen([sys.executable, "-u", str(ici / script), *quoi], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    while True:
        b = p.stdout.read1(4096)
        if not b:
            break
        t = b.decode("utf-8", "replace")
        sys.stdout.write(t)
        sys.stdout.flush()
        j.write(t)
        j.flush()
    p.wait()
    j.write("--- code de sortie %d\n" % p.returncode)
sys.exit(p.returncode)
