"""Mide operaciones convolucionales 2D sintéticas en CUDA sin entrenar modelos."""

import json
import sys
from pathlib import Path
from statistics import median

import torch


def measure():
    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA no está disponible en el entorno de aprendizaje existente."
        )
    torch.manual_seed(41)
    device = torch.device("cuda")
    free, total = torch.cuda.mem_get_info(device)
    results = {
        "device": torch.cuda.get_device_name(device),
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "initial_free_bytes": free,
        "total_bytes": total,
        "workload": "Convoluciones 2D sintéticas de 512 × 512, inferencia técnica sin pesos de detección ni entrenamiento",
        "runs": [],
    }
    with torch.inference_mode():
        network = (
            torch.nn.Sequential(
                torch.nn.Conv2d(3, 16, 3, padding=1),
                torch.nn.ReLU(),
                torch.nn.Conv2d(16, 16, 3, padding=1),
            )
            .to(device)
            .eval()
        )
        for batch in (1, 4):
            images = torch.randn(batch, 3, 512, 512, device=device)
            for _ in range(3):
                result = network(images)
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats(device)
            times = []
            for _ in range(20):
                start = torch.cuda.Event(enable_timing=True)
                end = torch.cuda.Event(enable_timing=True)
                start.record()
                result = network(images)
                end.record()
                end.synchronize()
                times.append(start.elapsed_time(end))
            assert result.shape == (batch, 16, 512, 512)
            times.sort()
            results["runs"].append(
                {
                    "batch": batch,
                    "samples": len(times),
                    "p50_ms": round(median(times), 3),
                    "p95_ms": round(times[18], 3),
                    "peak_allocated_bytes": torch.cuda.max_memory_allocated(device),
                    "peak_reserved_bytes": torch.cuda.max_memory_reserved(device),
                }
            )
            del images, result
    return results


if __name__ == "__main__":
    output = (
        Path(sys.argv[1]) if len(sys.argv) > 1 else Path("tmp/gpu-performance.json")
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    report = measure()
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(report, ensure_ascii=False))
