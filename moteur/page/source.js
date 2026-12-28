import "./langue.js";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

const $ = (s) => document.querySelector(s);
const calme = matchMedia("(prefers-reduced-motion: reduce)");
const doux = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);

// ---------- scene ----------
const toile = $("#scene");
const rendu = new THREE.WebGLRenderer({ canvas: toile, antialias: true, alpha: true });
rendu.setPixelRatio(2);
rendu.localClippingEnabled = true;
rendu.shadowMap.enabled = true;
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(rendu).fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;
const oeil = new THREE.PerspectiveCamera(17, 1, 0.05, 20);
const centre = new THREE.Vector3(0, 0.225, 0.01);
const clef = new THREE.DirectionalLight(0xfff6ea, 1.9);
clef.position.set(-0.7, 1.1, 1.3);
clef.castShadow = true;
clef.shadow.mapSize.set(2048, 2048);
clef.shadow.bias = -0.0004;
clef.shadow.normalBias = 0.002;
clef.shadow.radius = 6;
Object.assign(clef.shadow.camera, { left: -0.4, right: 0.4, top: 0.4, bottom: -0.4, near: 0.5, far: 3.5 });
const contre = new THREE.DirectionalLight(0xdfe9ff, 0.8);
contre.position.set(1.2, 0.6, -0.8);
scene.add(clef, contre, clef.target);
clef.target.position.copy(centre);

// La sellette : le plateau tournant du sculpteur.
const metal = new THREE.MeshStandardMaterial({ color: 0x33434a, roughness: 0.5, metalness: 0.5 });
const plateau = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.012, 96), metal);
plateau.position.y = 0.03;
const pied = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.6, 32), metal);
pied.position.y = -0.28;
const cale = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.16, 32), metal);
cale.position.y = 0.11;
plateau.receiveShadow = true;
scene.add(plateau, pied, cale);

const commandes = new OrbitControls(oeil, toile);
commandes.enableDamping = true;
commandes.enablePan = false;
commandes.minDistance = 0.45;
commandes.maxDistance = 3.2;
commandes.target.copy(centre);
const recul = 1.45;
oeil.position.set(0, centre.y + 0.02, centre.z + recul);

const matArgile = () => new THREE.MeshStandardMaterial({ color: 0x858d84, roughness: 0.78, side: THREE.DoubleSide });
const coupeHaut = new THREE.Plane(new THREE.Vector3(0, -1, 0), 9); // garde ce qui est dessous
const coupeBas = new THREE.Plane(new THREE.Vector3(0, 1, 0), 9); // garde ce qui est dessus
let argile = null, tete = null, morph = null, descente = null, virage = null;
let baseArgile = null;

