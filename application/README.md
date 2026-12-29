# OliveSmart — application et entraînement Kaggle

Application locale fonctionnelle : cinq services métier Spring Boot, une gateway avec
dashboard et un worker FastAPI chargé des poids sélectionnés. Le run Kaggle 389709360
utilise LightGBM à 3 et 14 jours et XGBoost à 7 jours, sélectionnés sur la MAE de validation.
Les modèles Kaggle publiés sont chargés par défaut. Un import ultérieur peut les remplacer
localement via `active-run.json`.

## Architecture exécutée

```mermaid
flowchart LR
  U[Dashboard navigateur] --> G[Gateway Spring Boot :8080]
  G --> W[Météo :8081]
  G --> S[Profils et sondes :8082]
  G --> B[Bilan simplifié :8083]
  G --> R[Recommandations :8084]
  G --> T[Journal des apports :8085]
  G --> AI[Worker FastAPI :8090]
  W --> AI
  AI --> NASA[NASA POWER]
  R --> W
  R --> S
  R --> AI
  W --> DW[(Base météo)]
  S --> DS[(Base profils et sondes)]
  B --> DB[(Base bilans)]
  R --> DR[(Base conseils)]
  T --> DT[(Base événements)]
  AI --> M[Poids + preprocessing + manifeste + contrôle de reproduction]
```

Les appels sont REST synchrones avec délais limités. Les profils, mesures, bilans,
conseils et apports sont persistés. Les conseils conservent les snapshots d'entrée et
l'empreinte du modèle. Un Idempotency-Key déduplique les apports et un changement de
payload avec la même clé renvoie 409. RabbitMQ/outbox, OIDC, rôles utilisateurs,
MLflow et commande de vannes ne sont pas implémentés dans cette version.

H2 fichier est utilisé pour le développement Windows. Le fichier Compose fournit
cinq PostgreSQL indépendants ; seule la gateway expose un port sur l'hôte.
Une clé API partagée protège les API. Elle ne remplace pas une gestion des identités
et des droits d'approbation agronomique. Le champ d'approbation est un état déclaré
dans ce prototype ; aucune dose opérationnelle n'est autorisée par le modèle proxy.

## Démarrage Windows

Prérequis Windows avec Chrome, Python 3.13 et un JDK 17 ou ultérieur. Le Maven Wrapper officiel est inclus.
Depuis la racine du dépôt :

```powershell
$env:JAVA_HOME = 'C:/chemin/vers/votre/jdk'
python -m venv application/.venv
application/.venv/Scripts/python.exe -m pip install -r application/ai-worker/requirements.txt
./application/backend/mvnw.cmd -f application/backend/pom.xml package
```

Les [bundles Kaggle publiés](../kaggle/benchmark_gpu_v1/README.md) sont prêts pour l’inférence. Le contrôle a rejoué 100 prédictions par horizon avec une tolérance de 0,0001 mm/j. Le worker vérifie les empreintes des bundles lors du chargement.

```powershell
# Facultatif pour le développement ; même variable pour Java, Python et tests.
# $env:APP_API_KEY = 'votre-cle-locale'
./Lancer-OliveSmart.bat
```

Après la préparation ci-dessus, un double-clic sur `Lancer-OliveSmart.bat` démarre les services et ouvre le dashboard dans Chrome dès qu’il est prêt. Laisser la fenêtre du lanceur ouverte. La connexion locale est automatique avec la clé de développement. Saisir une clé personnalisée dans le dashboard si `APP_API_KEY` a été configurée.
Le dashboard affiche les neuf modèles, MAE/RMSE/R², temps, courbes train/validation,
valeurs réelles/prédites et un replay d'inférence. La saisie de sondes nécessite de
véritables mesures : aucun jeu de données terrain n'est généré.

Les lancements contrôlés par un superviseur peuvent utiliser `start-local.ps1 -Wait`.
Arrêt : `./application/scripts/stop-local.ps1`, qui ne cible que les PID et dates
de création enregistrés par le lanceur.

## Tests

```powershell
./application/backend/mvnw.cmd -f application/backend/pom.xml test
python application/scripts/test_end_to_end.py
```

Les tests Maven vérifient le bilan physique, les validations, l'authentification et
l'idempotence HTTP. Le test de bout en bout requiert l'application démarrée et teste
les trois vrais modèles, les métriques, les dates périmées/dupliquées, la météo
incohérente, le blocage des conseils, la persistance et les conflits d'idempotence.
Les fixtures portant le préfixe `integration_test_` et la source `TEST_ONLY` sont
des données de test logiciel, jamais des observations agronomiques.

## Contrats principaux

Toutes les routes `/api/` nécessitent `X-API-Key`.

