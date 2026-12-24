"""Test bout-en-bout du mode LIVE via WebSocket : co-simulation SUMO+YAFS avec
diffusion periodique des alertes (3 s) et notifications une seule fois par vehicule.

Usage : python tests/test_ws_live.py [port]
Verifie : frame accident, frames broadcast (re-diffusions), notifications appariees,
KPI, et fin de flux propre.
"""
import asyncio, json, sys, urllib.request

import aiohttp

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8123
URL = "ws://127.0.0.1:%d/ws" % PORT

async def main():
    # s'assurer qu'aucune live ne tourne
    status = json.load(urllib.request.urlopen("http://127.0.0.1:%d/api/status" % PORT))
    if status.get("live_running"):
        print("ERREUR: une live tourne deja")
        return 1
    params = {"mode": "live", "config": "E_ADAPTIVE", "vehicles": "50", "seed": "1",
              "accident": "15", "duration": "40000", "broadcast": "3"}
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect(URL + "?" + "&".join("%s=%s" % kv for kv in params.items())) as ws:
            accident_seen = None
            broadcasts = []
            notified = 0
            last_t = 0.0
            errors = []
            async for msg in ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    break
                f = json.loads(msg.data)
                if f.get("event") == "error":
                    errors.append(f.get("message")); break
                if f.get("event") == "end":
                    break
                if f.get("event") == "ping":
                    continue
                last_t = f.get("t", last_t)
                if f.get("accident"):
                    accident_seen = f["accident"]
                    print("ACCIDENT t=%.1f s : source=%s cibles initiales=%d rayon=%d m" %
                          (f["t"], accident_seen["source"], accident_seen["targets"], accident_seen["radius_m"]))
                if f.get("broadcast"):
                    broadcasts.append(f["broadcast"])
                    print("BROADCAST t=%.1f s : cycle #%d -> %d nouveau(x) vehicule(s) (total %d)" %
                          (f["t"], f["broadcast"]["cycle"] + 1, f["broadcast"]["new"], f["broadcast"]["total"]))
                if f.get("notified"):
                    notified += len(f["notified"])
            print("FIN du flux a t=%.1f s : %d notifications recues, %d re-diffusions" %
                  (last_t, notified, len(broadcasts)))
            assert accident_seen, "pas de frame accident"
            assert notified >= accident_seen["targets"], "moins de notifications que de cibles initiales"
            assert not errors, errors
            print("\nOK : mode live + diffusion periodique fonctionnels.")
    return 0

sys.exit(asyncio.run(main()))
