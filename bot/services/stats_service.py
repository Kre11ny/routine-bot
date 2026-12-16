from __future__ import annotations

from pathlib import Path
from typing import Any
from PIL import Image, ImageDraw, ImageFont
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from bot.services.task_service import format_date_ru, format_minutes

plt.rcParams["font.family"] = "DejaVu Sans"


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    mpl_fonts = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    candidates = [
        # Windows системные шрифты с полной поддержкой кириллицы
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        # Встроенный в matplotlib DejaVuSans (есть на любой ОС)
        str(mpl_fonts / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")),
        # Linux системные шрифты
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def render_daily_card(
    iso_date: str,
    tasks: list[dict[str, Any]],
    out_path: str | Path,
) -> Path:
    """Генерирует яркую PNG-карточку дня (без стриков, с прогресс-баром и категориями)."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    w, h = 900, 420
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        t = y / h
        arr[y, :, 0] = int(20 + 26 * t)
        arr[y, :, 1] = int(24 + 14 * t)
        arr[y, :, 2] = int(52 + 38 * t)
    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([14, 14, w - 14, h - 14], radius=28, outline=(99, 102, 241), width=3)

    f_title = _load_font(34, bold=True)
    f_sub = _load_font(22, bold=False)
    f_med = _load_font(24, bold=True)
    f_pill = _load_font(20, bold=True)

    total = len(tasks)
    done = sum(1 for t in tasks if t["is_completed"])
    pct = int(round((done / total) * 100)) if total else 0
    total_planned_min = sum(int(t.get("actual_minutes") or t.get("predicted_minutes") or 0) for t in tasks)

    date_title = format_date_ru(iso_date)
    draw.text((44, 40), date_title, font=f_title, fill=(248, 250, 252))
    draw.text(
        (44, 90),
        f"Запланировано: {format_minutes(total_planned_min)}  •  Задач: {total}",
        font=f_sub,
        fill=(148, 163, 184),
    )

    bar_x, bar_y, bar_w, bar_h = 44, 150, w - 88, 36
    draw.rounded_rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + bar_h], radius=18, fill=(30, 41, 59))
    fill_w = max(36, int(bar_w * (pct / 100))) if pct > 0 else 0
    if fill_w > 0:
        draw.rounded_rectangle([bar_x, bar_y, bar_x + fill_w, bar_y + bar_h], radius=18, fill=(56, 189, 248))
    draw.text((44, 204), f"Выполнено: {pct}% ({done} из {total})", font=f_med, fill=(224, 242, 254))

    seen = []
    for t in tasks:
        key = (t["category_name"], t["category_color"])
        if key not in seen:
            seen.append(key)

    px, py = 44, 285
    for cat_name, hex_col in seen[:5]:
        rgb = tuple(int(hex_col.lstrip("#")[i:i+2], 16) for i in (0, 2, 4))
        tw = max(130, len(cat_name) * 14 + 44)
        if px + tw > w - 44:
            break
        draw.rounded_rectangle([px, py, px + tw, py + 48], radius=24, fill=(30, 41, 59), outline=rgb, width=3)
        draw.ellipse([px + 16, py + 15, px + 34, py + 33], fill=rgb)
        draw.text((px + 44, py + 11), cat_name, font=f_pill, fill=(241, 245, 249))
        px += tw + 16

    if not seen:
        draw.text((44, 292), "На этот день пока нет задач — добавьте первую!", font=f_sub, fill=(148, 163, 184))

    img.save(out)
    return out


def render_monthly_chart(
    month_label: str,
    tasks: list[dict[str, Any]],
    out_path: str | Path,
) -> Path:
    """Генерирует яркую PNG-инфографику успеваемости за месяц (кольцо + шкалы по категориям)."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    total = len(tasks)
    done = sum(1 for t in tasks if t["is_completed"])
    pct = round((done / total) * 100) if total else 0

    by_cat: dict[str, dict[str, Any]] = {}
    for t in tasks:
        if not t["is_completed"]:
            continue
        name = t["category_name"]
        mins = int(t.get("actual_minutes") or t.get("predicted_minutes") or 0)
        if name not in by_cat:
            by_cat[name] = {"minutes": 0, "color": t.get("category_color") or "#38BDF8"}
        by_cat[name]["minutes"] += mins

    fig = plt.figure(figsize=(10, 5.2), dpi=150, facecolor="#0F172A")
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.35], wspace=0.15)

    ax1 = fig.add_subplot(gs[0])
    ax1.set_facecolor("#0F172A")
    vals = [max(pct, 0), max(100 - pct, 0)]
    if total == 0:
        vals = [0, 100]
    ax1.pie(
        vals,
        colors=["#38BDF8", "#1E293B"],
        startangle=90,
        counterclock=False,
        wedgeprops=dict(width=0.28, edgecolor="#0F172A", linewidth=2),
    )
    ax1.text(0, 0.08, f"{pct}%", ha="center", va="center", fontsize=28, fontweight="bold", color="#F8FAFC")
    ax1.text(0, -0.22, f"{done} из {total} задач", ha="center", va="center", fontsize=11, color="#94A3B8")
    ax1.set_title(f"Успеваемость • {month_label}", fontsize=13, fontweight="bold", color="#F8FAFC", pad=10)

    ax2 = fig.add_subplot(gs[1])
    ax2.set_facecolor("#0F172A")
    for spine in ("top", "right", "bottom"):
        ax2.spines[spine].set_visible(False)
    ax2.spines["left"].set_color("#334155")

    if by_cat:
        items = sorted(by_cat.items(), key=lambda kv: kv[1]["minutes"])
        names = [k for k, _ in items]
        hours = [round(v["minutes"] / 60.0, 1) for _, v in items]
        colors = [v["color"] for _, v in items]
        bars = ax2.barh(names, hours, color=colors, height=0.55)
        ax2.tick_params(axis="y", colors="#E2E8F0", labelsize=11)
        ax2.tick_params(axis="x", colors="#64748B", labelsize=9)
        max_h = max(hours) if hours else 1
        ax2.set_xlim(0, max_h * 1.28)
        for bar, h_val in zip(bars, hours):
            ax2.text(
                bar.get_width() + max_h * 0.03,
                bar.get_y() + bar.get_height() / 2,
                f"{h_val} ч",
                va="center",
                ha="left",
                fontsize=10.5,
                fontweight="bold",
                color="#F8FAFC",
            )
    else:
        ax2.text(0.5, 0.5, "Нет выполненных задач\nза этот период", ha="center", va="center", color="#94A3B8", fontsize=12)
        ax2.set_xticks([])
        ax2.set_yticks([])

    ax2.set_title("Затраченное время по категориям", fontsize=13, fontweight="bold", color="#F8FAFC", pad=10)
    fig.savefig(out, bbox_inches="tight", facecolor="#0F172A")
    plt.close(fig)
    return out
