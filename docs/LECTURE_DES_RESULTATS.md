# Lire et présenter les résultats OliveSmart

Ce guide accompagne les tableaux archivés. Il ne décrit pas une nouvelle expérience.

## Ce que le modèle prédit

La sortie est une estimation de l'ETc journalière en mm/j à 3, 7 ou 14 jours.
La cible de référence est calculée : ETc = 0,65 × ET0 FAO-56.
Elle ne correspond pas à un volume d'irrigation mesuré sur une parcelle.
Le coefficient Kc constant est une hypothèse du benchmark.

## Pourquoi séparer validation et test

Les dates sont séparées chronologiquement avant l'entraînement. Les fenêtres
qui traversent les frontières des partitions sont purgées. Le prétraitement
est ajusté uniquement sur le train.

La validation choisit la configuration et le modèle ; le test mesure ensuite
leur performance. Un meilleur score test obtenu par un autre candidat ne suffit
pas à modifier rétrospectivement la sélection. Marrakech et Taounate servent
également à examiner le transfert vers des sites exclus du réglage.

## Comment lire les métriques

| Mesure | Interprétation | Sens souhaité |
|---|---|---|
| MAE | Erreur absolue moyenne, en mm/j | Plus petite |
| RMSE | Erreur en mm/j donnant plus de poids aux grands écarts | Plus petite |
| R² | Performance relative à une prédiction constante égale à la moyenne des cibles évaluées | Plus grand ; peut être négatif |

La MAE de validation est le critère de choix du projet. Les candidats retenus
sont GRU à 3 jours et XGBoost à 7 et 14 jours. Les métriques de classification
ne remplacent pas ces métriques de régression pour une cible continue.

## Ce que les courbes permettent de discuter

Une loss train qui baisse alors que la loss validation augmente suggère un
surapprentissage. Early Stopping retient les meilleurs poids observés sur la
validation. Les budgets 50, 100 et 150 sont des plafonds, et non une garantie
que toutes les époques ont été exécutées.

L'écart entre valeurs réelles et prédites permet de repérer les pics mal
anticipés. Il faut comparer les modèles sur les mêmes partitions et unités.

## Limites à annoncer

Les données publiques décrivent six sites météo, sans dose optimale observée,
sondes de sol ni démonstration d'économies d'eau. L'évaluation complémentaire
2026 utilise d'autres références climatiques et ne constitue pas une validation
agronomique. Les trois graines liées aux configurations ne sont pas des
répétitions indépendantes permettant un test statistique de supériorité.

## Vérifier les tableaux sans réentraîner

Depuis la racine du dépôt, après installation de `requirements-dev.txt` :

```bash
python scripts/verify_results.py
python -m unittest discover -s tests -v
```

Ces commandes contrôlent les archives et recalculent les métriques disponibles.
Elles ne lancent ni un entraînement GPU ni une nouvelle campagne de terrain.
