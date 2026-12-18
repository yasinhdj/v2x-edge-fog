"""Verifie le rattachement mobile et le journal des handovers."""
import csv
import os
import tempfile

from integration.live_sync import HandoverTracker
from yafs_simulation.selection import NearestSelection
from yafs_simulation.topology import FIRST_VEHICLE_ID, RSU_IDS


class FakeVehicleAPI:
    def __init__(self):
        self.roads = {"v0": "e1"}

    def getIDList(self):
        return list(self.roads)

    def getRoadID(self, vehicle):
        return self.roads[vehicle]

    def getPosition(self, vehicle):
        return (0, 0) if self.roads[vehicle] == "e1" else (10, 0)


class FakeTraCI:
    def __init__(self):
        self.vehicle = FakeVehicleAPI()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "handovers.csv")
        selector = NearestSelection()
        tracker = HandoverTracker(selector, 1, path, rsu_positions=[(0, 0), (10, 0)])
        traci = FakeTraCI()

        initial = tracker.update(traci, 0.5)
        assert initial == [(FIRST_VEHICLE_ID, None, RSU_IDS[0])]
        assert tracker.handovers == 0
        assert selector.vehicle_rsu[FIRST_VEHICLE_ID] == RSU_IDS[0]

        traci.vehicle.roads["v0"] = "e2"
        moved = tracker.update(traci, 1.0)
        assert moved == [(FIRST_VEHICLE_ID, RSU_IDS[0], RSU_IDS[1])]
        assert tracker.handovers == 1

        with open(path, newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 2
        assert int(rows[-1]["handovers_total"]) == 1
        assert int(rows[-1]["old_rsu"]) == RSU_IDS[0]
        assert int(rows[-1]["new_rsu"]) == RSU_IDS[1]
    print("OK : handover initial et changement journalises")


if __name__ == "__main__":
    main()
