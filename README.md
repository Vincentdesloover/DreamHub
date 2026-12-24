# DreamHub V0.87

Catalogue de 15 applications : DreamPhoto, Evolution, PVP et DreamMovie ajoutés. Les versions Web existantes ont été contrôlées le 24 décembre 2026 ; la version Evolution officielle est 0.185, la candidate 0.197 n’est pas promue. PVP 1.00 : installation Windows privée, accessible via recherche dans le Drive authentifié ; aucun identifiant de dossier privé, binaire ou source privée n’est publié. DreamMovie est explicitement un prototype local, sans adresse fictive. Les outils administratifs privés restent hors du catalogue public. L’identité PWA et les favoris sont conservés.

# DreamHub V0.86

Le lanceur web et Windows affiche une ligne par programme. Le logo et le nom ouvrent l’application disponible. L’étoile mémorise les favoris sur chaque interface. Le bouton + affiche les détails et les options d’installation ou de mise à jour. DreamDrive renvoie aux builds Android.

# DreamHub V0.85

Menu latéral épuré : toutes les applications, favoris et catégories uniquement. Le téléchargement du gestionnaire Windows reste accessible dans la fenêtre d’installation d’une application Windows. Le numéro de version reste sous le logo, sans répétition en bas du menu.

Connexion locale automatique au gestionnaire Windows, sans code manuel. Première connexion : confirmation dans la fenêtre native, valable pour ce navigateur jusqu’à révocation. Le serveur local n’écoute que 127.0.0.1 et accepte uniquement l’origine officielle du Hub. Les demandes d’autorisation expirent et sont à usage unique. Télécharge DreamHub-Desktop.zip, extrais-le et lance INSTALL-DREAMHUB.bat (Python 3.10+ requis). Le démarrage Windows est facultatif. Pour les releases privées, GitHub CLI doit déjà être connecté ou un jeton de lecture local doit être configuré. Avec un package vérifié disponible, le bouton Installer lance le téléchargement directement ; sinon le gestionnaire propose un ZIP local de confiance. Les mises à jour automatiques, archives et confirmations de désinstallation sont conservées. Chrome/Edge peuvent demander une autorisation d’accès au réseau local. Le navigateur ne peut pas lancer un gestionnaire absent ni désinstaller une PWA tierce.

# DreamHub V0.8

Le catalogue et sa recherche s’affichent directement, sans bandeau supérieur ni barre Gestionnaire Windows. Les catégories, favoris, commandes par application et vérifications automatiques restent disponibles.

# DreamHub V0.7

Catalogue de 11 programmes, catégories Image, Vidéo, Animation, Audio, Jeux vidéo, Documents, Web & SEO, Utilitaires et Autres (multi-catégories), avec filtres Web, Windows, Android et frameworks, favoris et préférence locale pour masquer les prototypes. DreamHub lui-même reste le lanceur. DWCDB, Animyou-Gestion, les anciens dépôts DreamRythmo et les outils internes ne sont pas publiés. Les URL Workers des nouveaux outils sont dérivées de leurs configurations Wrangler et doivent être confirmées sur Cloudflare. DreamDrive est un projet Android, pas une PWA. DreamEngine est exclu du catalogue et de la découverte automatique.

## Découverte automatique
Un futur dépôt Dream* appartenant à Vincentdesloover peut apparaître automatiquement dans le Hub web : ajouter le topic GitHub `dreamhub` et un fichier racine `dreamhub.json` contenant par exemple `{"publish":true,"kind":"web","name":"DreamFuture","url":"https://dreamfuture.animyou.workers.dev/","version":"0.001","development":true,"categories":["Image"],"description":"Nouvelle application"}`. Ce fichier constitue une autorisation explicite de publier les champs du catalogue. Seules les URL HTTPS *.animyou.workers.dev à la racine sont acceptées. Aucune découverte n'autorise une installation Windows automatique. Les métadonnées des dépôts non approuvés ne sont jamais renvoyées au navigateur. Le secret facultatif GITHUB_READ_TOKEN reste côté Worker ; les dépôts privés doivent être accessibles à ce jeton pour être découverts. La recherche est limitée à six candidats par actualisation pour respecter les limites Worker. Les entrées statiques restent disponibles en cas d'échec GitHub. Les versions sont distinguées selon leur origine : Web déployé, GitHub ou dernière valeur connue.

## Windows
Télécharger DreamHub-Desktop.zip, extraire, fermer l'ancien gestionnaire, démarrer START-DREAMHUB.bat. Pour accéder aux Releases privées, connecter GitHub CLI (`gh auth login`) ou configurer localement `DREAMHUB_GITHUB_TOKEN` (Contents read). Le gestionnaire accepte seulement les assets désignés dans le catalogue dont GitHub fournit une empreinte SHA-256. Il vérifie le digest et l'archive, refuse d'installer pendant l'exécution, archive la version précédente et propose une restauration. Mises à jour automatiques désactivables dans Paramètres. DreamStopMotion utilise un package `DreamStopMotion-Windows.zip`; les autres logiciels sont web, Android ou frameworks. Sans release vérifiable, utiliser un ZIP local de confiance. Les projets doivent être exportés et stockés hors du dossier d'installation. Le catalogue ne détecte pas les installations PWA d'autres origines.

## Déploiement
Cloudflare Workers : `npx wrangler deploy`, avec `worker.js` et les assets de `public/`. Ne pas déployer sur Pages en mode statique : l'API nécessite le Worker. Les adresses de DreamGame, DreamDirector et DreamToon sont dérivées des noms Workers et doivent être validées sur le compte Cloudflare. Les versions de secours datent du 8 décembre 2026.
