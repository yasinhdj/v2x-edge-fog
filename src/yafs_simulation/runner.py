"""Lance UNE simulation YAFS : une architecture (A-E), un nombre de vehicules, une graine.

Nouveautes v2 :
 - architecture E_ADAPTIVE : placement multi-couches + routage AdaptiveSelection ;
 - accident PHYSIQUE dans SUMO : le vehicule percute freine et s'arrete vraiment
   (les suiveurs reagissent via le modele de suivi), pendant que l'alerte V2X
   est diffusee dans YAFS ;
 - enregistrement des positions SUMO pas a pas (positions.csv) et des
   rattachements RSU, pour rejouer la run dans le tableau de bord ;
 - observer optionnel : hooks pour la diffusion temps reel (backend FastAPI).
"""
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
from yafs_simulation.placement import TierPlacement, MultiTierPlacement, CONFIGS
from yafs_simulation.selection import NearestSelection, AdaptiveSelection
from yafs_simulation.network import V2XSim


class RunObserver:
    """Hooks optionnels utilises par le backend temps reel (mode live)."""

    def on_step(self, t_s, vehicles, attachments, handovers=None):
        """Appele a chaque pas SUMO : vehicles = [(nom, x, y, vitesse_mps)],
        attachments = {noeud_vehicule: noeud_rsu}, handovers = [(noeud, ancien_rsu, nouveau_rsu)]."""

    def on_accident(self, event):
        """Appele au declenchement de l'accident (event = dict de accident_event.json)."""

    def on_broadcast(self, t_s, cycle, new_messages):
        """Appele apres chaque RE-diffusion periodique de l'alerte (cycle 0 =
        rafale de l'accident, exclu). new_messages = {id_message_yafs:
        noeud_vehicule_cible} pour les vehicules entres dans la zone depuis la
        diffusion precedente."""

    def on_done(self, out_dir):
        """Appele a la fin de la run ; out_dir contient toutes les sorties CSV/JSON."""


def _tiers_of(config, app):
    """Couches autorisees pour une application : liste (E) ou singleton (A-D)."""
    value = CONFIGS[config][app]
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _is_adaptive(config):
    """Vrai si la configuration utilise un placement multi-couches (E)."""
    return any(isinstance(v, (list, tuple)) for v in CONFIGS[config].values())


def run_one(config, num_vehicles, sim_time, out_dir, seed=1, rsu_of_vehicle=None,
            sync="snapshot", step_s=0.5, accident=None, observer=None, route_seed=None,
            realtime=False):
    """Retourne le chemin du sim_trace.csv produit dans out_dir.

    realtime=True (mode live du tableau de bord) : la boucle SUMO est cadencee
    sur l'horloge murale (1 s simulee = 1 s reelle) pour une demonstration en
    temps reel ; sinon la co-simulation tourne a la vitesse machine (campagnes).
    """
    random.seed(seed)
    np.random.seed(seed)
    os.makedirs(out_dir, exist_ok=True)

    quiet = io.StringIO()          # masque le long tableau de deploiement de YAFS
    with contextlib.redirect_stdout(quiet):
        return _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle,
                    sync, step_s, accident, observer, route_seed, realtime)


def _run(config, num_vehicles, sim_time, out_dir, seed, rsu_of_vehicle, sync="snapshot",
         step_s=0.5, accident=None, observer=None, route_seed=None, realtime=False):
    t = Topology()
    t.load(build_topology(num_vehicles, rsu_of_vehicle=rsu_of_vehicle, seed=seed))
    s = V2XSim(t, default_results_path=os.path.join(out_dir, "sim_trace"))

    adaptive = _is_adaptive(config)
    selector = AdaptiveSelection() if adaptive else NearestSelection()

    for name, (_, _, _, period) in APPS.items():
        app = create_application(name)
        tiers = _tiers_of(config, name)
        if adaptive:
            placement = MultiTierPlacement("place" + name)
            placement.set_tiers(tiers)
            placement.scaleService({name + "Service": REPLICAS[tiers[0]]})   # compte reel : REPLICAS[tier] par couche
        else:
            placement = TierPlacement("place" + name)
            placement.set_tier(tiers[0])
            placement.scaleService({name + "Service": REPLICAS[tiers[0]]})

        pop = Statical("pop" + name)
        pop.set_sink_control({"model": "vehicle", "number": 1,
                              "module": app.get_sink_modules()})
        dist = exponential_distribution(name="Exp" + name, lambd=period, seed=seed)
        pop.set_src_control({"model": "vehicle", "number": 1,
                             "message": app.get_message(name + ".A"),
                             "distribution": dist})
        s.deploy_app2(app, placement, pop, selector)

    if sync == "live":
        _run_live(s, sim_time, num_vehicles, selector, out_dir, step_s, accident,
                  observer, route_seed, adaptive, realtime)
    else:
        s.run(sim_time, show_progress_monitor=False)
    return os.path.join(out_dir, "sim_trace.csv")


