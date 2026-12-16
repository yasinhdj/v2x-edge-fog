"""
Reconstruit summary.csv a partir des simulations deja faites, sans les relancer.
Cherche (recursivement) tous les  <CONFIG>_<N>/sim_trace.csv  sous le dossier indique.

Usage :  python reanalyze.py --time 10000
         python reanalyze.py --time 10000 --results C:\\chemin\\vers\\results
"""
import os, glob, argparse, sys
import pandas as pd
from v2x_analyze import summarize

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--time", type=float, required=True, help="duree simulee (ms) utilisee au lancement")
ap.add_argument("--results", default=os.path.join(HERE, "results"))
a = ap.parse_args()

root = os.path.abspath(a.results)
print("Recherche dans :", root)
csvs = sorted(glob.glob(os.path.join(root, "**", "sim_trace.csv"), recursive=True))
frames = []
for csv in csvs:
    name = os.path.basename(os.path.dirname(csv))
    if "_" not in name or not name.rsplit("_", 1)[1].isdigit():
        continue                      # ignore results_test, etc.
    cfg, n = name.rsplit("_", 1)
    r = summarize(csv, int(n), a.time)
    r.insert(0, "vehicles", int(n)); r.insert(0, "config", cfg)
    frames.append(r)

if not frames:
    print("\nAucun fichier sim_trace.csv de type <CONFIG>_<N> trouve.")
    print("Contenu du dossier :", os.listdir(root) if os.path.isdir(root) else "(dossier inexistant)")
    print("-> soit indiquez le bon dossier avec --results, soit relancez :")
    print("   python run_experiments.py --vehicles 50 200 --time 10000")
    sys.exit(1)

out = pd.concat(frames)
os.makedirs(root, exist_ok=True)
dest = os.path.join(root, "summary.csv")
out.to_csv(dest, index=False)
print(out.round(2).to_string(index=False))
print("ecrit", dest)
