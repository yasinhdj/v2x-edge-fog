"""
Lance les architectures A, B, C, D pour plusieurs nombres de vehicules.
Valeurs par defaut : config/simulation.yaml.

Usage :  python experiments/run_experiments.py                 (positions aleatoires)
         python experiments/run_experiments.py --sumo          (positions issues de SUMO)
         python experiments/run_experiments.py --vehicles 50 200 --time 10000

Sorties : traces brutes   -> results/raw/<nom>/<CONFIG>_<N>/sim_trace.csv
          resume          -> results/processed/<nom>/summary.csv
          (<nom> = "random" ou "sumo", ou --name)
"""
import os, json, argparse, logging

import pandas as pd

from common.config import load
from common.paths import RAW_DIR, PROCESSED_DIR, ROAD_DIR
from yafs_simulation.runner import run_one
from metrics.analyze import summarize


def main(argv=None):
    sim = load("simulation")
    ap = argparse.ArgumentParser()
    ap.add_argument("--vehicles", type=int, nargs="+", default=sim["vehicles"])
    ap.add_argument("--time", type=float, default=sim["duration_ms"], help="duree simulee en ms")
    ap.add_argument("--configs", nargs="+", default=sim["architectures"])
    ap.add_argument("--seed", type=int, default=sim["seeds"][0])
    ap.add_argument("--name", default=None, help="nom de la serie (defaut : random, ou sumo avec --sumo)")
    ap.add_argument("--raw", default=None, help="dossier des traces (defaut : results/raw/<nom>)")
    ap.add_argument("--out", default=None, help="dossier du resume (defaut : results/processed/<nom>)")
    ap.add_argument("--sumo", action="store_true",
                    help="positions SUMO (scenarios/road/zones_N.json)")
    ap.add_argument("--zones-dir", default=None,
                    help="dossier contenant zones_<N>.json (positions issues de SUMO)")
    args = ap.parse_args(argv)
    if args.sumo and not args.zones_dir:
        args.zones_dir = ROAD_DIR
    name = args.name or ("sumo" if args.zones_dir else "random")
    raw = args.raw or os.path.join(RAW_DIR, name)
    out = args.out or os.path.join(PROCESSED_DIR, name)
    os.makedirs(out, exist_ok=True)
    logging.basicConfig(level=logging.ERROR)

    frames = []
    for cfg in args.configs:
        for n in args.vehicles:
            print("== %s | %d vehicules ==" % (cfg, n), flush=True)
            zones = None
            if args.zones_dir:
                zf = os.path.join(args.zones_dir, "zones_%d.json" % n)
                if os.path.isfile(zf):
                    with open(zf) as f:
                        zones = json.load(f)
                    print("   (positions des vehicules issues de SUMO : %s)" % zf, flush=True)
                else:
                    print("   (pas de %s : positions aleatoires)" % zf, flush=True)
            csv = run_one(cfg, n, args.time, os.path.join(raw, "%s_%d" % (cfg, n)),
                          seed=args.seed, rsu_of_vehicle=zones)
            df = summarize(csv, n, args.time)
            df.insert(0, "vehicles", n)
            df.insert(0, "config", cfg)
            frames.append(df)
            print(df.round(2).to_string(index=False), flush=True)
    dest = os.path.join(out, "summary.csv")
    pd.concat(frames).to_csv(dest, index=False)
    print("Resume ecrit dans", dest)


if __name__ == "__main__":
    main()
