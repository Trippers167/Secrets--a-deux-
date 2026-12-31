# Secrets à Deux 2.0 — Alpha multijoueur

Ce dossier constitue un prototype **séparé**. Il ne remplace pas le jeu GitHub Pages à la racine du dépôt. Aucun paiement, déblocage premium ou déploiement public n'est activé. Les questions de cette alpha sont des exemples non explicites; les contenus et fonctionnalités de la version actuelle ne sont pas encore tous migrés.

## Fonctionnel dans cette alpha

- Salon privé pour 2 amoureux, ou groupe de 2 à 12 amis.
- Invitation par lien à identifiant aléatoire de 128 bits; pas de saisie d'un code à quatre chiffres.
- Véritable serveur WebSocket : le serveur contrôle les tours, la question, la réponse, le score et la rotation. Le score ne peut pas être modifié par les clients.
- La réponse secrète n'est pas envoyée aux autres clients avant la révélation. Si une manche est passée, la réponse n'est pas révélée.
- Reconnexion avec un jeton individuel, conservé dans le stockage de session du navigateur; les participants ne voient pas le jeton des autres.
- Interface mobile, consentement 18+, choix de passer une question. Aucun journal d'accès ni stockage permanent des réponses. Les salons en mémoire expirent après deux heures d'inactivité et sont perdus au redémarrage du processus.
- Aucun recours au serveur MQTT public ni à un CDN de scripts.

## Lancer localement (Python 3.11+)

```
python -m venv .venv
# Linux/macOS : source .venv/bin/activate
# Windows : .venv\Scripts\activate
python -m pip install -r requirements.txt
python server.py
```

Ouvre `http://127.0.0.1:8080` sur deux fenêtres séparées. Crée une partie, partage le lien privé, rejoins-la et démarre. Chaque joueur répond ou devine selon son tour. Ne partage pas l'intégralité du lien dans un espace public : toute personne qui reçoit l'invitation peut rejoindre un salon disponible.

## Tests

```
python -m unittest -v test_game.py
node --check static/app.js
# Optionnel, test sur deux contextes de navigateur indépendants :
python -m pip install playwright
python -m playwright install chromium
python test_browser.py
```

Les tests WebSocket couvrent le salon, l'invitation, les rôles, une réponse privée, les scores, l'absence de double score, la reconnexion au serveur, le passage d'une question, la fin de partie et la rotation de trois joueurs. Test de navigateur fourni mais non exécuté ici : navigateur Chromium non disponible et téléchargement refusé. Ne pas considérer le test sur deux vrais appareils comme validé.

## Hébergement / prochaine étape

Le jeu a besoin d'un hébergement Python permanent avec WebSocket et HTTPS, séparé de GitHub Pages qui n'exécute pas de serveur. Déployer **ce dossier** avec `HOST=0.0.0.0`, `PORT` fourni par l'hébergeur, `PUBLIC_ORIGIN=https://ton-domaine.example` (adresse HTTPS exacte, sans chemin). Le proxy doit transmettre WebSocket. Utiliser un seul processus tant que les salons sont en mémoire. Aucun compte payant ni hébergement n'a été créé.

Avant une mise en production : test sur deux téléphones et plusieurs réseaux; gestion des abus à l'IP/compte au proxy; observabilité agrégée sans réponses; vérification de l'expiration et des limites avec une charge réelle; politique de confidentialité/conditions, contrôle d'accès administrateur côté serveur. Migrer ensuite le catalogue de questions et les langues, ajouter des packs premium seulement après validation sécurisée des paiements sur le serveur, puis le tableau de bord de conversion sans conserver les réponses intimes. Ne pas fusionner cette branche avec la production avant validation.

Pour un test gratuit sur Render : créer un **Web Service** depuis la branche `v2-multijoueur-prive`, Root Directory `secrets-v2`, Runtime `Python`, Build Command `pip install -r requirements.txt`, Start Command `HOST=0.0.0.0 python server.py`, Health Check Path `/health`, instance `Free`. Le serveur reconnaît automatiquement l'URL fournie par Render. L'offre de test se met en veille après 15 minutes sans trafic; les parties en mémoire sont alors perdues. Choisir une offre payante n'est pas nécessaire pour tester et nécessite une décision séparée.
