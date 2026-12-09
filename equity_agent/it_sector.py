"""Peer sweep across the NSE-listed Indian IT services companies.

The rest of the engine values one company at a time. This module runs it over a fixed universe and
lays the results side by side, which is what an IT-services peer comparison needs: the six companies
sell much the same thing into the same end markets, so the telling number is rarely the absolute
margin but the gap between TCS and the rest.

    from equity_agent.it_sector import UNIVERSE, sweep, frame
    rows = sweep(UNIVERSE)
    df = frame(rows)

One row per company, every figure on the latest reported year unless the name says otherwise:

* **margins** - gross, EBITDA, operating EBIT, net
* **returns** - ROE, ROCE (pre-tax), ROIC
* **leverage** - debt / equity, net debt, net debt / EBITDA (usually None: the sector is net cash)
* **cash conversion** - FCF / EBITDA, FCF / PAT, CFO / EBITDA
* **multiples** - P/E, EV/EBIT, EV/EBITDA, at the live price
* **valuation** - regression beta vs Nifty 50, WACC, terminal growth, DCF value, target, upside and
  the growth the current price implies (reverse DCF)

Every number comes from the existing engine: ``pipeline.analyse`` for the model and
``ratios`` / ``valuation`` for the definitions. Nothing is recomputed here, so a company in this
table and the same company's own workbook always agree.

A failed ticker never stops the sweep. It comes back as a row with ``error`` set and the rest None,
the same contract ``batch.py`` uses for coverage runs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import ratios
from .errors import BankNotSupported, NetworkError

# Screener.in symbols. LTIMindtree trades as LTIM after the 2022 L&T Infotech / Mindtree merger, so
# its reported history is shorter than the other five. Order is by market cap, largest first, which
# is also the order the charts read in.
UNIVERSE: List[str] = ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "LTIM"]

DISPLAY_NAMES: Dict[str, str] = {
    "TCS": "TCS",
    "INFY": "Infosys",
    "HCLTECH": "HCLTech",
    "WIPRO": "Wipro",
    "TECHM": "Tech Mahindra",
    "LTIM": "LTIMindtree",
}

# Column order of the peer table. Keys match the keys of a row.
COLUMNS: List[str] = [
    "company", "symbol", "price", "market_cap", "year",
    "gross_margin", "ebitda_margin", "ebit_margin", "net_margin",
    "roe", "roce", "roic",
    "debt_to_equity", "net_debt", "net_debt_ebitda",
    "fcf_ebitda", "fcf_pat", "cfo_ebitda",
    "pe", "ev_ebit", "ev_ebitda",
    "beta", "beta_raw", "wacc", "terminal_growth",
    "dcf_value", "target_price", "upside", "reverse_dcf_growth",
]

# Columns held as fractions that read as percentages (see ``to_percent``).
PERCENT_COLUMNS = {"gross_margin", "ebitda_margin", "ebit_margin", "net_margin", "roe", "roce",
                   "roic", "fcf_ebitda", "fcf_pat", "cfo_ebitda", "wacc", "terminal_growth",
                   "upside", "reverse_dcf_growth"}


@dataclass
class SweepRow:
    """One company's row, plus the full ``RunResult`` for anything the table does not carry."""
    symbol: str
    company: str
    values: Dict[str, Optional[float]] = field(default_factory=dict)
    result: Optional[object] = None
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _at(series, i: int):
    """``series[i]`` when it exists, else None. Guards short or empty ratio series."""
    try:
        return series[i]
    except (IndexError, TypeError, KeyError):
        return None


def row_from_result(res, symbol: str) -> Dict[str, Optional[float]]:
    """The peer-table row for one ``RunResult``, on its latest reported year.

    The index is ``fin.n - 1``: the ratio series run reported years first and forecast years after,
    so this is the last actual and never a forecast. Returns that need an opening balance (ROE,
    ROCE, ROIC) are None in a company's first reported year, which ``ratios.on_average`` handles.
    """
    fin, val = res.fin, res.valuation
    i = fin.n - 1
    ext = ratios.extended(res)
    ann = ratios.annual(res)
    mult = ratios.multiples(res, fin.price, ext)
    marg = ratios.margins(res, ext)
    lev = ratios.leverage(res)
    conv = ratios.fcf_conversion(res, ext)
    evebit = ratios.ev_ebit(res, fin.price, ext, mult)

    return {
        "company": DISPLAY_NAMES.get(symbol, fin.name),
        "symbol": symbol,
        "price": fin.price,
        "market_cap": fin.market_cap,
        "year": _at(ann["labels"], i),
        "gross_margin": _at(marg["gross_margin"], i),
        "ebitda_margin": _at(marg["ebitda_margin"], i),
        "ebit_margin": _at(marg["ebit_margin"], i),
        "net_margin": _at(marg["net_margin"], i),
        "roe": _at(ann["roe"], i),
        "roce": _at(ann["roce"], i),
        "roic": _at(ext["roic"], i),
        "debt_to_equity": _at(lev["debt_to_equity"], i),
        "net_debt": _at(lev["net_debt"], i),
        "net_debt_ebitda": _at(lev["net_debt_ebitda"], i),
        "fcf_ebitda": _at(conv["fcf_ebitda"], i),
        "fcf_pat": _at(conv["fcf_pat"], i),
        "cfo_ebitda": _at(conv["cfo_ebitda"], i),
        "pe": val.current_pe,
        "ev_ebit": _at(evebit, i),
        "ev_ebitda": val.current_ev_ebitda,
        "beta": val.beta,
        "beta_raw": val.beta_raw,
        "wacc": val.wacc,
        "terminal_growth": val.terminal_growth,
        "dcf_value": val.dcf_value,
        "target_price": val.target_price,
        "upside": val.upside,
        "reverse_dcf_growth": val.reverse_dcf_growth,
    }


