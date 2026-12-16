"""Trace les graphes a partir d'un summary.csv.
Usage :  python analysis/plot_results.py results/processed/sumo/summary.csv
(les images sont ecrites a cote du fichier summary.csv)"""
import os, sys

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common.paths import PROCESSED_DIR

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROCESSED_DIR, "random", "summary.csv")
df = pd.read_csv(path)
apps = ["Alert", "Traffic", "HDMap"]
label = {"A_CLOUD_ONLY": "A Cloud seul", "B_EDGE_CLOUD": "B Edge+Cloud",
         "C_FOG_CLOUD": "C Fog+Cloud", "D_EDGE_FOG_CLOUD": "D Edge+Fog+Cloud"}

for metric, title, fname, logy in [
        ("mean_ms", "Latence moyenne (ms)", "latence_moyenne.png", True),
        ("success_rate", "Taux de succes dans l'echeance", "taux_succes.png", False)]:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4))
    for ax, app in zip(axes, apps):
        for cfg, g in df[df.app == app].groupby("config"):
            g = g.sort_values("vehicles")
            ax.plot(g.vehicles, g[metric], marker="o", label=label.get(cfg, cfg))
        ax.set_title(app); ax.set_xlabel("Nombre de vehicules"); ax.set_ylabel(title)
        if logy: ax.set_yscale("log")
        ax.grid(alpha=.3)
    axes[0].legend()
    fig.tight_layout()
    out = os.path.join(os.path.dirname(path), fname)
    fig.savefig(out, dpi=150)
    print("ecrit", out)
