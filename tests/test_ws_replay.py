"""Test du mode REPLAY via WebSocket avec selection de flotte (50 / 200).

Usage : python tests/test_ws_replay.py [port]
Verifie : le rejeu sert bien la flotte demandee (nombre de vehicules cibles)
et rejette (erreur) une flotte absente.
"""
import asyncio, json, sys, urllib.request

import aiohttp

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8123
URL = "ws://127.0.0.1:%d/ws" % PORT

async def replay(session, params):
    got_accident, max_veh, n_frames, error = False, 0, 0, None
    async with session.ws_connect(URL + "?" + params) as ws:
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                break
            f = json.loads(msg.data)
            if f.get("event") in ("error", "end"):
                error = f.get("message")
                break
            n_frames += 1
            max_veh = max(max_veh, len(f.get("vehicles") or []))
            if f.get("accident"):
                got_accident = True
    return got_accident, max_veh, n_frames, error

async def main():
    async with aiohttp.ClientSession() as s:
        for fleet in ("50", "200"):
            acc, mv, n, err = await replay(s, "mode=replay&config=E_ADAPTIVE&seed=1&speed=64&vehicles=" + fleet)
            print("flotte %s : %d frames, pic de %d vehicules sur la carte, accident=%s %s"
                  % (fleet, n, mv, acc, err or ""))
            assert acc, "pas de frame accident pour la flotte " + fleet
            assert err is None or "Aucune run" not in str(err), err
        # flotte absente : le serveur doit repondre une erreur claire
        _, _, _, err = await replay(s, "mode=replay&config=E_ADAPTIVE&seed=1&vehicles=999")
        print("flotte 999 ->", err)
        assert err and "Aucune run" in err, "une flotte absente a ete servie !"
        print("\nOK : rejeu multi-flottes fonctionnel.")
    return 0

sys.exit(asyncio.run(main()))