# --------------------------------------------------------------------------
#                              MODE LIVE (SUMO)
# --------------------------------------------------------------------------
def _run_live(sim, sim_time_ms, num_vehicles, selector, out_dir, step_s, accident=None,
              observer=None, route_seed=None, adaptive=False, realtime=False):  # noqa: C901
    """Boucle maitre SUMO, avec avance incrementale de l'horloge SimPy YAFS."""
    import time
    from mobility import sumo_network
    from mobility.traci_utils import import_traci
    from integration.live_sync import HandoverTracker

    if step_s <= 0:
        raise ValueError("step_s doit etre strictement positif")
    traci = import_traci()
    cfg = sumo_network.ensure_setup(num_vehicles, spread=40.0, scenario="city",
                                    route_seed=route_seed)
    sumo_bin = sumo_network.find_sumo_tool("sumo")
    traci.start([sumo_bin, "-c", cfg, "--step-length", str(step_s), "--no-step-log", "true",
                 "--duration-log.disable", "true"])
    tracker = HandoverTracker(selector, num_vehicles, os.path.join(out_dir, "handovers.csv"))
    positions_path = os.path.join(out_dir, "positions.csv")
    positions_f = open(positions_path, "w", newline="", encoding="utf-8")
    positions = csv.writer(positions_f)
    positions.writerow(["t_s", "vehicle", "x", "y", "speed_mps", "rsu"])
    crashed = set()

    def _snapshot():
        """Positions courantes de tous les vehicules v<N> : [(nom, x, y, vitesse)]."""
        rows = []
        for name in traci.vehicle.getIDList():
            if not name.startswith("v") or not name[1:].isdigit():
                continue
            if int(name[1:]) >= num_vehicles:
                continue
            x, y = traci.vehicle.getPosition(name)
            rows.append((name, x, y, traci.vehicle.getSpeed(name)))
        return rows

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
        accident_injected = False
        broadcaster = None                 # diffusion periodique de l'alerte (voir _AccidentBroadcast)
        next_broadcast_s = None            # instant de la prochaine re-diffusion
        wall_t0 = time.perf_counter()      # cadencement temps reel du tableau de bord
        while traci.simulation.getTime() + 1e-9 < target_s and traci.simulation.getMinExpectedNumber() > 0:
            next_s = min(target_s, traci.simulation.getTime() + step_s)
            traci.simulationStep(next_s)
            changes = tracker.update(traci, traci.simulation.getTime())
            now_s = traci.simulation.getTime()

            # 1) accident PHYSIQUE : le vehicule percute freine et s'arrete vraiment
            #    (source réelle : v12 peut ne pas être encore inséré à cet instant)
            if accident and not accident_injected and now_s + 1e-9 >= accident["time_s"]:
                source = _pick_source(traci, accident["source"], num_vehicles)
                accident["source"] = source
                _crash_vehicle(traci, source)
                crashed.add(source)

            # le vehicule accidente reste immobile (setSpeed ne vaut qu'un pas)
            for name in list(crashed):
                try:
                    traci.vehicle.setSpeed(name, 0)
                    traci.vehicle.setColor(name, (255, 0, 0, 255))
                except traci.TraCIException:
                    crashed.discard(name)

            # 2) journal des positions + diffusion temps reel
            snapshot = _snapshot()
            for name, x, y, speed in snapshot:
                positions.writerow([now_s, name, x, y, round(speed, 3),
                                    tracker.current.get(_vehicle_node(name), "")])
            positions_f.flush()
            if observer is not None:
                # seuls les vrais handovers (rattachement initial exclu) sont diffusés
                observer.on_step(now_s, snapshot, dict(tracker.current),
                                 [(v, o, n) for v, o, n in changes if o is not None])

            # 3) avance de l'horloge YAFS jusqu'au pas SUMO courant
            target_ms = min(sim_time_ms, now_s * 1000.0)
            if target_ms > sim.env.now:
                sim.env.run(until=target_ms)

            # 4) alerte V2X : rafale a l'accident (cycle 0) puis diffusion
            #    PERIODIQUE toutes les broadcast_period_s (3 s) — chaque vehicule
            #    ne recoit le message QU'UNE SEULE FOIS, y compris ceux qui se
            #    trouvaient initialement hors du cercle et y entrent apres l'accident
            if accident and crashed:
                if not accident_injected:
                    broadcaster = _AccidentBroadcast(sim, traci, tracker, accident,
                                                     out_dir, crashed)
                    broadcaster.inject(sim, traci, now_s)
                    accident_injected = True
                    next_broadcast_s = now_s + broadcaster.period_s
                    if observer is not None:
                        with open(os.path.join(out_dir, "accident_event.json"), encoding="utf-8") as f:
                            observer.on_accident(json.load(f))
                elif next_broadcast_s is not None and now_s + 1e-9 >= next_broadcast_s:
                    new_messages, _ = broadcaster.inject(sim, traci, now_s)
                    next_broadcast_s = now_s + broadcaster.period_s
                    if observer is not None and new_messages:
                        observer.on_broadcast(now_s, len(broadcaster.broadcasts) - 1, new_messages)

            sim.metrics.flush()      # permet au backend de lire la trace en direct

            # cadencement temps reel : 1 s simulee = 1 s reelle (demo tableau de bord)
            if realtime:
                lag = wall_t0 + now_s - time.perf_counter()
                if lag > 0:
                    time.sleep(lag)

        if sim.env.now < sim_time_ms:
            sim.env.run(until=sim_time_ms)
        sim.metrics.close()
        positions_f.close()
        if accident and not accident_injected:
            raise RuntimeError("Instant accident non atteint dans la simulation SUMO")
        if accident:
            _write_accident_metrics(os.path.join(out_dir, "sim_trace.csv"), out_dir,
                                    accident["time_s"], _normalize_source(accident["source"]))
        if observer is not None:
            observer.on_done(out_dir)
    finally:
        if not positions_f.closed:
            positions_f.close()
        traci.close()


