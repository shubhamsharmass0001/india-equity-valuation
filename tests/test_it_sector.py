"""IT-services peer sweep: the added ratios, the sweep assembly, the frames and the charts.

Everything here runs offline against the TCS fixture in tests/fixtures/screener. The sweep takes
its ``analyse`` injected, so no test reaches Screener.in or yfinance.
"""
import matplotlib
import pytest

matplotlib.use("Agg")  # no display in CI; set before pyplot is imported anywhere

from equity_agent import it_charts, it_sector, ratios  # noqa: E402


# --------------------------------------------------------------------------- #
# the added ratio definitions
# --------------------------------------------------------------------------- #
def test_ev_ebit_is_ev_over_operating_ebit(res_tcs):
    """EV/EBIT must use the same EV as EV/EBITDA, so the two differ only by depreciation."""
    ext = ratios.extended(res_tcs)
    price = res_tcs.fin.price
    mult = ratios.multiples(res_tcs, price, ext)
    ev_ebit = ratios.ev_ebit(res_tcs, price, ext, mult)
    assert len(ev_ebit) == len(mult["ev"])
    for ev, ebit, got in zip(mult["ev"], ext["ebit_operating"], ev_ebit):
        if ev is not None and ebit is not None and ebit > 0:
            assert got == pytest.approx(ev / ebit, rel=1e-9)
        else:
            assert got is None


def test_ev_ebit_above_ev_ebitda(res_tcs):
    """EBIT is below EBITDA by depreciation, so EV/EBIT must be the higher multiple."""
    ext = ratios.extended(res_tcs)
    price = res_tcs.fin.price
    mult = ratios.multiples(res_tcs, price, ext)
    ev_ebit = ratios.ev_ebit(res_tcs, price, ext, mult)
    pairs = [(a, b) for a, b in zip(ev_ebit, mult["ev_ebitda"]) if a is not None and b is not None]
    assert pairs, "no year produced both multiples"
    for ebit_mult, ebitda_mult in pairs:
        assert ebit_mult >= ebitda_mult


def test_fcf_conversion_reconciles_to_free_cash_flow(res_tcs):
    """FCF/EBITDA x EBITDA must give back the same free cash flow the Ratios sheet charts."""
    ext = ratios.extended(res_tcs)
    conv = ratios.fcf_conversion(res_tcs, ext)
    L, F = res_tcs.fin.lines, res_tcs.forecast.lines
    ebitda = list(L["ebitda"]) + list(F["ebitda"])
    assert set(conv) == {"fcf_ebitda", "fcf_pat", "cfo_ebitda"}
    for ratio, e, fcf in zip(conv["fcf_ebitda"], ebitda, ext["fcf"]):
        if ratio is not None:
            assert ratio * e == pytest.approx(fcf, rel=1e-9)


def test_leverage_net_debt_definition(res_tcs):
    """Net debt = borrowings - cash - investments, and the ratio is None when the company is net cash."""
    lev = ratios.leverage(res_tcs)
    L, F = res_tcs.fin.lines, res_tcs.forecast.lines
    cat = lambda k: list(L[k]) + list(F[k])  # noqa: E731
    for nd, d, c, i in zip(lev["net_debt"], cat("borrowings"), cat("cash"), cat("investments")):
        assert nd == pytest.approx(d - c - i, rel=1e-9)
    for nd, ratio in zip(lev["net_debt"], lev["net_debt_ebitda"]):
        if nd <= 0:
            assert ratio is None


def test_leverage_debt_to_equity(res_tcs):
    lev = ratios.leverage(res_tcs)
    L, F = res_tcs.fin.lines, res_tcs.forecast.lines
    debt = list(L["borrowings"]) + list(F["borrowings"])
    equity = list(L["total_equity"]) + list(F["total_equity"])
    for got, d, e in zip(lev["debt_to_equity"], debt, equity):
        assert got == (pytest.approx(d / e, rel=1e-9) if e > 0 else None)


def test_margins_match_the_existing_definitions(res_tcs):
    """The margin helper must not re-define gross or net margin: it reuses annual/extended."""
    ext = ratios.extended(res_tcs)
    marg = ratios.margins(res_tcs, ext)
    assert marg["gross_margin"] == ratios.annual(res_tcs)["gross_margin"]
    assert marg["net_margin"] == ext["net_margin"]
    assert marg["ebit_margin"][0] is None or marg["ebit_margin"][0] <= marg["ebitda_margin"][0]


