"""Genera candidatos experimentales de píxeles originales; nunca los publica en la API."""

import argparse
import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageOps

from ml.datasets.fetch import DATA

from .registry import candidate
from .tiled import load, probabilities, regions, sha256


def video_metadata(path):
    probe = subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","file","-select_streams","v:0",
                                     "-show_entries","stream=time_base,width,height:stream_side_data=rotation:frame=pts,best_effort_timestamp",
                                     "-of","json",str(path)],timeout=180)
    metadata = json.loads(probe)
    times = [int(row.get("pts",row.get("best_effort_timestamp"))) for row in metadata["frames"]]
    stream = metadata["streams"][0]
    width,height = stream["width"],stream["height"]
    rotation = next((row["rotation"] for row in stream.get("side_data_list",[]) if "rotation" in row),0)
    if rotation % 180:
        width,height = height,width
    return times, (width, height), stream["time_base"]


def video_frames(path, pts, count=1, *, allow_short=False):
    if not 1 <= count <= 12:
        raise ValueError("Se requieren entre 1 y 12 fotogramas consecutivos.")
    times, (width, height), time_base = video_metadata(path)
    if times.count(pts) != 1:
        raise ValueError("PTS ausente o ambiguo en el original.")
    start = times.index(pts)
    selected = times[start:start+count]
    if allow_short:
        count = len(selected)
    if len(selected) != count or any(a >= b for a,b in zip(selected,selected[1:])):
        raise ValueError("Secuencia temporal incompleta o ambigua.")
    expression = "+".join(f"eq(pts\\,{value})" for value in selected)
    raw = subprocess.check_output(["ffmpeg","-v","error","-protocol_whitelist","file","-copyts","-i",str(path),
                                   "-map","0:v:0","-an","-vf",f"select={expression}","-fps_mode","passthrough",
                                   "-frames:v",str(count),"-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1"],timeout=180)
    if len(raw) != count*width*height*3:
        raise ValueError("Decodificación incompleta o dimensiones distintas.")
    frames = np.frombuffer(raw,dtype=np.uint8).reshape(count,height,width,3)
    return list(zip(selected,frames,strict=True)),time_base


def source_frame(path, pts):
    if pts is None:
        with Image.open(path) as image:
            return np.array(ImageOps.exif_transpose(image).convert("RGB")), None
    frames,time_base = video_frames(path,pts)
    return frames[0][1],time_base


def run(source, target, tasks, pts=None, *, versions=None):
    source, target = source.resolve(), target.resolve()
    if not source.is_file() or target.exists():
        raise ValueError("Original ausente o destino ya existente.")
    specs = [candidate(DATA,task,(versions or {}).get(task,"pilot01")) for task in tasks]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    original_digest = sha256(source)
    rgb,time_base = source_frame(source,pts)
    target.mkdir(parents=True,exist_ok=False)
    report = {"schema":1,"experimental":True,"eligible":False,"source_name":source.name,"source_sha256":original_digest,
              "width":rgb.shape[1],"height":rgb.shape[0],"pts":pts,"time_base":time_base,"tile":512,"stride":384,"models":[]}
    report["coordinates"] = "display_oriented_original_pixels"
    for spec in specs:
        start = time.perf_counter()
        model = load(spec,device)
        maps = probabilities(model,rgb,len(spec.labels),device)
        outputs = []
        for name,threshold,prob in zip(spec.names,spec.thresholds,maps,strict=True):
            mask,components = regions(prob,threshold)
            file = f"{spec.task}-{name}.png"
            if not cv2.imwrite(str(target/file),mask*255):
                raise OSError("No se pudo guardar máscara.")
            outputs.append({"class":name,"threshold":threshold,"mask":file,"mask_sha256":sha256(target/file),
                            "positive_pixels":int(mask.sum()),"regions":components})
        report["models"].append({"task":spec.task,"version":spec.version,"weights_sha256":spec.digest,"device":device,"seconds":round(time.perf_counter()-start,3),"outputs":outputs})
        del model,maps
    if sha256(source) != original_digest:
        raise ValueError("El original cambió durante el ensayo.")
    (target/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps({"experimental":True,"source":source.name,"size":[report["width"],report["height"]],
                      "models":[{"task":m["task"],"seconds":m["seconds"],"classes":[{"class":c["class"],"regions":len(c["regions"]),"pixels":c["positive_pixels"]} for c in m["outputs"]]} for m in report["models"]]}))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("target",type=Path)
    parser.add_argument("--tasks",nargs="+",choices=("fcd","bfdd"),default=["fcd","bfdd"])
    parser.add_argument("--pts",type=int)
    parser.add_argument("--fcd-version", default="pilot01")
    parser.add_argument("--bfdd-version", default="pilot01")
    args=parser.parse_args()
    run(args.source,args.target,args.tasks,args.pts,versions={"fcd":args.fcd_version,"bfdd":args.bfdd_version})
