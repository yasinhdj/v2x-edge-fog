"""Recalcule le delai de notification des runs accident ENREGISTREES avec la
definition corrigee « entree dans la zone » — SANS re-simuler.

Definition : notification_delay_ms = reception de l'alerte - instant de
REFERENCE, la reference etant :
  - l'INSTANT D'ENTREE du vehicule dans le cercle de notification (300 m) pour
    les vehicules initialement a l'exterieur du cercle qui y entrent apres
    l'accident (premier pas de simulation de positions.csv ou la distance au
    point d'impact passe sous le rayon, affine par interpolation lineaire) ;
  - l'INSTANT DE L'ACCIDENT pour les vehicules deja dans le cercle a l'instant
    de l'accident (cycle 0).

Le script relit accident_event.json + accident_delays.csv + positions.csv de
chaque run, remplace notification_delay_ms / reference_s, reecrit
accident_delays.csv et accident_summary.csv, puis regenere les syntheses
multi-graines (accident_summary_detail.csv, accident_summary_agg.csv,
accident_delays_all.csv).

Usage : PYTHONPATH=src python experiments/recompute_notification_delay.py [<dossier_resultats>]
"""
import os, sys

racine_projet = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(racine_projet, "results_accident")

from yafs_simulation.runner import recompute_notification_delay
from run_experiments import aggregate_accident

if not os.path.isdir(root):
    raise SystemExit("Dossier introuvable : %s" % root)

configs, seeds, runs = set(), set(), 0
for entry in sorted(os.listdir(root)):
    run_dir = os.path.join(root, entry)
    if not os.path.isdir(run_dir) or "_" not in entry:
        continue
    cfg, fleet = entry.rsplit("_", 1)
    if not fleet.isdigit():
        continue
    for seed_dir in sorted(os.listdir(run_dir)):
        if not seed_dir.startswith("seed_"):
            continue
        d = os.path.join(run_dir, seed_dir)
        if not os.path.isfile(os.path.join(d, "accident_delays.csv")):
            continue
        df = recompute_notification_delay(d)
        configs.add(cfg)
        seeds.add(int(seed_dir[5:]))
        runs += 1
        print("recalcule %s/%s : %d vehicules, moyenne %.1f ms" %
              (entry, seed_dir, len(df), df.notification_delay_ms.mean() if len(df) else float("nan")))

if runs:
    detail, agg = aggregate_accident(root, sorted(configs), sorted(seeds))
    if agg is not None:
        print("\n--- Synthese multi-graines (moyenne sur les graines) ---")
        print(agg.round(2).to_string(index=False))
    print("\n%d runs recalculees ; syntheses reecrites dans %s" % (runs, root))
else:
    print("Aucune run accident trouvee dans %s" % root)