def _vehicle_node(sumo_name):
    from yafs_simulation.topology import FIRST_VEHICLE_ID
    return FIRST_VEHICLE_ID + int(sumo_name[1:])


def _first_vehicle_id():
    from yafs_simulation.topology import FIRST_VEHICLE_ID
    return FIRST_VEHICLE_ID


def _normalize_source(source_name):
    """accepte 'v12' et 'Car_12'"""
    if source_name.startswith("Car_") and source_name[4:].isdigit():
        return "v" + source_name[4:]
    return source_name


def _pick_source(traci, source_name, num_vehicles):
    """Le véhicule demandé s'il est déjà sur la route, sinon le véhicule présent
    le plus proche de l'indice demandé (l'insertion progressive de SUMO peut rendre
    'v12' absent si l'accident est déclenché très tôt)."""
    source_name = _normalize_source(source_name)
    ids = [v for v in traci.vehicle.getIDList()
           if v.startswith("v") and v[1:].isdigit() and int(v[1:]) < num_vehicles]
    if source_name in ids:
        return source_name
    if not ids:
        raise ValueError("Aucun véhicule sur la route à cet instant")
    try:
        want = int(source_name[1:])
    except ValueError:
        want = 0
    return min(ids, key=lambda v: abs(int(v[1:]) - want))


