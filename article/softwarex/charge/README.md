# Test de charge (article microservices, exemple 3)

- Outil : Apache JMeter 5.6.3 (mode non graphique), Java 25, sur la même machine que tous les services
  (Intel Core i9-13980HX, 24 cœurs, 32 Go, Windows 11), le 2 janvier 2027.
- Plans : `generer_plan.py` écrit `lecture.jmx` (4 routes légères) et `arbres.jmx` (liste des 572 arbres d'une parcelle).
  Chaque utilisateur se connecte une fois par la Gateway, puis enchaîne les requêtes sans pause ; assertions HTTP 200
  et durée ≤ 1 000 ms.
- Lancement : `OLIVESMART_EMAIL=... OLIVESMART_PASSWORD=... ./lancer.sh` (JMeter dans le PATH, ou `JMETER=<chemin>`) (paliers 10, 50, 100 utilisateurs ; montée 10 s, stabilisation 10 s, plateau 120 ou 180 s).
- Résultats bruts : `resultats/*.jtl.gz` ; résumé du plateau : `python analyser.py` -> `resultats/resume.json`.
