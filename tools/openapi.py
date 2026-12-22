import json
from pathlib import Path
from cota.api import app

target = Path(__file__).resolve().parents[1] / "contracts/http/openapi.json"
target.parent.mkdir(exist_ok=True, parents=True)
target.write_text(
    json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf8"
)
