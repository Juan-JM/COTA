from cota.shared.ports import require

ROLES = {"admin", "analyst", "inspector", "maintenance", "reader"}
PLANS = {
    "essential": ("Esencial", 3, 5, 50),
    "professional": ("Profesional", 15, 20, 250),
    "portfolio": ("Cartera", 60, 80, 1000),
}


def authorize(roles, *allowed):
    require(set(roles).intersection(allowed))


def ordinary(roles):
    require(roles and set(roles) <= ROLES, 422, "Se requiere un rol ordinario.")
    return sorted(set(roles))