async function chargeArgile() {
  const [p, f] = await Promise.all(["sommets", "faces"].map((x) => fetch("/argile/" + x).then((r) => { if (!r.ok) throw 0; return r.arrayBuffer(); })));
  baseArgile = new Float32Array(p);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(baseArgile.slice(), 3));
  g.setIndex(new THREE.BufferAttribute(new Uint32Array(f), 1));
  g.computeVertexNormals();
  argile = new THREE.Mesh(g, matArgile());
  argile.castShadow = argile.receiveShadow = true;
  argile.frustumCulled = false;
  argile.visible = !tete;
  scene.add(argile);
}
function sculpte(but, duree = 1500) {
  if (!argile) return;
  const a = argile.geometry.attributes.position.array;
  morph = { de: a.slice(), vers: but, t0: performance.now(), duree: calme.matches ? 1 : duree };
}
function oteTete() {
  if (!tete) return;
  scene.remove(tete);
  tete.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); o.userData.peau.map?.dispose(); o.userData.peau.dispose(); o.userData.argile.dispose(); } });
  tete = null;
}
// ---------- expressions ----------
const jeu = { formes: null, mine: "Photo", parle: false, poids: {}, cible: {}, syllabe: 0, reste: 0, clin: 0, bouche: {} };
function expressions() {
  jeu.formes = null;
  tete?.traverse((o) => { if (o.isMesh && o.morphTargetDictionary) jeu.formes = o.morphTargetDictionary; });
  const complet = !!jeu.formes && "Joie" in jeu.formes;
  document.querySelectorAll('#mine button:nth-child(n+3)').forEach((b) => (b.hidden = !complet));
  $("#voix").hidden = !complet || vue.ecran !== "faite";
  if (!complet) parle(false);
}
function parle(oui) {
  jeu.parle = oui;
  jeu.syllabe = 0;
  jeu.bouche = {};
  $("#voix button").setAttribute("aria-pressed", oui);
}
// Un faux discours : des syllabes au hasard, des consonnes levres fermees, des pauses pour respirer.
function anime(t, dt) {
  if (!tete || !jeu.formes) return;
  const but = { Repos: 0, Joie: 0, Surprise: 0, Degout: 0, Souffler: 0, Gauche: 0, Cligne: 0, A: 0, O: 0, E: 0, M: 0 };
  if (jeu.mine !== "Photo") but[jeu.mine] = 1;
  if (jeu.parle) {
    if (t > jeu.syllabe) {
      if (jeu.reste-- <= 0) {
        jeu.reste = 5 + Math.floor(Math.random() * 9);
        jeu.bouche = {};
        jeu.syllabe = t + 280 + Math.random() * 450;
      } else {
        const son = jeu.bouche.M ? "AAEEO"[Math.floor(Math.random() * 5)] : "AAEEOOMM"[Math.floor(Math.random() * 8)];
        jeu.bouche = { [son]: son === "M" ? 1 : 0.45 + Math.random() * 0.55 };
        jeu.syllabe = t + (son === "M" ? 70 : 95 + Math.random() * 110);
      }
    }
    const force = !["Photo", "Repos"].includes(jeu.mine) ? 0.55 : 1;
    if (force < 1) but[jeu.mine] = 0.6;
    for (const k in jeu.bouche) but[k] = jeu.bouche[k] * force;
    if (t > jeu.clin + 170) jeu.clin = t + 1800 + Math.random() * 3200;
    if (t > jeu.clin) but.Cligne = 1;
  }
  for (const k in but) {
    const vite = calme.matches ? 1 : 1 - Math.exp(-dt * (k === "Cligne" ? 0.045 : k.length === 1 ? 0.022 : 0.007));
    jeu.poids[k] = (jeu.poids[k] ?? 0) + (but[k] - (jeu.poids[k] ?? 0)) * vite;
  }
  tete.traverse((o) => { if (o.morphTargetInfluences) for (const k in jeu.poids) if (k in o.morphTargetDictionary) o.morphTargetInfluences[o.morphTargetDictionary[k]] = jeu.poids[k]; });
}

