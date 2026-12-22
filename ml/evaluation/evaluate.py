import torch, cv2
import numpy as np


def metrics(tp, pred, real):
    return dict(
        iou=tp / (pred + real - tp) if pred + real else None,
        dice=2 * tp / (pred + real) if pred + real else None,
        precision=tp / pred if pred else None,
        recall=tp / real if real else None,
        positive_pixels=real,
        predicted_pixels=pred,
        true_positive=tp,
    )


@torch.inference_mode()
def evaluate(model, batches, ids, device, thresholds=None, baseline=False):
    model.eval()
    result = []
    grid = (
        [thresholds]
        if thresholds
        else [[v] * len(ids) for v in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)]
    )
    totals = np.zeros((len(grid), len(ids), 3), dtype=np.int64)
    classical = np.zeros(3, dtype=np.int64)
    per_image = []
    for x, target, raw, names in batches:
        with torch.autocast(device_type=device, enabled=device == "cuda"):
            prob = model(x).float().sigmoid()
        for index, values in enumerate(grid):
            pred = prob >= prob.new_tensor(values)[None, :, None, None]
            counts = (
                torch.stack(
                    [(pred * target).sum((2, 3)), pred.sum((2, 3)), target.sum((2, 3))],
                    dim=-1,
                )
                .long()
                .cpu()
                .numpy()
            )
            totals[index] += counts.sum(0)
            if thresholds:
                for name, rows in zip(names, counts, strict=True):
                    per_image.append(
                        dict(
                            image=name,
                            classes=[metrics(*map(int, row)) for row in rows],
                        )
                    )
        if baseline:
            for im, mask in zip(raw, target[:, 0].cpu().numpy(), strict=True):
                line = (
                    cv2.morphologyEx(
                        cv2.cvtColor(im, cv2.COLOR_RGB2GRAY),
                        cv2.MORPH_BLACKHAT,
                        np.ones((11, 11), np.uint8),
                    )
                    > 24
                )
                classical += np.array(
                    [(line * mask).sum(), line.sum(), mask.sum()], dtype=np.int64
                )
    for k, label in enumerate(ids):
        choices = [
            dict(label=label, threshold=grid[j][k], **metrics(*map(int, acc[k])))
            for j, acc in enumerate(totals)
        ]
        result.append(max(choices, key=lambda m: m["dice"] or 0))
    if thresholds:
        return dict(
            network=result,
            baseline=metrics(*map(int, classical)) if baseline else None,
            images=per_image,
        )
    return result
