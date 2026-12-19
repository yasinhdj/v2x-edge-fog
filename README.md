# V2X Edge / Fog / Cloud simulation (YAFS + SUMO)

Course project, Sujet 7 "Simulation de véhicules connectés (V2X) avec Edge/Fog".
Question: when a connected car needs something computed quickly, where should it run:
on the roadside unit (Edge), on a district server (Fog) or in a distant data centre (Cloud)?

- **SUMO** simulates the roads and the cars (where each car is).
- **TraCI** lets Python drive SUMO step by step.
- **YAFS** simulates the computing nodes, links and messages (how long each request takes).

## Layout

| Folder | Holds |
|---|---|
| `config/` | All parameters: `topology.yaml` (tiers, speeds, links), `apps.yaml` (Alert, Traffic, HDMap), `architectures.yaml` (A to D), `simulation.yaml` (duration, fleet sizes, seeds, accident) |
| `scenarios/road/` | SUMO network, routes and `.sumocfg`; `zones_N.json` (car to RSU, exported from SUMO) |
| `src/common/` | Repository paths and the YAML loader |
| `src/mobility/` | SUMO network generation (`sumo_network.py`), TraCI helpers (`traci_utils.py`), zone export (`export_zones.py`) |
| `src/yafs_simulation/` | YAFS topology, apps, placement, routing (selection), architectures, `runner.py` (one run) |
| `src/integration/` | SUMO-YAFS co-simulation loop (to do) |
| `src/v2x/` | Accident scenario logic (to do) |
| `src/metrics/` | Trace analysis (`analyze.py`) |
| `experiments/` | Entry points: `run_experiments.py`, `run_sumo_series.py`, `reanalyze.py` |
| `analysis/` | Charts for the slides (`plot_results.py`) |
| `demo/` | `sumo_demo.py`, the sumo-gui show |
| `tests/` | `test_small.py`, a 5-car smoke test |
| `results/raw/` | YAFS traces (not in git) |
| `results/processed/` | Summaries and charts, one folder per series |

## Setup (Windows, PowerShell)

Needs Python 3.12 or newer and Git.

```powershell
cd path\to\v2x-edge-fog
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e .
python tests\test_small.py
```

`pip install -e .` installs YAFS (pinned commit), SUMO 1.29 (`sumo`, `sumo-gui`, `netconvert`),
TraCI and the rest, and makes the `src/` packages importable from anywhere.

## Common commands

```powershell
python tests\test_small.py                                   # smoke test
python -m mobility.export_zones --vehicles 50 200 350 500 --at 202   # SUMO -> scenarios\road\zones_N.json
python experiments\run_experiments.py --sumo                 # A to D, positions from SUMO
python experiments\run_experiments.py --vehicles 50 200      # A to D, random positions
python analysis\plot_results.py results\processed\sumo\summary.csv
python demo\sumo_demo.py --config ALL                        # sumo-gui demo
python experiments\run_experiments.py --vehicles 50 200 350 500 --time 60000 --seeds 1 2 3 --name results_full
python experiments\run_experiments.py --vehicles 50 --configs A_CLOUD_ONLY --time 60000 --sync live --step-s 0.5
python experiments\run_experiments.py --scenario accident --vehicles 50 --configs A_CLOUD_ONLY B_EDGE_CLOUD C_FOG_CLOUD D_EDGE_FOG_CLOUD --seeds 1 --accident-time 60 --accident-source Car_12 --radius 300
```

## Parameters and results

Every parameter and the reason for its value: [docs/parameters.md](docs/parameters.md).
Legacy SUMO-position results are in `results/processed/sumo/`. The complete campaign produced
for this branch is `results_full/` (random offline positions, 3 seeds). Re-create the legacy
SUMO series with:

```powershell
python -m mobility.export_zones --vehicles 50 200 350 500 --at 202
python experiments\run_sumo_series.py
python analysis\plot_results.py results\processed\sumo\summary_agg.csv
python experiments\run_experiments.py --scenario accident --vehicles 50 --configs A_CLOUD_ONLY --accident-time 60 --accident-source v12 --radius 300
```

Le mode accident injecte une requete Alert one-shot depuis la RSU la plus proche pour chacun
des vehicules cibles detectes par TraCI. YAFS traite chaque requete et renvoie la reponse vers
l'actionneur du vehicule. Les resultats par graine comprennent `accident_event.json`,
`accident_targets.csv`, `accident_delays.csv` et `accident_summary.csv`.
Le mode `--sync live` avance SUMO comme horloge maitre et fait avancer SimPy jusqu'au meme
instant a chaque pas TraCI ; les changements de RSU les plus proches sont journalises dans
`handovers.csv` et le routage utilise la table vehicule-RSU courante. Exemple :

```powershell
python experiments\run_experiments.py --vehicles 50 --configs A_CLOUD_ONLY --time 60000 --sync live --step-s 0.5
```

Le prototype de mobilite a ete valide sur 50 vehicules et 60 s (88 handovers observes, pas de 0,5 s).
Le code encapsule l'initialisation YAFS 3.1 car la methode `Sim.run()` ne permet pas d'intercaler
des pas TraCI. Les liens precedents restent dans le graphe physique afin que les messages deja
en vol puissent les utiliser ; la selection de chemin ne propose que le rattachement courant.

Les valeurs du reseau sont des hypotheses de simulation documentees dans
[docs/parameters.md](docs/parameters.md) : 802.11p jusqu'a 27 Mbit/s, calcul Edge/Fog/Cloud
inspire d'EdgeCloudSim, et delais de propagation configures dans `config/topology.yaml`.
Consulter [CHANGES.md](CHANGES.md) pour les decisions et limites de cette branche.

La campagne versionnee `results_full/` utilise des positions aleatoires hors ligne ;
`results_full_sumo/` contient la campagne complementaire avec positions SUMO : 4 flottes,
4 configurations, 3 graines et 60 000 ms dans chaque serie. Les CSV agreges donnent moyenne,
ecart-type et IC 95 %.
Les parametres effectivement configures sont 27 Mbit/s pour le lien vehicule-RSU, 1 Gbit/s sur
les liens d'infrastructure, 1000/4000/10000 MIPS Edge/Fog/Cloud (classes inspirees d'EdgeCloudSim)
et 1/5/30 ms de propagation unidirectionnelle vehicule-RSU / RSU-Fog / Fog-Cloud. Les hypotheses
et limites de ces valeurs sont detaillees dans [docs/parameters.md](docs/parameters.md).

## Modèle de liens et lecture des résultats

Le temps de propagation est un délai fixe ajouté à chaque message. Dans le modèle réseau
YAFS 3.1 d'origine, le lien reste toutefois occupé pendant transmission **et** propagation.
Cela sérialise artificiellement les messages et peut produire des latences de plusieurs
secondes vers le Cloud sous charge, même si le minimum observé (environ 101,2 ms) correspond
aux 1 + 5 + 30 ms de propagation aller et retour dans la topologie configurée. Ce comportement
est un artefact de l'occupation des liens, pas une prédiction de la latence réelle d'Internet.
Le simulateur utilise `V2XSim` (`src/yafs_simulation/network.py`), qui ne réserve le lien que
pendant la transmission et ajoute la propagation au trajet. Le modèle YAFS original reste
disponible pour comparaison via `LINK_MODEL = "yafs"`.

Les traces brutes sont ignorées par Git. Si elles sont absentes, les résumés doivent être
régénérés en relançant les expériences ; le fichier traité historique ne permet pas de
reconstruire des traces manquantes.
