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
```

## Parameters and results

Every parameter and the reason for its value: [docs/parameters.md](docs/parameters.md).
Current results (A to D, 50 to 500 cars, 5 seeds, SUMO positions): `results/processed/sumo/`
(`summary_agg.csv` and the charts). Re-create them with:

```powershell
python -m mobility.export_zones --vehicles 50 200 350 500 --at 202
python experiments\run_sumo_series.py
python analysis\plot_results.py results\processed\sumo\summary_agg.csv
```
