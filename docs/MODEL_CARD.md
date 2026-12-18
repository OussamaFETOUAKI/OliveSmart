# Modèles OliveSmart - fiche d’usage

## Tâche et entrées

Régression : ETc journalière à t+3, t+7 ou t+14. Fenêtre de 14 jours, treize variables configurées et un canal physique connu à l’origine. Pour les réseaux, la forme est `(N, 14, 14)`. La cible est calculée avec Kc=0,65, non mesurée sur les oliviers.

## Sélection

MAE validation minimale : GRU à 3 jours, XGBoost à 7 et 14 jours. Le test n’est pas utilisé pour cette règle. Il a depuis été consulté et ne peut plus servir à une nouvelle sélection indépendante. Les comparaisons test entre modèles ne remplacent pas le choix fixé sur validation.

## Artefacts

Les résultats des 27 modèles sont dans `results/public_proxy_v1/`. Le dépôt versionne uniquement les trois candidats choisis sur validation ; les autres poids et PNG restent dans l’archive locale complète. Les prétraitements et scalers cibles y sont conservés. Les versions d’origine sont dans `docs/pip_freeze.txt` ; utiliser des versions compatibles pour la désérialisation. Les contrôles numériques doivent précéder un changement d’environnement d’inférence.

## Usage prévu

Étude pédagogique de prévision climatique et comparaison de méthodes. Les sorties ne sont pas approuvées comme doses d’irrigation. Aucune API, sonde ou vanne déployée n’est démontrée par ces artefacts.

## Limites

Six sites de grille météo, Kc constant, cible de substitution, fenêtres corrélées, grille limitée de réglage, absence de walk-forward multi-campagne et de répétitions indépendantes par configuration. Pas d’intervalle calibré, de test de supériorité statistique, de mesure d’économies d’eau ni d’impact sur le rendement. La sortie linéaire des réseaux ne garantit pas la non-négativité ou une contrainte agronomique.

## Évaluation externe

Inférence gelée sur 2026 avec entrées ERA5-Seamless et références ETc-ERA5 ou 0,65 × WaPOR RET. Ces références restent climatiques, sans vérité terrain. Les dates nominales ne simulent pas les délais opérationnels de publication des réanalyses.
