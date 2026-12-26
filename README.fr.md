<p align="center"><img src="docs/images/icon.png" width="96" alt=""></p>
<h1 align="center">Lumen Control</h1>
<p align="center">Éclairage, remappage des touches, macros et profils par application pour les appareils Razer sous Linux, avec <a href="https://openrazer.github.io">OpenRazer</a>.</p>
<p align="center"><a href="README.md">English</a></p>

![Le studio d'éclairage avec sept appareils](docs/images/studio.png)

> Lumen Control est un projet indépendant. Il n'est **ni affilié à Razer Inc., ni approuvé par elle**. Razer, Chroma, Synapse et les noms des produits sont des marques de Razer Inc., citées seulement pour dire quel matériel est pris en charge.

## Ce qu'il fait

- **Studio d'éclairage.** Place tes appareils sur une zone de travail, peins chaque LED et empile des effets qui passent d'un appareil à l'autre.
- **Visualiseur audio.** L'éclairage suit le son de l'ordinateur.
- **Remappage des touches et des boutons**, avec une deuxième couche (Hypershift) et des macros.
- **Profils par application.** Un profil, ses touches et son éclairage s'activent quand un programme passe au premier plan.
- **Fonctionne en arrière-plan** et remet tout en place à l'ouverture de session.
- **51 langues.** Le français est la langue d'origine et l'anglais est complet. Les 49 autres sont partielles.

## Appareils

| Appareil | Par | État |
| --- | --- | --- |
| Nommo Chroma, Base Station Chroma, Tartarus V2 | OpenRazer | Fonctionne sur le matériel de l'auteur |
| Basilisk V3 Pro et DeathStalker V2 Pro jumelés à un tapis HyperFlux V2 | Lumen Control | Éclairage, luminosité, batterie, DPI, fréquence, jumelage, limite de charge |
| Kraken V4 Pro | Lumen Control | L'éclairage, les réglages et une partie de l'écran fonctionnent. [Détails et problèmes ouverts](docs/openrazer/KRAKEN_AND_HYPERFLUX.md) (en anglais) |
| Autres appareils gérés par OpenRazer | OpenRazer | Devraient fonctionner, non testés |

## Installer

Testé sur Ubuntu 26.10 avec GNOME sous Wayland.

1. Installe [OpenRazer](https://openrazer.github.io/#download).
2. Télécharge le fichier `.deb` dans les [versions publiées](../../releases).
3. Lance :

   ```sh
   sudo apt install ./lumen-control_*_all.deb
   ```

4. Ferme ta session, rouvre-la, puis ouvre Lumen Control.

Le [README anglais](README.md) donne aussi l'installation depuis le code source, les permissions et l'aide en cas de problème.

Écrit avec l'aide d'une IA (Claude) et testé sur le matériel de l'auteur. Licence : [GPL-2.0-or-later](LICENSE), comme OpenRazer.
