# Acquisition gratuite — bêta Secrets à Deux

## Objectif

Mesurer ce qui attire une vraie partie et ce qui fait revenir à une revanche, plutôt que compter des followers comme des joueurs. Les 100 premiers testeurs sont un objectif, pas un chiffre acquis.

## Canal et partage

- TikTok : `https://secrets-a-deux-beta.onrender.com/?src=tiktok`
- Facebook : `https://secrets-a-deux-beta.onrender.com/?src=facebook`
- YouTube : `https://secrets-a-deux-beta.onrender.com/?src=youtube`
- Instagram (si disponible) : `https://secrets-a-deux-beta.onrender.com/?src=instagram`
- Presse : `https://secrets-a-deux-beta.onrender.com/?src=press`
- Quand activée, la bêta crée elle-même des liens d'invitation (`invite`) et de défi (`challenge`). Le code de salon reste dans le fragment du lien et n'est pas dans les statistiques.

Les liens restent jouables avec ou sans la mesure. Les balises d'aperçu social et le lien canonique redirigent la découverte au lancement officiel, pas aux anciennes versions. Le lien de confidentialité est mis à jour lorsque la mesure est activée.

## Activation et portée

**Par défaut désactivée.** Sur le serveur bêta seulement, activer `BETA_GROWTH_METRICS=1` après validation et à un moment sans partie en cours. Aucun nouveau service, aucune base de données, aucun compte administrateur ou endpoint public. Ne pas toucher à Neon, Stripe, staging ni à l'ancienne version. Les métriques journalières agrégées sont écrites en deltas dans les journaux privés Render au plus une fois par minute lorsque de nouveaux événements existent, et à l'arrêt gracieux.

Le suivi distingue page requests (bots/rafraîchissements potentiels), salons créés valides, entrées acceptées, parties commencées, places occupées au lancement, parties terminées/interruptions et revanches. Les canaux sont des catégories fixes, auto-déclarées et non une preuve d'origine. Les statistiques de partie sont attribuées au canal du créateur; les entrées au canal du joueur qui rejoint. Une nouvelle partie dans le même salon depuis le résultat constitue une revanche. Aucun nom, identifiant de salon/joueur, réponse, adresse IP, référent complet, cookies de mesure ou profil individuel ne sont utilisés. Des données peuvent être perdues à un arrêt brutal ou quand l'hébergement supprime ses journaux. Ne pas qualifier les places cumulées de joueurs uniques; ce système ne mesure pas une rétention individuelle. Ne pas interpréter le ratio des compteurs de dates différentes comme une conversion exacte de visiteurs.

Exporter les journaux autorisés (privés), puis `python growth_report.py render-beta.log` pour agréger les deltas, en dédupliquant les lots. Ne partager que des totaux anonymes et les limites du comptage.

## Plan d'expérimentation

1. Acquisition : publier la question intrigante, le duel à distance, le défi entre amis en FR/EN/ES, éviter les publications identiques en rafale. Lien de campagne par réseau quand activé.
2. Activation : comparer salons créés et parties commencées; si beaucoup de salons restent vides, améliorer l'invitation, pas seulement la quantité de vidéos.
3. Engagement : analyser parties terminées et revanches par lots suffisamment grands. Les questions et réponses restent privées.
4. Boucle organique : inviter des amis volontairement; inviter à partager une carte de score agrégée (pas les réponses ni noms). Pas de récompense pour faux avis, faux comptes, spam ou manipulation.
5. Viabilité : surveiller le quota Render et les coûts, garder la bêta gratuite. Avant des revenus réels : validation de Stripe, conformité, facturation, politique de remboursement et décision du propriétaire. Aucun revenu garanti.
