"""
Lance les architectures A, B, C, D pour plusieurs nombres de vehicules et plusieurs graines.
Valeurs par defaut : config/simulation.yaml.

Usage :  python experiments/run_experiments.py --sumo          (positions issues de SUMO)
         python experiments/run_experiments.py                 (positions aleatoires)
         python experiments/run_experiments.py --vehicles 50 200 --seeds 1 2 3 --jobs 4

Sorties : traces brutes -> results/raw/<nom>/<CONFIG>_<N>/seed_<s>/sim_trace*.csv
          resultats     -> results/processed/<nom>/
               summary.csv      une ligne par (architecture, vehicules, application, graine)
               summary_agg.csv  moyenne et IC 95 % sur les graines
               link_load.csv    debit moyen des liens par simulation
          (<nom> = "random" ou "sumo", ou --name)
"""
import os, json, argparse, logging
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from common.config import load
from common.paths import RAW_DIR, PROCESSED_DIR, ROAD_DIR
from metrics.analyze import summarize, link_load
from metrics.aggregate import aggregate


def _one(job):
    cfg, n, seed, sim_time, raw, zones = job
    logging.basicConfig(level=logging.ERROR)
    from yafs_simulation.runner import run_one
    csv = run_one(cfg, n, sim_time, os.path.join(raw, "%s_%d" % (cfg, n), "seed_%d" % seed),
                  seed=seed, rsu_of_vehicle=zones)
    df = summarize(csv, n, sim_time)
    for col, val in (("seed", seed), ("vehicles", n), ("config", cfg)):
        df.insert(0, col, val)
    load_row = dict(config=cfg, vehicles=n, seed=seed, **link_load(csv, sim_time))
    return df, load_row


def main(argv=None):
    sim = load("simulation")
    ap = argparse.ArgumentParser()
    ap.add_argument("--vehicles", type=int, nargs="+", default=sim["vehicles"])
    ap.add_argument("--time", type=float, default=sim["duration_ms"], help="duree simulee en ms")
    ap.add_argument("--configs", nargs="+", default=sim["architectures"])
    ap.add_argument("--seeds", type=int, nargs="+", default=sim["seeds"])
    ap.add_argument("--jobs", type=int, default=1, help="simulations en parallele (coeurs)")
    ap.add_argument("--name", default=None, help="nom de la serie (defaut : random, ou sumo avec --sumo)")
    ap.add_argument("--raw", default=None, help="dossier des traces (defaut : results/raw/<nom>)")
    ap.add_argument("--out", default=None, help="dossier des resultats (defaut : results/processed/<nom>)")
    ap.add_argument("--sumo", action="store_true", help="positions SUMO (scenarios/road/zones_N.json)")
    ap.add_argument("--zones-dir", default=None, help="dossier contenant zones_<N>.json")
    args = ap.parse_args(argv)
    if args.sumo and not args.zones_dir:
        args.zones_dir = ROAD_DIR
    name = args.name or ("sumo" if args.zones_dir else "random")
    raw = args.raw or os.path.join(RAW_DIR, name)
    out = args.out or os.path.join(PROCESSED_DIR, name)
    os.makedirs(out, exist_ok=True)

    jobs = []
    for cfg in args.configs:
        for n in args.vehicles:
            zones = None
            if args.zones_dir:
                zf = os.path.join(args.zones_dir, "zones_%d.json" % n)
                if os.path.isfile(zf):
                    with open(zf) as f:
                        zones = json.load(f)
                else:
                    print("   (pas de %s : positions aleatoires)" % zf, flush=True)
            for seed in args.seeds:
                jobs.append((cfg, n, seed, args.time, raw, zones))

    frames, loads = [], []
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for job, (df, load_row) in zip(jobs, pool.map(_one, jobs)):
            print("== %s | %d vehicules | graine %d ==" % job[:3], flush=True)
            print(df[["app", "tier", "sent", "pdr", "success_rate", "mean_ms", "p95_ms", "cpu_util"]]
                  .round(3).to_string(index=False), flush=True)
            frames.append(df)
            loads.append(load_row)

    summary = pd.concat(frames)
    summary.to_csv(os.path.join(out, "summary.csv"), index=False)
    aggregate(summary).to_csv(os.path.join(out, "summary_agg.csv"), index=False)
    pd.DataFrame(loads).to_csv(os.path.join(out, "link_load.csv"), index=False)
    print("Resultats ecrits dans", out)


if __name__ == "__main__":
    main()
