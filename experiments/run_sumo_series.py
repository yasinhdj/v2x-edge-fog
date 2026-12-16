"""
Lance la serie complete avec les positions SUMO (commande courte) :
    python experiments/run_sumo_series.py
Equivalent a :
    python experiments/run_experiments.py --sumo --jobs 4
(fleets, duree et graines : config/simulation.yaml)
Options facultatives : python experiments/run_sumo_series.py 50 200      (tailles de flotte)
"""
import os, sys

from run_experiments import main

sizes = [a for a in sys.argv[1:] if a.isdigit()]
argv = ["--sumo", "--jobs", str(os.cpu_count() or 1)]
if sizes:
    argv += ["--vehicles"] + sizes
main(argv)
