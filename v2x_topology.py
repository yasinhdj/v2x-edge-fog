"""
Topologie V2X pour YAFS : Cloud - 2 Fog - 14 RSU (Edge) - N vehicules.
N'importe PAS yafs : retourne un dict JSON a donner a Topology().load(...).

UNITES (a garder partout) :
  temps = milliseconde (ms)
  BW    = Mo par ms : temps d'emission = octets / (BW * 1e6)   (deduit de votre CSV)
          ex. 100 Mbit/s = 12.5 Mo/s = 0.0125 Mo/ms
  PR    = delai de propagation (ms)
  IPT   = instructions par ms (1e6 = 1000 MIPS)
"""
import random

# ---------------- PARAMETRES (a ajuster ici) ----------------
NUM_RSU = 14
NUM_FOG = 2

IPT_EDGE  = 1.0e6     # 1000 MIPS  (comme la VM Edge d'EdgeCloudSim)
IPT_FOG   = 4.0e6     # 4000 MIPS  (comme la VM Fog)
IPT_CLOUD = 1.0e7     # 10000 MIPS (comme la VM Cloud)

BW_VEH_RSU  = 0.003375   # ~27 Mbit/s  (802.11p)
BW_RSU_FOG  = 0.125      # 1 Gbit/s
BW_FOG_CLOUD = 0.0125    # 100 Mbit/s

PR_VEH_RSU   = 1       # ms
PR_RSU_FOG   = 15      # ms  (delai Fog)
PR_FOG_CLOUD = 85      # ms  (Cloud = 15 + 85 = 100 ms depuis le RSU)

# ---------------- IDENTIFIANTS ----------------
CLOUD_ID = 0
FOG_IDS = list(range(1, 1 + NUM_FOG))                        # 1, 2
RSU_IDS = list(range(1 + NUM_FOG, 1 + NUM_FOG + NUM_RSU))    # 3 .. 16
FIRST_VEHICLE_ID = 1 + NUM_FOG + NUM_RSU                     # 17


def fog_of_rsu(rsu_index):
    """Fog 1 couvre les RSU 0..6, Fog 2 les RSU 7..13."""
    return FOG_IDS[0] if rsu_index < NUM_RSU // 2 else FOG_IDS[1]


def build_topology(num_vehicles, rsu_of_vehicle=None, seed=1):
    """
    rsu_of_vehicle : liste (longueur num_vehicles) d'indices de RSU 0..13.
                     Par defaut : tirage aleatoire. Plus tard : issu de SUMO.
    """
    rnd = random.Random(seed)
    if rsu_of_vehicle is None:
        rsu_of_vehicle = [rnd.randrange(NUM_RSU) for _ in range(num_vehicles)]

    topo = {"entity": [], "link": []}
    E, L = topo["entity"], topo["link"]

    E.append({"id": CLOUD_ID, "model": "cloud", "mytag": "cloud",
              "IPT": IPT_CLOUD, "RAM": 40000, "COST": 3, "WATT": 20.0})
    for f in FOG_IDS:
        E.append({"id": f, "model": "fog", "mytag": "fog", "IPT": IPT_FOG,
                  "RAM": 16000, "COST": 2, "WATT": 30.0})
        L.append({"s": CLOUD_ID, "d": f, "BW": BW_FOG_CLOUD, "PR": PR_FOG_CLOUD})
    for i, r in enumerate(RSU_IDS):
        E.append({"id": r, "model": "rsu", "mytag": "rsu", "IPT": IPT_EDGE,
                  "RAM": 4000, "COST": 3, "WATT": 40.0})
        L.append({"s": fog_of_rsu(i), "d": r, "BW": BW_RSU_FOG, "PR": PR_RSU_FOG})
    for v in range(num_vehicles):
        vid = FIRST_VEHICLE_ID + v
        E.append({"id": vid, "model": "vehicle", "mytag": "vehicle", "IPT": 100 * 10 ** 3,
                  "RAM": 1000, "COST": 0, "WATT": 10.0})
        L.append({"s": RSU_IDS[rsu_of_vehicle[v]], "d": vid,
                  "BW": BW_VEH_RSU, "PR": PR_VEH_RSU})
    return topo
