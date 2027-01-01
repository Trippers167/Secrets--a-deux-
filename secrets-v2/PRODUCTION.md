# Secrets à deux — portail de mise en production

## Séparation obligatoire
- La branche publique de validation `v2-complicite` reste en mode démo/sandbox.
- `release-security` contient les contrôles de production. Ne pas déployer ce code de paiement sur le service de test.
- La base réelle doit avoir la marque `live_wallet.release_marker = production`. Les historiques, soldes et clés de récupération démo ne sont jamais migrés. L'API démo ne doit pas être montée avec l'API réelle.
- Le serveur réel exige une nouvelle origine HTTPS et une base PostgreSQL isolée avec TLS vérifié.
- Clé Stripe serveur restreinte `rk_live_` et signature webhook réelle `whsec_`, jamais dans le dépôt ni dans le navigateur. Les clés test ne peuvent pas ouvrir le mode réel.
- Variables documentées dans `production_payments.validate_release`. Le marqueur de validation n'est pas une preuve : ne définir `LIVE_RELEASE_APPROVED=1` qu'après toutes les vérifications ci-dessous. `LIVE_NEW_SALES=0` pause les nouvelles ventes sans couper les webhooks ou les soldes.

## Règles des coins et sécurité des joueurs
- Les trois recharges sont fixes côté serveur : 20/50/70 coins pour 1,99/4,99/6,99 CAD, avant taxes si applicables. Les coins ne sont pas remboursables en espèces sur demande et ne sont ni transférables ni convertibles; toute politique de remboursement doit néanmoins respecter la législation et les droits applicables.
- Les comptes sont rattachés au sujet du JWT Neon Auth (clé publique EdDSA, émetteur, expiration, audience si applicable, courriel vérifié et compte actif), pas à un numéro fourni par le client.
- Achat réservé aux adultes qui acceptent la version des conditions. La confirmation doit montrer le prix en dollars, le nombre de coins et fournir une annulation simple. Pas de relance incitant les mineurs à payer.
- Plafond provisoire de 25 CAD sur 24 h et de 1 000 coins, une recharge en attente à la fois. Aucun renouvellement automatique ni transfert.
- Crédit uniquement après webhook Stripe signé, mode réel, montant/devise et session attendus, paiement réellement payé. Le retour navigateur ne peut pas créer de coins. Paiements en double idempotents. Aucun endpoint de crédits gratuits.
- Un remboursement (même partiel) ou un litige déclenche une mise en examen et gèle les dépenses et accès premium du compte; audit conservé. Un événement de risque arrivé avant le paiement doit bloquer son crédit. Le traitement de résolution des litiges et des remboursements doit être validé par le propriétaire; ne pas promettre de remboursement automatique.
- Le registre de paiements/achats est transactionnel. Ne jamais modifier les soldes manuellement. Tâches de réconciliation, alertes de webhook en échec et restauration de sauvegarde doivent être mises en place avant lancement.

## Critères à cocher AVANT vente réelle
1. **Compte Stripe et contenu** : compte réel autorisé aux encaissements, et confirmation de l'admissibilité du jeu et de ses packs exacts (y compris les contenus potentiellement adultes) et de la monnaie virtuelle. Conditions : https://stripe.com/fr-ca/legal/restricted-businesses. Ne pas masquer le contenu.
2. **Identité** : fournisseur Neon Auth isolé, SMTP de production et domaine de confiance configurés (localhost interdit, vérification du courriel obligatoire, révocation au changement de mot de passe). https://neon.com/docs/auth/production-checklist. Connecter et valider le flux UI inscription, connexion, vérification, récupération et déconnexion de deux comptes indépendants. Évaluer la politique d'âge et les contrôles applicables.
3. **Service** : hôte distinct et fiable, endpoint des webhooks disponible y compris quand l'application est inactive; journalisation, alertes, sauvegarde et restauration testées. Le service gratuit actuel peut dormir et ne constitue pas encore un engagement de disponibilité.
4. **Produits et taxes** : vérifier traitement TPS/TVQ et ventes internationales, afficher devise et prix total avant paiement, fournir coordonnées de support, politique de remboursement, conditions et confidentialité; obtenir confirmation du propriétaire. Ne pas activer Stripe Tax tant que les inscriptions fiscales nécessaires ne sont pas vérifiées.
5. **Integration** : connecter UI de production au module `ProductionGateway`, jamais au portefeuille de test. Ajouter les événements signés `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`, `charge.refunded` et `charge.dispute.created` dans un environnement de validation isolé. Tester toute la chaîne avec paiement sandbox, échec, répétition/ordre inversé, remboursement, solde insuffisant, accès croisé, perte de session, réconciliation et restauration.
6. **Validation finale** : confirmer toutes les sections, activer la destination webhook réelle (pas de test en mode réel avec une fausse carte), vérifier le compte lié à la clé, limitation des permissions, mode d'urgence et réconciliation; faire approuver le lancement par le propriétaire. L'activation du compte Stripe ou le fait que des tests locaux passent ne suffit pas.
7. **Android** : vérifier les exigences de facturation du canal de distribution (Google Play le cas échéant); le test du site Web ne suffit pas à autoriser Stripe dans une application distribuée par une boutique.

## État de cette branche
Le socle de registre, l'identité vérifiable et le module API sont isolés; tests de sécurité sur PostgreSQL local avec événements signés fictifs. L'interface du véritable service, SMTP, hébergement de production, procédures de réconciliation et feu vert de conformité restent à valider. Aucun encaissement réel ni clé réelle n'est activé par cette branche.
