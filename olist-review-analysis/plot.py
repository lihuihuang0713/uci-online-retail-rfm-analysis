"""从 results 中的汇总表生成 README 的趋势与贡献图。"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter


RESULTS = Path(__file__).resolve().parent / "results"
INK, MUTED, GRID = "#132E42", "#4E6576", "#D8E2E9"
LOW, LATE, OTHER = "#C04922", "#007D75", "#5067A3"


def main():
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    choices = ["Noto Sans CJK SC", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK JP", "SimHei"]
    selected = next((name for name in choices if name in fonts), None)
    if selected is None:
        raise SystemExit("请先安装 Noto Sans CJK SC 或其他受支持的中文字体。")
    plt.rcParams.update({"font.family": selected, "font.size": 12, "text.color": INK,
                         "axes.unicode_minus": False, "axes.labelcolor": MUTED})
    weeks = pd.read_csv(RESULTS / "weekly.csv", parse_dates=["week_start"])
    categories = pd.read_csv(RESULTS / "categories.csv")
    peak = weeks.change_pp.idxmax()
    x = np.arange(len(weeks))
    fig = plt.figure(figsize=(13.4, 4.45), dpi=150, facecolor="white")
    ax = fig.add_axes([.057, .205, .488, .56])
    bars = fig.add_axes([.618, .205, .357, .585])
    fig.text(.018, .892, "每周差评率与延迟率", size=17, weight="bold")
    fig.text(.618, .892, "差评率涨幅分解", size=17, weight="bold")
    fig.text(.975, .895, "单位  ·  百分点", color=MUTED, size=11, ha="right")

    ax.axvspan(peak - 1, peak, color="#FBEFE9", zorder=0)
    for key, label, color, style in [("low_pct", "差评率", LOW, "-"),
                                     ("delay_pct", "延迟率", LATE, "--")]:
        ax.plot(x, weeks[key], label=label, color=color, ls=style, linewidth=2.3)
        ax.scatter(peak, weeks.loc[peak, key], color=color, s=42, ec="white", zorder=4)
    ax.set_xlim(0, len(weeks) - 1)
    ax.set_ylim(0, 32)
    ax.set_yticks([0, 10, 20, 30])
    ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
    ticks = [0, 5, peak, 17, 23, len(weeks) - 1]
    ax.set_xticks(ticks, weeks.week_start.iloc[ticks].dt.strftime("%m/%d"))
    ax.tick_params(length=0, labelsize=10, pad=7, labelcolor=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=.85)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.legend(loc="upper right", bbox_to_anchor=(1.025, 1.12), frameon=False,
              ncols=2, fontsize=11, columnspacing=1.3, handlelength=1.9, handletextpad=.55)
    ax.text(peak, weeks.loc[peak, "low_pct"] + 2.5, f"{weeks.loc[peak, 'low_pct']:.2f}%",
            color=LOW, ha="center", weight="bold", size=12)
    fig.text(.056, .037, "2018 年  ·  按预计送达日归周，横轴为每周一", color=MUTED, size=10)

    rows = [("delay_pp", "品类内延迟率变化", LATE),
            ("within_pp", "同品类、同交付状态下的差评率变化", OTHER),
            ("mix_pp", "品类订单占比变化", "#8599A9")]
    total = categories.total_pp.sum()
    bars.set(xlim=(0, total), ylim=(-.3, 3.1))
    bars.axis("off")
    for y, (field, label, color) in zip([2.05, .89, -.27], rows):
        value = categories[field].sum()
        bars.barh(y + .14, total, height=.205, color="#EDF2F6")
        bars.barh(y + .14, value, height=.205, color=color)
        bars.text(0, y + .42, label, size=12, va="bottom")
        bars.text(total, y + .42, f"{value:+.2f}", size=14, color=INK, ha="right",
                  va="bottom", weight="bold")
    fig.text(.618, .037, f"03/19 当周较上周上升 {total:.2f} 个百分点，按六种替换顺序取平均",
             color=MUTED, size=10)
    fig.savefig(RESULTS / "overview.png", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
