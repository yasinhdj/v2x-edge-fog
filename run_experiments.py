"""
Lance les configurations A, B, C, D pour plusieurs nombres de vehicules.
Usage :  python run_experiments.py                (positions aleatoires)
         python run_experiments.py --sumo         (positions issues de SUMO)
         python run_experiments.py --vehicles 50 200 --time 10000
"""
import os, sys, io, random, argparse, logging, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
YAFS_SRC = os.environ.get("YAFS_SRC", os.path.join(HERE, "..", "YAFS", "src"))
sys.path.insert(0, YAFS_SRC)
sys.path.insert(0, HERE)

import numpy as np
import pandas as pd
from yafs.core import Sim
from yafs.topology import Topology
from yafs.population import Statical
from yafs.distribution import exponential_distribution

from v2x_topology import build_topology
from v2x_apps import APPS, create_application
from v2x_placement import TierPlacement, CONFIGS
from v2x_selection import NearestSelection
from v2x_analyze import summarize

# nombre de repliques (~ coeurs/VM) par noeud de chaque couche
REPLICAS = {"rsu": 2, "fog": 4, "cloud": 8}


def run_one(config, num_vehicles, sim_time, out_dir, seed=1, rsu_of_vehicle=None):
    random.seed(seed)
    np.random.seed(seed)
    os.makedirs(out_dir, exist_ok=True)

    quiet = io.StringIO()          # masque le long tableau de deploiement de YAFS
    with contextlib.redirect_stdout(quiet):
        return _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle)


def _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle):
    t = Topology()
    t.load(build_topology(num_vehicles, rsu_of_vehicle=rsu_of_vehicle, seed=seed))
    s = Sim(t, default_results_path=os.path.join(out_dir, "sim_trace"))
    selector = NearestSelection()

    for name, (_, _, _, period) in APPS.items():
        app = create_application(name)
        tier = CONFIGS[config][name]
        placement = TierPlacement("place" + name)
        placement.set_tier(tier)
        placement.scaleService({name + "Service": REPLICAS[tier]})

        pop = Statical("pop" + name)
        pop.set_sink_control({"model": "vehicle", "number": 1,
                              "module": app.get_sink_modules()})
        dist = exponential_distribution(name="Exp" + name, lambd=period, seed=seed)
        pop.set_src_control({"model": "vehicle", "number": 1,
                             "message": app.get_message(name + ".A"),
                             "distribution": dist})
        s.deploy_app2(app, placement, pop, selector)

    s.run(sim_time, show_progress_monitor=False)
    return os.path.join(out_dir, "sim_trace.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vehicles", type=int, nargs="+", default=[50, 200, 350, 500])
    ap.add_argument("--time", type=float, default=10000, help="duree simulee en ms")
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS.keys()))
    ap.add_argument("--out", default=None, help="dossier de sortie (defaut : results, ou results_sumo avec --sumo)")
    ap.add_argument("--sumo", action="store_true",
                    help="raccourci : positions SUMO (sumo/zones_N.json) + sortie dans results_sumo")
    ap.add_argument("--zones-dir", default=None,
                    help="dossier contenant zones_<N>.json (positions issues de SUMO)")
    args = ap.parse_args()
    if args.sumo and not args.zones_dir:
        args.zones_dir = os.path.join(HERE, "sumo")
    if args.out is None:
        args.out = os.path.join(HERE, "results_sumo" if args.sumo else "results")
    logging.basicConfig(level=logging.ERROR)

    frames = []
    for cfg in args.configs:
        for n in args.vehicles:
            print("== %s | %d vehicules ==" % (cfg, n), flush=True)
            zones = None
            if args.zones_dir:
                zf = os.path.join(args.zones_dir, "zones_%d.json" % n)
                if os.path.isfile(zf):
                    import json
                    zones = json.load(open(zf))
                    print("   (positions des vehicules issues de SUMO : %s)" % zf, flush=True)
                else:
                    print("   (pas de %s : positions aleatoires)" % zf, flush=True)
            csv = run_one(cfg, n, args.time, os.path.join(args.out, "%s_%d" % (cfg, n)),
                          rsu_of_vehicle=zones)
            df = summarize(csv, n, args.time)
            df.insert(0, "vehicles", n)
            df.insert(0, "config", cfg)
            frames.append(df)
            print(df.round(2).to_string(index=False), flush=True)
    pd.concat(frames).to_csv(os.path.join(args.out, "summary.csv"), index=False)
    print("Resume ecrit dans", os.path.join(args.out, "summary.csv"))


if __name__ == "__main__":
    main()
