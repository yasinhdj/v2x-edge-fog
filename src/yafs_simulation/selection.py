"""
Routage V2X pour YAFS.
 - Requete (xxx.A)  : vers le deploiement le PLUS PROCHE (nombre de sauts minimal),
                      repartition tournante entre les repliques a egalite.
 - Reponse (xxx.B)  : vers le vehicule d'origine, identifie par message.original_DES_src.
(MinimunPath du tutoriel garde le DERNIER deploiement : inutilisable avec 14 RSU.)
"""
import networkx as nx
from yafs.selection import Selection


class NearestSelection(Selection):

    def __init__(self):
        self.rr = {}          # compteurs de repartition tournante
        self.cache = {}       # (src, dst) -> chemin
        self.origin = {}      # (app, id du message) -> DES du capteur d'origine

    def _path(self, G, src, dst):
        key = (src, dst)
        if key not in self.cache:
            self.cache[key] = list(nx.shortest_path(G, source=src, target=dst))
        return self.cache[key]

    def get_path(self, sim, app_name, message, topology_src, alloc_DES,
                 alloc_module, traffic, from_des):
        G = sim.topology.G
        DES_dst = alloc_module[app_name][message.dst]

        # ---- reponse vers le vehicule d'origine ----
        if message.name.endswith(".B"):
            origin = message.original_DES_src
            if origin is None:
                # YAFS 3.x ne recopie pas original_DES_src dans la reponse ;
                # on retrouve l'origine grace a l'id du message (conserve par YAFS).
                origin = self.origin.pop((app_name, message.id), None)
            if origin is None:
                raise RuntimeError(
                    "message.original_DES_src est vide pour %s : le coeur de YAFS ne "
                    "propage pas l'origine. Envoyer a Claude le resultat de : "
                    "findstr /n /i original_DES_src src\\yafs\\core.py" % message.name)
            target_node = alloc_DES[origin]
            for des in DES_dst:
                if alloc_DES[des] == target_node:
                    return [self._path(G, topology_src, target_node)], [des]
            raise RuntimeError("Aucun actionneur sur le noeud %s" % target_node)

        # ---- requete vers le deploiement le plus proche ----
        if message.original_DES_src is not None:
            self.origin[(app_name, message.id)] = message.original_DES_src
        cands = []
        for des in DES_dst:
            node = alloc_DES[des]
            p = self._path(G, topology_src, node)
            cands.append((len(p), des, node, p))
        shortest = min(c[0] for c in cands)
        ties = sorted([c for c in cands if c[0] == shortest], key=lambda c: c[1])
        key = (message.dst, ties[0][2])
        k = self.rr.get(key, 0)
        self.rr[key] = (k + 1) % len(ties)
        _, des, _, path = ties[k % len(ties)]
        return [path], [des]
