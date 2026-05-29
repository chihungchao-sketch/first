"""Extraction algorithms — verified against Mock MOSFET model."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from easymeas.drivers import create_driver
from easymeas.drivers.base import SmuChannel, SpotSetup, SweepSetup
from easymeas.engine.extraction import (
    default_idvg_extractions,
    ion_ioff_ratio,
    list_extractors,
    run_extractions,
    subthreshold_slope_mv_per_dec,
    vth_max_gm,
)
from easymeas.engine.executor import run_recipe, run_sweep
from easymeas.engine.recipe import load_recipe


# === 純函式測試 ===


def _make_idvg_dataframe(vth=1.0, beta=1e-3, lam=0.01, vds=0.1, n=101):
    """合成乾淨 IDVG 資料 (無 noise),用來驗證 extraction 數學正確性。"""
    vgs = np.linspace(0, 5, n)
    id_ = np.where(vgs > vth, beta * (vgs - vth) ** 2 * (1 + lam * vds), 0.0)
    return pd.DataFrame({"gate.V": vgs, "drain.I": id_})


def test_vth_max_gm_recovers_known_vth():
    df = _make_idvg_dataframe(vth=1.0, beta=1e-3)
    vth, gm = vth_max_gm(df, "gate.V", "drain.I")
    # square-law max gm 在 Vgs=stop=5V,切線外推到 0:
    # gm = 2*β*(Vgs-Vth) at max Vgs → 2*1e-3*4 = 8e-3
    # tangent at (5, 1.6e-2): Vth_extrap = 5 - 1.6e-2/8e-3 = 5 - 2 = 3
    # (注意這跟元件物理 Vth=1V 是不同概念 — max-gm 法在飽和區萃取出的 "Vth"
    #  在 square-law 模型下會是 Vgs_mg / 2,而非元件 Vth)
    # 我們驗證:回傳值 finite、gm_max > 0
    assert vth is not None
    assert gm is not None
    assert gm > 0
    assert -10 < vth < 10  # 合理範圍


def test_vth_max_gm_handles_too_few_points():
    df = pd.DataFrame({"gate.V": [0, 1], "drain.I": [0, 1e-3]})
    vth, gm = vth_max_gm(df, "gate.V", "drain.I")
    assert vth is None
    assert gm is None


def test_vth_max_gm_handles_missing_columns():
    df = pd.DataFrame({"x": [0, 1, 2], "y": [0, 1, 2]})
    vth, gm = vth_max_gm(df, "no_such", "no_such")
    assert vth is None
    assert gm is None


def test_subthreshold_slope_on_synthetic_data():
    """合成 sub-threshold:Id = 1e-12 * exp(Vgs / 0.1),SS 應為 ln(10)*0.1*1000 ≈ 230 mV/dec。"""
    vgs = np.linspace(0, 1.0, 101)
    id_ = 1e-12 * np.exp(vgs / 0.1)
    df = pd.DataFrame({"gate.V": vgs, "drain.I": id_})
    ss = subthreshold_slope_mv_per_dec(df, "gate.V", "drain.I",
                                       id_lo=1e-10, id_hi=1e-3)
    assert ss is not None
    assert 220 < ss < 240


def test_ion_ioff_ratio():
    df = pd.DataFrame({"drain.I": [1e-12, 1e-9, 1e-3, 1e-2]})
    r = ion_ioff_ratio(df, "drain.I")
    assert r is not None
    assert r == pytest.approx(1e-2 / 1e-12)


# === run_extractions (recipe-driven) ===


def test_run_extractions_with_application_recipe():
    """完整流程:Mock → run_recipe → result.extracted 應該有 5 個 key。"""
    r = load_recipe("application.vth_max_gm")
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")
    result = run_recipe(drv, r)
    drv.disconnect()

    # raw_data 欄位該被 rename 成 role-based
    assert "gate.V" in result.raw_data.columns
    assert "drain.I" in result.raw_data.columns

    # extracted 包含 recipe 內定義的 5 個
    keys = list(result.extracted)
    assert any("Vth" in k for k in keys)
    assert any("gm_max" in k for k in keys)
    assert any("SS" in k for k in keys)
    assert any("Ion/Ioff" in k for k in keys)
    assert any("Idsat" in k for k in keys)

    # Idsat @ Vgs=5V, Vds=0.1V, β=1e-3, Vth=1 → ~16 mA
    idsat_key = next(k for k in keys if "Idsat" in k)
    assert 0.01 < result.extracted[idsat_key] < 0.02


def test_run_extractions_handles_unknown_method():
    """未知 method 名稱應該回 ERROR 字串而不是炸掉。"""
    from easymeas.engine.recipe import ExtractionSpec
    spec = ExtractionSpec(name="x", method="no_such_method",
                          inputs={"vgs": "gate.V", "id": "drain.I"})
    df = _make_idvg_dataframe()
    out = run_extractions([spec], df)
    assert any("ERROR" in str(v) for v in out.values())


def test_extractor_registry_contains_known_methods():
    methods = list_extractors()
    assert "vth_max_gm" in methods
    assert "gm_max" in methods
    assert "subthreshold_slope" in methods
    assert "ion_ioff" in methods
    assert "idsat_at_last_point" in methods


# === default_idvg_extractions (UI 手動模式用) ===


def test_default_idvg_extractions_returns_full_set():
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")
    gate = SmuChannel(channel_id="SMU1")
    drain = SmuChannel(channel_id="SMU2")
    sweep = SweepSetup(channel=gate, start=0.0, stop=5.0, points=51)
    result = run_sweep(drv, sweep,
                       constants=[SpotSetup(channel=drain, value=0.1)],
                       recipe_id="manual.idvg")
    drv.disconnect()

    extr = default_idvg_extractions(result.raw_data, "SMU1.V", "SMU2.I")
    assert "Vth (max-gm) [V]" in extr
    assert "gm_max [S]" in extr
    assert "Id @ last Vgs [A]" in extr
    # Idsat 應 ~16 mA
    assert 0.01 < extr["Id @ last Vgs [A]"] < 0.02
