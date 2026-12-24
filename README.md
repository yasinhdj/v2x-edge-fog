# V2X Edge / Fog / Cloud — simulation SUMO + YAFS et tableau de bord temps réel

Projet du module « Réseaux V2X, Edge et Fog Computing » (sujet 7 — simulation
de véhicules connectés). Question directrice : quand une voiture connectée a
besoin d'un calcul, où l'exécuter — sur le RSU en bord de route (Edge), sur le
serveur de quartier (Fog) ou dans le datacenter distant (Cloud) ?

- **SUMO** simule la ville et les voitures (où est chaque véhicule, à quelle vitesse) ;
- **TraCI** pilote SUMO pas à pas depuis Python (accident physique, positions) ;
- **YAFS 3.1** simule les nœuds de calcul, les liens et les messages (combien de
  temps prend chaque requête) ;
- l'architecture **E adaptative** choisit, requête par requête, l'instance au
  délai total estimé minimal (propagation + attente de file + service).

Résultats clés (campagnes réelles incluses dans l'image) : à 350 véhicules,
les architectures Fog (C, D) saturent (~3 s de latence, 0 % de succès) alors
que **E reste à ~86 ms avec ~100 % de succès** ; sur le scénario d'accident,
l'alerte est **diffusée à l'accident puis re-diffusée toutes les 3 s** — les
véhicules du rayon de 300 m reçoivent l'alerte en ~39 ms (E, 50 véhicules)
et **ceux qui entrent dans la zone après l'accident la reçoivent à la
diffusion suivante (~60 ms après leur détection), une seule fois chacun**.

Deux flottes sont pré-calculées pour le scénario d'accident : **50 et 200
véhicules** (5 architectures × 5 graines chacune) ; le tableau de bord permet
de basculer d'une flotte à l'autre (boutons de la page Comparaison, sélecteurs
de la page Télémétrie). Le **délai de notification** est mesuré depuis
l'instant d'**entrée du véhicule dans le cercle de 300 m** — instant de
l'accident pour les véhicules qui s'y trouvaient déjà — jusqu'à la réception
de l'alerte (colonne `reference_s` de `accident_delays.csv`).

---

## Démarrage express — une seule commande Docker

```bash
docker compose up --build
```

Puis ouvrir **http://localhost:3000**.

Équivalent sans `docker compose` :

```bash
docker build -t v2x-edge-fog .
docker run --rm -p 3000:3000 v2x-edge-fog
```

L'image contient tout : le backend FastAPI (API REST + WebSocket), le
tableau de bord Next.js pré-construit, le simulateur SUMO (paquet pip, mode
headless), le réseau routier, ainsi que les résultats des campagnes
(100 runs générale + 50 runs accident sur deux flottes) — rien d'autre à installer.

| Page | Contenu |
|---|---|
| **Télémétrie** | Plan de ville animé (bâtiments, rond-point, trafic par segment), mode **rejeu** (une run accident enregistrée, flotte 50 ou 200 véhicules, vitesse ×1 à ×16) et mode **live** (vraie co-simulation SUMO + YAFS cadencée temps réel, flotte **50 ou 200 véhicules** au choix, instant de l'accident réglable) ; KPI roulants par application, journal des handovers/alertes et des **re-diffusions périodiques** |
| **Comparaison** | Campagne générale (5 architectures × 4 flottes × 5 graines, IC 95 %, 7 métriques) et scénario d'accident avec **boutons de sélection 50 / 200 véhicules** (barres + détail par véhicule + tableau), verdict |
| **Architectures** | Placement A-E couche par couche, principe du routage adaptatif E, chiffres clés |

API : `http://localhost:3000/api/health`, `/api/meta`, `/api/campaign`,
`/api/accident`, `/api/status` ; WebSocket `ws://localhost:3000/ws?mode=replay|live&...`
(paramètre `vehicles` : flotte 50 ou 200 en rejeu comme en live).

> Le mode **live** exécute la co-simulation dans le conteneur (SUMO + YAFS,
> 1 s simulée = 1 s réelle) : une run de 120 s dure ~2 min d'horloge murale,
> une seule à la fois.

## Arborescence

| Dossier | Contenu |
|---|---|
| `src/api/` | Serveur FastAPI : REST (résultats, métadonnées), WebSocket (rejeu + live), service du tableau de bord |
| `src/yafs_simulation/` | Topologie (Cloud-2 Fog-14 RSU-N véhicules), applications, placement, routage `NearestSelection` (A-D) et `AdaptiveSelection` (E), `runner.py` (une run, boucle co-simulée, accident) |
| `src/integration/` | `live_sync.py` : rattachement véhicule → RSU la plus proche, handovers, journal CSV |
| `src/mobility/` | Génération du réseau SUMO (ville 5×5 + rond-point, variantes par graine), utilitaires TraCI, export des zones |
| `src/metrics/`, `experiments/`, `analysis/` | Analyse des traces, campagnes (`run_experiments.py`, `run_sumo_series.py`), graphiques |
| `config/` | `topology.yaml`, `apps.yaml` (Alert 20 ms, Traffic 500 ms, HDMap 5 s), `architectures.yaml`, `simulation.yaml` |
| `scenarios/road/` | Réseau SUMO, routes, `.sumocfg`, zones par flotte |
| `results/processed/` | Résumés et graphiques de la campagne générale (100 runs) |
| `results_accident/` | Runs accident (5 architectures × flottes 50 et 200 × 5 graines) : positions, handovers, délais de notification, historique des diffusions |
| `v2x-dashboard/` | Source Next.js (`src/`) + export pré-construit (`out/`) servi par l'API |
| `vendor/` | Roue YAFS 3.1.0 figée (absente de PyPI — branche YAFS3.1, commit 98425c1) |
| `tests/` | `test_small.py` (smoke test), `test_live_sync.py` (rattachement + handover), `test_accident_broadcast.py` (diffusion périodique), `test_ws_live.py` / `test_ws_replay.py` (WebSocket) |

## Installation manuelle (sans Docker)

Python 3.12+ requis.

```bash
python3 -m venv .venv && . .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt vendor/yafs-3.1.0-py3-none-any.whl
PYTHONPATH=src python -m api --host 0.0.0.0 --port 3000   # http://localhost:3000
```

(`pip install -e .` fonctionne aussi : il installe la dépendance `yafs`
depuis le commit GitHub épinglé ; la roue vendue dans `vendor/` est identique
et évite le clonage.)

Le tableau de bord est servi pré-construit (`v2x-dashboard/out/`). Pour
modifier l'interface et la reconstruire : Node 18+,

```bash
cd v2x-dashboard
npm install
NEXT_EXPORT=1 npm run build        # régénère v2x-dashboard/out/
```

## Commandes usuelles (hors Docker, venv activé)

```bash
PYTHONPATH=src python tests/test_small.py                        # smoke test (5 voitures)
PYTHONPATH=src python tests/test_accident_broadcast.py           # diffusion periodique de l'alerte
PYTHONPATH=src python -m mobility.export_zones --vehicles 50 200 350 500 --at 202
PYTHONPATH=src python experiments/run_experiments.py --sumo       # campagne A-D (positions SUMO)
PYTHONPATH=src python experiments/run_experiments.py --scenario accident \
        --vehicles 50 200 --seeds 1 2 3 4 5                       # runs accident (2 flottes)
# options accident : --accident-time 60 --accident-source v12 --radius 300 \
#                    --broadcast-period 3 --aftermath-s 90
PYTHONPATH=src python experiments/reanalyze.py                   # réagrège les résultats
PYTHONPATH=src python analysis/plot_results.py results/processed/sumo/summary_agg.csv
PYTHONPATH=src python demo/sumo_demo.py --config ALL            # démo sumo-gui
```

Tous les paramètres et leur justification : [docs/parameters.md](docs/parameters.md).
Journal détaillé des étapes : [CHANGES.md](CHANGES.md).

## Notes

- `sumo-data` doit rester en **1.29.0 exactement** (1.29.0.1 embarque une
  libFOX incompatible : `sumo` refuse de démarrer → « Could not connect »).
- Le mode live écrit ses traces dans `results/raw/live/` (montage anonyme ou
  volume Docker pour les conserver).
