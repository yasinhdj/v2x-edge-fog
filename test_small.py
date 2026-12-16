"""Petit test (5 vehicules, 5 s simulees, configuration D) pour valider le montage."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import logging
logging.basicConfig(level=logging.ERROR)
from run_experiments import run_one
from v2x_analyze import summarize
import pandas as pd

csv = run_one("D_EDGE_FOG_CLOUD", 5, 5000, os.path.join(HERE, "results_test"))
raw = pd.read_csv(csv)
print("\n--- 6 premieres lignes du CSV ---")
print(raw.head(6).to_string())
print("\n--- resume ---")
print(summarize(csv, 5, 5000).round(2).to_string(index=False))
