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
    cfg, n, seed, sim_time, raw, zones, sync, step_s = job
    logging.basicConfig(level=logging.ERROR)
    from yafs_simulation.runner import run_one
    csv = run_one(cfg, n, sim_time, os.path.join(raw, "%s_%d" % (cfg, n), "seed_%d" % seed),
                  seed=seed, rsu_of_vehicle=zones, sync=sync, step_s=step_s)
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
    ap.add_argument("--sync", choices=["snapshot", "live"], default="snapshot")
    ap.add_argument("--step-s", type=float, default=0.5, help="pas TraCI en secondes pour --sync live")
    ap.add_argument("--scenario", choices=["periodic", "accident"], default="periodic")
    ap.add_argument("--accident-time", type=float, default=60.0, help="instant de l'accident SUMO (s)")
    ap.add_argument("--accident-source", default="v12", help="ID SUMO du vehicule source (defaut v12)")
    ap.add_argument("--radius", type=float, default=300.0, help="rayon de notification (m)")
    args = ap.parse_args(argv)
    if args.scenario == "accident":
        from yafs_simulation.runner import run_one
        accident_time_ms = args.accident_time * 1000.0
        duration_ms = max(args.time, accident_time_ms + 10000.0)
        for cfg in args.configs:
            for n in args.vehicles:
                for seed in args.seeds:
                    target = os.path.join(os.path.dirname(os.path.dirname(__file__)), "results_accident",
                                          "%s_%d" % (cfg, n), "seed_%d" % seed)
                    os.makedirs(target, exist_ok=True)
                    trace = run_one(cfg, n, duration_ms, target, seed=seed, sync="live", step_s=args.step_s,
                                    accident={"time_s": args.accident_time, "source": args.accident_source,
                                              "radius_m": args.radius})
                    print("Accident simule via YAFS : %s" % trace, flush=True)
        return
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
                jobs.append((cfg, n, seed, args.time, raw, zones, args.sync, args.step_s))

    frames, loads = [], []
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for job, (df, load_row) in zip(jobs, pool.map(_one, jobs)):
            print("== %s | %d vehicules | graine %d | sync %s ==" % (job[0], job[1], job[2], job[6]), flush=True)
            print(df[["app", "tier", "sent", "pdr", "success_rate", "mean_ms", "p95_ms", "cpu_util"]]
                  .round(3).to_string(index=False), flush=True)
            frames.append(df)
            loads.append(load_row)

    summary = pd.concat(frames)
    summary.to_csv(os.path.join(out, "summary.csv"), index=False)
    summary.to_csv(os.path.join(out, "summary_full.csv"), index=False)
    aggregate(summary).to_csv(os.path.join(out, "summary_agg.csv"), index=False)
    pd.DataFrame(loads).to_csv(os.path.join(out, "link_load.csv"), index=False)
    print("Resultats ecrits dans", out)


if __name__ == "__main__":
    main()
