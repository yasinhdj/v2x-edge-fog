# Journal des changements

## Correctif — definition du delai de notification (instant d'entree dans la zone)

- `src/yafs_simulation/runner.py` : `notification_delay_ms` est desormais mesure
  depuis l'INSTANT D'ENTREE du vehicule dans le cercle de notification (300 m) —
  et non plus depuis l'instant de l'accident — pour les vehicules initialement
  a l'exterieur du cercle qui y entrent apres l'accident ; pour les vehicules
  deja presents dans le cercle a l'instant de l'accident (cycle 0), la
  reference reste l'instant de l'ACCIDENT. L'instant d'entree est le premier
  pas de simulation (positions.csv) ou la distance au point d'impact passe
  sous le rayon, affine par interpolation lineaire entre les deux pas qui
  encadrent le franchissement (`_zone_entry_instants`) ; nouvelle colonne
  `reference_s` dans `accident_delays.csv` (instant de reference utilise par
  vehicule, pour la tracabilite). `entry_to_alert_ms` (detection a la
  diffusion -> reception) garde sa definition.
- Nouvelle fonction `recompute_notification_delay()` + script
  `experiments/recompute_notification_delay.py` : recalcul des 50 runs
  accident enregistrees SANS re-simuler (relit accident_event.json +
  accident_delays.csv + positions.csv) et regeneration des syntheses
  (`accident_summary.csv` par run, `accident_summary_detail.csv`,
  `accident_summary_agg.csv`, `accident_delays_all.csv`).
- `src/api/live.py` : meme definition en mode live — l'observateur date
  l'entree de chaque vehicule dans le cercle (premier pas dans le rayon) et le
  journal affiche reception - entree dans la zone (instant de l'accident pour
  les vehicules du cycle 0), comme les campagnes.
- `v2x-dashboard/src/app/comparaison/page.tsx` : la description du scenario
  precise la nouvelle definition du delai mesure.
- Campagnes recalculees : le delai moyen baisse mechaniquement pour les runs
  avec entrants tardifs (ex. E_ADAPTIVE, moyenne sur 5 graines : 4 006 ms ->
  262 ms a 50 vehicules, 5 633 ms -> 289 ms a 200 vehicules) ; les vehicules
  du cycle 0 sont INCHANGES au millieme de ms pres (38,0 ms a 50 vehicules,
  52,2 ms a 200 vehicules).
- `tests/test_accident_broadcast.py` : assertions mises a jour — coherence
  notification_delay_ms = (received_s - reference_s) x 1000, reference du
  cycle 0 egale a l'instant de l'accident, entrant tardif alerte au plus une
  periode de diffusion apres son entree dans la zone.

## Etape 4 — diffusion periodique de l'alerte (3 s) + flottes 50 / 200 dans le tableau de bord

### Diffusion periodique des alertes d'accident (message recu une seule fois)