def _crash_vehicle(traci, source_name):
    """Accident PHYSIQUE : freinage brutal jusqu'a l'arret, vehicule fige sur sa voie."""
    traci.vehicle.setSpeed(source_name, 0)           # consigne nulle -> deceleration maximale
    traci.vehicle.setLaneChangeMode(source_name, 0)   # reste sur sa voie (bloque la circulation)
    traci.vehicle.setColor(source_name, (255, 0, 0, 255))


class _AccidentBroadcast:
    """Diffusion PERIODIQUE de l'alerte d'accident depuis la RSU passerelle.

    Cycle 0 (instant de l'accident) : tous les vehicules presents dans le rayon
    de notification (300 m) recoivent l'alerte. Ensuite, l'alerte est RE-DIFFUSEE
    toutes les `broadcast_period_s` (3 s par defaut) : seuls les vehicules pas
    encore alertes et presents dans la zone a cet instant recoivent un message —
    en pratique les vehicules qui se trouvaient initialement a l'exterieur du
    cercle et qui s'en rapprochent / y entrent apres l'accident.

    Chaque vehicule ne recoit le message QU'UNE SEULE FOIS (deduplication par
    noeud YAFS), meme s'il reste dans la zone plusieurs cycles.

    Etats ecrits dans out_dir :
      accident_event.json    historique complet (broadcasts, cibles, messages)
      accident_targets.csv   une ligne par vehicule alerte (cycle, distances)
    """

    def __init__(self, sim, traci, tracker, accident, out_dir, crashed=None):
        from yafs_simulation.topology import FIRST_VEHICLE_ID, RSU_IDS

        self.FIRST_VEHICLE_ID = FIRST_VEHICLE_ID
        self.sim = sim
        self.tracker = tracker
        self.out_dir = out_dir
        self.period_s = float(accident.get("broadcast_period_s", 3.0))
        self.radius = float(accident["radius_m"])
        self.source_name = _normalize_source(accident["source"])
        if self.source_name not in traci.vehicle.getIDList():
            raise ValueError("Vehicule source %s absent a t=%.2f s"
                             % (self.source_name, accident["time_s"]))
        self.x, self.y = traci.vehicle.getPosition(self.source_name)
        zone = min(range(len(tracker.rsu_positions)), key=lambda i: math.hypot(
            self.x - tracker.rsu_positions[i][0], self.y - tracker.rsu_positions[i][1]))
        self.gateway = RSU_IDS[zone]
        self.crashed = sorted(crashed or [])
        self.timestamp_s = traci.simulation.getTime()
        self.alert = sim.apps["Alert"].get_message("Alert.A")
        # DES source de l'application Alert de chaque vehicule (retour Alert.B)
        self.source_des = {sim.alloc_DES[d]: d for d, src in sim.alloc_source.items()
                           if src.get("app") == "Alert"}
        # distance de chaque vehicule present a l'instant de l'accident : permet
        # de distinguer les cibles initiales des entrants tardifs dans la zone
        self.dist_at_accident = {}
        for vehicle in traci.vehicle.getIDList():
            vx, vy = traci.vehicle.getPosition(vehicle)
            self.dist_at_accident[vehicle] = math.hypot(vx - self.x, vy - self.y)
        self.notified = {}       # noeud YAFS -> infos d'alerte (une entree par vehicule, jamais retiree)
        self.broadcasts = []     # [{cycle, t_s, zone_vehicles, new_targets, messages}]
        self.injected = []       # [{id, vehicle_node}] (accumule — cle accident_event.json historique)

    # ----------------------------------------------------------------
    def inject(self, sim, traci, t_s):
        """Diffuse l'alerte aux vehicules de la zone pas encore notifies.

        Retourne ({id_message: noeud_vehicule}, nb_vehicules_dans_la_zone)."""
        ids = list(traci.vehicle.getIDList())
        zone = {}
        for vehicle in ids:
            vx, vy = traci.vehicle.getPosition(vehicle)
            distance = math.hypot(vx - self.x, vy - self.y)
            if distance <= self.radius:
                zone[vehicle] = (vx, vy, distance)
        id_by_vehicle = {v: self.FIRST_VEHICLE_ID + int(v[1:]) for v in zone
                         if v.startswith("v") and v[1:].isdigit()}
        cycle = len(self.broadcasts)
        new_messages = {}
        # Un DES source temporaire sur la passerelle emet chaque alerte ;
        # original_DES_src pointe vers le capteur de la cible pour que Alert.B
        # revienne a son actionneur.
        for name, vehicle_node in id_by_vehicle.items():
            if vehicle_node in self.notified:
                continue                      # deja alerte : message unique par vehicule
            origin = self.source_des.get(vehicle_node)
            if origin is None:
                continue
            gateway_des = sim.deploy_source(
                "Alert", self.gateway, self.alert,
                deterministic_distribution(name="one-shot-%s" % name, time=1e9))
            msg = copy.copy(self.alert)
            msg.timestamp = sim.env.now
            msg.id = sim._Sim__getIDMessage()
            msg.original_DES_src = origin
            sim._Sim__send_message("Alert", msg, gateway_des, sim.SOURCE_METRIC)
            new_messages[msg.id] = vehicle_node
            vx, vy, distance = zone[name]
            self.notified[vehicle_node] = {
                "vehicle": name, "cycle": cycle, "t_s": t_s,
                "x": vx, "y": vy, "distance_m": distance,
                "distance_at_accident_m": self.dist_at_accident.get(name)}
        if new_messages:
            self.injected.extend({"id": mid, "vehicle_node": node}
                                 for mid, node in new_messages.items())
        self.broadcasts.append({
            "cycle": cycle, "t_s": round(t_s, 3), "zone_vehicles": len(zone),
            "new_targets": sorted(self.notified[n]["vehicle"] for n in new_messages.values()),
            "messages": [{"id": mid, "vehicle_node": node}
                         for mid, node in new_messages.items()]})
        self._write_files()
        return new_messages, len(zone)

    # ----------------------------------------------------------------
    def late_entries(self):
        """Noms des vehicules alertes APRES la rafale initiale (entrants tardifs)."""
        return sorted(info["vehicle"] for info in self.notified.values()
                      if info["cycle"] > 0)

    def _write_files(self):
        event = {"event_id": "accident-%s-%d" % (self.source_name, int(self.timestamp_s * 1000)),
                 "source_vehicle": self.source_name, "position_x": self.x,
                 "position_y": self.y, "timestamp_s": self.timestamp_s,
                 "gateway_rsu": self.gateway, "radius_m": self.radius,
                 "broadcast_period_s": self.period_s,
                 "target_count": len(self.notified),
                 "initial_zone_targets": len(self.broadcasts[0]["new_targets"]) if self.broadcasts else 0,
                 "late_entries": self.late_entries(),
                 "physical": True, "crashed_vehicles": self.crashed,
                 "broadcasts": self.broadcasts,
                 "injected_messages": self.injected}
        with open(os.path.join(self.out_dir, "accident_event.json"), "w", encoding="utf-8") as f:
            json.dump(event, f, indent=2)
        with open(os.path.join(self.out_dir, "accident_targets.csv"), "w",
                  newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["vehicle", "x", "y", "distance_m", "detected_s", "cycle",
                             "distance_at_accident_m"])
            for info in sorted(self.notified.values(), key=lambda r: r["vehicle"]):
                daa = info["distance_at_accident_m"]
                writer.writerow([info["vehicle"], info["x"], info["y"],
                                 info["distance_m"], info["t_s"], info["cycle"],
                                 "" if daa is None else round(daa, 3)])


