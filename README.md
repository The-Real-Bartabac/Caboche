# Caboche

**[English version below](#english-version)**, after the French one.

Des photos d'un visage, et une tête 3D texturée en sort. Tout se passe sur ton PC, dans une page web locale : aucune photo n'est envoyée sur Internet.

![Caboche : la tête de Louison, faite avec une planche de trois vues](images/caboche.jpg)

## Ce que ça fait

- Accepte de 1 à 8 photos de la même personne, ou une planche avec plusieurs vues côte à côte (elle est découpée toute seule).
- Retrouve la forme du crâne et du visage, puis projette la peau, les yeux et les lèvres des photos dessus.
- Complète les zones que les photos ne montrent pas.
- Ajoute cinq expressions (joie, surprise, dégoût, souffler, bouche à gauche), le clignement des yeux et une animation de parole.
- Donne un fichier `.glb`, lisible par Blender, Unity (avec un module glTF), Unreal, etc.

## Il te faut

- Windows 10 ou 11, 64 bits.
- Pas besoin d'installer Python : l'installateur met Python 3.12 dans le dossier de Caboche, sans toucher à celui que tu as peut-être déjà.
- Environ 3 Go de libres et une connexion pour l'installation.
- Une carte graphique récente si possible. Sans elle, ça marche aussi : compte environ une minute par vue en plus.

## Installation

1. Télécharge le projet (bouton vert **Code**, puis **Download ZIP**) et décompresse-le.
2. Lance `1 - Installer.bat`. Il télécharge Python, ses bibliothèques et les modèles (1,7 Go), le tout dans le dossier de Caboche.
3. Lance `3 - Activer la carte graphique.bat` si tu en as une (facultatif). Il ajoute deux fichiers signés par Microsoft.
4. Lance `2 - Lancer Caboche.bat`. La page s'ouvre dans ton navigateur.

Windows peut afficher un avertissement au premier lancement, parce que les fichiers viennent d'Internet et ne sont pas signés. Tu peux les ouvrir avec le Bloc-notes pour voir ce qu'ils font.

Pour désinstaller, supprime le dossier.

## Utilisation

Dépose tes images dans la page, donne un nom, clique sur **Faire la tête**. Pour essayer tout de suite, prends `exemples/Louison.jpg`.

Le résultat est dans `resultats/<nom>` :

| Fichier | Contenu |
|---|---|
| `tete.glb` | la tête, avec l'expression de la photo et les autres expressions en formes animables |
| `tete_neutre.glb` | la même au repos |
| `tete_peau.png` | la texture de peau |
| `apercu.jpg` | la photo et la tête 3D côte à côte |

### Pour un beau résultat

- Trois vues : de face, puis tournée d'environ 35 degrés de chaque côté. Une seule photo de face marche, mais les côtés seront inventés.
- Une lumière douce et la même partout.
- Une expression neutre, bouche fermée.
- Les cheveux dégagés, ou un crâne rasé : Caboche ne fait pas les cheveux.

![Les expressions de Louison](images/expressions.jpg)

### Ajouter tes propres expressions

Dans Blender, importe `tete.glb` : les expressions sont dans **Object Data > Shape Keys**, avec un curseur chacune. Tu peux les mélanger, ou en ajouter une avec **+** et la sculpter.

Unity les appelle Blend Shapes et Unreal, Morph Targets. Ce sont des déformations : il n'y a pas d'os dans le visage.

## Comment ça marche

1. Un modèle de Google place 729 repères sur chaque visage.
2. Caboche règle les 253 paramètres de forme de la tête GNM pour que ces repères tombent au bon endroit sur toutes les photos à la fois.
3. Les photos sont projetées sur la tête, débarrassées d'une partie de leur éclairage, puis fondues en une seule texture.

Le code est dans `moteur/` : `calage.py` pour la forme, `projection.py` pour la peau et les yeux, `interface.py` et `page/` pour l'interface. Pour reconstruire la page après avoir modifié `source.js` : `npm install` puis `npm run build` dans `moteur/page`.

## Limites

- Pas de cheveux, pas de corps, pas de cils en relief.
- Les dents et la langue sont celles du modèle, pas celles de la personne.
- Pas encore essayé dans Unity ni dans Unreal.
- Testé sur un seul PC, avec une RTX 5060 Ti.

## Un visage, c'est quelqu'un

Demande l'accord des gens avant de faire leur tête, et surtout avant de la publier. N'utilise pas Caboche pour tromper ou humilier quelqu'un.

## Licence

Le code de Caboche est sous licence [MIT](LICENSE). Il s'appuie sur d'autres projets, listés dans [LICENCES-TIERCES.md](LICENCES-TIERCES.md).

**Usage commercial :** les deux petits modèles qui séparent la peau, les cheveux et les yeux ont été entraînés sur CelebAMask-HQ, un jeu d'images réservé à la recherche non commerciale. Vérifie ses conditions avant de vendre quoi que ce soit fait avec Caboche.

Louison n'existe pas : son visage a été généré par une IA.

---

# English version

Give it photos of a face, get a textured 3D head. Everything runs on your own PC, in a local web page: no photo is ever sent over the Internet.

**The interface is in French.** There are only a few buttons, and they are [translated below](#the-buttons-in-english).

## What it does

- Takes 1 to 8 photos of the same person, or one sheet with several views side by side (it is split automatically).
- Finds the shape of the skull and face, then projects the skin, eyes and lips from the photos onto it.
- Fills in the areas the photos don't show.
- Adds five expressions (joy, surprise, disgust, blowing, mouth to the left), blinking and a talking animation.
- Gives you a `.glb` file that opens in Blender, Unity (with a glTF package), Unreal, etc.

## What you need

- Windows 10 or 11, 64-bit.
- No need to install Python: the installer puts Python 3.12 inside the Caboche folder and leaves any version you already have alone.
- About 3 GB of free space, and a connection for the installation.
- A recent graphics card if possible. It works without one too, but count about one more minute per view.

## Installation

1. Download the project (green **Code** button, then **Download ZIP**) and unzip it.
2. Run `1 - Installer.bat`. It downloads Python, its libraries and the models (1.7 GB), all inside the Caboche folder.
3. If you have a graphics card, run `3 - Activer la carte graphique.bat` (optional). It adds two files signed by Microsoft.
4. Run `2 - Lancer Caboche.bat`. The page opens in your browser.

Windows may show a warning the first time, because the files come from the Internet and are not signed. You can open them in Notepad to see what they do.

To uninstall, delete the folder.

## How to use it

Drop your images on the page, type a name and click **Faire la tête**. To try it right away, use `exemples/Louison.jpg`.

The result is in `resultats/<name>`:

| File | Content |
|---|---|
| `tete.glb` | the head, with the expression from the photo and the other expressions as shape keys |
| `tete_neutre.glb` | the same head at rest |
| `tete_peau.png` | the skin texture |
| `apercu.jpg` | the photo and the 3D head side by side |

### The buttons in English

| On screen | Meaning |
|---|---|
| Dépose une planche ou des photos | Drop a sheet or photos here |
| Nom | Name |
| Faire la tête / Arrêter | Make the head / Stop |
| Ouvrir le dossier / Nouvelle tête | Open the folder / New head |
| Têtes déjà faites | Heads already made |
| Face, Trois quarts, Profil, Dos | Front, three-quarter, side, back |
| Peau / Argile | Skin / Clay |
| Photo / Au repos | Expression from the photo / At rest |
| Joie, Surprise, Dégoût, Souffler, Bouche à gauche | Joy, surprise, disgust, blowing, mouth to the left |
| Parler | Talk |

### For a good result

- Three views: one from the front, then one turned about 35 degrees to each side. A single front photo works, but the sides will be made up.
- Soft light, the same in every photo.
- A neutral expression, mouth closed.
- Hair out of the way, or a shaved head: Caboche doesn't make hair.

### Adding your own expressions

In Blender, import `tete.glb`: the expressions are in **Object Data > Shape Keys**, with one slider each. You can mix them, or add one with **+** and sculpt it.

Unity calls them Blend Shapes, and Unreal calls them Morph Targets. They are deformations: there are no bones in the face.

## How it works

1. A Google model places 729 landmarks on each face.
2. Caboche adjusts the 253 shape parameters of the GNM head so that these landmarks fall in the right place in all the photos at once.
3. The photos are projected onto the head, part of their lighting is removed, and they are blended into a single texture.

The code is in `moteur/`: `calage.py` for the shape, `projection.py` for the skin and eyes, `interface.py` and `page/` for the interface. To rebuild the page after editing `source.js`, run `npm install` then `npm run build` in `moteur/page`.

## Limits

- No hair, no body, no modelled eyelashes.
- The teeth and tongue come from the model, not from the person.
- Not tried in Unity or Unreal yet.
- Tested on a single PC, with an RTX 5060 Ti.

## A face is a person

Ask people before you make their head, and above all before you publish it. Don't use Caboche to deceive or humiliate anyone.

## License

Caboche's own code is under the [MIT license](LICENSE). It relies on other projects, listed in [LICENCES-TIERCES.md](LICENCES-TIERCES.md) (in French).

**Commercial use:** the two small models that separate skin, hair and eyes were trained on CelebAMask-HQ, an image set reserved for non-commercial research. Check its terms before selling anything made with Caboche.

Louison doesn't exist: her face was generated by an AI.