- `src/yafs_simulation/runner.py` : `_inject_accident` (rafale one-shot) devient
  la classe `_AccidentBroadcast` — l'alerte est diffusee a l'instant de l'accident
  (cycle 0) puis RE-DIFFUSEE toutes les `broadcast_period_s` (3 s par defaut) :
  a chaque cycle, seuls les vehicules presents dans le rayon de 300 m et pas
  encore alertes recoivent un message. Les vehicules initialement a l'exterieur
  du cercle qui s'en rapprochent / y entrent apres l'accident sont donc alertes
  a la diffusion suivante ; chaque vehicule ne recoit le message QU'UNE FOIS
  (deduplication par noeud YAFS, memes s'il reste dans la zone plusieurs cycles).
- `accident_event.json` : nouvelle cle `broadcast_period_s`, historique complet
  `broadcasts` (cycle, instant, vehicules presents dans la zone, nouveaux cibles,
  messages injectes) et liste `late_entries` (vehicules alertes apres la rafale) ;
  `injected_messages` reste cumulatif (compatibilite).
- `accident_targets.csv` : colonnes ajoutees `cycle` et `distance_at_accident_m`
  (vide pour les vehicules absents de la route a l'instant de l'accident).
- `accident_delays.csv` : colonnes ajoutees `cycle` et `entry_to_alert_ms`
  (detection dans la zone -> reception) ; `notification_delay_ms` garde sa
  definition (instant de l'accident -> reception) pour rester comparable.
- `accident_summary.csv` : cles ajoutees `initial_zone_targets`, `late_entries`,
  `broadcast_cycles`.
- `src/api/live.py` : nouveau hook `RunObserver.on_broadcast` — le backend met a
  jour sa table de messages injectes et diffuse une frame `broadcast` au tableau
  de bord (journalisee comme « Re-diffusion de l'alerte (#n, toutes les 3 s) »).
- `config/simulation.yaml` : `accident.broadcast_period_s: 3` ; `run_experiments.py`
  : option `--broadcast-period` (defaut 3).
- Campagnes reexecutees : 5 architectures × flottes 50 et 200 × 5 graines = 50
  runs dans `results_accident/`. Resultats (cycle 0, moyenne 5 graines) :
  E alerte les vehicules presents dans le rayon en 39,0 ms (50 veh.) et 52,6 ms
  (200 veh.) ; les entrants tardifs (7 a 50 veh., 27 a 200 veh. en moyenne)
  recoivent l'alerte ~60 ms apres leur detection a la diffusion suivante.

### Selection du nombre de vehicules (50 / 200) dans le tableau de bord

- `experiments/run_experiments.py` : `aggregate_accident` groupe par
  (architecture, flotte) — les campagnes 50 et 200 cohabitent dans
  `results_accident/accident_summary_agg.csv`.
- `src/api/data.py` : `accident_aggregate` renvoie une ligne par architecture x
  flotte (champs `vehicles`, `initial_zone`, `late_entries`) ;
  `accident_delays(config, seed, vehicles)` sert la flotte demandee STRICTEMENT
  (404 si la flotte n'existe pas, pas de repli silencieux).
- `src/api/replay.py` : `_load_run` + `ReplayServer` acceptent `vehicles` —
  le rejeu sert exactement la flotte choisie.
- `src/api/app.py` : parametre `vehicles` accepte sur `/api/accident/{config}`
  et sur le WebSocket (`mode=replay&vehicles=...` comme `mode=live&vehicles=...`) ;
  le mode live accepte aussi `broadcast` (periode de re-diffusion, defaut 3 s).
- `v2x-dashboard/src/app/comparaison/page.tsx` : boutons **50 véhicules / 200
  véhicules** au-dessus du scenario d'accident — basculent barres, detail par
  vehicule, tableau et verdict ; deux colonnes ajoutees au tableau (« Alertes a
  l'accident » / « Alertes en entrant dans la zone »).
- `v2x-dashboard/src/app/page.tsx` : rejeu — selecteur de flotte (les graines
  proposees suivent la flotte choisie) ; live — le selecteur de vehicules
  propose EXACTEMENT 50 et 200 (les valeurs 20/30 sont retirees) ; le journal
  affiche les re-diffusions periodiques ; l'en-tete de la carte rappelle la
  flotte.
- `v2x-dashboard/src/lib/types.ts` : `SimFrame.broadcast`,
  `AccidentAgg.vehicles/initial_zone/late_entries`.
- Export statique du tableau de bord reconstruit (`v2x-dashboard/out/`).

### Tests

- `tests/test_accident_broadcast.py` : nouveau test de non-regression (run
  accident 20 vehicules/90 s) — unicite des messages par vehicule, periodicite
  stricte des cycles, coherence delays <-> event.
- `tests/test_ws_live.py`, `tests/test_ws_replay.py` : tests bout-en-bout du
  WebSocket (live : frame accident + frames broadcast + notifications ;
  rejeu : flotte 50 et 200 servies, flotte absente refusee).
- `tests/test_small.py`, `tests/test_live_sync.py` : inchanges, revalides.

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

## Etape 3 — campagne 5 graines + architecture E + tableau de bord temps reel

- `src/yafs_simulation/selection.py` : `AdaptiveSelection` (architecture E) — routage par delai estime minimal (propagation + file + service), file FIFO virtuelle par noeud.
- `experiments/run_experiments.py`, `src/yafs_simulation/runner.py` : accident PHYSIQUE SUMO (setSpeed 0 + interdiction de changer de voie), journalisation positions.csv, pipeline parallele + aggregation CI95 sur 5 graines.
- Campagne generale : 5 architectures x 4 flottes (50/100/350/500) x 5 graines = 100 runs reels dans `results/processed/sumo/summary_agg.csv`. A 350 vehicules, Traffic explose sur C/D (~3041 ms, 0 % de succes) tandis que E reste a ~86 ms.
- Campagne accident : 5 architectures x 50 vehicules x 5 graines = 25 runs dans `results_accident/` — E a le meilleur delai d'alerte (38,0 ms ± 7,5 contre 73,5 pour A).
- `src/api/` : serveur FastAPI (REST + WebSocket rejeu/live, export statique du tableau de bord servi sur le port 3000).
- `v2x-dashboard/` : Next.js + React + ECharts — 3 pages (Telemetrie, Comparaison, Architectures).

### Carte « plan de ville » (telemetrie)

- `v2x-dashboard/src/components/CityMap.tsx` : refonte complete en plan de ville realiste (style carte de navigation sombre) :
  - couche statique offscreen reconstruite au redimensionnement : ilots avec trottoirs, batiments generes de facon deterministe (PRNG seme), deux parcs arbore + etang, rues avec bordures sombres et marquage axial pointille, rond-point centrale (anneau, terre-plein vert, chevrons de sens, passages pieton aux 4 entrees) ;
  - couche dynamique : etat du trafic par segment de rue (vert fluide / ambre ralenti / rouge bloque, calcule depuis la vitesse des vehicules rapportee a la limite du troncon), vehicules orientes (cap par delta de position) et interpoler entre les frames, phares / feux stop selon la vitesse, zones de couverture des deux Fog, rattachements RSU, ondes d'alerte V2X, boussole, echelle 100 m et legende de trafic integrees.
- `v2x-dashboard/src/app/page.tsx` : correction du bug de perte d'evenements — un paquet WebSocket peut contenir plusieurs frames ; TOUTES les nouvelles frames sont desormais traitees (l'accident n'apparait que sur une seule frame, les notifications arrivent en rafale). Verifie en rejeu x16. Cartes KPI : derniere fenetre KPI disponible (les dernieres frames d'une run peuvent etre vides) ; journal : handovers echantillonnes (1/12) pour ne pas noyer les alertes.
- `v2x-dashboard/src/lib/ws.ts` : memoire de flux portee a 2000 frames (une run complete = 300 frames a 0,5 s/pas).

### Mode live : cadencement temps reel + notifications corrigees

- `src/yafs_simulation/runner.py` : nouveau parametre `realtime` — la boucle SUMO est cadencee sur l'horloge murale (1 s simulee = 1 s reelle) pour la demonstration ; les campagnes restent a la vitesse machine. Les handovers du pas sont desormais transmis a l'observer (rattachement initial exclu).
- `src/api/live.py` : `LiveRunner` passe `realtime=True`. Correction de l'appariement des notifications live : la cle utilisait `TOPO.src` (la RSU passerelle) alors que le SINK_M d'une cible porte `TOPO.dst` = vehicule cible et `time_emit == time_out` du COMP_M (logique alignee sur `_write_accident_metrics`) — verifie 46/46 notifications appariees en live. Les frames live portent maintenant aussi les handovers.
- `src/api/replay.py` : les lignes d'initialisation de handovers.csv (`old_rsu` vide -> NaN) produisaient du JSON invalide (`NaN`), silencieusement jete par `JSON.parse` cote navigateur — la frame entiere etait perdue ; elles sont desormais filtrees.

## Livraison Docker — projet complet en une commande

- `Dockerfile` + `docker-compose.yml` + `.dockerignore` : image `python:3.12-slim` (bibliothèques système requises par le binaire sumo du paquet pip : libGL, libX11, etc.), dépendances figées, code + données + tableau de bord pré-construit. `docker compose up --build` suffit ; aucune étape npm, aucun SUMO système.
- `requirements.txt` : pile figée sur l'environnement testé. Piège documenté : `sumo-data` doit rester 1.29.0 (1.29.0.1 embarque une libFOX incompatible, sumo refuse de démarrer).
- `vendor/yafs-3.1.0-py3-none-any.whl` : YAFS 3.1.0 est absent de PyPI ; la roue est construite depuis le commit GitHub épinglé (acsicuib/YAFS@98425c1, branche YAFS3.1) pour une installation reproductible hors ligne.
- `tests/test_live_sync.py` : test unitaire du HandoverTracker (rattachement initial, handover, départ/ré-entrée, compteur et format CSV).
- `README.md` : réécrit en français — démarrage Docker en une commande, pages du tableau de bord, arborescence, installation manuelle, commandes des expériences.

### Tableau de bord — thème clair, icônes, carte

- Dashboard en thème clair uniquement (panneaux blancs, fond `#f1f5f9`), toutes les icônes passées aux pictogrammes Lucide (`lucide-react`) ; plus aucun emoji.
- `CityMap.tsx` : voierie en asphalte sombre (`#3b4454`/`#454f63`) bordée de gris clair — marquages axals dorés, passages piéton blancs, halos de lampadaires chauds ; noms de voies et de parcs décoratifs supprimés (« BD SUMO », « AV. YAFS », …) ; boussole, échelle et légende de trafic restylées en pastilles claires ; info-bulle claire avec ombre ; libellés CLOUD et zone d'alerte recolorés pour le fond clair.
