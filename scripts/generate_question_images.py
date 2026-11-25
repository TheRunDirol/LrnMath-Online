"""Generate high-resolution mathematical illustrations for question banks."""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "questions" / "lineynaya_i_vysshaya_algebra"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def generate_formula_image():
    fig, ax = plt.subplots(figsize=(9.6, 5.0), dpi=140, facecolor="#131722")
    ax.set_facecolor("#131722")
    ax.axis("off")

    ax.text(0.5, 0.92, "Формула обратной матрицы второго порядка", color="#f1f5f9",
            fontsize=16, weight="bold", ha="center", va="center")

    bbox_main = dict(boxstyle="round,pad=0.9", facecolor="#1a2234", edgecolor="#38bdf8", lw=1.8)
    formula_text = (
        "Квадратная матрица:\n"
        "A = [ [ a,  b ],\n"
        "      [ c,  d ] ]\n\n"
        "Условие обратимости:   det(A) = a·d − b·c ≠ 0\n\n"
        "Формула обратной матрицы:\n"
        "A⁻¹ = (1 / det(A)) · [ [  d, −b ],\n"
        "                       [ −c,  a ] ]"
    )
    ax.text(0.5, 0.53, formula_text, color="#7dd3fc", fontsize=13.5, family="monospace",
            ha="center", va="center", bbox=bbox_main)

    rule_text = (
        "• Главная диагональ: элементы a и d меняются местами (a ↔ d)\n"
        "• Побочная диагональ: элементы сохраняют позиции, но меняют знак (−b, −c)\n"
        "• Вся матрица делится на определитель det(A)"
    )
    bbox_rule = dict(boxstyle="round,pad=0.5", facecolor="#0f172a", edgecolor="#475569", lw=1.0)
    ax.text(0.5, 0.12, rule_text, color="#cbd5e1", fontsize=10.5, ha="center", va="center", bbox=bbox_rule)

    target = OUT_DIR / "formula_inv_2x2.png"
    fig.savefig(target, facecolor=fig.get_facecolor(), edgecolor="none", bbox_inches="tight")
    plt.close(fig)
    print("Saved:", target, target.stat().st_size, "bytes")


def generate_geometric_image():
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(11.0, 4.2), dpi=140, facecolor="#131722")
    for ax in (ax1, ax2, ax3):
        ax.set_facecolor("#171d2b")
        ax.set_xlim(-0.6, 2.8)
        ax.set_ylim(-0.6, 2.5)
        ax.grid(True, color="#334155", linestyle="--", alpha=0.55)
        ax.tick_params(colors="#94a3b8", labelsize=8.5)
        for spine in ax.spines.values():
            spine.set_color("#475569")

    # 1. Исходный квадрат
    sq = np.array([[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]], dtype=float)
    ax1.fill(sq[:, 0], sq[:, 1], color="#38bdf8", alpha=0.35)
    ax1.plot(sq[:, 0], sq[:, 1], color="#38bdf8", lw=2.2)
    ax1.set_title("1. Исходный квадрат (S = 1)", color="#f8fafc", fontsize=11.5, pad=9, weight="bold")
    ax1.text(0.5, 0.5, "I\nS = 1", color="#e0f2fe", fontsize=10, ha="center", va="center", weight="bold")

    # 2. Действие A = [[1.8, 0.4], [0, 1.4]] (det = 2.52)
    A = np.array([[1.8, 0.4], [0.0, 1.4]])
    sq_t = sq @ A.T
    ax2.fill(sq_t[:, 0], sq_t[:, 1], color="#c084fc", alpha=0.35)
    ax2.plot(sq_t[:, 0], sq_t[:, 1], color="#c084fc", lw=2.2)
    ax2.set_title("2. Отображение x ↦ Ax", color="#f8fafc", fontsize=11.5, pad=9, weight="bold")
    ax2.text(1.1, 0.7, "det(A) = 2.52\nS' = 2.52", color="#f3e8ff", fontsize=10, ha="center", va="center", weight="bold")

    # 3. Возврат через A^{-1}
    A_inv = np.linalg.inv(A)
    sq_back = sq_t @ A_inv.T
    ax3.fill(sq_back[:, 0], sq_back[:, 1], color="#34d399", alpha=0.35)
    ax3.plot(sq_back[:, 0], sq_back[:, 1], color="#34d399", lw=2.2)
    ax3.set_title("3. Возврат Ax ↦ x через A⁻¹", color="#f8fafc", fontsize=11.5, pad=9, weight="bold")
    ax3.text(0.5, 0.5, "A⁻¹A = I\nS = 1", color="#d1fae5", fontsize=10, ha="center", va="center", weight="bold")

    plt.suptitle("Геометрический смысл: A⁻¹ точно отменяет растяжение и восстанавливает исходную фигуру",
                 color="#f8fafc", fontsize=12.5, y=1.03, weight="bold")
    target = OUT_DIR / "geom_inv_mapping.png"
    fig.savefig(target, facecolor=fig.get_facecolor(), edgecolor="none", bbox_inches="tight")
    plt.close(fig)
    print("Saved:", target, target.stat().st_size, "bytes")


def generate_system_image():
    fig, ax = plt.subplots(figsize=(9.6, 4.8), dpi=140, facecolor="#131722")
    ax.set_facecolor("#131722")
    ax.axis("off")

    ax.text(0.5, 0.92, "Матричный метод решения СЛАУ: A · X = B", color="#f1f5f9",
            fontsize=16, weight="bold", ha="center", va="center")

    bbox_main = dict(boxstyle="round,pad=0.8", facecolor="#1a2234", edgecolor="#10b981", lw=1.8)
    content = (
        "Система уравнений:   { 2x +  y = 5\n"
        "                     { 3x + 2y = 8\n\n"
        "Матричный вид:       [ [2, 1], [3, 2] ] · [x, y]ᵀ = [5, 8]ᵀ\n\n"
        "Шаг 1. det(A) = 2·2 − 1·3 = 1 ≠ 0  (матрица обратима)\n"
        "Шаг 2. A⁻¹ = [ [ 2, −1], [−3, 2] ]\n"
        "Шаг 3. X = A⁻¹·B = [ [2, −1], [−3, 2] ] · [5, 8]ᵀ = [2, 1]ᵀ"
    )
    ax.text(0.5, 0.51, content, color="#a7f3d0", fontsize=12, family="monospace",
            ha="center", va="center", bbox=bbox_main)

    ax.text(0.5, 0.08, "Итог: x = 2,  y = 1.  Проверка: 2(2) + 1 = 5,  3(2) + 2(1) = 8.",
            color="#94a3b8", fontsize=11, ha="center", style="italic")

    target = OUT_DIR / "matrix_equation_system.png"
    fig.savefig(target, facecolor=fig.get_facecolor(), edgecolor="none", bbox_inches="tight")
    plt.close(fig)
    print("Saved:", target, target.stat().st_size, "bytes")


if __name__ == "__main__":
    generate_formula_image()
    generate_geometric_image()
    generate_system_image()
    print("All illustrations successfully generated!")
