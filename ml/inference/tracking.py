"""Asociación conservadora de una región con una detección posterior de su clase."""

import cv2
import numpy as np


def associate(previous, current, region, detections, *, cut=False):
    """Imágenes RGB y máscaras en píxeles originales, sin interpolar evidencias.

    region contiene un componente confirmado como punto inicial del seguimiento.
    detections contiene la máscara de la misma clase detectada en el cuadro siguiente.
    Devuelve el componente detectado o una causa de término de la trayectoria.
    """
    if cut:
        return None, "scene_cut"
    if previous.shape != current.shape or region.shape != previous.shape[:2] or detections.shape != region.shape:
        return None, "geometry_changed"
    if not region.any() or not detections.any():
        return None, "missing_detection"

    before = cv2.cvtColor(previous, cv2.COLOR_RGB2GRAY)
    after = cv2.cvtColor(current, cv2.COLOR_RGB2GRAY)
    small_before = cv2.resize(before, (48, 27), interpolation=cv2.INTER_AREA)
    small_after = cv2.resize(after, (48, 27), interpolation=cv2.INTER_AREA)
    if cv2.absdiff(small_before, small_after).mean() > 48:
        return None, "scene_cut"

    # Buscar textura local con margen para regiones finas, sin depender del fondo lejano.
    support = cv2.dilate(region.astype(np.uint8), np.ones((31, 31), np.uint8))
    points = cv2.goodFeaturesToTrack(before, maxCorners=80, qualityLevel=0.01,
                                     minDistance=5, mask=support)
    if points is None or len(points) < 6:
        return None, "insufficient_texture"
    flow = dict(winSize=(21, 21), maxLevel=3,
                criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    forward, status, _ = cv2.calcOpticalFlowPyrLK(before, after, points, None, **flow)
    if forward is None or status is None:
        return None, "lost_flow"
    backward, back_status, _ = cv2.calcOpticalFlowPyrLK(after, before, forward, None, **flow)
    if backward is None or back_status is None:
        return None, "lost_flow"
    valid = (status.ravel() == 1) & (back_status.ravel() == 1)
    valid &= np.linalg.norm((backward - points).reshape(-1, 2), axis=1) <= 1.5
    if valid.sum() < 6 or valid.mean() < 0.6:
        return None, "lost_flow"
    shifts = (forward - points).reshape(-1, 2)[valid]
    shift = np.median(shifts, axis=0)
    inliers = np.linalg.norm(shifts - shift, axis=1) <= 3
    if inliers.sum() < 6 or inliers.mean() < 0.7:
        return None, "inconsistent_motion"
    shift = np.median(shifts[inliers], axis=0)
    transform = np.float32([[1, 0, shift[0]], [0, 1, shift[1]]])
    projected = cv2.warpAffine(region.astype(np.uint8), transform,
                               (region.shape[1], region.shape[0]), flags=cv2.INTER_NEAREST) != 0

    count, labels = cv2.connectedComponents((detections != 0).astype(np.uint8), connectivity=8)
    candidates = []
    for component in np.unique(labels[projected]):
        if component == 0 or component >= count:
            continue
        detected = labels == component
        iou = np.count_nonzero(projected & detected) / np.count_nonzero(projected | detected)
        if iou >= 0.3:
            candidates.append(detected)
    if len(candidates) != 1:
        return None, "ambiguous_detection" if candidates else "lost_overlap"
    return candidates[0], "redetected"
