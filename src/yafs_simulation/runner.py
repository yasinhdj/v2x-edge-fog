"""Lance UNE simulation YAFS : une architecture (A-D), un nombre de vehicules, une graine."""
import os, io, random, contextlib

import numpy as np
from yafs.topology import Topology
from yafs.population import Statical
from yafs.distribution import exponential_distribution
from yafs.distribution import deterministic_distribution

from yafs_simulation.topology import build_topology, REPLICAS
from yafs_simulation.apps import APPS, create_application
from yafs_simulation.placement import TierPlacement, CONFIGS
from yafs_simulation.selection import NearestSelection
from yafs_simulation.network import V2XSim


def run_one(config, num_vehicles, sim_time, out_dir, seed=1, rsu_of_vehicle=None,
            sync="snapshot", step_s=0.5):
    """Retourne le chemin du sim_trace.csv produit dans out_dir."""
    random.seed(seed)
    np.random.seed(seed)
    os.makedirs(out_dir, exist_ok=True)

    quiet = io.StringIO()          # masque le long tableau de deploiement de YAFS
    with contextlib.redirect_stdout(quiet):
        return _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle, sync, step_s)


def _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle, sync="snapshot", step_s=0.5):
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

    if sync == "live":
        _run_live(s, sim_time, num_vehicles, selector, out_dir, step_s)
    else:
        s.run(sim_time, show_progress_monitor=False)
    return os.path.join(out_dir, "sim_trace.csv")


def _run_live(sim, sim_time_ms, num_vehicles, selector, out_dir, step_s):
    """Boucle maitre SUMO, avec avance incrementale de l'horloge SimPy YAFS."""
    from mobility import sumo_network
    from mobility.traci_utils import import_traci
    from integration.live_sync import HandoverTracker

    if step_s <= 0:
        raise ValueError("step_s doit etre strictement positif")
    traci = import_traci()
    cfg = sumo_network.ensure_setup(num_vehicles, spread=40.0, scenario="city")
    sumo_bin = sumo_network.find_sumo_tool("sumo")
    traci.start([sumo_bin, "-c", cfg, "--step-length", str(step_s), "--no-step-log", "true",
                 "--duration-log.disable", "true"])
    tracker = HandoverTracker(selector, num_vehicles, os.path.join(out_dir, "handovers.csv"))
    try:
        # Miroir de l'initialisation de Sim.run() YAFS 3.1, necessaire pour
        # inserer les pas TraCI entre des appels successifs a env.run(until=...).
        sim.env.process(sim._Sim__network_process())
        for pop in sim.population_policy.items():
            for app_name in pop[1]["apps"]:
                pop[1]["population_policy"].initial_allocation(sim, app_name)
        for place in sim.placement_policy.items():
            for app_name in place[1]["apps"]:
                place[1]["placement_policy"].initial_allocation(sim, app_name)
        sim.until = sim_time_ms
        sim.env.process(sim._Sim__add_stop_monitor(
            "Stop_Control_Monitor", sim._Sim__ctrl_progress_monitor,
            deterministic_distribution(name="SIM_Deterministic", time=200), False,
            time_shift=200))

        target_s = sim_time_ms / 1000.0
        tracker.update(traci, traci.simulation.getTime())
        while traci.simulation.getTime() + 1e-9 < target_s and traci.simulation.getMinExpectedNumber() > 0:
            next_s = min(target_s, traci.simulation.getTime() + step_s)
            traci.simulationStep(next_s)
            tracker.update(traci, traci.simulation.getTime())
            target_ms = min(sim_time_ms, traci.simulation.getTime() * 1000.0)
            if target_ms > sim.env.now:
                sim.env.run(until=target_ms)
        if sim.env.now < sim_time_ms:
            sim.env.run(until=sim_time_ms)
        sim.metrics.close()
    finally:
        traci.close()
