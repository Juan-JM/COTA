"""Entrenamiento interno. No registra pesos en la aplicación ni abre datos de clientes."""

import argparse
import json
import os
import platform
import random
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import segmentation_models_pytorch as smp
import torch
import torch.nn.functional as F

from ml.datasets.fetch import DATA, digest, download
from ml.evaluation.evaluate import evaluate

BASE_SHA = "f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec"
LABELS = {"fcd": [1], "bfdd": [4, 5]}


def validate(rows):
    groups = {}
    for row in rows:
        if row["split"] == "excluded":
            continue
        if groups.setdefault(row["group"], row["split"]) != row["split"]:
            raise ValueError("Cruce entre particiones")


@lru_cache(maxsize=96)
def read(folder, image, mask, sha, mask_sha):
    if digest(folder / image) != sha or digest(folder / mask) != mask_sha:
        raise ValueError("Cambió un archivo")
    return cv2.imread(str(folder / image))[:, :, ::-1], cv2.imread(
        str(folder / mask), -1
    )


def batches(folder, rows, ids, device, train=False, *, partial_labels=False):
    rows = list(rows)
    if train:
        random.shuffle(rows)
    for i in range(0, len(rows), 2):
        images, targets, reviewed = [], [], []
        for row in rows[i : i + 2]:
            x, y = read(
                DATA if row.get("external_train") else folder,
                row["image"],
                row["mask"],
                row["image_sha256"],
                row["mask_sha256"],
            )
            if train:
                if min(x.shape[:2]) < 512:
                    raise ValueError("Imagen de entrenamiento menor que el parche")
                top = random.randint(0, x.shape[0] - 512)
                left = random.randint(0, x.shape[1] - 512)
                if partial_labels and random.random() < 0.7:
                    labels = [label for label in ids if np.any(y == label)]
                    if labels:
                        ys, xs = np.where(y == random.choice(labels))
                        index = random.randrange(len(xs))
                        top = min(
                            max(int(ys[index]) - random.randint(0, 511), 0),
                            x.shape[0] - 512,
                        )
                        left = min(
                            max(int(xs[index]) - random.randint(0, 511), 0),
                            x.shape[1] - 512,
                        )
                x, y = (
                    x[top : top + 512, left : left + 512],
                    y[top : top + 512, left : left + 512],
                )
                if random.random() < 0.5:
                    x, y = x[:, ::-1], y[:, ::-1]
                x = cv2.convertScaleAbs(
                    x, alpha=random.uniform(0.85, 1.15), beta=random.randint(-8, 8)
                )
            images.append(x)
            targets.append(np.stack([y == k for k in ids]))
            if partial_labels:
                fully_reviewed = row.get("reviewed_classes", ids)
                positive_only = row.get("positive_only_classes", [])
                reviewed.append(
                    np.stack(
                        [
                            (y != 255)
                            if label in fully_reviewed
                            else (y == label)
                            if label in positive_only
                            else np.zeros_like(y, dtype=bool)
                            for label in ids
                        ]
                    )
                )
        raw = np.stack(images)
        x = torch.from_numpy(raw).to(device).permute(0, 3, 1, 2).float() / 255
        x = (
            x - x.new_tensor([0.485, 0.456, 0.406])[None, :, None, None]
        ) / x.new_tensor([0.229, 0.224, 0.225])[None, :, None, None]
        y = torch.from_numpy(np.stack(targets)).to(device).float()
        names = [r["image"] for r in rows[i : i + 2]]
        if partial_labels:
            yield (
                x,
                y,
                raw,
                names,
                torch.from_numpy(np.stack(reviewed)).to(device),
            )
        else:
            yield x, y, raw, names


def dump(file, data):
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.replace(tmp, file)


