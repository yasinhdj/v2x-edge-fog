"""
Lit sim_trace.csv (colonnes : id,type,app,module,message,DES.src,DES.dst,TOPO.src,
TOPO.dst,module.src,service,time_in,time_out,time_emit,time_reception)
et calcule, par application : latence moyenne / p95, decomposition, taux dans l'echeance.
Latence de bout en bout = reception de la reponse (SINK_M) - emission de la requete (COMP_M).
"""
import pandas as pd

from common.config import load

_A = load("apps")
DEADLINE_MS = {name: a["deadline_ms"] for name, a in _A.items()}
PERIOD_MS = {name: a["period_ms"] for name, a in _A.items()}


def summarize(csv_path, num_vehicles, sim_time_ms):
    df = pd.read_csv(csv_path)
    comp = df[df["type"] == "COMP_M"].copy()
    sink = df[df["type"] == "SINK_M"].copy()
    # NB : l'id des reponses (SINK_M) vaut -1 dans YAFS ; on apparie donc par
    # (application, vehicule, instant) : la reponse est emise exactement quand
    # le service a fini (sink.time_emit == comp.time_out).
    comp["vehicle"] = comp["TOPO.src"]          # le capteur est sur le vehicule
    sink["vehicle"] = sink["TOPO.dst"]          # l'actionneur aussi
    comp["key"] = comp["time_out"].round(6)
    sink["key"] = sink["time_emit"].round(6)
    sink = sink.drop_duplicates(["app", "vehicle", "key"])
    m = comp.merge(sink, on=["app", "vehicle", "key"], suffixes=("_c", "_s"))
    if m.empty:
        print("[analyze] aucun couple requete/reponse. lignes=%d types=%s apps=%s" %
              (len(df), df["type"].value_counts().to_dict(), df["app"].value_counts().to_dict()))
    m["latency"] = m["time_reception_s"] - m["time_emit_c"]
    m["uplink"] = m["time_in_c"] - m["time_emit_c"]
    m["compute_queue"] = m["time_out_c"] - m["time_in_c"]
    m["downlink"] = m["time_reception_s"] - m["time_out_c"]
    rows = []
    for app, g in m.groupby("app"):
        expected = num_vehicles * int(sim_time_ms // PERIOD_MS.get(app, 1))
        ok = (g["latency"] <= DEADLINE_MS.get(app, float("inf"))).sum()
        rows.append({
            "app": app, "completed": len(g), "expected": expected,
            "mean_ms": g["latency"].mean(), "p95_ms": g["latency"].quantile(0.95),
            "uplink_ms": g["uplink"].mean(), "compute_queue_ms": g["compute_queue"].mean(),
            "downlink_ms": g["downlink"].mean(),
            "success_rate": min(1.0, ok / expected) if expected else float("nan"),
        })
    cols = ["app","completed","expected","mean_ms","p95_ms","uplink_ms","compute_queue_ms","downlink_ms","success_rate"]
    return pd.DataFrame(rows, columns=cols)


if __name__ == "__main__":
    import sys
    print(summarize(sys.argv[1], int(sys.argv[2]), float(sys.argv[3])).round(2).to_string())