let demande = 0;
async function poseTete(nom, fichier, descend) {
  const moi = ++demande;
  const gltf = await new GLTFLoader().loadAsync(`/resultat/${encodeURIComponent(nom)}/${fichier}`);
  if (moi !== demande) return;
  oteTete();
  tete = gltf.scene;
  tete.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = o.receiveShadow = true;
    if (o.material.map) o.material.map.anisotropy = rendu.capabilities.getMaxAnisotropy();
    o.userData.peau = o.material;
    o.userData.argile = matArgile();
  });
  scene.add(tete);
  jeu.poids = {};
  expressions();
  matiere(vue.matiere);
  if (descend && argile && !calme.matches) {
    tete.traverse((o) => { if (o.isMesh) { o.material.clippingPlanes = [coupeBas]; o.material.clipShadows = false; } });
    argile.material.clippingPlanes = [coupeHaut];
    argile.material.needsUpdate = true;
    descente = { t0: performance.now(), duree: 2400 };
  } else if (argile) argile.visible = false;
}
function finDescente() {
  descente = null;
  argile.visible = false;
  argile.material.clippingPlanes = null;
  tete?.traverse((o) => { if (o.isMesh) { o.userData.peau.clippingPlanes = null; o.userData.argile.clippingPlanes = null; o.material.needsUpdate = true; } });
}
function matiere(m) {
  vue.matiere = m;
  tete?.traverse((o) => { if (o.isMesh) o.material = o.userData[m]; });
  document.querySelectorAll("#matiere button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.m === m));
}
function tourne(deg) {
  const p = oeil.position.clone().sub(centre), s = new THREE.Spherical().setFromVector3(p);
  let but = THREE.MathUtils.degToRad(deg);
  while (but - s.theta > Math.PI) but -= 2 * Math.PI;
  while (but - s.theta < -Math.PI) but += 2 * Math.PI;
  virage = { de: s, vers: new THREE.Spherical(recul, Math.PI / 2 - 0.015, but), t0: performance.now(), duree: calme.matches ? 1 : 700 };
}
commandes.addEventListener("start", () => { virage = null; });

function taille() {
  const l = toile.clientWidth, h = toile.clientHeight;
  rendu.setSize(l, h, false);
  oeil.aspect = l / h;
  const large = innerWidth > 900;
  // La tete se place au milieu de l'espace libre, entre la colonne et les photos.
  const droite = large && $("#planche").childElementCount ? $("#planche").offsetWidth + 28 : 0;
  const bas = $("#reglages").getBoundingClientRect().bottom; // deux lignes de boutons : tout descend un peu
  oeil.setViewOffset(l, h, large ? (droite - 396) / 2 : 0, large ? -14 - Math.max(0, bas - 64) : 0, l, h);
  oeil.updateProjectionMatrix();
  $("#planche").style.top = large ? Math.max(96, bas + 20) + "px" : "";
}
addEventListener("resize", taille);

let balance = 0, avant = 0;
rendu.setAnimationLoop((t) => {
  if (morph) {
    const k = Math.min(1, (t - morph.t0) / morph.duree), e = doux(Math.max(0, k));
    const p = argile.geometry.attributes.position;
    for (let i = 0; i < p.array.length; i++) p.array[i] = morph.de[i] + (morph.vers[i] - morph.de[i]) * e;
    p.needsUpdate = true;
    argile.geometry.computeVertexNormals();
    if (k >= 1) morph = null;
  }
  if (descente) {
    const k = Math.min(1, (t - descente.t0) / descente.duree), y = 0.43 - 0.39 * doux(Math.max(0, k));
    coupeHaut.constant = y;
    coupeBas.constant = -y;
    if (k >= 1) finDescente();
  }
  if (virage) {
    const k = Math.min(1, (t - virage.t0) / virage.duree), e = doux(Math.max(0, k)), { de, vers } = virage;
    oeil.position.setFromSpherical(new THREE.Spherical(de.radius + (vers.radius - de.radius) * e, de.phi + (vers.phi - de.phi) * e, de.theta + (vers.theta - de.theta) * e)).add(centre);
    if (k >= 1) virage = null;
  }
  // Pendant le travail, la sellette oscille doucement : on voit que ca vit.
  const but = etat?.travail?.etat === "cours" && !calme.matches ? 0.5 * Math.sin(t / 2600) : 0;
  balance += (but - balance) * 0.03;
  for (const o of [argile, tete, plateau]) if (o) o.rotation.y = balance;
  if (tete && jeu.parle && !calme.matches) tete.rotation.y += 0.035 * Math.sin(t / 900) + 0.02 * Math.sin(t / 370);
  anime(t, Math.min(100, t - avant));
  avant = t;
  commandes.update();
  rendu.render(scene, oeil);
});

// ---------- page ----------
const vue = { matiere: "peau", resultat: null, travailVu: null, forme: 0, ecran: "" };
let etat = null, decalage = 0, choisies = [], nomTouche = false;

async function envoie(chemin, corps = {}) {
  let r;
  try {
    r = await fetch(chemin, { method: "POST", headers: { "X-Caboche": "1", "Content-Type": "application/json" }, body: JSON.stringify(corps) });
  } catch { throw new Error("Le programme ne répond plus. Relance « 2 - Caboche.bat »."); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erreur || "Ça n'a pas marché.");
}
function erreur(m) { $("#erreur").hidden = !m; $("#erreur").textContent = m || ""; }

function ecran(e) {
  if (vue.ecran === e) return;
  vue.ecran = e;
  $("#nouvelle").hidden = e !== "nouvelle";
  $("#encours").hidden = e !== "encours";
  $("#faite").hidden = e !== "faite";
  $("#matiere").hidden = $("#mine").hidden = e !== "faite";
  if (e !== "faite") { $("#voix").hidden = true; parle(false); }
  document.querySelectorAll("#liste button").forEach((b) => (b.disabled = e === "encours"));
  taille();
}

function ajoute(fichiers) {
  if (vue.ecran === "encours") return erreur("Une tête est déjà en cours. Attends la fin, ou arrête-la.");
  const bons = [...fichiers].filter((f) => /^image\/(png|jpeg|webp)$/.test(f.type));
  if (!bons.length) return fichiers.length && erreur("Il me faut des images PNG, JPG ou WebP.");
  if (vue.ecran !== "nouvelle") nouvelle();
  erreur(choisies.length + bons.length > 8 ? "8 images au maximum, j'ai gardé les premières." : "");
  choisies = choisies.concat(bons).slice(0, 8);
  dessineChoix();
}
let urls = [];
function dessineChoix() {
  urls.forEach(URL.revokeObjectURL);
  urls = choisies.map((f) => URL.createObjectURL(f));
  $("#choisies").replaceChildren(...choisies.map((f, i) => {
    const li = document.createElement("li"), im = document.createElement("img"), b = document.createElement("button");
    im.src = urls[i];
    im.alt = f.name;
    b.type = "button";
    b.textContent = "×";
    b.setAttribute("aria-label", "Retirer " + f.name);
    b.onclick = () => { choisies.splice(i, 1); dessineChoix(); };
    li.append(im, b);
    return li;
  }));
  $("#nouvelle").classList.toggle("rempli", choisies.length > 0);
  $("#zone strong").textContent = choisies.length ? "Ajouter d'autres images" : "Dépose une planche ou des photos";
  if (!nomTouche) $("#nom").value = choisies.length && !/^(image|capture|sans titre)/i.test(choisies[0].name) ? choisies[0].name.replace(/\.[^.]+$/, "") : "";
  $("#lance").disabled = !choisies.length;
}
function nouvelle() {
  demande++;
  vue.resultat = null;
  choisies = [];
  nomTouche = false;
  dessineChoix();
  erreur("");
  oteTete();
  if (descente) finDescente();
  if (argile) { argile.visible = true; sculpte(baseArgile, 900); }
  $("#planche").replaceChildren();
  taille();
  ecran("nouvelle");
  marque();
}
$("#choix").onchange = (e) => { ajoute(e.target.files); e.target.value = ""; };
$("#nom").oninput = () => { nomTouche = $("#nom").value !== ""; };
addEventListener("paste", (e) => { if (e.clipboardData.files.length) { e.preventDefault(); ajoute(e.clipboardData.files); } });
let survol = 0;
const fichiersDedans = (e) => e.dataTransfer?.types.includes("Files");
addEventListener("dragenter", (e) => { if (fichiersDedans(e)) { survol++; $("#depose").hidden = false; } });
addEventListener("dragleave", (e) => { if (fichiersDedans(e) && --survol <= 0) { survol = 0; $("#depose").hidden = true; } });
addEventListener("dragover", (e) => { if (fichiersDedans(e)) e.preventDefault(); });
addEventListener("drop", (e) => { if (fichiersDedans(e)) { e.preventDefault(); survol = 0; $("#depose").hidden = true; ajoute(e.dataTransfer.files); } });

const lis = (f) => new Promise((ok, non) => { const r = new FileReader(); r.onload = () => ok(r.result.slice(r.result.indexOf(",") + 1)); r.onerror = () => non(new Error("Impossible de lire « " + f.name + " ».")); r.readAsDataURL(f); });
$("#nouvelle").onsubmit = async (e) => {
  e.preventDefault();
  if (!choisies.length) return;
  erreur("");
  $("#lance").disabled = true;
  try {
    const fichiers = await Promise.all(choisies.map(async (f) => ({ nom: f.name, contenu: await lis(f) })));
    await envoie("/creer", { nom: $("#nom").value, fichiers });
    await regarde();
  } catch (x) { erreur(x.message); $("#lance").disabled = false; }
};
$("#arrete").onclick = async () => {
  $("#arrete").disabled = true;
  $("#arrete").textContent = "Arrêt après l'action en cours…";
  await envoie("/arreter").catch((x) => erreur(x.message));
};
$("#ouvre").onclick = () => { erreur(""); envoie("/ouvrir", { nom: vue.resultat }).catch((x) => erreur(x.message)); };
$("#encore").onclick = nouvelle;
$("#vues").onclick = (e) => { if (e.target.dataset.v) tourne(+e.target.dataset.v); };
$("#matiere").onclick = (e) => { if (e.target.dataset.m) { if (descente) finDescente(); matiere(e.target.dataset.m); } };
$("#mine").onclick = (e) => {
  const g = e.target.dataset.g;
  if (!g || g === jeu.mine) return;
  mine(g);
  if (jeu.formes) return;
  // Tete faite avant les expressions : deux fichiers separes.
  if (descente) finDescente();
  poseTete(vue.resultat, g === "Repos" ? "tete_neutre.glb" : "tete.glb").catch(rate);
};
$("#voix").onclick = () => parle(!jeu.parle);
function mine(g) { jeu.mine = g; document.querySelectorAll("#mine button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.g === g)); }
const rate = () => erreur("Impossible de charger cette tête en 3D. Ses fichiers ont peut-être été déplacés.");

function montre(nom, descend, bilan) {
  vue.resultat = nom;
  mine("Photo");
  parle(false);
  matiere("peau");
  $("#nomfait").textContent = nom;
  $("#bilan").textContent = bilan || "";
  $("#bilan").hidden = !bilan;
  ecran("faite");
  marque();
  return poseTete(nom, "tete.glb", descend).catch(rate);
}
const marque = () => document.querySelectorAll("#liste button").forEach((b) => b.setAttribute("aria-current", b.dataset.nom === vue.resultat));
async function galerie() {
  const r = await fetch("/resultats").then((x) => x.json()).catch(() => []);
  $("#galerie").hidden = !r.length;
  $("#liste").replaceChildren(...r.map((x) => {
    const li = document.createElement("li"), b = document.createElement("button"), im = document.createElement("img"), s = document.createElement("span");
    im.src = `/resultat/${encodeURIComponent(x.nom)}/vignette.jpg`;
    im.alt = "";
    im.loading = "lazy";
    s.textContent = b.title = b.dataset.nom = x.nom;
    b.disabled = vue.ecran === "encours";
    b.onclick = () => { erreur(""); if (descente) finDescente(); $("#planche").replaceChildren(); taille(); montre(x.nom); };
    b.append(im, s);
    li.append(b);
    return li;
  }));
  marque();
}

// ---------- suivi ----------
const secondes = (s) => (s < 60 ? Math.floor(s) + " s" : Math.floor(s / 60) + " min " + String(Math.floor(s % 60)).padStart(2, "0") + " s");
const sens = (a) => (Math.abs(a) > 110 ? "De dos" : Math.abs(a) < 4 ? "De face" : `Tournée de ${Math.abs(a)}° vers la ${a > 0 ? "droite" : "gauche"}`);
function legende(t) {
  if (t.etat === "attente") return "En attente";
  if (t.etat === "cherche") return "Je cherche le visage…";
  if (t.etat === "perdue") return "Pas de visage trouvé, ignorée";
  if (t.etat === "ecartee") return "Ne colle pas avec les autres, ignorée";
  return t.angle == null ? `Visage trouvé, ${t.points.length} points` : `${sens(t.angle)}, écart ${String(t.ecart).replace(".", ",")} px`;
}
function points(c, pts) {
  const t0 = performance.now(), d = calme.matches ? 1 : 900;
  c.width = c.clientWidth * 2;
  c.height = c.clientHeight * 2;
  const g = c.getContext("2d");
  const ordre = pts.map((p, i) => i).sort((a, b) => pts[a][1] - pts[b][1]);
  (function trace(t) {
    const n = Math.ceil(pts.length * Math.min(1, Math.max(0, t - t0) / d));
    g.clearRect(0, 0, c.width, c.height);
    g.fillStyle = "#2a3fc9";
    for (let i = 0; i < n; i++) { const [x, y] = pts[ordre[i]]; g.fillRect(x * c.width - 1.2, y * c.height - 1.2, 2.4, 2.4); }
    if (n < pts.length) requestAnimationFrame(trace);
  })(t0);
}
function planche(T) {
  const ul = $("#planche");
  if (ul.dataset.id !== T.id || ul.childElementCount !== T.tetes.length) {
    ul.dataset.id = T.id;
    ul.style.setProperty("--rangs", T.tetes.length <= 4 ? T.tetes.length : Math.ceil(T.tetes.length / 2));
    ul.replaceChildren(...T.tetes.map((t, i) => {
      const li = document.createElement("li"), f = document.createElement("figure"), im = document.createElement("img"), c = document.createElement("canvas"), p = document.createElement("p");
      im.src = `/tete/${T.id}/${i}`;
      im.alt = t.titre;
      f.style.aspectRatio = t.l / t.h;
      f.append(im, c);
      li.append(f, p);
      return li;
    }));
    taille();
  }
  T.tetes.forEach((t, i) => {
    const li = ul.children[i];
    li.className = t.etat;
    li.lastChild.textContent = legende(t);
    if (t.points && !li.dataset.pts) { li.dataset.pts = 1; points(li.querySelector("canvas"), t.points); }
  });
}
function etapes(T) {
  const la = etat.heure + (performance.now() - decalage) / 1000, trouves = T.tetes.filter((t) => t.points).length, faites = T.tetes.filter((t) => !["attente", "cherche"].includes(t.etat)).length, n = T.tetes.length;
  const s = (k, un, des) => k + " " + (k > 1 ? des : un);
  const detail = {
    decoupe: etat.moteur.etat === "chargement" ? "Le moteur se réveille, ça démarre juste après" : n ? s(n, "tête à analyser", "têtes à analyser") : "",
    visages: n ? (faites < n ? `Tête ${faites + 1} sur ${n}` : `${s(trouves, "visage trouvé", "visages trouvés")} sur ${n}`) : "",
    forme: T.etapes.forme.fin ? "Calée sur les photos" : "",
    peau: T.etapes.peau.fin ? "" : T.etapes.peau.detail || "",
  };
  document.querySelectorAll("#etapes li").forEach((li) => {
    const e = T.etapes[li.dataset.e], c = li.dataset.e;
    li.className = e.fin ? "finie" : e.debut ? "cours" : "";
    li.querySelector("time").textContent = e.debut ? secondes((e.fin || la) - e.debut) : "";
    li.querySelector("span").textContent = detail[c];
  });
}
async function regarde() {
  let e;
  try {
    const r = await fetch("/etat");
    if (!r.ok) throw 0;
    e = await r.json();
  } catch {
    $("#moteur").textContent = "";
    vue.coupe = true;
    return erreur("Le programme ne répond plus. Relance « 2 - Caboche.bat », cette page se reconnectera toute seule.");
  }
  if (vue.coupe) { vue.coupe = false; erreur(""); vue.ecran !== "faite" && vue.ecran !== "nouvelle" && nouvelle(); galerie(); }
  etat = e;
  decalage = performance.now();
  if (e.argile && !argile && !vue.argile) { vue.argile = true; await chargeArgile().catch(() => { vue.argile = false; }); }
  $("#moteur").textContent = { chargement: "Le moteur démarre. Tu peux déjà déposer tes images. La toute première fois, il essaie ta carte graphique : compte une ou deux minutes.", panne: "Le moteur n'a pas démarré : " + e.moteur.erreur, pret: e.moteur.carte === false ? "Recherche des visages sur le processeur : compte environ une minute par tête." : "" }[e.moteur.etat];
  const T = e.travail;
  if (!T || vue.travailVu === T.id) return;
  if (T.etat === "cours" && vue.ecran !== "encours") {
    vue.forme = 0;
    demande++;
    oteTete();
    if (argile) argile.visible = true;
    $("#titre").textContent = T.nom;
    $("#arrete").disabled = false;
    $("#arrete").textContent = "Arrêter";
    erreur("");
    ecran("encours");
  }
  planche(T);
  etapes(T);
  if (argile && T.forme > vue.forme) {
    vue.forme = T.forme;
    const r = await fetch(`/forme/${T.id}/${T.forme}`);
    if (r.ok) sculpte(new Float32Array(await r.arrayBuffer()));
  }
  if (T.etat === "cours") return;
  vue.travailVu = T.id;
  if (T.etat === "fini") {
    const duree = T.etapes.peau.fin - (T.etapes.decoupe.debut || T.debut);
    await montre(T.resultat, vue.forme > 0, `${T.couverture} % de la peau vient de tes images, le reste est complété. Faite en ${secondes(duree)}.`);
  } else {
    const garde = choisies, n = $("#nom").value;
    nouvelle();
    choisies = garde;
    nomTouche = !!n;
    $("#nom").value = n;
    dessineChoix();
    if (T.etat === "echec") erreur(T.erreur);
  }
  galerie();
}
(async function boucle() {
  await regarde().catch(console.error);
  setTimeout(boucle, etat?.travail?.etat === "cours" || etat?.moteur.etat === "chargement" ? 400 : 2500);
})();
setInterval(() => { if (etat?.travail?.etat === "cours" && vue.ecran === "encours") etapes(etat.travail); }, 250);
ecran("nouvelle");
taille();
galerie();
