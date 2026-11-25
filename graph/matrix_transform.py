"""Numerical model for a 2D linear transformation by a 2x2 matrix."""

import numpy as np


def transform_points(matrix, points):
    matrix = np.asarray(matrix, dtype=float)
    points = np.asarray(points, dtype=float)
    if matrix.shape != (2, 2):
        raise ValueError("Матрица преобразования должна иметь размер 2×2.")
    if points.shape[-1] != 2:
        raise ValueError("Точки должны содержать две координаты.")
    return points @ matrix.T


def determinant(matrix) -> float:
    matrix = np.asarray(matrix, dtype=float)
    if matrix.shape != (2, 2):
        raise ValueError("Матрица преобразования должна иметь размер 2×2.")
    return float(np.linalg.det(matrix))


def transform_summary(matrix) -> dict[str, float | str]:
    det = determinant(matrix)
    if abs(det) < 1e-10:
        orientation = "Площадь сплющена до нуля; преобразование вырождено."
    elif det < 0:
        orientation = "Ориентация меняется на противоположную."
    else:
        orientation = "Ориентация сохраняется."
    return {"determinant": det, "area_scale": abs(det), "orientation": orientation}
