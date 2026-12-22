"""Inferencia 2D local en coordenadas originales, sin alterar capturas."""

from pathlib import Path

import cv2
import numpy as np
import segmentation_models_pytorch as smp
import torch

from .registry import candidate, sha256 as sha256


def pilot(root: Path, task: str, *, allow_experimental=False):
    if not allow_experimental:
        raise ValueError("El piloto no es elegible para publicar candidatos.")
    return candidate(root, task, "pilot01")


def load(spec, device):
    model = smp.Unet(encoder_name="resnet18", encoder_weights=None, classes=len(spec.labels))
    model.load_state_dict(torch.load(spec.weights, map_location="cpu", weights_only=True), strict=True)
    return model.to(device).eval()


def starts(length, tile, stride):
    if length <= tile:
        return [0]
    positions = list(range(0, length-tile+1, stride))
    if positions[-1] != length-tile:
        positions.append(length-tile)
    return positions


def probabilities(model, rgb, classes, device, *, tile=512, stride=384, batch=2):
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
        raise ValueError("Se requiere original RGB uint8 orientado.")
    if not 0 < stride <= tile or batch < 1 or tile < 64:
        raise ValueError("Configuración de recortes inválida.")
    height, width = rgb.shape[:2]
    padding = ((0,max(0,tile-height)),(0,max(0,tile-width)),(0,0))
    padded = np.pad(rgb,padding,mode="edge")
    h,w = padded.shape[:2]
    out = np.zeros((classes,h,w),dtype=np.float32)
    weight_sum = np.zeros((h,w),dtype=np.float32)
    taper = np.maximum(np.hanning(tile),0.05).astype(np.float32)
    weights = np.outer(taper,taper)
    locations = [(y,x) for y in starts(h,tile,stride) for x in starts(w,tile,stride)]
    mean = torch.tensor([0.485,0.456,0.406],device=device).view(1,3,1,1)
    std = torch.tensor([0.229,0.224,0.225],device=device).view(1,3,1,1)
    with torch.inference_mode():
        for index in range(0,len(locations),batch):
            coords = locations[index:index+batch]
            images = [padded[y:y+tile,x:x+tile] for y,x in coords]
            if tile != 512:
                images = [cv2.resize(image,(512,512),interpolation=cv2.INTER_LINEAR) for image in images]
            tensor = torch.from_numpy(np.stack(images)).to(device).permute(0,3,1,2).float()/255
            predicted = model((tensor-mean)/std).sigmoid().float().cpu().numpy()
            for (y,x),prob in zip(coords,predicted,strict=True):
                if tile != 512:
                    prob = np.stack([cv2.resize(channel,(tile,tile),interpolation=cv2.INTER_LINEAR) for channel in prob])
                out[:,y:y+tile,x:x+tile] += prob*weights
                weight_sum[y:y+tile,x:x+tile] += weights
    return (out / weight_sum)[:,:height,:width].copy()


def regions(probability, threshold):
    mask = (probability >= threshold).astype(np.uint8)
    count, connected, stats, _ = cv2.connectedComponentsWithStats(mask,connectivity=8)
    output = []
    for label in range(1,count):
        x,y,w,h,area = map(int,stats[label])
        selected = connected[y:y+h,x:x+w] == label
        values = probability[y:y+h,x:x+w][selected]
        output.append({"component":label,"bbox":[x,y,w,h],"area_pixels":area,
                       "mean_probability":round(float(values.mean()),6),"max_probability":round(float(values.max()),6)})
    return mask, output