| Route gateway | Usage |
|---|---|
| GET `/api/ai/models` | Manifestes des trois candidats |
| GET `/api/ai/metrics/{3,7,14}` | Comparaison de tous les modèles et partitions |
| GET `/api/ai/learning/{horizon}` | Courbes des configurations DL retenues |
| GET `/api/ai/predictions/{horizon}` | 120 premières prédictions test archivées |
| GET `/api/ai/demo/replay/{horizon}` | Inférence réelle sur une fenêtre historique |
| POST `/api/ai/predict` | Fenêtre ordonnée, dates, horizon, référence physique |
| POST `/api/weather/collect` | Collecte NASA pour une coordonnée |
| POST/GET `/api/plots[/{id}]` | Profil agronomique déclaré |
| POST `/api/sensors/readings` | Mesure calibrée et horodatée |
| POST `/api/balances` | Simulation d'un bilan journalier simplifié |
| POST `/api/irrigation/recommendations` | Prévision sous contrôles de qualité |
| POST `/api/irrigation/events` | Apport réel déclaré + Idempotency-Key |
| GET `/api/irrigation/events/{id}` | Historique persistant des apports |

Un conseil est **BLOCKED** si une entrée critique manque, est périmée ou incohérente,
si le profil n'est pas approuvé ou si le worker est indisponible. Une inférence valide
est **RESEARCH_ONLY** : `operationalDoseMm=null`, `fieldValidated=false`.
La prévision journalière à t+h n'est pas multipliée par h pour inventer un cumul.
Le replay historique annonce explicitement sa date de référence ; il ne sert pas de
conseil actuel. Les fenêtres de prévision actuelles doivent se terminer depuis moins
de 48 heures, avec des observations quotidiennes consécutives.

## Nouvelle campagne Kaggle GPU

Importer [OliveSmart_Kaggle_GPU_Light.ipynb](../kaggle/OliveSmart_Kaggle_GPU_Light.ipynb) dans Kaggle, puis attacher le dataset privé `oussamafetouaki2/olivesmart-multisource-weather-2020-2025`.
La version complète avec données embarquées dépasse la limite Kaggle de 1 MB ; utiliser la version Light.
La version 1 (`scriptVersionId=389709360`) a terminé sur deux GPU T4 avec TensorFlow 2.21.0. Les 52 608 observations ont été vérifiées par SHA-256. Les résultats définitifs sont disponibles dans le dépôt.
Activer GPU et Internet, puis Run All. Un compte connecté et l'accès au GPU Kaggle
sont nécessaires. Le notebook échoue explicitement si aucun GPU n'est disponible.

Le notebook contient le code source et le dataset réel précollecté, vérifiés par SHA-256.
Le dataset NASA POWER + ERA5-Seamless couvre 12 sites en 2020–2025 : 52 608 observations
et 24 séries fournisseur/site. Le collecteur est inclus pour reconstruire ces données.
Le notebook compare ensuite les neuf modèles pour 3/7/14 jours.
Les deux fournisseurs d'un même site restent dans les mêmes partitions. Quatre sites
sont réservés : Marrakech, Taounate, Essaouira et Chefchaouen.
Les altitudes sont des hypothèses régionales, pas des relevés de parcelles.

Les sources sont corrélées et leur duplication ne double pas le nombre de parcelles
indépendantes. ERA5-Seamless utilise notamment ERA5-Land pour température/humidité ;
ce n'est pas l'export GEE pur demandé dans la fiche. L'accès Earth Engine proprement
dit nécessite un projet autorisé. SoilGrids n'est pas injecté artificiellement si son
API est suspendue. Les références WaPOR 2026 déjà étudiées restent complémentaires,
pas un test aveugle nouvellement découvert ni une vérité terrain.

Le choix se fait sur la validation avant test ; les budgets sont 50/100/150 avec Early
Stopping. Trois configurations sont testées. La grille lie la graine à la configuration
et ne constitue pas une étude de répétitions indépendantes. Le protocole implémenté
utilise un bloc chronologique fixe ; aucun walk-forward multi-campagne ni intervalle
conforme calibré n'est revendiqué.

À la fin, télécharger `OliveSmart_Kaggle_Resultats.zip`. Il contient tous les modèles,
résultats, graphiques et les trois bundles choisis, avec un contrôle de reproduction.
Extraire uniquement l'archive de **votre propre exécution de confiance** : joblib est
un format de sérialisation exécutable.

```powershell
application/.venv/Scripts/python.exe application/scripts/import_kaggle_run.py C:/chemin/run-extrait
```

Cette commande rejoue localement les prédictions avant de changer atomiquement
`active-run.json`. Redémarrer les services pour charger le nouveau modèle et les
nouveaux tableaux. En cas d'incompatibilité de version, le changement est refusé ;
adapter l'environnement aux versions enregistrées, puis revérifier.

## Docker / PostgreSQL

Avec un moteur Docker actif, définir `APP_API_KEY` et `DB_PASSWORD`, puis :

```powershell
docker compose -f application/compose.json up --build
```

Compose monte les bundles, les résultats et les données Kaggle publiés en lecture seule. Pour déployer une autre campagne, adapter les trois volumes du worker. Les tests de bout en bout de cette version ont été exécutés avec le lancement Windows et H2.
