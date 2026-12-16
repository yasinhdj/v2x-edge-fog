"""Les 4 configurations (sans dependance a YAFS, utilisable par la demo SUMO)."""
# couche ("mytag" des noeuds) ou chaque application est deployee
CONFIGS = {
    "A_CLOUD_ONLY":     {"Alert": "cloud", "Traffic": "cloud", "HDMap": "cloud"},
    "B_EDGE_CLOUD":     {"Alert": "rsu",   "Traffic": "cloud", "HDMap": "cloud"},
    "C_FOG_CLOUD":      {"Alert": "fog",   "Traffic": "fog",   "HDMap": "cloud"},
    "D_EDGE_FOG_CLOUD": {"Alert": "rsu",   "Traffic": "fog",   "HDMap": "cloud"},
}
