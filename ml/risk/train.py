"""Entrena y evalúa el pronóstico de fachada con datos públicos de Nueva York.

Uso, desde cota/:  .venv/Scripts/python.exe ml/risk/train.py [--download]
Predice la primera clasificación de un edificio en un ciclo usando solo lo presentado antes.
"""

import argparse
import csv
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend/src"))
from cota.modules.insights.domain.risk_features import CLASSES, names, row

DATA = ROOT / "tmp/riesgo"
MODEL = Path(__file__).with_name("model.joblib")
REPORT = Path(__file__).with_name("metrics.json")
FACADES = "https://data.cityofnewyork.us/resource/xubg-57si.csv"
PLUTO = "https://data.cityofnewyork.us/resource/64uk-42ks.csv"
STATUS = {"SAFE": "safe", "SWARMP": "swarmp", "UNSAFE": "unsafe"}
BOROUGHS = {"Manhattan": 1, "Bronx": 2, "Brooklyn": 3, "Queens": 4, "Staten Island": 5}
MATERIAL_WORDS = {
    "masonry": ("MASONRY",),
    "natural_stone": ("NATURAL STONE", "STONE MARBLE", "STONE LIMESTONE", "STONE GRANITE", "BROWNSTONE"),
    "terra_cotta": ("TERRA COTTA",),
    "cast_stone": ("CAST STONE",),
    "concrete": ("CONCRETE",),
    "stucco": ("STUCCO/EIFS", "STUCCO"),
    "metal": ("METAL", "SHEET METAL", "CAST IRON"),
    "glass": ("GLASS",),
    "other": ("OTHER", "GFRC"),
}
# Solo estas columnas se descargan: sin nombres ni direcciones de propietarios o inspectores.
COLUMNS = "cycle,bin,borough,block,lot,sequence_no,filing_date,filing_status,exterior_wall_material_s_"
TRAIN_CYCLES, TEST_CYCLE = (7, 8), 9
CYCLE_START = {7: 2010, 8: 2015, 9: 2020}
SEED = 7


def fetch(url, **query):
    address = url + "?" + urllib.parse.urlencode(query)
    with urllib.request.urlopen(address, timeout=180) as response:
        return response.read().decode("utf-8")


def bbl(item):
    try:
        return BOROUGHS[item["borough"]] * 10**9 + int(item["block"]) * 10**4 + int(item["lot"])
    except (KeyError, ValueError):
        return None


def download():
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "nyc.csv").write_text(fetch(FACADES, **{"$select": COLUMNS, "$limit": 200000}), "utf-8")
    keys = sorted({bbl(item) for item in read("nyc.csv")} - {None})
    found = ["bbl,yearbuilt,numfloors"]
    for start in range(0, len(keys), 400):
        group = ",".join(str(key) for key in keys[start : start + 400])
        text = fetch(
            PLUTO, **{"$select": "bbl,yearbuilt,numfloors", "$where": f"bbl in ({group})", "$limit": 1000}
        )
        found += text.strip().splitlines()[1:]
    (DATA / "pluto.csv").write_text("\n".join(found) + "\n", "utf-8")


