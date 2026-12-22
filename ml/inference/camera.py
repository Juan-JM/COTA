"""Movimiento de la cámara entre cuadros: dónde queda en cada uno una zona ya señalada.

Una fachada es casi plana y no se mueve; basta una homografía entre cuadros vecinos.
"""

import cv2
import numpy as np

SIDE = 640


class Camera:
    def __init__(self, width, height):
        self.width, self.height = width, height
        ratio = min(1, SIDE / max(width, height))
        self.size = (max(1, round(width * ratio)), max(1, round(height * ratio)))
        self.scale = np.diag([self.size[0] / width, self.size[1] / height, 1.0])
        self.matrices, self.segments = [], []
        self.previous = self.shot = None

    def add(self, gray, shot=0):
        """Añade un cuadro en gris del tamaño self.size."""
        step = None
        if self.previous is not None and shot == self.shot:
            step = self.between(self.previous, gray)
        if step is None:
            self.segments.append(self.segments[-1] + 1 if self.segments else 0)
            self.matrices.append(np.eye(3))
        else:
            full = np.linalg.inv(self.scale) @ step @ self.scale
            self.segments.append(self.segments[-1])
            self.matrices.append(full @ self.matrices[-1])
        self.previous, self.shot = gray.copy(), shot

    @staticmethod
    def between(a, b):
        points = cv2.goodFeaturesToTrack(a, 600, 0.01, 8)
        if points is None or len(points) < 12:
            return None
        moved, found, _ = cv2.calcOpticalFlowPyrLK(a, b, points, None, winSize=(21, 21), maxLevel=3)
        good = found.ravel() == 1
        if good.sum() < 12:
            return None
        matrix, inliers = cv2.findHomography(points[good], moved[good], cv2.RANSAC, 3.0)
        if matrix is None or inliers.sum() < 10 or not 0.7 < np.linalg.det(matrix[:2, :2]) < 1.4:
            return None
        return matrix

    def corners(self, box, source, target):
        x, y, w, h = box
        points = np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]]).reshape(-1, 1, 2)
        matrix = self.matrices[target] @ np.linalg.inv(self.matrices[source])
        return cv2.perspectiveTransform(points, matrix).reshape(-1, 2)

    def inside(self, points):
        """Área del cuadrilátero que queda dentro de la imagen y área total."""
        frame = np.float32([[0, 0], [self.width, 0], [self.width, self.height], [0, self.height]])
        shape = cv2.convexHull(np.float32(points))
        area = cv2.contourArea(shape)
        if area <= 0:
            return 0.0, 0.0
        return cv2.intersectConvexConvex(shape, frame)[0], area

    def warp(self, box, source, target):
        """Caja [x, y, ancho, alto] en el cuadro destino, o None si ya no se ve.

        Puede sobresalir de la imagen: así la máscara no se deforma en los bordes.
        """
        if self.segments[source] != self.segments[target]:
            return None
        points = self.corners(box, source, target)
        visible, area = self.inside(points)
        size = box[2] * box[3]
        if visible < 0.3 * area or not 0.2 * size < area < 5 * size:
            return None
        left, top = points.min(axis=0)
        right, bottom = points.max(axis=0)
        if right - left < 4 or bottom - top < 4:
            return None
        return [round(float(left)), round(float(top)), round(float(right - left)), round(float(bottom - top))]

    def keyframes(self, frames, limit=8, fill=False):
        """Cuadros nítidos que juntos cubren las distintas zonas recorridas."""
        frame = [0, 0, self.width, self.height]
        chosen = []
        for i, info in enumerate(frames):
            if info["reason"] != "usable" or any(abs(i - k) < 15 for k in chosen):
                continue
            seen = False
            for k in chosen:
                if self.segments[k] != self.segments[i]:
                    continue
                visible, area = self.inside(self.corners(frame, k, i))
                # Ya analizada: la vista anterior cubre esta y no hubo un gran acercamiento.
                if visible > 0.55 * self.width * self.height and area < 2.5 * self.width * self.height:
                    seen = True
                    break
            if seen:
                continue
            window = [
                j
                for j in range(i, min(i + 10, len(frames)))
                if frames[j]["reason"] == "usable" and self.segments[j] == self.segments[i]
            ]
            chosen.append(max(window, key=lambda j: frames[j]["sharpness"]))
        if len(chosen) > limit:
            chosen = [chosen[round(n * (len(chosen) - 1) / max(1, limit - 1))] for n in range(limit)]
        usable = [i for i, info in enumerate(frames) if info["reason"] == "usable"]
        # Si se pidieron más vistas, se reparten en los tramos más alejados de las ya elegidas.
        while fill and len(chosen) < limit:
            extra = max(usable, key=lambda i: min((abs(i - k) for k in chosen), default=len(frames)))
            if extra in chosen or min((abs(i - extra) for i in chosen), default=len(frames)) < 15:
                break
            chosen.append(extra)
        return sorted(set(chosen))