def test_added_ratios_do_not_touch_the_excel_row_labels():
    """The Ratios sheet is unchanged: the new functions are deliberately not sheet rows."""
    for key in ("ev_ebit", "fcf_conversion", "debt_to_equity", "net_debt_ebitda"):
        assert key not in ratios.EXTENDED_LABELS
        assert key not in ratios.MULTIPLE_LABELS
        assert key not in ratios.IMPLIED_LABELS


# --------------------------------------------------------------------------- #
# the sweep
# --------------------------------------------------------------------------- #
def test_universe_is_the_six_it_companies():
    assert it_sector.UNIVERSE == ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "LTIM"]
    assert set(it_sector.DISPLAY_NAMES) == set(it_sector.UNIVERSE)


def test_row_from_result_fills_every_column(res_tcs):
    row = it_sector.row_from_result(res_tcs, "TCS")
    assert set(row) == set(it_sector.COLUMNS)
    assert row["company"] == "TCS"
    assert row["price"] == res_tcs.fin.price
    assert row["wacc"] == res_tcs.valuation.wacc
    assert row["beta"] == res_tcs.valuation.beta
    assert row["dcf_value"] == res_tcs.valuation.dcf_value
    assert row["reverse_dcf_growth"] == res_tcs.valuation.reverse_dcf_growth


def test_row_uses_the_last_reported_year_not_a_forecast(res_tcs):
    """The index must be fin.n - 1: the ratio series run actuals first, forecasts after."""
    row = it_sector.row_from_result(res_tcs, "TCS")
    labels = ratios.annual(res_tcs)["labels"]
    assert row["year"] == labels[res_tcs.fin.n - 1]
    assert row["roe"] == ratios.annual(res_tcs)["roe"][res_tcs.fin.n - 1]


def test_sweep_runs_every_symbol_in_order(res_tcs):
    seen = []

    def fake(symbol, **kw):
        seen.append(symbol)
        return res_tcs

    rows = it_sector.sweep(["TCS", "INFY"], analyse=fake)
    assert seen == ["TCS", "INFY"]
    assert [r.symbol for r in rows] == ["TCS", "INFY"]
    assert [r.company for r in rows] == ["TCS", "Infosys"]
    assert all(r.ok for r in rows)


def test_sweep_reports_progress(res_tcs):
    calls = []
    it_sector.sweep(["TCS", "INFY"], analyse=lambda s, **kw: res_tcs,
                    on_progress=lambda s, n, t: calls.append((s, n, t)))
    assert calls == [("TCS", 1, 2), ("INFY", 2, 2)]


def test_one_failed_ticker_never_stops_the_sweep(res_tcs):
    def fake(symbol, **kw):
        if symbol == "WIPRO":
            raise RuntimeError("Screener returned nothing")
        return res_tcs

    rows = it_sector.sweep(["TCS", "WIPRO", "LTIM"], analyse=fake)
    assert [r.ok for r in rows] == [True, False, True]
    bad = rows[1]
    assert bad.values == {}
    assert "Screener returned nothing" in bad.error
    assert bad.company == "Wipro"


def test_sweep_defaults_to_the_universe(res_tcs):
    rows = it_sector.sweep(analyse=lambda s, **kw: res_tcs)
    assert [r.symbol for r in rows] == it_sector.UNIVERSE


# --------------------------------------------------------------------------- #
# the frames
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def rows_three(res_tcs):
    def fake(symbol, **kw):
        if symbol == "WIPRO":
            raise RuntimeError("boom")
        return res_tcs

    return it_sector.sweep(["TCS", "INFY", "WIPRO"], analyse=fake)


def test_frame_drops_failed_rows_by_default(rows_three):
    df = it_sector.frame(rows_three)
    assert list(df.index) == ["TCS", "Infosys"]
    assert list(df.columns) == [c for c in it_sector.COLUMNS if c != "company"]


def test_frame_can_keep_failed_rows(rows_three):
    df = it_sector.frame(rows_three, failed=True)
    assert list(df.index) == ["TCS", "Infosys", "Wipro"]
    assert df.loc["Wipro", "roe"] is None or df.loc["Wipro"].isna()["roe"]


def test_to_percent_scales_only_the_ratio_columns(rows_three):
    df = it_sector.frame(rows_three)
    pct = it_sector.to_percent(df)
    assert pct.loc["TCS", "roe"] == pytest.approx(df.loc["TCS", "roe"] * 100)
    assert pct.loc["TCS", "pe"] == df.loc["TCS", "pe"]
    assert pct.loc["TCS", "price"] == df.loc["TCS", "price"]