ACCIDENT_DELAY_COLUMNS = ["vehicle_node", "vehicle", "detected_s", "sent_s", "processed_s",
                          "received_s", "notification_delay_ms", "reference_s", "cycle",
                          "entry_to_alert_ms"]


def _zone_entry_instants(event, positions_path, only=None):
    """Instant de REFERENCE du delai de notification pour chaque vehicule alerte.

    Definition du delai de notification (duree entre le moment ou le vehicule
    devient destinataire potentiel de l'alerte et la reception du message) :
      - vehicule present dans le rayon de notification a l'instant de
        l'accident (cycle 0) -> reference = instant de l'ACCIDENT ;
      - vehicule initialement a l'exterieur du cercle entre APRES l'accident
        -> reference = instant d'ENTREE dans le cercle : premier pas de
        simulation (positions.csv) ou la distance au point d'impact passe sous
        le rayon, affine par interpolation lineaire entre les deux pas qui
        encadrent le franchissement.

    `only` restreint le calcul aux vehicules nommes (les entrants tardifs) ;
    retourne {nom_sumo ("v12") : instant_s}. Les vehicules absents de
    positions.csv ne figurent pas dans le dict — l'appelant retombe alors sur
    l'instant de detection a la diffusion.
    """
    t_acc = float(event["timestamp_s"])
    ax, ay = float(event["position_x"]), float(event["position_y"])
    radius = float(event["radius_m"])
    ref = {}
    first_vehicle = _first_vehicle_id()
    broadcasts = event.get("broadcasts", [])
    if broadcasts:                       # cycle 0 : vehicules dans le cercle a l'accident
        for m in broadcasts[0].get("messages", []):
            ref["v%d" % (int(m["vehicle_node"]) - first_vehicle)] = t_acc
    if not os.path.isfile(positions_path):
        return ref
    import pandas as pd
    pos = pd.read_csv(positions_path, usecols=["t_s", "vehicle", "x", "y"])
    if pos.empty:
        return ref
    if only is not None:                 # seuls les entrants tardifs ont besoin des positions
        pos = pos[pos["vehicle"].isin(only)]
        if pos.empty:
            return ref
    pos = pos.assign(_d=np.hypot(pos["x"].to_numpy() - ax, pos["y"].to_numpy() - ay))
    pos = pos.sort_values(["vehicle", "t_s"], kind="mergesort")
    eps = 1e-6
    for name, g in pos.groupby("vehicle", sort=False):
        if name in ref:
            continue                     # deja reference a l'instant de l'accident
        gg = g[g["t_s"] >= t_acc - 1e-9]
        if gg.empty:
            continue
        ts = gg["t_s"].to_numpy()
        ds = gg["_d"].to_numpy()
        inside = np.nonzero(ds <= radius + eps)[0]
        if len(inside) == 0:
            continue
        i = int(inside[0])
        if i == 0:
            ref[name] = float(ts[0])     # deja dans la zone au premier pas connu
            continue
        t0, t1, d0, d1 = float(ts[i - 1]), float(ts[i]), float(ds[i - 1]), float(ds[i])
        if d0 - d1 > eps and t1 > t0:    # franchissement interpole entre les deux pas
            ref[name] = min(max(t0 + (t1 - t0) * (d0 - radius) / (d0 - d1), t0), t1)
        else:
            ref[name] = t1
    return ref


