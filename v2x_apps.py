"""
Les 3 applications V2X pour YAFS (meme structure que main1.py).
Chaque vehicule execute les 3 applications ; chaque application est
  Sensor (vehicule) -> Service (Edge/Fog/Cloud selon le placement) -> Actuator (vehicule)
"""
from yafs.application import Application, Message, fractional_selectivity

# name : (instructions_service, octets_requete, octets_reponse, periode_ms)
APPS = {
    "Alert":   (5e6,    500,        200,       500),    # alerte collision
    "Traffic": (200e6,  20000,      5000,      2000),   # optimisation du trafic
    "HDMap":   (2000e6, 3_000_000,  2_000_000, 10000),  # analyse / cartes HD
}
DEADLINE_MS = {"Alert": 20, "Traffic": 500, "HDMap": 5000}   # pour les graphes


def create_application(name):
    instr, req_bytes, resp_bytes, _ = APPS[name]
    a = Application(name=name)
    a.set_modules([
        {name + "Sensor":   {"Type": Application.TYPE_SOURCE}},
        {name + "Service":  {"RAM": 10, "Type": Application.TYPE_MODULE}},
        {name + "Actuator": {"Type": Application.TYPE_SINK}},
    ])
    m_a = Message(name + ".A", name + "Sensor", name + "Service",
                  instructions=instr, bytes=req_bytes)
    m_b = Message(name + ".B", name + "Service", name + "Actuator",
                  instructions=1, bytes=resp_bytes)
    a.add_source_messages(m_a)
    a.add_service_module(name + "Service", m_a, m_b, fractional_selectivity, threshold=1.0)
    return a
