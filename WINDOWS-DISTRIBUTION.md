# Distribution Windows signée d’Animyou

La PWA et l'API du catalogue restent indépendantes de la distribution Windows. L'index et ses fragments sont assemblés comme ressources statiques du Worker DreamHub.

- La publication officielle provient de la chaîne privée de signature, et non d'un build Web.
- La configuration versionnée `distribution-release.json` épingle l'archive officielle par tag, nom, taille, SHA-256 et séquence. La compilation Cloudflare exécute `python3 scripts/build_distribution.py` avant `npx wrangler deploy`. Un échec de vérification interrompt le déploiement.
- La signature Ed25519 de l'index, l'expiration, les fichiers et les empreintes des fragments et des packages sont vérifiés avant de matérialiser `public/distribution`. Cette signature est distincte d'Authenticode.
- Les archives de distribution ne contiennent ni données professionnelles, ni jeton, ni clé privée. La clé privée ne doit jamais être déposée dans ce référentiel.
- Pour une nouvelle distribution, augmenter la séquence, préserver les paquets approuvés et leurs octets vérifiés, et remplacer la configuration uniquement après qualification. Ne jamais republier un index ancien en retour arrière : utiliser une nouvelle séquence signée et les versions encore autorisées. Le renouvellement doit précéder l'expiration du précédent index.
- Les tests locaux `python3 scripts/test_materialize_distribution.py` emploient des clés synthétiques jetables. N'utiliser jamais une clé privée réelle pour les tests locaux.

La première séquence comprend DreamHub V0.90, Bitmap V0.003 et Vector V0.003 x64. La PWA V0.89 reste inchangée. Les tests de l'installation et de l'intégration Windows ont réussi ; la qualification GPU physique reste distincte.
