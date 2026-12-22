def category(action):
    if action.startswith(("member.", "roles.")):
        return "roles"
    if action.startswith("session.") or action.endswith(".accessed"):
        return "access"
    if action.startswith("report.download.") or action.endswith(".exported"):
        return "exports"
    if action.startswith(("organization.", "subscription.", "preferences.", "report.text_preferences")):
        return "settings"
    return "technical"