def _apply_reference_instants(delays_df, event, out_dir):
    """Ajoute `reference_s` et recalcule `notification_delay_ms` (definition
    « entree dans la zone ») sur un tableau de delais accident (colonnes
    vehicle, received_s, detected_s et, si presente, cycle)."""
    import pandas as pd
    if delays_df.empty:
        delays_df["reference_s"] = pd.Series(dtype=float)
        delays_df["notification_delay_ms"] = pd.Series(dtype=float)
        return
    if "cycle" in delays_df.columns:
        late_names = set(delays_df.loc[delays_df["cycle"] > 0, "vehicle"])
    else:                                # anciens formats : detected_s = instant de l'accident au cycle 0
        t_acc = float(event["timestamp_s"])
        late_names = set(delays_df.loc[delays_df["detected_s"] > t_acc + 1e-9, "vehicle"])
    ref = _zone_entry_instants(event, os.path.join(out_dir, "positions.csv"), only=late_names)
    reference = [ref.get(v, d) for v, d in zip(delays_df["vehicle"], delays_df["detected_s"])]
    delays_df["reference_s"] = [round(float(r), 6) for r in reference]
    delays_df["notification_delay_ms"] = \
        (delays_df["received_s"] - delays_df["reference_s"]) * 1000.0


def _finalize_accident_metrics(delays_df, event, out_dir):
    """Ecrit accident_delays.csv (ordre de colonnes canonique) et
    accident_summary.csv (moyenne / P95 / max des delais de notification)."""
    import pandas as pd
    delays_df.to_csv(os.path.join(out_dir, "accident_delays.csv"), index=False,
                     columns=ACCIDENT_DELAY_COLUMNS)
    delays = delays_df.notification_delay_ms if len(delays_df) else pd.Series(dtype=float)
    broadcasts = event.get("broadcasts", [])
    initial_zone = broadcasts[0]["new_targets"] if broadcasts else []
    pd.DataFrame([{"targets_received": len(delays_df),
                   "mean_notification_ms": delays.mean(),
                   "p95_notification_ms": delays.quantile(.95),
                   "max_notification_ms": delays.max(),
                   "initial_zone_targets": len(initial_zone),
                   "late_entries": len(event.get("late_entries", [])),
                   "broadcast_cycles": sum(1 for b in broadcasts if b["new_targets"])}]
                 ).to_csv(os.path.join(out_dir, "accident_summary.csv"), index=False)


