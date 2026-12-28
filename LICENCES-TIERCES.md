# Ce que Caboche utilise

## Fourni avec Caboche

| Quoi | Où | Licence |
|---|---|---|
| [GNM](https://github.com/google/GNM), de Google : une partie du code source | `moteur/gnm_source.zip` | Apache 2.0 (texte dans le zip) |
| Données calculées à partir du modèle GNM (ombrage, expressions) | `moteur/ombrage.npz`, `moteur/expressions.npz` | Apache 2.0, comme GNM |
| [three.js](https://threejs.org) | dans `moteur/page/app.js` | MIT, Copyright 2010-2026 Three.js Authors |

## Téléchargé à l'installation, chez son auteur

| Quoi | Licence |
|---|---|
| [Modèles GNM v4](https://huggingface.co/google/gnm-v4) de Google (tête et repères du visage) | Apache 2.0 |
| [face-parsing](https://github.com/yakhyo/face-parsing) (`resnet18_v2.onnx`, `segformer_b0.onnx`) | code MIT ; modèles entraînés sur CelebAMask-HQ, réservé à la recherche non commerciale |
| [DirectXShaderCompiler](https://github.com/microsoft/DirectXShaderCompiler) de Microsoft (facultatif) | voir le projet |
| [uv](https://github.com/astral-sh/uv), Python et les bibliothèques de `moteur/requirements.txt` | chacun la sienne |

### Licence MIT de three.js

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
