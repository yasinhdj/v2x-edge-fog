"""
Placement des modules de service selon la configuration A, B, C ou D.
Meme principe que CloudPlacement (simplePlacement.py) mais sur la couche choisie.
"""
from yafs.placement import Placement

from v2x_configs import CONFIGS   # noqa: F401  (reexporte pour run_experiments)


class TierPlacement(Placement):
    """Deploie les modules du service sur TOUS les noeuds d'une couche."""

    def set_tier(self, tier):
        self.tier = tier

    def initial_allocation(self, sim, app_name):
        ids = sim.topology.find_IDs({"mytag": self.tier})
        app = sim.apps[app_name]
        for module in app.services:
            if module in self.scaleServices:
                for rep in range(0, self.scaleServices[module]):
                    sim.deploy_module(app_name, module, app.services[module], ids)
