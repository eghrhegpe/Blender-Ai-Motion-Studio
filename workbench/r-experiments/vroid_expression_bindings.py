"""Map VRM0 simple, full-weight clips to native shape-key labels.

Composite/material clips are deliberately not misrepresented as single keys.
The original target index remains visible in each label.
"""
def single_target_names(groups, mesh, count):
    result = {}
    for group in groups:
        binds = group.get("binds", [])
        for bind in binds:
            if bind["mesh"] == mesh and not 0 <= bind["index"] < count:
                raise ValueError("VRM target outside the imported mesh")
        if len(binds) != 1 or group.get("materialValues"):
            continue
        bind = binds[0]
        if bind["mesh"] != mesh or bind["weight"] != 100:
            continue
        i = bind["index"]
        if i in result:
            raise ValueError("Ambiguous single-target names")
        result[i] = f'{group["name"]} (target_{i})'
    return result
