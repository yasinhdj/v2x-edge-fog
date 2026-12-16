"""
Lance la serie complete avec les positions SUMO (commande courte, sans arguments) :
    python run_sumo_series.py
Equivalent a :
    python run_experiments.py --vehicles 50 200 350 500 --time 10000 --zones-dir sumo --out results_sumo
Options facultatives : python run_sumo_series.py 50 200      (liste de tailles de flotte)
"""
import sys
import run_experiments

sizes = [a for a in sys.argv[1:] if a.isdigit()] or ["50", "200", "350", "500"]
sys.argv = ["run_experiments.py", "--vehicles"] + sizes + [
    "--time", "10000", "--zones-dir", "sumo", "--out", "results_sumo"]
run_experiments.main()
