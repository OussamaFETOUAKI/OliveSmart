# Données : état vérifié le 27 décembre 2026

| Source de la fiche OLV-3 | État dans cette version |
|---|---|
| [NASA POWER](https://power.larc.nasa.gov/docs/services/api/temporal/daily/) | Collecte réelle 2020–2025, 12 coordonnées, JSON bruts conservés localement |
| [ERA5-Land GEE](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR) | Script d'export fourni ; exécution GEE et projet autorisé requis. Pas revendiqué comme téléchargé |
| [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api) | Collecte réelle ERA5-Seamless 2020–2025, 12 coordonnées ; mélange explicite ERA5-Land/ERA5 |
| [FAO WaPOR](https://www.fao.org/in-action/remote-sensing-for-water-productivity/wapor-data-access/en) | Références 2026 déjà collectées dans `data/external_2026`, évaluation complémentaire archivée ; non utilisées comme doses terrain |
| [FAO-56](https://www.fao.org/4/x0490e/x0490e00.htm) | Calcul Penman-Monteith journalier, Kc supposé 0,65 |
| [SoilGrids](https://isric.org/explore/soilgrids/) | Suspension REST annoncée par ISRIC ; aucun chiffre de sol inventé |
| Collecte Maroc | Absente ; sondes, apports et dose optimale validée restent à collecter |

Le dataset assemblé contient 52 608 journées-sites-fournisseurs, 12 sites et 24 séries
fournisseur/site, du 1er janvier 2020 au 31 décembre 2025. Les deux fournisseurs sont
corrélés. Les sites ne constituent pas 12 parcelles d'oliviers instrumentées.
Les paramètres, unités, URLs et SHA-256 figurent dans les fichiers de provenance.
Un ralentissement HTTP 429 d'Open-Meteo a été traité par cache et attente, sans
substitution de données ni changement de fournisseur caché.

Les jeux Olive Tree Drought Stress, OLEA-PRED et Sentinel-2 mentionnés dans le premier
message ne remplacent pas les sources de la fiche OLV-3 fournie ensuite. Ils ne sont
pas injectés dans cette régression sans cible et alignement temporel justifiés.

Les résultats 2026 déjà inspectés ne sont pas présentés comme un test aveugle inédit.
L'extrapolation opérationnelle requiert des prévisions météo disponibles à la date de
décision, une validation multi-campagne et des mesures agronomiques indépendantes.
