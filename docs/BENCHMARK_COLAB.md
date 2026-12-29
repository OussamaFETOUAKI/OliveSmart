# Benchmark historique Colab

Première campagne à six sites météo, conservée pour reproduire les résultats du rapport initial. L’application utilise les résultats de la [campagne Kaggle](../kaggle/benchmark_gpu_v1/README.md).

## Données et protocole

- **NASA POWER : 13 152 journées-sites**, 2020-2025, six coordonnées régionales marocaines. Températures, humidité, vent, pression, pluie et rayonnement alimentent le calcul ET0.
- Quatre sites de développement : Fès, Meknès, Settat et Béni Mellal. **Marrakech et Taounate sont exclus du réglage** et évalués sur le dernier bloc temporel.
- Fenêtres de **14 jours**, cible journalière à t+h. Entrées réseau **(N, 14, 14)** : treize variables et un canal physique connu à l’origine.
- 70/15/15 des dates uniques, ordre chronologique, purge des fenêtres traversantes. Imputation et standardisation ajustées seulement sur train. Les effectifs après purge diffèrent des pourcentages initiaux.
- Baselines moyenne et persistance FAO-56, Random Forest, XGBoost, LightGBM, hybride FAO56-XGBoost, LSTM, GRU et CNN-LSTM.
- Trois configurations par famille apprise. Pour chaque réseau et horizon : trois budgets **50/100/150**, Early Stopping patience 12, Adam, MSE sur cible standardisée, batch 32, shuffle=False. **81 essais DL** au total.
- La **MAE validation choisit les modèles avant le test**. Le test est maintenant consulté : toute nouvelle décision influencée par ces scores demande une nouvelle évaluation indépendante.
- Les trois graines sont liées aux trois configurations ; ce ne sont pas des répétitions indépendantes par configuration. Pas d’Optuna ni de walk-forward multi-campagne exécuté dans cette version.

## Résultats primaires réels

Candidats retenus sur validation. MAE et RMSE en mm/j, R² sans unité.

| Horizon | Candidat | MAE test | RMSE test | R² test |
|---|---|---:|---:|---:|
| 3 jours | GRU | 0,476564 | 0,625229 | 0,841922 |
| 7 jours | XGBoost | 0,532578 | 0,681827 | 0,812407 |
| 14 jours | XGBoost | 0,553877 | 0,713351 | 0,794246 |

Tous les modèles figurent dans les [comparaisons CSV](../results/public_proxy_v1/). Un autre modèle peut obtenir une meilleure MAE test sans remplacer le candidat choisi sur validation. La différence GRU/LSTM à 3 jours est faible et ne constitue pas une preuve statistique de supériorité.

### Paramètres des réseaux retenus à 3 jours

| Réseau | Unités | Dropout externe | Learning rate | Poids appris | Époques exécutées / poids retenus |
|---|---:|---:|---:|---:|---:|
| GRU | 128 | 0,30 | 0,0001 | 59 457 | 50 / 47 |
| LSTM | 128 | 0,30 | 0,0001 | 77 377 | 50 / 41 |
| CNN-LSTM | 32 | 0,10 | 0,001 | 10 785 | 17 / 5 |

Le Dropout est une couche séparée, pas un dropout récurrent interne. CNN-LSTM ajoute une Conv1D causale (32 filtres, noyau 3). Les réseaux utilisent Dense(32, ReLU), puis Dense(1, linéaire). Une sortie linéaire ne garantit pas une dose opérationnelle admissible.

## Évaluation complémentaire 2026

**2 004 journées-sites**, janvier-novembre 2026. Entrées ERA5-Seamless via Open-Meteo (température/humidité ERA5-Land, forçages ERA5). Deux références distinctes : ETc calculée sur ERA5 et 0,65 × WaPOR RET. Les modèles restent gelés, sans fit et sans nouvelle sélection.

Les **27 modèles** ont reproduit chacun 100 prédictions NASA archivées à la tolérance 0,0001 mm/j. L’inférence complémentaire a eu lieu sur CPU local, après l’entraînement Colab T4. Les écarts mélangent prévision, période et fournisseur ; les délais de publication ne sont pas simulés.

Les [108 lignes de scores](../external_results/public_proxy_v1/external_comparison.csv), [contrôles de reproduction](../external_results/public_proxy_v1/inference_reproduction_checks.csv) et prédictions des candidats sont conservés. Les rasters bruts ne sont pas versionnés ; `additional_data.py` permet leur collecte avec contrôle MD5. RET reste une référence climatique, pas une dose optimale de terrain.

## Exécuter sans réentraînement

Le notebook pédagogique fonctionne en mode archive par défaut (`RUN_TRAINING=False`). Les données et résultats nécessaires sont embarqués : aucun téléchargement de données n’est requis pour l’analyse. Ce mode reconstruit un contrôle du prétraitement sur train mais n’entraîne aucun prédicteur.

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate
# Linux/macOS : source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python scripts/verify_results.py
python -m unittest discover -s tests -v
```

## Réentraîner sur GPU

Dans Colab : GPU T4, `RUN_TRAINING=True`, puis cellules dans l’ordre. Après modification des versions, redémarrer la session si NumPy était déjà chargé. Les sorties d’une nouvelle expérience sont séparées des archives.

Pour une machine GPU compatible :

```bash
python -m pip install -r requirements-training.txt
python scripts/train.py --horizons 3 7 14
```

Le script exige un GPU et crée un nouveau dossier. Les versions exactes d’origine figurent dans [pip_freeze.txt](../docs/pip_freeze.txt). Les durées dépendent du matériel ; les budgets de recherche des familles sont différents. Sous Windows natif, utiliser Colab ou un environnement compatible GPU TensorFlow pour l’entraînement.

Pour refaire le contrôle externe complet, il faut d’abord disposer des 27 poids de l’archive complète ou d’un nouveau benchmark. Le dépôt Git contient seulement les trois candidats retenus ; la commande suivante concerne une archive complète avec les neuf modèles par horizon :

```bash
python src/external_validation.py . data/external_2026/external_2026.csv external_results/nouvelle_verification
```

Les modèles `.keras` et `.joblib` du dépôt sont les artefacts de l’exécution archivée, pas des modèles agronomiques approuvés pour le terrain. Ne charger des fichiers sérialisés que depuis une source de confiance. Le script refuse d’écraser une évaluation externe terminée.

## Distribution des poids

Pour la campagne Colab, seuls GRU à 3 jours et XGBoost à 7/14 jours sont versionnés, avec les prétraitements. Les 54 tableaux de prédictions test/sites réservés, les partitions, tous les scores et les historiques sont conservés pour contrôler la comparaison des 27 modèles. Les autres poids et les PNG régénérables restent dans l’archive locale complète et sont exclus de Git. Le notebook affiche déjà les figures et le code permet de réentraîner les neuf familles. [Manifeste de distribution](../docs/FROZEN_DISTRIBUTION.json).