def test_to_percent_survives_an_all_blank_column(rows_three):
    """A column no company filled stays object dtype holding None; scaling it must not raise.

    ``reverse_dcf_growth`` is the real case: when no growth rate in the search range reaches the
    price, every company comes back None and the column never becomes numeric.
    """
    df = it_sector.frame(rows_three)
    df["reverse_dcf_growth"] = None
    pct = it_sector.to_percent(df)
    assert pct["reverse_dcf_growth"].isna().all()


def test_charts_survive_an_all_blank_column(rows_three):
    """Medians are taken on coerced columns, so an empty one gives no median rather than raising."""
    df = it_sector.frame(rows_three)
    df["pe"] = None
    fig = it_charts.multiples_chart(df)
    assert fig.axes
    fig.clf()


def test_summary_gives_median_min_max(rows_three):
    s = it_sector.summary(it_sector.frame(rows_three))
    assert list(s.columns) == ["median", "min", "max"]
    assert "roce" in s.index


def test_rank_sorts_and_puts_blanks_last(rows_three):
    df = it_sector.frame(rows_three)
    assert list(it_sector.rank(df, "roe").index) == list(df.sort_values("roe", ascending=False).index)


def test_sensitivity_frame_matches_the_engine_grid(res_tcs):
    sf = it_sector.sensitivity_frame(res_tcs)
    v = res_tcs.valuation
    assert sf.shape == (len(v.sensitivity_wacc), len(v.sensitivity_g))
    assert sf.index.name == "WACC"
    assert sf.columns.name == "terminal growth"


def test_reverse_dcf_frame_gap_is_implied_minus_model(rows_three):
    rdf = it_sector.reverse_dcf_frame(rows_three)
    assert list(rdf.index) == ["TCS", "Infosys"]
    for _, r in rdf.iterrows():
        if r["implied_growth"] is not None and r["model_growth"] is not None:
            assert r["gap"] == pytest.approx(r["implied_growth"] - r["model_growth"])


def test_write_csv_round_trips(rows_three, tmp_path):
    import pandas as pd

    p = it_sector.write_csv(it_sector.frame(rows_three), tmp_path / "sub" / "peers.csv")
    assert p.exists()
    assert list(pd.read_csv(p)["company"]) == ["TCS", "Infosys"]


# --------------------------------------------------------------------------- #
# the charts
# --------------------------------------------------------------------------- #
def test_every_chart_builds(rows_three, res_tcs):
    df = it_sector.frame(rows_three)
    rdf = it_sector.reverse_dcf_frame(rows_three)
    for fig in (it_charts.margin_chart(df), it_charts.returns_chart(df),
                it_charts.multiples_chart(df), it_charts.conversion_chart(df),
                it_charts.reverse_dcf_chart(rdf), it_charts.sensitivity_chart(res_tcs)):
        assert fig.axes, "chart produced no axes"
        fig.clf()


def test_save_all_writes_the_expected_files(rows_three, tmp_path):
    df = it_sector.frame(rows_three)
    rdf = it_sector.reverse_dcf_frame(rows_three)
    ok = [r for r in rows_three if r.ok]
    written = it_charts.save_all(df, rows=ok, rdf=rdf, out_dir=tmp_path / "charts", dpi=60)
    names = {p.name for p in written}
    assert {"margins.png", "returns_roe_roce.png", "multiples_pe_ev_ebit.png",
            "fcf_conversion.png", "reverse_dcf.png"} <= names
    assert "sensitivity_tcs.png" in names
    assert all(p.exists() and p.stat().st_size > 0 for p in written)


def test_company_colours_cover_the_universe():
    for sym in it_sector.UNIVERSE:
        assert it_sector.DISPLAY_NAMES[sym] in it_charts.COMPANY_COLOURS


# --------------------------------------------------------------------------- #
# the CLI flag
# --------------------------------------------------------------------------- #
def test_it_sector_flag_parses():
    from equity_agent.cli import build_parser

    args = build_parser().parse_args(["--it-sector"])
    assert args.it_sector is True
    assert args.ticker is None


def test_it_sector_is_exclusive_with_ticker():
    from equity_agent.cli import build_parser

    with pytest.raises(SystemExit):
        build_parser().parse_args(["--it-sector", "--ticker", "TCS"])


def test_it_symbols_overrides_the_universe():
    from equity_agent.cli import build_parser

    args = build_parser().parse_args(["--it-sector", "--it-symbols", "TCS,INFY", "--no-charts"])
    assert args.it_symbols == "TCS,INFY"
    assert args.no_charts is True
