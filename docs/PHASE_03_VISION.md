# Phase 3 · Décrire les images et les vidéos

## Essayer le parcours

Dans le dossier du projet, lancer `uv sync --frozen` puis `uv run flask --app app db upgrade`.
La migration ajoute le mode et la progression de la vision aux tâches existantes.
Démarrer Flask et Streamlit dans deux terminaux.

```powershell
uv run python app.py
```

```powershell
uv run streamlit run streamlit_app.py
```

Ouvrir [SmartFiles Studio](http://127.0.0.1:8501), se connecter et choisir la bibliothèque
Demo. Cocher **Décrire les images et vidéos avec Ollama** puis cliquer sur **Analyser ce
dossier**. La section **Descriptions visuelles** apparaît avec le rapport. Elle reste
consultable depuis l’historique.

Ollama doit répondre sur `127.0.0.1:11434` et disposer de `qwen2.5vl:3b`.
FFmpeg et ffprobe sont nécessaires pour la vidéo. Les placer sur le PATH, dans
`instance/tools/`, ou définir `SMARTFILES_FFMPEG` et `SMARTFILES_FFPROBE` sur le serveur.
Voir le [téléchargement FFmpeg](https://ffmpeg.org/download.html).

## Comprendre le trajet d’un média

```mermaid
flowchart LR
  UI[Streamlit] -->|POST vision-jobs| API[Flask]
  API --> Job[Exécuteur et bibliothèque autorisée]
  Job --> Image[Pillow pour les photos]
  Job --> Video[ffprobe + FFmpeg pour les vidéos]
  Image --> Ollama[Ollama local]
  Video --> Ollama
  Ollama -->|JSON validé| DB[(Rapport SQLite)]
  DB -->|via l’API| UI
```

1. Flask vérifie le compte et la bibliothèque. Le compteur suit d’abord les fichiers
   inventoriés, puis les médias traités. Les chemins d’accès viennent du dossier autorisé.
2. Pour une photo, Pillow applique l’orientation EXIF, redimensionne l’image et encode
   un JPEG en mémoire. Pour une vidéo, ffprobe lit la durée et FFmpeg tente d’extraire
   trois images, au début et aux deux tiers intermédiaires. `yield` livre les images
   une à une. Le champ `pts_time` de FFmpeg donne l’horodatage réellement décodé.
3. Ollama reçoit les pixels JPEG encodés en base64. Son schéma JSON demande une
   description et une liste de mots-clés. Le package valide la réponse avant de la
   transmettre au worker. Flask conserve le modèle, son empreinte et la version du pipeline.
4. La transaction finale enregistre le rapport. Les erreurs individuelles apparaissent
   à côté des médias concernés. Si Ollama est inaccessible au démarrage, la tâche échoue
   avec un message et peut être relancée. L’annulation prend effet entre deux opérations.

Le package `smartfiles_ai` sépare le décodage et les appels au modèle de Flask.
Construire la wheel avec `uv build --wheel packages/smartfiles_ai`. Les références
techniques sont la [vision Ollama](https://docs.ollama.com/capabilities/vision), les
[réponses structurées](https://docs.ollama.com/capabilities/structured-outputs) et la
[documentation ffprobe](https://ffmpeg.org/ffprobe.html).

## Vérification du 28 novembre 2026

Parcours exécuté avec une vraie API depuis Streamlit AppTest, Ollama 0.40.19 et
`qwen2.5vl:3b` (empreinte `fb90415cde1e`), sur le PC équipé d’une RTX 2070 Max-Q 8 Gio.
Le clip de six secondes enchaîne trois illustrations à 0, 2 et 4 secondes.

| Média | Attendu | Observé | Traitement |
| --- | --- | --- | ---: |
| IMG_001.jpg | Vélo rouge | Vélo et cadre rouge reconnus. Vue de face annoncée à tort. | 39,16 s |
| VID_042.mp4 | Pomme, voilier, fleur | Trois sujets reconnus à 0,000 s, 2,000 s et 4,000 s. Le modèle a ajouté des détails inexacts sur la fleur. | 12,39 s |

Durée totale du travail : **52,11 s**, sur un seul essai. Les empreintes des fichiers source
ont été comparées avant et après et sont identiques. Ce premier essai mesure le fonctionnement
sur une mini-démo illustrée. Des photos réelles et des vidéos variées sont nécessaires pour
évaluer la qualité générale.

## Exercice pour vérifier ce que tu as compris

Compare le résultat avec l’image et le clip. Note un sujet bien reconnu et un détail inventé,
puis explique comment l’horodatage t’aide à les distinguer. Relance en mode inventaire pour
observer la différence de durée et de contenu du rapport.

Le traitement est limité à quatre médias compatibles par tâche, avec priorité à une image
et une vidéo lorsqu’elles sont présentes. L’échantillonnage peut manquer des scènes entre
deux images. Le prototype couvre les JPEG, PNG, WebP et GIF, ainsi que les conteneurs
MP4, MOV, MKV, WebM et AVI selon les codecs disponibles. Les animations d’images sont lues
sur leur première image. La transcription audio et les suggestions de noms sont des étapes ultérieures.