def _write_accident_metrics(trace_path, out_dir, event_time_s, source_name):
    """Fait correspondre les traitements et receptions des messages accidentels.

    notification_delay_ms : reception de l'alerte - instant de REFERENCE, ou la
      reference est l'INSTANT D'ENTREE du vehicule dans le cercle de
      notification (300 m) — premier pas ou il figure dans le rayon, lu dans
      positions.csv ; pour les vehicules deja dans le cercle a l'instant de
      l'accident, la reference est l'instant de l'ACCIDENT lui-meme (voir
      _zone_entry_instants). Le delai mesure ainsi le temps reel de prevention
      a partir du moment ou le vehicule devient destinataire potentiel de
      l'alerte, sans penaliser les entrants tardifs du temps passe hors de la
      zone.
    reference_s           : instant de reference effectivement utilise (accident
      ou entree dans le cercle), pour la tracabilite.
    entry_to_alert_ms     : detection a la diffusion (cycle) -> reception.
    """
    import pandas as pd
    df = pd.read_csv(trace_path)
    with open(os.path.join(out_dir, "accident_event.json"), encoding="utf-8") as f:
        event = json.load(f)
    injected = {int(item["id"]): int(item["vehicle_node"]) for item in event["injected_messages"]}
    # meta par message injecte : (cycle de diffusion, instant de detection)
    msg_meta = {}
    for b in event.get("broadcasts", []):
        for m in b.get("messages", []):
            msg_meta[int(m["id"])] = (b["cycle"], b["t_s"])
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
        # infos de la diffusion qui a alerte ce vehicule (cycle, instant de detection)
        cycle, detected_s = msg_meta.get(int(c.id), (0, event_time_s))
        received_s = s.time_reception / 1000.0
        rows.append({"vehicle_node": target_node,
                     "vehicle": "v%d" % (target_node - _first_vehicle_id()),
                     "detected_s": detected_s,
                     "sent_s": c.time_emit / 1000.0, "processed_s": c.time_out / 1000.0,
                     "received_s": received_s,
                     "cycle": cycle,
                     "entry_to_alert_ms": (received_s - detected_s) * 1000.0})
    out = pd.DataFrame(rows)
    _apply_reference_instants(out, event, out_dir)
    _finalize_accident_metrics(out, event, out_dir)


def recompute_notification_delay(out_dir):
    """Recalcule les delais d'une run accident EXISTANTE avec la definition
    « entree dans la zone » (experiments/recompute_notification_delay.py) :
    relit accident_event.json + accident_delays.csv + positions.csv, remplace
    notification_delay_ms / reference_s et reecrit accident_summary.csv.
    Retourne le tableau des delais recalcules."""
    import pandas as pd
    with open(os.path.join(out_dir, "accident_event.json"), encoding="utf-8") as f:
        event = json.load(f)
    delays = pd.read_csv(os.path.join(out_dir, "accident_delays.csv"))
    _apply_reference_instants(delays, event, out_dir)
    _finalize_accident_metrics(delays, event, out_dir)
    return delays
