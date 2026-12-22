from cota.modules.inspections.public import Files


class OrderFiles(Files):
    def __init__(self, root, org):
        self.folder = root / "tenants" / str(org) / "orders"

    def path(self, item, raw=False):
        return self.folder / str(item["order_id"]) / ("raw" if raw else "staging") / str(item["id"])
