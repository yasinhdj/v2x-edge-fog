"""
Lance la serie complete avec les positions SUMO (commande courte) :
    python experiments/run_sumo_series.py
Equivalent a :
    python experiments/run_experiments.py --vehicles 50 200 350 500 --time 10000 --sumo
Options facultatives : python experiments/run_sumo_series.py 50 200      (tailles de flotte)
"""
import sys

from run_experiments import main

sizes = [a for a in sys.argv[1:] if a.isdigit()] or ["50", "200", "350", "500"]
main(["--vehicles"] + sizes + ["--time", "10000", "--sumo"])
