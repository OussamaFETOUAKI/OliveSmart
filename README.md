# OliveSmart

**Prévision des besoins en eau de l’olivier à 3, 7 et 14 jours**

Projet pédagogique OLV-3 développé par [Oussama FETOUAKI](https://github.com/OussamaFETOUAKI) et [Hamza RAFIK](https://github.com/hamza-rafik). OliveSmart combine un benchmark de prévision de l’évapotranspiration de la culture (ETc) avec une application locale pour comparer les modèles, rejouer une prédiction et suivre les apports d’irrigation.

**[Démarrage Windows](#démarrage-rapide) · [Architecture](#architecture) · [Résultats Kaggle](#résultats-kaggle) · [Documentation](#documentation-et-citation)**

[![Dashboard OliveSmart affichant les résultats du benchmark Kaggle à 3 jours](docs/olivesmart-dashboard.png)](presentation/OliveSmart_Demonstration.mp4)

[▶ Voir la démonstration, 49 secondes](presentation/OliveSmart_Demonstration.mp4)

## Fonctionnalités

- **Comparer les modèles** par horizon à l’aide des métriques du test, des temps de calcul, des courbes d’apprentissage et des prédictions.
- **Rejouer une prévision historique** avec le modèle Kaggle retenu et son prétraitement enregistrés.
- **Suivre une parcelle** avec les données météo, les mesures de sol saisies et un journal des apports. Le service applique des contrôles de fraîcheur, de cohérence et d’approbation agronomique.

## Démarrage rapide

**Prérequis Windows** · Git, Chrome, Python 3.13 et JDK 17 ou supérieur. Le dépôt inclut Maven Wrapper et les trois modèles Kaggle nécessaires à l’inférence.

Dans PowerShell, exécuter une fois les commandes suivantes. Utiliser le chemin de votre JDK installé pour `JAVA_HOME`. Si ce chemin diffère de celui indiqué, définir aussi `JAVA_HOME` dans les variables utilisateur de Windows pour les prochains lancements par double-clic.

```powershell
git clone https://github.com/OussamaFETOUAKI/OliveSmart.git
cd OliveSmart
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-23'
python -m venv application/.venv
.\application\.venv\Scripts\python.exe -m pip install -r application/ai-worker/requirements.txt
.\application\backend\mvnw.cmd -f application/backend/pom.xml package
```

Double-cliquer sur [Lancer-OliveSmart.bat](Lancer-OliveSmart.bat), ou exécuter `.\Lancer-OliveSmart.bat` depuis PowerShell. Le lanceur attend que les services soient prêts, puis ouvre [le dashboard connecté dans Chrome](http://localhost:8080/?connect=local) avec la clé de développement. Laisser la fenêtre du lanceur ouverte pendant l’utilisation.

Dans **Tester le modèle**, choisir **7 jours**, puis cliquer sur **Exécuter l’inférence** pour rejouer une prédiction d’ETc avec XGBoost.

La [vidéo de démonstration commentée](presentation/OliveSmart_Demo_DevOps.mp4) présente le benchmark, le rejeu d’une prédiction et les interfaces Consul, Prometheus et Grafana. Le [guide DevOps](application/ops/README.md) décrit aussi la configuration locale de Jenkins et SonarQube.

Pour arrêter les services, exécuter `.\application\scripts\stop-local.ps1` dans un autre terminal. Les options Docker Compose et la configuration d’une clé API personnalisée sont décrites dans le [guide de l’application](application/README.md).

## Architecture

```mermaid
flowchart LR
    UI[Dashboard web] --> Gateway[Gateway Spring Boot · 8080]
    Gateway --> Services[Cinq services métier Spring Boot]
    Gateway --> Worker[Worker Python et FastAPI · 8090]
    Services --> DB[(H2 en local · PostgreSQL avec Compose)]
    Services --> Worker
    Worker --> Models[Bundles Kaggle à 3, 7 et 14 jours]
    Worker --> NASA[NASA POWER]
```

Les cinq services gèrent la météo, les profils et sondes de sol, le bilan hydrique, les recommandations et le journal des apports. Le worker exécute l’inférence à partir des trois bundles publiés et fournit au dashboard les métriques et graphiques du benchmark. [Schéma détaillé et configurations](application/README.md)

| Composant | Technologies |
|---|---|
| Application et API REST | Java 17, Spring Boot 3.5, Maven Wrapper |
| Worker IA | Python 3.13, FastAPI, scikit-learn, LightGBM, XGBoost |
| Entraînement et expérimentation | TensorFlow/Keras, notebooks Jupyter, Kaggle GPU |
| Persistance et exécution | H2 sous Windows, PostgreSQL avec Docker Compose |

## Résultats Kaggle

La campagne `389709360` a tourné sur deux GPU T4. Le dataset assemble **52 608 observations** de NASA POWER et d’ERA5-Seamless sur **12 sites météo marocains**, de 2020 à 2025. Neuf modèles sont comparés, dont les réseaux LSTM, GRU et CNN-LSTM et les références physiques. La séparation est chronologique et quatre sites sont réservés à l’évaluation géographique.

La MAE de validation détermine le modèle retenu avant l’évaluation finale. Le tableau présente ses scores sur le **test chronologique**.

| Horizon | Modèle retenu | MAE (mm/j) | RMSE (mm/j) | R² |
|---|---|---:|---:|---:|
| 3 jours | LightGBM | 0,434 | 0,583 | 0,842 |
| 7 jours | XGBoost | 0,464 | 0,607 | 0,829 |
| 14 jours | LightGBM | 0,464 | 0,612 | 0,826 |

**Portée scientifique.** La cible est une ETc journalière estimée à partir de `0,65 × ET₀` selon FAO-56. Les points météo servent à évaluer la prévision de cette cible. La validation d’une dose réelle, d’une économie d’eau ou d’un effet sur le rendement nécessite des mesures sur des parcelles instrumentées. [Résultats complets, rapports, modèles et attribution des données](kaggle/benchmark_gpu_v1/README.md)

## API et vérification

La gateway sert le dashboard et les routes `/api/` sur le port `8080`. Le [Swagger du worker IA](http://127.0.0.1:8090/docs) est disponible lorsque l’application tourne. Les requêtes d’inférence protégées utilisent l’en-tête `X-API-Key`.

| Route de la gateway | Usage |
|---|---|
| `GET /api/ai/models` | Modèles actifs et métadonnées |
| `GET /api/ai/metrics/{horizon}` | Scores et temps par modèle |
| `GET /api/ai/learning/{horizon}` | Courbes d’apprentissage |
| `GET /api/ai/demo/replay/{horizon}` | Rejouer une prédiction historique |

Avec l’application démarrée, la commande suivante exécute les tests de bout en bout.

```powershell
.\application\.venv\Scripts\python.exe .\application\scripts\test_end_to_end.py
```

Le dernier contrôle publié compte **12 vérifications réussies**, dont l’inférence avec les poids Kaggle aux trois horizons. [Contrats API et tests](application/README.md#contrats-principaux) · [Rapport des tests](application/verification_report.json)

## Organisation du dépôt

| Chemin | Contenu |
|---|---|
| [`application/`](application/) | Microservices, dashboard, worker IA et configuration Compose |
| [`kaggle/benchmark_gpu_v1/`](kaggle/benchmark_gpu_v1/) | Données météo préparées, artefacts d’inférence et résultats Kaggle |
| [`src/`](src/) | Collecte météo, calcul FAO-56, préparation et entraînement |
| [`notebook/`](notebook/) et [`results/`](results/) | Notebooks Colab et résultats historiques |
| [`article/`](article/) et [`presentation/`](presentation/) | Article, sources Overleaf, PowerPoint et démonstration |

## Documentation et citation

- [Notebook Kaggle](kaggle/OliveSmart_Kaggle_GPU_Light.ipynb), [protocole et sources](kaggle/SOURCES.md) et [benchmark historique Colab](docs/BENCHMARK_COLAB.md).
- [Article scientifique du projet](article/OliveSmart_Article_Scientifique_FETOUAKI_RAFIK.pdf), [Overleaf](article/overleaf/) et [rapport de synthèse](article/rapport_comparatif_4_pages.pdf). Pour compiler l’article dans Overleaf, importer le dossier et sélectionner `main.tex` avec XeLaTeX.
- [PowerPoint de soutenance](presentation/OliveSmart_FETOUAKI_RAFIK.pptx) et [guide de lecture des résultats](docs/LECTURE_DES_RESULTATS.md).
- Citer **Oussama FETOUAKI et Hamza RAFIK, OliveSmart** et les fournisseurs des données réutilisées. [Métadonnées de citation](CITATION.cff) · [Attribution des données](kaggle/benchmark_gpu_v1/README.md#attribution-des-données)
