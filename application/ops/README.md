# OliveSmart DevOps

Démarrer Docker Desktop et OliveSmart. Depuis la racine du projet, lancer dans PowerShell `powershell -ExecutionPolicy Bypass -File application/ops/start-ops.ps1` pour configurer les outils. Le premier démarrage initialise la base SonarQube et télécharge les dépendances. Utiliser `-MonitoringOnly` pour démarrer Consul, Prometheus et Grafana seuls.

Ouvrir les cinq interfaces avec `Ouvrir-OliveSmart-DevOps.bat`. Toutes les interfaces sont publiées sur la boucle locale. Les paramètres administrateur restent dans `application/runtime/ops/ops.env` et le jeton d’analyse reste dans `application/runtime/ops/sonar-token`.

- [Consul](http://127.0.0.1:8500/ui/dc1/services) contrôle la santé des six services Spring Boot et du worker IA.
- [Prometheus](http://127.0.0.1:9090/targets) découvre et interroge les points de métriques via Consul.
- [Grafana](http://127.0.0.1:3000/d/olivesmart-operations/olivesmart-supervision) affiche les métriques de l’application.
- [SonarQube](http://127.0.0.1:9000/dashboard?id=olivesmart) affiche l’analyse statique du backend Java.
- [Jenkins](http://127.0.0.1:8086/job/OliveSmart/) compile et teste le backend, puis transmet l’analyse à SonarQube. Lancer un build avec `powershell -ExecutionPolicy Bypass -File application/ops/build.ps1`.

Après le build, lancer `powershell -ExecutionPolicy Bypass -File application/ops/test-ops.ps1` pour vérifier les cibles, le tableau de bord, l’analyse et le résultat du build.

Si Elasticsearch signale une limite `vm.max_map_count` trop basse dans Docker Desktop avec WSL 2, exécuter `wsl.exe -d docker-desktop -u root -- sysctl -w vm.max_map_count=524288` puis relancer le script. Le réglage peut être perdu au redémarrage de WSL.
