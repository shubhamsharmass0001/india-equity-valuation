"""Matplotlib exhibits for the IT-services peer sweep.

Five charts, each answering one question a sector note has to answer:

* ``margin_chart``      - who earns more per rupee of revenue, and at which line
* ``returns_chart``     - ROE against ROCE: how much of a high ROE is leverage rather than returns
* ``multiples_chart``   - P/E against EV/EBIT, with the peer median, so a re-rating is visible
* ``conversion_chart``  - how much EBITDA each company turns into free cash
* ``sensitivity_chart`` - one company's DCF value across the WACC x terminal-growth grid
* ``reverse_dcf_chart`` - implied growth against forecast growth, per company

Every function takes the output of ``it_sector`` and returns a ``matplotlib.figure.Figure``, so a
caller can show it, restyle it or save it. ``save_all`` writes the set to a directory as PNGs.

The backend is left alone on import. ``save_all`` switches to Agg only when no display is
configured, so these import cleanly inside a test run or a container.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Sequence

# A single palette so the six companies keep one colour across every exhibit.
COMPANY_COLOURS: Dict[str, str] = {
    "TCS": "#1f4e79",
    "Infosys": "#2e75b6",
    "HCLTech": "#548235",
    "Wipro": "#bf8f00",
    "Tech Mahindra": "#c55a11",
    "LTIMindtree": "#7030a0",
}
GREY = "#595959"
MEDIAN_LINE = "#c00000"


def _colours(labels: Sequence[str]) -> List[str]:
    return [COMPANY_COLOURS.get(x, GREY) for x in labels]


def _num(df, column: str):
    """One column as a numeric Series, blanks as NaN.

    A column every company left blank arrives as object dtype holding None. matplotlib copes with
    that, but ``Series.median`` on object dtype raises, so every read goes through here.
    """
    import pandas as pd

    return pd.to_numeric(df[column], errors="coerce")


def _fig(width: float = 9.0, height: float = 5.0):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(width, height))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", color="#d9d9d9", linewidth=0.6)
    ax.set_axisbelow(True)
    return fig, ax


def _pct_axis(ax, axis: str = "y") -> None:
    from matplotlib.ticker import FuncFormatter

    fmt = FuncFormatter(lambda v, _: f"{v:.0%}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def margin_chart(df, keys: Optional[Sequence[str]] = None):
    """Grouped bars: gross, EBITDA, EBIT and net margin for every company.

    Grouped rather than stacked because the four margins are nested, not additive: stacking them
    would double-count revenue.
    """
    import numpy as np

    keys = list(keys or ["gross_margin", "ebitda_margin", "ebit_margin", "net_margin"])
    labels = {"gross_margin": "Gross", "ebitda_margin": "EBITDA", "ebit_margin": "EBIT",
              "net_margin": "Net"}
    names = list(df.index)
    fig, ax = _fig(10.0, 5.0)
    x = np.arange(len(names), dtype=float)
    w = 0.8 / max(len(keys), 1)
    for n, k in enumerate(keys):
        ax.bar(x + n * w - 0.4 + w / 2, _num(df, k).values, width=w,
               label=labels.get(k, k), edgecolor="white", linewidth=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=20, ha="right")
    ax.set_ylabel("margin on revenue")
    ax.set_title("Profitability by line, latest reported year")
    _pct_axis(ax)
    ax.legend(frameon=False, ncol=len(keys))
    fig.tight_layout()
    return fig


def returns_chart(df):
    """ROE against ROCE, one labelled point per company, with a 45-degree line.

    A point well above the line earns its ROE partly from leverage: ROCE is pre-tax and on capital
    employed, ROE is post-tax and on equity alone. For a net-cash sector the two sit close together,
    so a company drifting off the line is the thing worth explaining.
    """
    fig, ax = _fig(7.0, 6.0)
    names = list(df.index)
    xs = _num(df, "roce").values
    ys = _num(df, "roe").values
    ax.scatter(xs, ys, s=130, c=_colours(names), zorder=3, edgecolor="white", linewidth=1.2)
    for name, x, y in zip(names, xs, ys):
        if x == x and y == y:  # skip NaN
            ax.annotate(name, (x, y), textcoords="offset points", xytext=(8, 5), fontsize=9)
    finite = [v for v in list(xs) + list(ys) if v == v]
    if finite:
        lo, hi = min(finite) * 0.9, max(finite) * 1.1
        ax.plot([lo, hi], [lo, hi], color=GREY, linewidth=0.9, linestyle="--", zorder=1)
    ax.set_xlabel("ROCE (pre-tax, on average capital employed)")
    ax.set_ylabel("ROE (post-tax, on average equity)")
    ax.set_title("Returns: ROE against ROCE")
    _pct_axis(ax, "x")
    _pct_axis(ax, "y")
    fig.tight_layout()
    return fig


def multiples_chart(df):
    """P/E against EV/EBIT, with the peer median on both axes.

    EV/EBIT rather than EV/EBITDA: depreciation differs across the six with leases and capitalised
    development, and EBITDA hides that. The median lines split the chart into quadrants, so a
    company cheap on one multiple and dear on the other stands out.
    """
    fig, ax = _fig(7.5, 6.0)
    names = list(df.index)
    xs = _num(df, "ev_ebit").values
    ys = _num(df, "pe").values
    ax.scatter(xs, ys, s=130, c=_colours(names), zorder=3, edgecolor="white", linewidth=1.2)
    for name, x, y in zip(names, xs, ys):
        if x == x and y == y:
            ax.annotate(name, (x, y), textcoords="offset points", xytext=(8, 5), fontsize=9)
    mx, my = _num(df, "ev_ebit").median(), _num(df, "pe").median()
    if mx == mx:
        ax.axvline(mx, color=MEDIAN_LINE, linewidth=0.9, linestyle=":",
                   label=f"peer median EV/EBIT {mx:.1f}x")
    if my == my:
        ax.axhline(my, color=MEDIAN_LINE, linewidth=0.9, linestyle="--",
                   label=f"peer median P/E {my:.1f}x")
    ax.set_xlabel("EV / operating EBIT (x)")
    ax.set_ylabel("trailing P/E (x)")
    ax.set_title("Peer multiples at the current price")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    return fig


def conversion_chart(df):
    """FCF / EBITDA and FCF / PAT per company, with the peer median marked.

    Cash conversion is where an IT services model is actually tested: revenue can be booked on
    milestones, so a company whose FCF lags its PAT is carrying receivables, not earning cash.
    """
    import numpy as np

    names = list(df.index)
    fig, ax = _fig(9.5, 5.0)
    x = np.arange(len(names), dtype=float)
    ax.bar(x - 0.2, _num(df, "fcf_ebitda").values, width=0.4, label="FCF / EBITDA",
           color="#2e75b6", edgecolor="white", linewidth=0.5)
    ax.bar(x + 0.2, _num(df, "fcf_pat").values, width=0.4, label="FCF / PAT",
           color="#bf8f00", edgecolor="white", linewidth=0.5)
    med = _num(df, "fcf_pat").median()
    if med == med:
        ax.axhline(med, color=MEDIAN_LINE, linewidth=0.9, linestyle="--",
                   label=f"peer median FCF/PAT {med:.0%}")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=20, ha="right")
    ax.set_ylabel("free cash flow (CFO - capex) as a share of profit")
    ax.set_title("Free cash flow conversion, latest reported year")
    _pct_axis(ax)
    ax.legend(frameon=False)
    fig.tight_layout()
    return fig


def sensitivity_chart(res, title: Optional[str] = None):
    """Heat map of one company's DCF value per share across the WACC x terminal-growth grid.

    Cells are annotated with the value and the current price is named in the subtitle, so the
    reader can see which corner of the grid the market is standing in.
    """
    import numpy as np

    v = res.valuation
    grid = np.array([[float("nan") if c is None else c for c in row] for row in v.sensitivity_grid],
                    dtype=float)
    fig, ax = _fig(8.5, 6.0)
    ax.grid(False)
    im = ax.imshow(grid, cmap="RdYlGn", aspect="auto")
    ax.set_xticks(range(len(v.sensitivity_g)))
    ax.set_xticklabels([f"{g:.1%}" for g in v.sensitivity_g])
    ax.set_yticks(range(len(v.sensitivity_wacc)))
    ax.set_yticklabels([f"{w:.1%}" for w in v.sensitivity_wacc])
    ax.set_xlabel("terminal growth")
    ax.set_ylabel("WACC")
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            if grid[i, j] == grid[i, j]:
                ax.text(j, i, f"{grid[i, j]:,.0f}", ha="center", va="center", fontsize=8,
                        color="#1a1a1a")
    name = title or getattr(res.fin, "name", "")
    ax.set_title(f"{name}: DCF value per share\nWACC {v.wacc:.2%}, g {v.terminal_growth:.2%}, "
                 f"price Rs {res.fin.price:,.0f}")
    fig.colorbar(im, ax=ax, label="value per share (Rs)")
    fig.tight_layout()
    return fig


def reverse_dcf_chart(rdf):
    """Implied five-year growth against the model's forecast growth, per company.

    Bars above the forecast line are the companies where the price is already paying for growth the
    model does not forecast. This is the reverse DCF read the right way round: not a valuation, a
    statement of what has to be true.
    """
    import numpy as np

    names = list(rdf.index)
    fig, ax = _fig(9.5, 5.0)
    x = np.arange(len(names), dtype=float)
    ax.bar(x - 0.2, _num(rdf, "implied_growth").values, width=0.4,
           label="growth implied by the price", color="#c00000", edgecolor="white", linewidth=0.5)
    ax.bar(x + 0.2, _num(rdf, "model_growth").values, width=0.4,
           label="model forecast growth", color="#2e75b6", edgecolor="white", linewidth=0.5)
    ax.axhline(0, color=GREY, linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=20, ha="right")
    ax.set_ylabel("revenue CAGR over the explicit forecast")
    ax.set_title("Reverse DCF: what the price is paying for")
    _pct_axis(ax)
    ax.legend(frameon=False)
    fig.tight_layout()
    return fig


def save_all(df, rows=None, rdf=None, out_dir="output/it_sector", dpi: int = 150) -> List[Path]:
    """Write the peer charts to ``out_dir`` as PNGs and return the paths written.

    ``rows`` adds one sensitivity heat map per company that ran; ``rdf`` adds the reverse-DCF
    chart. Figures are closed as they are written, so a six-company sweep does not hold the whole
    set in memory.
    """
    import matplotlib

    if not matplotlib.get_backend():
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []

    def _save(fig, name: str) -> None:
        p = out / name
        fig.savefig(p, dpi=dpi, bbox_inches="tight")
        plt.close(fig)
        written.append(p)

    if df is not None and len(df):
        _save(margin_chart(df), "margins.png")
        _save(returns_chart(df), "returns_roe_roce.png")
        _save(multiples_chart(df), "multiples_pe_ev_ebit.png")
        _save(conversion_chart(df), "fcf_conversion.png")
    if rdf is not None and len(rdf):
        _save(reverse_dcf_chart(rdf), "reverse_dcf.png")
    for r in rows or []:
        if getattr(r, "ok", False) and r.result is not None:
            _save(sensitivity_chart(r.result, r.company),
                  f"sensitivity_{r.symbol.lower()}.png")
    return written