def sample_external(additions, target):
    sources = defaultdict(list)
    for row in additions:
        sources[row.get("source_id", "external")].append(row)
    groups = list(sources.values())
    selected = []
    remaining = min(target, len(additions))
    for i, group in enumerate(groups):
        amount = min(len(group), remaining // (len(groups) - i))
        selected.extend(random.sample(group, amount))
        remaining -= amount
    if remaining:
        chosen = {row["image_sha256"] for row in selected}
        selected.extend(
            random.sample(
                [row for row in additions if row["image_sha256"] not in chosen],
                remaining,
            )
        )
    return selected


def main(args):
    task = args.task
    manifest = DATA / f"{task}.json"
    base = DATA / (
        "datasets/fcd108/v1" if task == "fcd" else "datasets/bfdd-v1/1/Dataset_1x"
    )
    source = json.loads(manifest.read_text())
    if source.get("license") != "CC BY 4.0":
        raise ValueError("Permisos pendientes")
    validate(source["rows"])
    ids = LABELS[task]
    additions = []
    if args.external_train:
        extra_path = (DATA / args.external_train).resolve()
        if not extra_path.is_relative_to(DATA.resolve()):
            raise ValueError("Manifiesto externo fuera del almacén local")
        extra = json.loads(extra_path.read_bytes())
        permitted = {"CC BY 4.0", "CDLA Permissive 2.0"}
        licenses = set(extra.get("licenses", [extra.get("license")]))
        if not licenses or not licenses <= permitted:
            raise ValueError("Licencia externa no verificada")
        hashes = {row["image_sha256"] for row in source["rows"]}
        for row in extra["rows"]:
            if row.get("license", extra.get("license")) not in licenses:
                raise ValueError("Licencia de recorte no reconocida")
            if row["split"] != "train" or row["image_sha256"] in hashes:
                raise ValueError("Cruce o duplicado externo")
            hashes.add(row["image_sha256"])
            if (
                set(row["reviewed_classes"]) | set(row.get("positive_only_classes", []))
            ) & set(ids):
                additions.append(dict(row, external_train=True))
        if not additions:
            raise ValueError("No hay clases externas utilizables")
        validate(source["rows"] + additions)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    amp = device == "cuda"
    seed = 41
    torch.manual_seed(seed)
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    torch.backends.cudnn.benchmark = False
    run = DATA / "models" / task / args.run
    run.mkdir(parents=True, exist_ok=args.resume or args.evaluate)
    weights = DATA / "base/resnet18.pth"
    download(
        "https://download.pytorch.org/models/resnet18-f37072fd.pth",
        weights,
        46830571,
        bytes.fromhex("504b0304"),
        BASE_SHA,
    )
    model = smp.Unet(encoder_name="resnet18", encoder_weights=None, classes=len(ids))
    model.encoder.load_state_dict(
        torch.load(weights, map_location="cpu", weights_only=True), strict=True
    )
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003)
    scaler = torch.amp.GradScaler("cuda", enabled=amp)
    config = dict(
        seed=seed,
        task=task,
        classes=ids,
        architecture="Unet/resnet18",
        lr=0.0003,
        batch=2,
        accumulation=2,
        patch=512,
        encoder=BASE_SHA,
        manifest=digest(manifest),
        script=digest(Path(__file__)),
        device=torch.cuda.get_device_name(0) if amp else "cpu",
        python=platform.python_version(),
        cuda=torch.version.cuda,
        torch=str(torch.__version__),
        smp=smp.__version__,
        opencv=cv2.__version__,
        experimental=True,
    )
    if args.external_train:
        config["external_training"] = {
            "manifest": extra_path.relative_to(DATA.resolve()).as_posix(),
            "sha256": digest(extra_path),
            "pairs": len(additions),
            "sampling": "balanced_by_source_per_epoch",
            "ratio": args.external_ratio,
            "partial_labels": True,
        }
    history = []
    best = -1
    if args.resume or args.evaluate:
        if json.loads((run / "config.json").read_text()) != config:
            raise ValueError("Cambió el entorno o la partición")
        if args.resume:
            checkpoint = torch.load(
                run / "last.pt", map_location=device, weights_only=True
            )
            model.load_state_dict(checkpoint["model"])
            optimizer.load_state_dict(checkpoint["optimizer"])
            scaler.load_state_dict(checkpoint["scaler"])
            history = checkpoint["history"]
            best = max(x["dice"] for x in history)
    else:
        dump(run / "config.json", config)

    def partition(split):
        return [r for r in source["rows"] if r["split"] == split]

    training = partition("train")
    for epoch in range(len(history), 0 if args.evaluate else args.epochs):
        torch.manual_seed(seed + epoch)
        random.seed(seed + epoch)
        start = time.perf_counter()
        model.train()
        losses = []
        optimizer.zero_grad()
        epoch_rows = training
        if additions:
            epoch_rows = training + sample_external(
                additions, round(len(training) * args.external_ratio)
            )
        for step, batch in enumerate(
            batches(base, epoch_rows, ids, device, True, partial_labels=bool(additions))
        ):
            x, y = batch[:2]
            with torch.autocast(device_type=device, enabled=amp):
                logits = model(x)
                p = logits.float().sigmoid()
                if additions:
                    known = batch[4]
                    active = known.any((0, 2, 3))
                    dice = (
                        1
                        - (
                            (2 * (p * y * known).sum((0, 2, 3)) + 1)
                            / ((p * known + y * known).sum((0, 2, 3)) + 1)
                        )[active].mean()
                    )
                    per_pixel = F.binary_cross_entropy_with_logits(
                        logits, y, reduction="none"
                    )
                    loss = dice + (per_pixel * known).sum() / known.sum()
                else:
                    dice = (
                        1
                        - (
                            (2 * (p * y).sum((0, 2, 3)) + 1)
                            / ((p + y).sum((0, 2, 3)) + 1)
                        ).mean()
                    )
                    loss = dice + F.binary_cross_entropy_with_logits(logits, y)
            if not torch.isfinite(loss):
                raise ValueError("Pérdida no finita")
            scaler.scale(loss / 2).backward()
            if step % 2 or (step + 1) * 2 >= len(epoch_rows):
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad()
            losses.append(loss.item())
            if step == 0:
                print("Paso de optimización iniciado", task, loss.item(), flush=True)
        validation = evaluate(
            model, batches(base, partition("valid"), ids, device), ids, device
        )
        score = float(np.mean([m["dice"] for m in validation]))
        history.append(
            dict(
                epoch=epoch + 1,
                loss=float(np.mean(losses)),
                dice=score,
                validation=validation,
                seconds=round(time.perf_counter() - start, 2),
            )
        )
        if score > best:
            best = score
            torch.save(model.state_dict(), run / "candidate.pt")
            os.replace(run / "candidate.pt", run / "best.pt")
        torch.save(
            dict(
                model=model.state_dict(),
                optimizer=optimizer.state_dict(),
                scaler=scaler.state_dict(),
                history=history,
            ),
            run / "checkpoint.pt",
        )
        os.replace(run / "checkpoint.pt", run / "last.pt")
        dump(run / "curve.json", history)
        print(task, epoch + 1, score, history[-1]["seconds"], flush=True)
        if epoch - max(range(len(history)), key=lambda i: history[i]["dice"]) >= 4:
            break
    model.load_state_dict(
        torch.load(run / "best.pt", map_location=device, weights_only=True)
    )
    chosen = max(json.loads((run / "curve.json").read_text()), key=lambda r: r["dice"])
    thresholds = [r["threshold"] for r in chosen["validation"]]
    test = evaluate(
        model,
        batches(base, partition("test"), ids, device),
        ids,
        device,
        thresholds,
        baseline=task == "fcd",
    )
    report = dict(
        epoch=chosen["epoch"],
        weights=digest(run / "best.pt"),
        test=test,
        peak_vram=torch.cuda.max_memory_allocated() if amp else None,
    )
    if task == "fcd":
        external = [
            r
            for r in json.loads((DATA / "bfdd.json").read_text())["rows"]
            if r["split"] == "test"
        ]
        report["external_bfdd"] = evaluate(
            model,
            batches(DATA / "datasets/bfdd-v1/1/Dataset_1x", external, [1], device),
            [1],
            device,
            thresholds,
            baseline=True,
        )
    dump(run / "metrics.json", report)
    print(
        json.dumps(
            {
                "epoch": report["epoch"],
                "test": report["test"]["network"],
                "weights": report["weights"],
                "peak_vram": report["peak_vram"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=LABELS)
    parser.add_argument("--run", default="pilot01")
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--external-train", metavar="MANIFEST")
    parser.add_argument("--external-ratio", type=float, default=1.0)
    main(parser.parse_args())
