# Fusion de l’interface originale et du serveur 2.0 (brouillon)
Cette branche n'est pas le jeu public. Elle conserve les couleurs, polices et composants de l'interface originale et utilise le serveur WebSocket déjà testé dans la branche v2-multijoueur-prive. Les deux sites actuellement en ligne sont inchangés.

## Catalogue
- 200 entrées en français, anglais et espagnol, 156 identifiants de questions distinctes (180 entrées originales + 20 nouvelles).
- 28 questions gratuites uniques dans chacun des pools couple et amis mixtes. Une partie de 8 questions évite tout doublon. Les nouveaux salons favorisent les questions jamais vues par les participants, grâce aux seuls identifiants conservés sur le navigateur, sans conserver les réponses. Si tous les choix ont déjà été vus, le serveur choisit les moins souvent/récemment vues. L'exception est le défi du jour demandé expressément.
- Changer une question ne montre pas de nouveau une question déjà révélée dans cette même partie.
- Les questions premium et les pools spécialisés de l'ancienne version sont conservés dans le catalogue, mais ne sont pas proposés avant migration et validation du paiement. Pas de paiement activé dans ce brouillon.

## Interface
Couleurs et composants CSS d'origine, mêmes polices, modes Amoureux/Amis, invitations, réponses libres ou à choix, option de passer, changement de question, trois langues, défi quotidien et premiers niveaux/badges sur le navigateur. Ce sont les fonctions de la fusion à vérifier, et non une annonce d'équivalence complète avec l'ancien jeu. Le paiement, tableau admin, APK, progression ancienne et options de groupe spécialisées restent à vérifier ou migrer. Aucune modification de main ni du déploiement Render existant. Ne pas remplacer la production avant les tests de non-régression, de compatibilité et les essais sur deux téléphones.

## Vérifications à faire
`python -m unittest -v test_questions test_game`, `node --check static/app.js`, puis `python test_browser.py` (Playwright Chromium). Le nouveau serveur est volontairement isolé jusqu'aux tests.
