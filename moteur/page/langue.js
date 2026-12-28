// L'interface est ecrite en francais. En anglais, chaque texte qui s'affiche est traduit ici au passage.
const MOTS = {
  "Dépose une planche ou des photos": "Drop a sheet or photos here",
  "Ajouter d'autres images": "Add more images",
  "Clique pour choisir, ou colle une capture avec Ctrl+V. Jusqu'à 8 images de la même personne.": "Click to choose, or paste a screenshot with Ctrl+V. Up to 8 images of the same person.",
  "Lâche tes images": "Drop your images",
  "Nom": "Name",
  "Faire la tête": "Make the head",
  "Découpe": "Splitting",
  "Visages": "Faces",
  "Forme de la tête": "Head shape",
  "Peau": "Skin",
  "Argile": "Clay",
  "Arrêter": "Stop",
  "Arrêt après l'action en cours…": "Stopping after the current step…",
  "Ouvrir le dossier": "Open the folder",
  "Nouvelle tête": "New head",
  "Têtes déjà faites": "Heads already made",
  "Face": "Front",
  "Trois quarts": "Three-quarter",
  "Profil": "Side",
  "Dos": "Back",
  "Au repos": "At rest",
  "Joie": "Joy",
  "Dégoût": "Disgust",
  "Souffler": "Blow",
  "Bouche à gauche": "Mouth left",
  "Parler": "Talk",
  "Point de vue": "Point of view",
  "Matière": "Material",
  "Photos analysées": "Analysed photos",
  "Tête en 3D. Fais glisser pour la tourner, molette pour zoomer.": "3D head. Drag to turn it, use the wheel to zoom.",
  "En attente": "Waiting",
  "Je cherche le visage…": "Looking for the face…",
  "Pas de visage trouvé, ignorée": "No face found, skipped",
  "Ne colle pas avec les autres, ignorée": "Doesn't match the others, skipped",
  "Le moteur se réveille, ça démarre juste après": "The engine is waking up, this starts right after",
  "Calée sur les photos": "Fitted to the photos",
  "Assemblage de la peau": "Assembling the skin",
  "Écriture des fichiers": "Writing the files",
  "Dessin de l'aperçu": "Drawing the preview",
  "Vue de dos ignorée : la tête n'est pas rasée": "Back view skipped: the head isn't shaved",
  "Le moteur démarre. Tu peux déjà déposer tes images. La toute première fois, il essaie ta carte graphique : compte une ou deux minutes.": "The engine is starting. You can already drop your images. The very first time, it tests your graphics card: allow a minute or two.",
  "Recherche des visages sur le processeur : compte environ une minute par tête.": "Faces are searched on the processor: allow about one minute per view.",
  "Le programme ne répond plus. Relance « 2 - Caboche.bat ».": "The program has stopped responding. Run “2 - Caboche.bat” again.",
  "Le programme ne répond plus. Relance « 2 - Caboche.bat », cette page se reconnectera toute seule.": "The program has stopped responding. Run “2 - Caboche.bat” again and this page will reconnect by itself.",
  "Ça n'a pas marché.": "That didn't work.",
  "Une tête est déjà en cours. Attends la fin, ou arrête-la.": "A head is already being made. Wait for it to finish, or stop it.",
  "Une tête est déjà en cours.": "A head is already being made.",
  "Il me faut des images PNG, JPG ou WebP.": "I need PNG, JPG or WebP images.",
  "8 images au maximum, j'ai gardé les premières.": "8 images at most, I kept the first ones.",
  "8 images au maximum.": "8 images at most.",
  "Ajoute au moins une image.": "Add at least one image.",
  "Images trop lourdes (300 Mo au maximum).": "Images too large (300 MB at most).",
  "Ce dossier n'existe plus.": "This folder no longer exists.",
  "Impossible de charger cette tête en 3D. Ses fichiers ont peut-être été déplacés.": "Can't load this 3D head. Its files may have been moved.",
  "Aucun visage trouvé. Essaie avec des photos plus nettes, où le visage est entier et pas trop de profil.": "No face found. Try sharper photos, with the whole face visible and not too much from the side.",
  "Pas assez de peau visible sur la photo principale.": "Not enough visible skin in the main photo.",
};
const PHRASES = [
  [/^Tournée de (\d+)° vers la (droite|gauche), écart ([\d,]+) px$/, (_, a, c, e) => `Turned ${a}° to the ${c === "droite" ? "right" : "left"}, ${e.replace(",", ".")} px off`],
  [/^De (face|dos), écart ([\d,]+) px$/, (_, c, e) => `${c === "face" ? "Front" : "Back"} view, ${e.replace(",", ".")} px off`],
  [/^Visage trouvé, (\d+) points$/, "Face found, $1 points"],
  [/^(\d+) têtes? à analyser$/, (_, n) => n + (n > 1 ? " heads" : " head") + " to analyse"],
  [/^Tête (\d+) sur (\d+)$/, "Head $1 of $2"],
  [/^(\d+) visages? trouvés? sur (\d+)$/, (_, a, b) => `${a} ${a > 1 ? "faces" : "face"} found out of ${b}`],
  [/^Lecture de la photo (\d+) sur (\d+)$/, "Reading photo $1 of $2"],
  [/^(\d+) % de la peau vient de tes images, le reste est complété\. Faite en (.+)\.$/, "$1% of the skin comes from your images, the rest is filled in. Made in $2."],
  [/^Le moteur n'a pas démarré : (.*)$/s, (_, e) => "The engine didn't start: " + traduis(e)],
  [/^Le programme a planté : (.*)\. Ouvre un ticket sur GitHub avec la fin de journal\.txt\.$/s, (_, e) => `The program crashed: ${traduis(e)}. Open an issue on GitHub with the end of journal.txt.`],
  [/^« (.*) » n'est pas une image PNG, JPG ou WebP lisible\.$/, "“$1” isn't a readable PNG, JPG or WebP image."],
  [/^Impossible de lire « (.*) »\.$/, "Can't read “$1”."],
  [/^Écriture impossible : (.*)$/s, "Can't write: $1"],
  [/^Fichier abime : (.*)\. Relance\.$/, "Damaged file: $1. Run it again."],
  [/^Retirer (.*)$/, "Remove $1"],
];
function traduis(t) {
  const c = t.trim();
  if (!c) return t;
  if (Object.hasOwn(MOTS, c)) return t.replace(c, () => MOTS[c]);
  for (const [de, vers] of PHRASES) if (de.test(c)) return c.replace(de, vers);
  return t;
}

let anglais = !/^fr/i.test(navigator.language || "");
try { const g = localStorage.getItem("langue"); if (g) anglais = g === "en"; } catch {}

// Les noms donnes par l'utilisateur ne se traduisent pas.
const PRIVE = "#liste, #nomfait, #titre, #langue, script, style";
const ATTRIBUTS = ["aria-label", "title", "placeholder"];
const origine = new Map(); // noeud -> { cle: [francais, affiche] }
function passe(n, cle, lit, ecrit) {
  const o = origine.get(n) || {}, v = lit();
  if (v == null) return;
  if (!o[cle] || v !== o[cle][1]) o[cle] = [v, v];
  const but = anglais ? traduis(o[cle][0]) : o[cle][0];
  o[cle][1] = but;
  origine.set(n, o);
  if (but !== v) ecrit(but);
}
function visite(n) {
  if (n.nodeType === 3) { if (n.parentElement && !n.parentElement.closest(PRIVE)) passe(n, "texte", () => n.data, (x) => { n.data = x; }); return; }
  if (n.nodeType !== 1 || n.closest(PRIVE)) return;
  for (const a of ATTRIBUTS) if (n.hasAttribute(a)) passe(n, a, () => n.getAttribute(a), (x) => n.setAttribute(a, x));
  n.childNodes.forEach(visite);
}
function tout() {
  document.documentElement.lang = anglais ? "en" : "fr";
  for (const n of origine.keys()) if (!n.isConnected) origine.delete(n);
  visite(document.body);
  document.querySelectorAll("#langue button").forEach((b) => b.setAttribute("aria-pressed", (b.dataset.l === "en") === anglais));
}
document.querySelector("#langue").onclick = (e) => {
  if (!e.target.dataset.l) return;
  anglais = e.target.dataset.l === "en";
  try { localStorage.setItem("langue", anglais ? "en" : "fr"); } catch {}
  tout();
  dispatchEvent(new Event("resize"));
};
new MutationObserver((l) => {
  for (const m of l) if (m.type === "childList") m.addedNodes.forEach(visite); else visite(m.target);
  if (origine.size > 3000) for (const n of origine.keys()) if (!n.isConnected) origine.delete(n);
}).observe(document.body, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ATTRIBUTS });
tout();