def sweep(symbols: Optional[Sequence[str]] = None, cache_dir="cache", offline: bool = False,
          refresh: bool = False, cfg: Optional[dict] = None, analyse=None,
          on_progress=None) -> List[SweepRow]:
    """Run the engine over ``symbols`` (default ``UNIVERSE``) and return one ``SweepRow`` each.

    Sequential on purpose: Screener.in is rate-limited to roughly one request a second per process,
    which is why ``batch.py`` runs tickers in turn as well. A six-company sweep takes a couple of
    minutes on a cold cache and seconds on a warm one.

    ``analyse`` is injected so tests can run the sweep offline against fixtures; it defaults to
    ``pipeline.analyse``. ``on_progress(symbol, index, total)`` is called before each ticker.
    """
    syms = list(symbols) if symbols is not None else list(UNIVERSE)
    if analyse is None:
        from .pipeline import analyse as analyse  # imported late: pulls in the whole engine
    rows: List[SweepRow] = []
    for n, sym in enumerate(syms, start=1):
        if on_progress is not None:
            on_progress(sym, n, len(syms))
        name = DISPLAY_NAMES.get(sym, sym)
        try:
            res = analyse(sym, cache_dir=cache_dir, offline=offline, refresh=refresh, cfg=cfg)
        except (NetworkError, BankNotSupported) as exc:
            rows.append(SweepRow(sym, name, error=f"{type(exc).__name__}: {exc}"))
            continue
        except Exception as exc:  # one bad ticker must not end the sweep
            rows.append(SweepRow(sym, name, error=f"{type(exc).__name__}: {exc}"))
            continue
        try:
            rows.append(SweepRow(sym, name, values=row_from_result(res, sym), result=res))
        except Exception as exc:
            rows.append(SweepRow(sym, name, result=res,
                                 error=f"row failed: {type(exc).__name__}: {exc}"))
    return rows


def frame(rows: Sequence[SweepRow], failed: bool = False):
    """The peer table as a pandas DataFrame, indexed by company, columns in ``COLUMNS`` order.

    Only rows that ran are included unless ``failed`` is True, which adds the failed tickers with
    every figure None, so the caller sees what is missing rather than a silently shorter table.
    """
    import pandas as pd

    keep = [r for r in rows if r.ok or failed]
    data = []
    for r in keep:
        v = dict(r.values) if r.ok else {"company": r.company, "symbol": r.symbol}
        data.append({c: v.get(c) for c in COLUMNS})
    df = pd.DataFrame(data, columns=COLUMNS)
    return df.set_index("company") if not df.empty else df


def rank(df, column: str, ascending: bool = False):
    """``df`` sorted on one column, blanks last. A peer table is read a column at a time."""
    return df.sort_values(column, ascending=ascending, na_position="last")


def summary(df):
    """Median, min and max of every numeric column: the peer-median line of a comps table."""
    import pandas as pd

    num = df.select_dtypes("number")
    return pd.DataFrame({"median": num.median(), "min": num.min(), "max": num.max()})


def to_percent(df):
    """A display copy with the ratio columns in percentage points rather than fractions.

    Columns are coerced with ``to_numeric`` first. A column every company left blank - most often
    ``reverse_dcf_growth``, where no growth rate in the search range reaches the price - arrives as
    object dtype holding None, and multiplying that raises rather than giving back a blank column.
    """
    import pandas as pd

    out = df.copy()
    for c in PERCENT_COLUMNS:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce") * 100
    return out


def sensitivity_frame(res):
    """One company's WACC x terminal-growth grid as a DataFrame: WACC down the rows, g across.

    The grid itself is ``valuation.sensitivity_grid``, computed by the engine; this only labels it.
    """
    import pandas as pd

    v = res.valuation
    return pd.DataFrame(
        v.sensitivity_grid,
        index=pd.Index([f"{w:.2%}" for w in v.sensitivity_wacc], name="WACC"),
        columns=pd.Index([f"{g:.2%}" for g in v.sensitivity_g], name="terminal growth"),
    )


def reverse_dcf_frame(rows: Sequence[SweepRow]):
    """Implied five-year revenue growth against the model's own forecast growth, per company.

    The gap is the point of a reverse DCF: where the implied rate sits above what the company is
    forecast to compound at, the price carries an expectation the model does not support.
    """
    import pandas as pd

    data = []
    for r in rows:
        if not r.ok or r.result is None:
            continue
        rev = list(r.result.forecast.lines["sales"])
        model = ((rev[-1] / rev[0]) ** (1 / (len(rev) - 1)) - 1) if len(rev) > 1 and rev[0] > 0 else None
        implied = r.values.get("reverse_dcf_growth")
        data.append({"company": r.company, "implied_growth": implied, "model_growth": model,
                     "gap": None if implied is None or model is None else implied - model})
    df = pd.DataFrame(data, columns=["company", "implied_growth", "model_growth", "gap"])
    return df.set_index("company") if not df.empty else df


def write_csv(df, path) -> Path:
    """Write a table to CSV and return the path."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(p)
    return p
