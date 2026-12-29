# OliveSmart - Estimation intelligente des besoins en irrigation

**[Oussama FETOUAKI](https://github.com/OussamaFETOUAKI) et [Hamza RAFIK](https://github.com/hamza-rafik)**

- [Application Spring Boot et installation](application/README.md)
- [Lanceur Windows](Lancer-OliveSmart.bat) et [vidéo de démonstration MP4](presentation/OliveSmart_Demonstration.mp4)
- [Résultats, graphiques et modèles Kaggle](kaggle/benchmark_gpu_v1/README.md) et [notebook Kaggle](kaggle/OliveSmart_Kaggle_GPU_Light.ipynb)

### Résultats Kaggle sur le test

La campagne GPU a traité 52 608 observations issues de 12 sites météo. Le modèle de chaque horizon a été choisi sur la MAE de validation.

| Horizon | Modèle retenu | MAE (mm/j) | RMSE (mm/j) | R² |
|---|---|---:|---:|---:|
| 3 jours | LightGBM | 0,434 | 0,583 | 0,842 |
| 7 jours | XGBoost | 0,464 | 0,607 | 0,829 |
| 14 jours | LightGBM | 0,464 | 0,612 | 0,826 |

Projet pédagogique de prévision de l’ETc à **3, 7 et 14 jours**, avec comparaison de modèles classiques, temporels et hybrides. Le dépôt contient le code, les données, les modèles entraînés, les résultats, le notebook, la présentation et l’article avec son code Overleaf.

> La météo est réelle. La cible est un **proxy ETc = 0,65 × ET0 FAO-56**, avec Kc constant supposé. La validation d’une dose d’irrigation, d’une économie d’eau ou d’un effet sur le rendement nécessite des mesures de parcelles. Les sections historiques ci-dessous décrivent le benchmark précédent à six sites météo.

## Lire le projet

| Ressource | Accès |
|---|---|
| Notebook pédagogique, sorties déjà visibles | [30 cellules : code, résultats et graphiques](notebook/OliveSmart_Irrigation_FETOUAKI_RAFIK.ipynb) |
| Notebook GPU complet avec phase externe | [Google Colab](notebook/OliveSmart_Colab_GPU_complet.ipynb) |
| Article scientifique de 8 pages | [PDF](article/OliveSmart_Article_Scientifique_FETOUAKI_RAFIK.pdf) |
| Code modifiable dans Overleaf | [main.tex et figures](article/overleaf/) |
| Présentation de soutenance, centrée sur 3 jours | [PowerPoint](presentation/OliveSmart_FETOUAKI_RAFIK.pptx) |
| Synthèse des trois horizons | [Rapport de quatre pages](article/rapport_comparatif_4_pages.pdf) |
| Contrôle des résultats | [Script de vérification](scripts/verify_results.py) |
| Préparer la discussion scientifique | [Guide de lecture des résultats](docs/LECTURE_DES_RESULTATS.md) |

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

Tous les modèles figurent dans les [comparaisons CSV](results/public_proxy_v1/). Un autre modèle peut obtenir une meilleure MAE test sans remplacer le candidat choisi sur validation. La différence GRU/LSTM à 3 jours est faible et ne constitue pas une preuve statistique de supériorité.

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

Les [108 lignes de scores](external_results/public_proxy_v1/external_comparison.csv), [contrôles de reproduction](external_results/public_proxy_v1/inference_reproduction_checks.csv) et prédictions des candidats sont conservés. Les rasters bruts ne sont pas versionnés ; `additional_data.py` permet leur collecte avec contrôle MD5. RET reste une référence climatique, pas une dose optimale de terrain.

## Structure

```text
OliveSmart/
├── article/                 # article PDF, synthèse et sources Overleaf
├── notebook/                # notebooks autonomes Colab
├── presentation/            # présentation finale
├── data/                    # CSV réellement utilisés et provenance
├── src/                     # collecte, pipeline, validation et rapport
├── results/public_proxy_v1/ # métriques, partitions, historiques, 3 modèles retenus
├── external_results/        # scores 2026 et prédictions des candidats
├── docs/                    # versions, paramètres et empreintes
├── scripts/                 # commandes de contrôle et entraînement
└── tests/                   # intégrité des résultats archivés
```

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

Le script exige un GPU et crée un nouveau dossier. Les versions exactes d’origine figurent dans [pip_freeze.txt](docs/pip_freeze.txt). Les durées dépendent du matériel ; les budgets de recherche des familles sont différents. Sous Windows natif, utiliser Colab ou un environnement compatible GPU TensorFlow pour l’entraînement.

Pour refaire le contrôle externe complet, il faut d’abord disposer des 27 poids de l’archive complète ou d’un nouveau benchmark. Le dépôt Git contient seulement les trois candidats retenus ; la commande suivante concerne une archive complète avec les neuf modèles par horizon :

```bash
python src/external_validation.py . data/external_2026/external_2026.csv external_results/nouvelle_verification
```

Les modèles `.keras` et `.joblib` du dépôt sont les artefacts de l’exécution archivée, pas des modèles agronomiques approuvés pour le terrain. Ne charger des fichiers sérialisés que depuis une source de confiance. Le script refuse d’écraser une évaluation externe terminée.

## Article dans Overleaf

Importer le contenu de `article/overleaf/`, conserver `figures/`, sélectionner **main.tex** puis **XeLaTeX**. Le document contient le texte justifié, les tableaux modifiables et les références liées. Le PDF issu de LaTeX peut avoir une pagination légèrement différente du PDF ReportLab initial.

## Portée et état de la solution

Le benchmark et l’inférence gelée sont exécutés. Le dossier d’architecture décrit des microservices envisagés ; ce dépôt ne prétend pas livrer leur déploiement, des sondes connectées ou des vannes pilotées. Avant une recommandation réelle, il faut une collecte terrain, Kc et sols contextualisés, des campagnes indépendantes, des prévisions disponibles à l’origine et une supervision agronomique.

## Auteurs, sources et référence d’organisation

- Oussama FETOUAKI
- Hamza RAFIK

Sources : [NASA POWER](https://power.larc.nasa.gov/), [FAO-56](https://www.fao.org/4/x0490e/x0490e00.htm), [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api), [WaPOR RET](https://developers.google.com/earth-engine/datasets/catalog/FAO_WAPOR_3_L1_RET_E). Les conditions des fournisseurs s’appliquent aux données.

Le dépôt [aminebella/OliveSmart](https://github.com/aminebella/OliveSmart) a été consulté comme référence d’organisation des livrables. Il traite du rendement oléicole, un sujet distinct. Son code, ses données et ses résultats n’ont pas été copiés. Les artefacts de ce dépôt proviennent du benchmark d’irrigation préparé dans ce projet avec assistance d’outils de développement et de rédaction ; ils sont fournis pour étude et vérification, sans revendication de publication évaluée par les pairs.

Compilation des sources Overleaf vérifiée localement avec Tectonic (moteur XeTeX) : 8 pages. [PDF issu du LaTeX](article/OliveSmart_Article_LaTeX.pdf).

## Distribution des poids

Pour garder ce dépôt léger, seuls GRU à 3 jours et XGBoost à 7/14 jours sont versionnés, avec les prétraitements. Les 54 tableaux de prédictions test/sites réservés, les partitions, tous les scores et les historiques sont conservés pour contrôler la comparaison des 27 modèles. Les autres poids et les PNG régénérables restent dans l’archive locale complète et sont exclus de Git. Le notebook affiche déjà les figures et le code permet de réentraîner les neuf familles. [Manifeste de distribution](docs/FROZEN_DISTRIBUTION.json).
