# DreamHub V0.3

Catalogue web installable (PWA) et gestionnaire local Windows connecté.

## Déploiement GitHub / Cloudflare
- Décompresser le ZIP et placer le contenu du dossier DreamHub-v0.3 à la racine du dépôt GitHub (public/ et wrangler.jsonc).
- Cloudflare Workers : connecter le dépôt, aucune commande de build, déploiement `npx wrangler deploy`. Cloudflare Pages : preset None, build vide, dossier de sortie `public`.
- Ouvrir l'adresse HTTPS dans Chrome ou Edge. Le bouton Installer de DreamHub est en haut à droite. Lorsqu'il est installé, le bouton Désinstaller explique comment le supprimer dans le navigateur (une PWA ne peut pas se désinstaller par JavaScript).

## Connecter les installations Windows au hub web
1. Depuis DreamHub web, télécharger le gestionnaire Windows, extraire le ZIP et lancer START-DREAMHUB.bat. Python 3.10+ avec Tkinter est requis. Fermer l'ancien gestionnaire V0.1/V0.2 s'il est ouvert.
2. Dans le gestionnaire, cliquer sur « Copier le code de connexion ».
3. Sur ton propre site DreamHub, cliquer sur « Connecter » et coller le code. Autoriser l'accès au réseau local si Chrome/Edge le demande. Le gestionnaire doit rester ouvert. Le code est stocké dans le navigateur ; ne jamais le partager ni le coller sur un autre site.
4. Cliquer sur Installer. Une confirmation s'affiche dans le gestionnaire Windows. Si le catalogue contient un ZIP HTTPS, il propose de le télécharger ; sinon, sélectionner l'archive locale. Le bouton devient Ouvrir + Désinstaller une fois l'installation terminée. La désinstallation archive l'intégralité du dossier pour préserver les projets éventuels.
5. Le hub compare les versions numériques installées et disponibles. Si la version disponible est plus récente, « Mettre à jour » apparaît. Le bouton Actualiser recharge le catalogue et interroge GitHub.

Les PWA externes (installées via Chrome/Edge) et les programmes installés en dehors du gestionnaire ne sont pas détectables par ce site. Les boutons gèrent uniquement les installations ZIP du gestionnaire. Si le navigateur bloque le réseau local, utiliser directement DreamHub Desktop. La connexion est limitée à 127.0.0.1:47831 et protégée par un code aléatoire ; les actions nécessitent une confirmation dans la fenêtre locale.

## Publier les versions de tes applications
Dans `public/catalog.json`, compléter chaque application. Aucun bouton de configuration dans l'interface.
- `githubRepo` : le propriétaire et le dépôt réels, sous la forme `proprietaire/depot`, sans URL.
- `assetName` : nom exact du ZIP joint à la Release si plusieurs ZIP existent ; vide = premier ZIP de la Release.
- `url` : adresse web de l'application.
- `version`, `releasedAt` (AAAA-MM-JJ) et `download` : version, date et URL HTTPS du ZIP à utiliser en l'absence d'une Release accessible.
- `knownAt` : date de constat de la version, distincte d'une date de publication.

Pour publier une mise à jour, créer une GitHub Release publique (par exemple tag `v1.6.18`), joindre le ZIP réellement exécutable et publier la Release non brouillon/non préversion. Le hub utilise l'API GitHub `releases/latest`, la date de publication et le ZIP joint. Un dépôt privé, une limite d'API ou une Release absente déclenche le repli sur le catalogue. Les noms réels des dépôts ne sont pas fournis : ils restent vides, tout comme les dates de publication non vérifiées. DreamRythmo et DreamStopMotion ont leurs dernières versions connues préremplies, les autres versions restent non renseignées. Les archives des applications ne sont pas incluses.

## Test local
`python -m http.server 8000 --directory public` puis http://localhost:8000. Pour les applications HTML installées, le gestionnaire démarre un serveur local ; pour les scripts/EXE, les dépendances éventuelles restent nécessaires. Les anciennes installations sont conservées dans `%LOCALAPPDATA%\DreamHub\Archives`.
