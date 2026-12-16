"""Lance UNE simulation YAFS : une architecture (A-D), un nombre de vehicules, une graine."""
import os, io, random, contextlib

import numpy as np
from yafs.topology import Topology
from yafs.population import Statical
from yafs.distribution import exponential_distribution

from yafs_simulation.topology import build_topology, REPLICAS
from yafs_simulation.apps import APPS, create_application
from yafs_simulation.placement import TierPlacement, CONFIGS
from yafs_simulation.selection import NearestSelection
from yafs_simulation.network import V2XSim


def run_one(config, num_vehicles, sim_time, out_dir, seed=1, rsu_of_vehicle=None):
    """Retourne le chemin du sim_trace.csv produit dans out_dir."""
    random.seed(seed)
    np.random.seed(seed)
    os.makedirs(out_dir, exist_ok=True)

    quiet = io.StringIO()          # masque le long tableau de deploiement de YAFS
    with contextlib.redirect_stdout(quiet):
        return _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle)


def _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle):
    t = Topology()
    t.load(build_topology(num_vehicles, rsu_of_vehicle=rsu_of_vehicle, seed=seed))
    s = V2XSim(t, default_results_path=os.path.join(out_dir, "sim_trace"))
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
