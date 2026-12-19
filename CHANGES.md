# Journal des changements

## Etape 0 — audit

- `src/yafs_simulation/selection.py` : retrait du texte de debogage dans l'exception de routage.
- `requirements.txt` : dependances explicites, alignees sur `pyproject.toml`.
- `README.md` : explication de l'artefact d'occupation des liens YAFS et de l'absence des traces SUMO historiques.
- `results/processed/step0-smoke/` : resultats reels du smoke run A / 50 vehicules / graine 1 / 12 000 ms.
- `results/processed/step0-smoke/` contient aussi les resultats reels d'un run de controle graine 2.
- `results/processed/sumo/` : resume historique regenere depuis les 48 traces SUMO completes (144 lignes detaillees, 48 lignes agregees) ; graphiques actualises.

## Etapes en cours

- `src/yafs_simulation/runner.py`, `experiments/run_experiments.py` : scenario accident one-shot, selection TraCI dans le rayon et injection par la RSU la plus proche ; chaque alerte YAFS est reliee a l'actionneur de sa cible.
- `results_accident/<CONFIG>_50/seed_1/` : executions reelles pour A/B/C/D, 48 cibles notifiees sur 48 dans chaque configuration.
- `src/yafs_simulation/selection.py`, `src/integration/live_sync.py` : table mutable vehicule-RSU et journal de changements ; pas encore integres dans une boucle co-simulee SUMO/YAFS.
- `src/yafs_simulation/runner.py`, `experiments/run_experiments.py` : option `--sync live` et avance successive de SimPy alignee sur SUMO. Prototype reel 50 vehicules / 60 s / pas 0,5 s : 88 handovers journalises.
- `tests/test_live_sync.py` : test du rattachement initial et d'un handover.
- `src/metrics/analyze.py`, `src/metrics/aggregate.py`, `analysis/plot_results.py` : metriques par couche, octets et occupation reseau, agregation multi-graines et graphes supplementaires.
- `results_full/` : campagne snapshot YAFS executee pour 50/200/350/500 vehicules, 4 configurations et graines 1/2/3. Ces donnees sont des sorties d'execution reelles.
- `results_full_sumo/` : seconde campagne complete avec positions SUMO, 48 runs (4 flottes x 4 configurations x 3 graines), resumes et graphiques ; reanalyse validee sur 144 lignes.
- `results_accident/<CONFIG>_50/seed_1/` : executions live reelles des quatre configurations ; 48 cibles recues par run et delais par ID de message YAFS.

## Decisions et limites

- La serie `results_full/` utilise les positions aleatoires ; `results_full_sumo/` utilise les zones SUMO exportees.
- Le mode live a ete valide avec un run YAFS ; la table de routage mobile est utilisee par la selection de chemins.
- Les delais accident sont mesures par ID de message YAFS et apparies a l'actionneur cible.
