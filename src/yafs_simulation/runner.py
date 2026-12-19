"""Lance UNE simulation YAFS : une architecture (A-D), un nombre de vehicules, une graine."""
import os, io, random, contextlib
import copy
import csv
import json
import math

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
            sync="snapshot", step_s=0.5, accident=None):
    """Retourne le chemin du sim_trace.csv produit dans out_dir."""
    random.seed(seed)
    np.random.seed(seed)
    os.makedirs(out_dir, exist_ok=True)

    quiet = io.StringIO()          # masque le long tableau de deploiement de YAFS
    with contextlib.redirect_stdout(quiet):
        return _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle, sync, step_s, accident)


def _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle, sync="snapshot", step_s=0.5, accident=None):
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
        _run_live(s, sim_time, num_vehicles, selector, out_dir, step_s, accident)
    else:
        s.run(sim_time, show_progress_monitor=False)
    return os.path.join(out_dir, "sim_trace.csv")


def _run_live(sim, sim_time_ms, num_vehicles, selector, out_dir, step_s, accident=None):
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
        accident_written = False
        while traci.simulation.getTime() + 1e-9 < target_s and traci.simulation.getMinExpectedNumber() > 0:
            next_s = min(target_s, traci.simulation.getTime() + step_s)
            traci.simulationStep(next_s)
            tracker.update(traci, traci.simulation.getTime())
            target_ms = min(sim_time_ms, traci.simulation.getTime() * 1000.0)
            if target_ms > sim.env.now:
                sim.env.run(until=target_ms)
            if accident and not accident_written and target_ms >= accident["time_s"] * 1000.0:
                _inject_accident(sim, traci, tracker, accident, out_dir)
                accident_written = True
        if sim.env.now < sim_time_ms:
            sim.env.run(until=sim_time_ms)
        sim.metrics.close()
        if accident and not accident_written:
            raise RuntimeError("Instant accident non atteint dans la simulation SUMO")
        if accident:
            _write_accident_metrics(os.path.join(out_dir, "sim_trace.csv"), out_dir,
                                    accident["time_s"], accident["source"])
    finally:
        traci.close()


def _inject_accident(sim, traci, tracker, accident, out_dir):
    """Diffuse une Alert one-shot depuis la RSU la plus proche vers chaque vehicule cible."""
    from yafs.distribution import deterministic_distribution
    from yafs_simulation.topology import FIRST_VEHICLE_ID, RSU_IDS

    source_name = accident["source"]
    if source_name.startswith("Car_") and source_name[4:].isdigit():
        source_name = "v" + source_name[4:]
    ids = list(traci.vehicle.getIDList())
    if source_name not in ids:
        raise ValueError("Vehicule source %s absent a t=%.2f s" % (source_name, accident["time_s"]))
    x, y = traci.vehicle.getPosition(source_name)
    distances = {}
    for vehicle in ids:
        vx, vy = traci.vehicle.getPosition(vehicle)
        distance = math.hypot(vx - x, vy - y)
        if distance <= accident["radius_m"]:
            distances[vehicle] = (vx, vy, distance)
    zone = min(range(len(tracker.rsu_positions)), key=lambda i: math.hypot(
        x - tracker.rsu_positions[i][0], y - tracker.rsu_positions[i][1]))
    gateway = RSU_IDS[zone]
    alert = sim.apps["Alert"].get_message("Alert.A")
    id_by_vehicle = {v: FIRST_VEHICLE_ID + int(v[1:]) for v in distances
                     if v.startswith("v") and v[1:].isdigit()}
    source_des = {sim.alloc_DES[d]: d for d, src in sim.alloc_source.items()
                  if src.get("app") == "Alert"}
    event = {"event_id": "accident-%s-%d" % (source_name, int(accident["time_s"] * 1000)),
             "source_vehicle": source_name, "position_x": x, "position_y": y,
             "timestamp_s": traci.simulation.getTime(), "gateway_rsu": gateway,
             "radius_m": accident["radius_m"], "target_count": len(id_by_vehicle),
             "injected_messages": []}
    event_path = os.path.join(out_dir, "accident_event.json")
    with open(event_path, "w", encoding="utf-8") as f:
        json.dump(event, f, indent=2)
    targets_path = os.path.join(os.path.dirname(event_path), "accident_targets.csv")
    with open(targets_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f); writer.writerow(["vehicle", "x", "y", "distance_m", "detected_s"])
        for name, (vx, vy, distance) in distances.items():
            writer.writerow([name, vx, vy, distance, traci.simulation.getTime()])
    # Un DES source temporaire sur la passerelle emet chaque alerte ; original_DES_src
    # pointe vers le capteur de la cible pour que Alert.B revienne a son actionneur.
    for name, vehicle_node in id_by_vehicle.items():
        origin = source_des.get(vehicle_node)
        if origin is None:
            continue
        gateway_des = sim.deploy_source("Alert", gateway, alert,
                                        deterministic_distribution(name="one-shot-%s" % name, time=1e9))
        msg = copy.copy(alert)
        msg.timestamp = sim.env.now
        msg.id = sim._Sim__getIDMessage()
        msg.original_DES_src = origin
        sim._Sim__send_message("Alert", msg, gateway_des, sim.SOURCE_METRIC)
        event["injected_messages"].append({"id": msg.id, "vehicle_node": vehicle_node})
    with open(event_path, "w", encoding="utf-8") as f:
        json.dump(event, f, indent=2)


def _write_accident_metrics(trace_path, out_dir, event_time_s, source_name):
    """Fait correspondre les traitements et receptions des messages accidentels."""
    import pandas as pd
    df = pd.read_csv(trace_path)
    with open(os.path.join(out_dir, "accident_event.json"), encoding="utf-8") as f:
        event = json.load(f)
    t_ms = event_time_s * 1000.0
    injected = {int(item["id"]): int(item["vehicle_node"]) for item in event["injected_messages"]}
    comp = df[(df.type == "COMP_M") & (df.app == "Alert") & (df.id.isin(injected))]
    sink = df[(df.type == "SINK_M") & (df.app == "Alert")]
    rows = []
    for _, c in comp.iterrows():
        target_node = injected[int(c.id)]
        hit = sink[(sink["TOPO.dst"] == target_node) &
                   ((sink.time_emit - c.time_out).abs() < 1e-5)]
        if hit.empty:
            continue
        s = hit.iloc[0]
        rows.append({"vehicle_node": target_node, "detected_s": event_time_s,
                     "sent_s": c.time_emit / 1000.0, "processed_s": c.time_out / 1000.0,
                     "received_s": s.time_reception / 1000.0,
                     "notification_delay_ms": s.time_reception - t_ms})
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(out_dir, "accident_delays.csv"), index=False)
    delays = out.notification_delay_ms if len(out) else pd.Series(dtype=float)
    pd.DataFrame([{"targets_received": len(out), "mean_notification_ms": delays.mean(),
                   "p95_notification_ms": delays.quantile(.95), "max_notification_ms": delays.max()}]
                 ).to_csv(os.path.join(out_dir, "accident_summary.csv"), index=False)
