# Caboche

Des photos d'un visage, et une tête 3D texturée en sort. Tout se passe sur ton PC, dans une page web locale : aucune photo n'est envoyée sur Internet.

![Caboche : la tête de Louison, faite avec une planche de trois vues](images/caboche.jpg)

*In English: Caboche turns one or more photos of a face into a textured 3D head (`.glb`), entirely on your own Windows PC. It fits Google's GNM head model to the photos, then projects them onto the mesh. The interface is in French.*

## Ce que ça fait

- Accepte de 1 à 8 photos de la même personne, ou une planche avec plusieurs vues côte à côte (elle est découpée toute seule).
- Retrouve la forme du crâne et du visage, puis projette la peau, les yeux et les lèvres des photos dessus.
- Complète les zones que les photos ne montrent pas.
- Ajoute cinq expressions (joie, surprise, dégoût, souffler, bouche à gauche), le clignement des yeux et une animation de parole.
- Donne un fichier `.glb`, lisible par Blender, Unity (avec un module glTF), Unreal, etc.

## Il te faut

- Windows 10 ou 11, 64 bits.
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
