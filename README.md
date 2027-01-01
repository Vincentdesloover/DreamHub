# Forge V0.93 — boutons WEB / Installer (PWA)

Chaque fiche affiche exactement WEB et Installer, alignés en grille comme en liste. Le menu Installer présente Windows, macOS et Linux ; les versions natives non qualifiées ou non publiées restent grisées. Le navigateur vérifie la signature Ed25519 du catalogue de métadonnées et la distribution Windows signée séparément ; les anciennes indications de packages de /api/catalog ne sont pas une autorité de déploiement. La dernière adresse WEB embarquée publiée reste disponible hors ligne comme référence, sans prétendre l'avoir revérifiée. Les installations Windows passent par Forge Windows, pas par un faux téléchargement depuis le navigateur. Le menu contextuel conserve les informations et la gestion historique explicitement distincte.

Identifiant PWA, URL, icônes, manifeste et préférences inchangés. Nouveau cache V0.93. La mise à jour PWA ne publie aucun nouvel installateur Windows et ne change ni le Worker /api/catalog ni la recette de distribution signée ; la séquence stable existante et son sidecar restent intacts. Le catalogue distant indépendant sera alimenté uniquement par snapshots authentifiés. À cette étape, aucune distribution macOS ou Linux n'est qualifiée.

# Forge V0.92 — Creative Suite by Animyou (PWA)

Forge remplace le nom affiché DreamHub. L’URL historique, les identifiants, les favoris, le stockage, le protocole du gestionnaire historique et les 23 fiches du catalogue restent inchangés. Project est affiché sous Anvil (alias Project), avec le même ID et la même URL. Six versions web vérifiées le 01/01/2027 sont actualisées dans le catalogue hors ligne.

La version Windows signée stable reste DreamHub V0.90.2 / séquence 3. Aucun installateur Forge Windows n’est publié par cette mise à jour. La future version native nécessite une qualification distincte, sans migration automatique des chemins ni des données. Déployer uniquement le Worker et ses assets complets, conserver /api/catalog, l’intégralité de la distribution signée et les réglages existants.

# DreamHub V0.91 — PWA uniquement

Six onglets Production (par défaut), Web, Gestion, Utilitaires, Prototype, Toutes. Les favoris existants remontent dans leur catégorie et Toutes. Le catalogue web contient les 23 fiches vérifiées déjà référencées dans la suite, avec identifiants historiques et alias Rythmo/ShotDirector. Le navigateur conserve les préférences et la gestion PWA ; le gestionnaire Python historique reste inchangé. Le catalogue distingue les états vérifiés des valeurs de référence hors ligne.

La distribution Windows stable reste **DreamHub V0.90.2 / séquence signée 3**, sans nouveau paquet Windows V0.91 ni modification de l'index, du sidecar ou des installateurs existants. La qualification native de V0.91.0 est indépendante et non terminée ; cette publication Web ne la remplace pas.

# DreamHub V0.89

Actualisation du catalogue après publication vérifiée de Bitmap et Vector V0.002. Identifiants internes `photolab` / `vectorlab` et anciens noms de recherche préservés pour les favoris, nouvelles adresses et icônes officielles. Aucune autre modification des logiciels ou du lanceur.

Refonte du gestionnaire : deux barres horizontales, grille 4 colonnes adaptable et liste, recherche, filtres catégorie/état, tri, favoris persistants et menus par carte. Palette exacte Animyou UI Standard V0.002 / DreamStopMotion V0.41. Le manifeste PWA conserve son identifiant et son logo. Catalogue de 20 entrées : AniToon conserve l'identifiant dreamtoon, MotionEffect, Project, Bitmap (ancien PhotoLab), Vector (ancien VectorLab) et DreamMail ont été ajoutés après vérification des versions effectivement publiées. DreamDrive et DreamMovie restent des prototypes clairement indiqués ; PVP demeure un programme Windows à installation privée. DreamMail pointe vers son déploiement dédié effectivement actif, sans toucher à l'ancien Worker.

Le manifeste commun du catalogue conserve la provenance des versions et les états de publication vérifiés. /api/catalog vérifie les versions des applications, les packages signés par empreinte SHA-256 et la disponibilité des nouvelles découvertes autorisées. Aucun état d'installation PWA tierce n'est inventé ; le bouton Installer guide vers l'origine officielle. Les sous-requêtes utilisent explicitement les routes publiques Cloudflare avec rejet des redirections, budget de 45 requêtes et échéance de 14 secondes ; aucune liaison privilégiée avec les autres applications. Les mises à jour Windows sont signalées uniquement avec un package vérifié et une version installée connue. Les préférences de recherche, vues et favoris ne modifient pas les autres logiciels. Le gestionnaire Desktop conserve ses mécanismes de sécurité et d'archives, avec une disposition compacte adaptée ; tests réels de son serveur local, validation physique Windows restant nécessaire.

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
