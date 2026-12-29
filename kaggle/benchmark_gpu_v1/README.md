# Benchmark Kaggle GPU d’OliveSmart

Version 1 du notebook `olivesmart-kaggle-gpu-light`, exécution `389709360` sur deux NVIDIA T4. Les fichiers `comparaison.csv` contiennent les métriques de validation, du test chronologique et des sites réservés. Les dossiers contiennent également les prédictions, courbes d’apprentissage et rapports PDF.

| Horizon | Modèle sélectionné sur validation | Résultats |
|---|---|---|
| 3 jours | LightGBM | [Tableau](results/horizon_3j/comparaison.csv) · [Rapport](results/horizon_3j/rapport_4_pages.pdf) |
| 7 jours | XGBoost | [Tableau](results/horizon_7j/comparaison.csv) · [Rapport](results/horizon_7j/rapport_4_pages.pdf) |
| 14 jours | LightGBM | [Tableau](results/horizon_14j/comparaison.csv) · [Rapport](results/horizon_14j/rapport_4_pages.pdf) |

Le [registre](model-registry/) fournit les poids et le prétraitement des trois modèles utilisés par l’application. Les métriques restent une évaluation de l’ETc estimée. La validation agronomique nécessite des données terrain.

## Attribution des données

Le [CSV publié](data/observations_multisource.csv) assemble des séries météorologiques de 2020 à 2025 sur 12 coordonnées. OliveSmart a harmonisé les unités, ajouté des variables de calendrier et calculé l’ET₀ FAO-56 et le proxy ETc. [Provenance et limites](../SOURCES.md)

- Données solaires et météorologiques du projet NASA Langley Research Center POWER, financé par la NASA Earth Science Division. [Guide de citation NASA POWER](https://power.larc.nasa.gov/docs/referencing/)
- Réanalyse ERA5-Seamless fournie par Open-Meteo sous licence CC BY 4.0. [Licence Open-Meteo](https://open-meteo.com/en/licence) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Contient des informations modifiées du Copernicus Climate Change Service pour 2020–2025. La Commission européenne et le CEPMMT (ECMWF) déclinent toute responsabilité quant à l’usage de ces informations. [Documentation ERA5](https://confluence.ecmwf.int/pages/viewpage.action?pageId=185081924)
