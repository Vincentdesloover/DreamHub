# DreamHub V0.1

Hub web installable (PWA) et gestionnaire ZIP local pour Windows.

## GitHub + Cloudflare
1. Extraire l'archive. Créer un dépôt GitHub `DreamHub` puis y mettre le contenu du dossier (avec `public/` et `wrangler.jsonc` à la racine).
2. Dans Cloudflare > Workers & Pages, créer un Worker relié au dépôt GitHub. Ne pas définir de commande de build. Commande de déploiement : `npx wrangler deploy`. La configuration sert les fichiers statiques de `public/`.
3. Alternative Cloudflare Pages : connecter le dépôt, preset None, commande de build vide, dossier de sortie `public`.
4. Ouvrir le domaine attribué par Cloudflare. Le site peut être installé dans Chrome/Edge comme PWA.

## Catalogue
Modifier `public/catalog.json` dans GitHub pour ajouter les adresses web, les liens ZIP (par exemple vers GitHub Releases), et les versions de chaque logiciel. Les champs `url` et `download` vides restent à configurer. La version web DreamRythmo est préremplie, les autres URLs ne sont pas supposées. Les réglages accessibles dans la page sont des surcharges locales au navigateur uniquement. Les versions affichées dans le site sont déclaratives, pas une détection des installations.

## Gestionnaire Windows
Télécharger `DreamHub-Desktop.zip` depuis le hub, l'extraire et lancer `START-DREAMHUB.bat` (Python 3.10+ avec Tkinter requis). Importer les ZIP de ses logiciels et utiliser Ouvrir, Mettre à jour ou Désinstaller. La désinstallation archive les dossiers, au lieu de les supprimer définitivement. Le gestionnaire n'installe pas automatiquement les dépendances des programmes. Voir `desktop/README.txt`.

Les deux interfaces sont indépendantes dans cette version : le site ne peut pas directement installer ou désinstaller les programmes sur Windows et ne lit pas l'état des installations du gestionnaire. Le catalogue local est livré dans le ZIP du gestionnaire. Les quatre programmes ne sont pas inclus.

## Test en local
Depuis le dossier du dépôt : `python -m http.server 8000 --directory public` puis ouvrir http://localhost:8000.
