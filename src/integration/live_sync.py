"""Lecture de mobilite TraCI et production du journal des changements de RSU."""
import csv
import math
import os

from yafs_simulation.topology import FIRST_VEHICLE_ID, RSU_IDS


class HandoverTracker:
    """Convertit les routes SUMO en affectations de noeuds YAFS et journalise les handovers."""

    def __init__(self, selector, num_vehicles, csv_path, rsu_positions=None):
        self.selector = selector
        self.num_vehicles = num_vehicles
        self.csv_path = csv_path
        self.current = {}
        self.rsu_positions = rsu_positions
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["t_s", "vehicle", "old_rsu", "new_rsu", "handovers_total"])

    def update(self, traci, time_s):
        if self.rsu_positions is None:
            from mobility import sumo_network
            n = sumo_network.CITY_N
            corners = {}
            for i in range(n):
                for j in range(n):
                    if (i, j) == sumo_network.CITY_CENTER:
                        points = [traci.junction.getPosition("c%d" % k)
                                  for k in range(sumo_network.RING_NODES)]
                        corners[(i, j)] = (sum(p[0] for p in points) / len(points),
                                           sum(p[1] for p in points) / len(points))
                    else:
                        corners[(i, j)] = tuple(traci.junction.getPosition("g%d_%d" % (i, j)))
            skip = {(0, 0), (n - 2, n - 2)}
            self.rsu_positions = []
            for i in range(n - 1):
                for j in range(n - 1):
                    if (i, j) not in skip:
                        x0, y0 = corners[(i, j)]
                        x1, y1 = corners[(i + 1, j + 1)]
                        self.rsu_positions.append(((x0 + x1) / 2, (y0 + y1) / 2))
        assignments = {}
        for name in traci.vehicle.getIDList():
            if not name.startswith("v") or not name[1:].isdigit():
                continue
            idx = int(name[1:])
            if idx >= self.num_vehicles:
                continue
            x, y = traci.vehicle.getPosition(name)
            zone = min(range(len(self.rsu_positions)),
                       key=lambda i: math.hypot(x - self.rsu_positions[i][0], y - self.rsu_positions[i][1]))
            assignments[FIRST_VEHICLE_ID + idx] = RSU_IDS[zone]
        changes = self.selector.update_vehicle_rsu_batch(assignments)
        # Le premier rattachement est une initialisation, pas un handover.
        total = getattr(self, "handovers", 0) + sum(old is not None for _, old, _ in changes)
        self.handovers = total
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            for vehicle, old, new in changes:
                writer.writerow([time_s, vehicle, "" if old is None else old, new, total])
        self.current.update(assignments)
        return changes