def read(name):
    with open(DATA / name, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def materials(text):
    parts = {part.strip() for part in text.split(";")}
    return {key for key, words in MATERIAL_WORDS.items() if parts & set(words)}


def examples():
    """Un ejemplo por edificio y ciclo, con información anterior a su primera presentación."""
    lots = {
        int(float(item["bbl"])): (int(float(item["yearbuilt"] or 0)), float(item["numfloors"] or 0))
        for item in read("pluto.csv")
    }
    buildings = defaultdict(list)
    for item in read("nyc.csv"):
        if item["cycle"].isdigit() and item["bin"]:
            item["cycle"] = int(item["cycle"])
            item["order"] = (item["filing_date"] or "9999", item["sequence_no"])
            buildings[item["bin"]].append(item)
    result = []
    for identifier, filings in buildings.items():
        filings.sort(key=lambda item: item["order"])
        for cycle in (*TRAIN_CYCLES, TEST_CYCLE):
            judged = [f for f in filings if f["cycle"] == cycle and f["filing_status"] in STATUS]
            if not judged:
                continue
            target = judged[0]
            before = [f for f in filings if f["cycle"] < cycle and f["order"][0] < target["order"][0]]
            previous = [f for f in before if f["cycle"] == cycle - 1 and f["filing_status"] in STATUS]
            walls = next(
                (materials(f["exterior_wall_material_s_"]) for f in reversed(before)
                 if f["exterior_wall_material_s_"]),
                set(),
            )
            year, floors = lots.get(bbl(target), (0, 0))
            result.append(
                {
                    "building": identifier,
                    "cycle": cycle,
                    "target": CLASSES.index(STATUS[target["filing_status"]]),
                    "inputs": dict(
                        previous_result=STATUS[previous[-1]["filing_status"]] if previous else None,
                        year_built=year or None,
                        floors=floors or None,
                        materials=sorted(walls),
                        reference_year=CYCLE_START[cycle],
                    ),
                }
            )
    return result


def matrix(items, history):
    x = np.array([row(history, **item["inputs"]) for item in items])
    return x, np.array([item["target"] for item in items])


def boosting(**options):
    return HistGradientBoostingClassifier(
        random_state=SEED, early_stopping=False, min_samples_leaf=100, **options
    )


def scores(truth, predicted, probability=None):
    unsafe = CLASSES.index("unsafe")
    result = {
        "accuracy": accuracy_score(truth, predicted),
        "balanced_accuracy": balanced_accuracy_score(truth, predicted),
        "macro_f1": f1_score(truth, predicted, average="macro", zero_division=0),
        "unsafe_recall": recall_score(truth, predicted, labels=[unsafe], average="macro", zero_division=0),
        "unsafe_precision": precision_score(
            truth, predicted, labels=[unsafe], average="macro", zero_division=0
        ),
        "confusion": confusion_matrix(truth, predicted, labels=[0, 1, 2]).tolist(),
    }
    if probability is not None:
        result["log_loss"] = log_loss(truth, probability, labels=[0, 1, 2])
        result["unsafe_auc"] = roc_auc_score(truth == unsafe, probability[:, unsafe])
    return result


def select(items, history):
    """Elige el tamaño del modelo entrenando en el ciclo 7 y validando en el 8."""
    fit = [item for item in items if item["cycle"] == 7]
    check = [item for item in items if item["cycle"] == 8]
    (x, y), (vx, vy) = matrix(fit, history), matrix(check, history)
    grid = [
        dict(max_iter=iterations, learning_rate=0.05, max_leaf_nodes=leaves)
        for iterations in (50, 100, 200)
        for leaves in (7, 15, 31)
    ]
    return min(grid, key=lambda options: log_loss(vy, boosting(**options).fit(x, y).predict_proba(vx)))


def train(items, history):
    fit = [item for item in items if item["cycle"] in TRAIN_CYCLES]
    test = [item for item in items if item["cycle"] == TEST_CYCLE]
    (x, y), (tx, ty) = matrix(fit, history), matrix(test, history)
    options = select(items, history)
    model = boosting(**options).fit(x, y)
    logistic = make_pipeline(
        SimpleImputer(add_indicator=True, keep_empty_features=True),
        StandardScaler(),
        LogisticRegression(max_iter=2000),
    ).fit(x, y)
    common = Counter(y.tolist()).most_common(1)[0][0]
    probability = model.predict_proba(tx)
    other = logistic.predict_proba(tx)
    report = {
        "train_rows": len(fit),
        "test_rows": len(test),
        "parameters": options,
        "test_classes": {CLASSES[key]: value for key, value in sorted(Counter(ty.tolist()).items())},
        "model": scores(ty, probability.argmax(1), probability),
        "logistic": scores(ty, other.argmax(1), other),
        "majority": scores(ty, np.full_like(ty, common)),
    }
    if history:
        previous = np.array(
            [CLASSES.index(i["inputs"]["previous_result"]) if i["inputs"]["previous_result"] else common
             for i in test]
        )
        known = np.array([bool(i["inputs"]["previous_result"]) for i in test])
        report["same_as_before"] = scores(ty, previous)
        report["test_rows_with_history"] = int(known.sum())
        report["with_history_only"] = {
            "model": scores(ty[known], probability[known].argmax(1), probability[known]),
            "same_as_before": scores(ty[known], previous[known]),
        }
    unsafe = probability[:, 2]
    edges = np.quantile(unsafe, np.linspace(0, 1, 6))
    bins = np.clip(np.searchsorted(edges, unsafe, side="right") - 1, 0, 4)
    report["unsafe_calibration"] = [
        {
            "rows": int((bins == i).sum()),
            "predicted": float(unsafe[bins == i].mean()),
            "observed": float((ty[bins == i] == 2).mean()),
        }
        for i in range(5)
        if (bins == i).any()
    ]
    importance = permutation_importance(
        model, tx, ty, scoring="neg_log_loss", n_repeats=5, random_state=SEED
    ).importances_mean
    report["importance"] = dict(zip(names(history), importance.tolist()))
    base = float((y == 2).mean())
    return model, base, report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    if parser.parse_args().download or not (DATA / "pluto.csv").exists():
        download()
    items = examples()
    bundle = {"sklearn": sklearn.__version__, "test_cycle": TEST_CYCLE}
    report = {
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sklearn": sklearn.__version__,
        "data_sha256": {
            name: hashlib.sha256((DATA / name).read_bytes()).hexdigest()
            for name in ("nyc.csv", "pluto.csv")
        },
        "train_cycles": TRAIN_CYCLES,
        "test_cycle": TEST_CYCLE,
        "missing_share": {
            field: sum(not item["inputs"][field] for item in items) / len(items)
            for field in ("previous_result", "year_built", "floors", "materials")
        },
    }
    for key, history in (("with_history", True), ("without_history", False)):
        model, base, report[key] = train(items, history)
        bundle[key] = {"model": model, "unsafe_base_rate": base, "features": names(history)}
    bundle["version"] = f"nyc-{report['data_sha256']['nyc.csv'][:8]}-{report['trained_at'][:10]}"
    report["version"] = bundle["version"]
    joblib.dump(bundle, MODEL, compress=3)
    report["model_bytes"] = MODEL.stat().st_size
    REPORT.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
