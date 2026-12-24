"""Test du mecanisme de diffusion periodique de l'alerte d'accident.

Valide, sur une vraie co-simulation SUMO + YAFS (20 vehicules, accident tot) :
  1. chaque vehicule recoit l'alerte AU PLUS UNE FOIS (dedup par noeud YAFS) ;
  2. la rafale initiale (cycle 0) couvre les vehicules presents dans le rayon ;
  3. les re-diffusions suivantes (toutes les broadcast_period_s) alertent les
     vehicules entres dans la zone apres l'accident — jamais de doublon ;
  4. accident_delays.csv est coherent avec accident_event.json (cyles, instants).

Usage : PYTHONPATH=src python tests/test_accident_broadcast.py [out_dir]
"""
import os, sys, logging, tempfile

import pandas as pd

from yafs_simulation.runner import run_one

logging.basicConfig(level=logging.ERROR)

NUM = 20
SIM_MS = 90_000          # accident a 30 s + 60 s d'apres-accident (10 cycles de 3 s)
ACCIDENT_S = 30.0
PERIOD_S = 3.0

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    tempfile.gettempdir(), "v2x_broadcast_test")
trace = run_one("E_ADAPTIVE", NUM, SIM_MS, out, seed=1, sync="live", step_s=0.5,
                accident={"time_s": ACCIDENT_S, "source": "v12", "radius_m": 300.0,
                          "broadcast_period_s": PERIOD_S})

import json
with open(os.path.join(out, "accident_event.json"), encoding="utf-8") as f:
    ev = json.load(f)

# --- 1. un seul message par vehicule --------------------------------------
msgs = [m for b in ev["broadcasts"] for m in b["messages"]]
nodes = [m["vehicle_node"] for m in msgs]
assert len(nodes) == len(set(nodes)), "un vehicule a recu plusieurs alertes : %s" % nodes
print("OK : %d messages pour %d vehicules uniques (dedup respectee)" % (len(nodes), len(set(nodes))))

# --- 2. la rafale initiale est le cycle 0 ---------------------------------
assert ev["broadcasts"][0]["cycle"] == 0
assert ev["broadcasts"][0]["t_s"] == ACCIDENT_S, ev["broadcasts"][0]["t_s"]
assert ev["initial_zone_targets"] == len(ev["broadcasts"][0]["new_targets"])
print("OK : cycle 0 a t=%.1f s -> %d vehicules dans le rayon de %.0f m"
      % (ACCIDENT_S, ev["initial_zone_targets"], ev["radius_m"]))

# --- 3. les cycles suivants sont periodiques ------------------------------
for prev, b in zip(ev["broadcasts"], ev["broadcasts"][1:]):
    assert abs(b["t_s"] - prev["t_s"] - PERIOD_S) < 1e-6, (prev["t_s"], b["t_s"])
print("OK : %d re-diffusions periodiques (pas de %.1f s)" % (len(ev["broadcasts"]) - 1, PERIOD_S))

# --- 4. coherence delays <-> event ----------------------------------------
# Definition du delai : reference = instant d'ENTREE dans le cercle (positions.csv)
# pour les entrants tardifs, instant de l'ACCIDENT pour les vehicules du cycle 0.
d = pd.read_csv(os.path.join(out, "accident_delays.csv"))
s = pd.read_csv(os.path.join(out, "accident_summary.csv")).iloc[0]
assert len(d) <= len(msgs), "plus de receptions que de messages injectes"
assert d.vehicle.nunique() == d.vehicle_node.nunique()
assert (d.notification_delay_ms >= -1e-6).all(), "delai de notification negatif"
assert ((d.received_s - d.reference_s) * 1000.0 - d.notification_delay_ms).abs().max() < 1e-3, \
    "notification_delay_ms n'est pas (received_s - reference_s) * 1000"
zero = d[d.cycle == 0]
assert (zero.reference_s == ACCIDENT_S).all(), \
    "cycle 0 : la reference doit etre l'instant de l'accident"
if ev["late_entries"]:
    late = d[d.cycle > 0]
    assert len(late) >= 1, "des entrants tardifs sont listes mais jamais notifies"
    # reference = entree dans le cercle (apres l'accident) ; le vehicule recoit
    # l'alerte a la premiere re-diffusion suivant son entree, soit <= 1 periode + marge
    assert (late.reference_s >= ACCIDENT_S - 1e-9).all(), \
        "reference anterieure a l'accident pour un entrant tardif"
    assert (late.notification_delay_ms <= PERIOD_S * 1000 + 500).all(), \
        "un entrant tardif a attendu plus d'une periode de diffusion apres son entree"
assert int(s.targets_received) == len(d)
assert int(s.initial_zone_targets) == ev["initial_zone_targets"]
assert int(s.late_entries) == len(ev["late_entries"])
print("OK : %d cibles notifiees au total (%d a l'accident + %d en entrant dans la zone)"
      % (int(s.targets_received), int(s.initial_zone_targets), int(s.late_entries)))

print("\nOK : mecanisme de diffusion periodique valide.")
