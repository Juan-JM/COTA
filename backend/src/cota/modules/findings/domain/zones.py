def zone_key(region):
    """Identidad de una zona sugerida; coincide con groupKey del navegador."""
    first = region["samples"][0]
    return ":".join(str(v) for v in (region["group"], region["label"], first["pts"], *first["box"]))
