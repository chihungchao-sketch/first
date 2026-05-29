"""Recipe loader + schema + inherits tests."""
from __future__ import annotations

from pathlib import Path

import pytest

from easymeas.engine.recipe import (
    Recipe,
    list_builtin_recipes,
    load_recipe,
    recipe_to_sweep,
    rename_smu_to_role,
)


# === 內建 recipe 的存在性與載入 ===


def test_builtin_recipes_discovered():
    ids = list_builtin_recipes()
    assert "classic.idvg_basic" in ids
    assert "application.vth_max_gm" in ids


def test_load_classic_idvg_basic():
    r = load_recipe("classic.idvg_basic")
    assert isinstance(r, Recipe)
    assert r.recipe_id == "classic.idvg_basic"
    assert "gate" in r.channels
    assert "drain" in r.channels
    assert r.primary_sweep.channel == "gate"
    assert r.primary_sweep.points == 51
    assert len(r.constants) == 1
    assert r.constants[0].channel == "drain"
    assert r.extraction == []


def test_load_application_vth_with_inheritance():
    """vth_max_gm 繼承 idvg_basic,所以 channels / primary_sweep / constants 都該存在。"""
    r = load_recipe("application.vth_max_gm")
    # 自身的 id
    assert r.recipe_id == "application.vth_max_gm"
    # 從 parent 繼承
    assert "gate" in r.channels
    assert "drain" in r.channels
    assert r.primary_sweep.points == 51
    assert len(r.constants) == 1
    # 自身定義
    assert len(r.extraction) == 5
    methods = [e.method for e in r.extraction]
    assert "vth_max_gm" in methods
    assert "gm_max" in methods
    assert "subthreshold_slope" in methods
    assert "ion_ioff" in methods


# === 錯誤處理 ===


def test_load_unknown_recipe_raises():
    with pytest.raises(FileNotFoundError):
        load_recipe("classic.does_not_exist")


def test_recipe_id_format_validation():
    """Recipe id 必須 category.name 格式。"""
    with pytest.raises(ValueError):
        load_recipe("no_dot_in_name")


# === Schema 驗證 ===


def test_schema_extra_field_rejected(tmp_path):
    """extra='forbid' 應該拒絕未知欄位。"""
    bad = tmp_path / "bad.yaml"
    bad.write_text("""
schema_version: 1
recipe_id: test.bad
unknown_field: oops
channels:
  gate:
    role: gate
primary_sweep:
  channel: gate
  start: 0
  stop: 1
  points: 11
""", encoding="utf-8")
    with pytest.raises(Exception):  # pydantic validation error
        load_recipe(str(bad))


def test_schema_points_below_2_rejected(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("""
schema_version: 1
recipe_id: test.toofew
channels:
  gate:
    role: gate
primary_sweep:
  channel: gate
  start: 0
  stop: 1
  points: 1
""", encoding="utf-8")
    with pytest.raises(Exception):
        load_recipe(str(bad))


# === Recipe → driver 參數轉換 ===


def test_recipe_to_sweep_default_mapping():
    r = load_recipe("classic.idvg_basic")
    sweep, constants, mapping = recipe_to_sweep(r)
    # 預設 gate → SMU1, drain → SMU2
    assert sweep.channel.channel_id == "SMU1"
    assert sweep.start == 0.0
    assert sweep.stop == 5.0
    assert sweep.points == 51
    assert len(constants) == 1
    assert constants[0].channel.channel_id == "SMU2"
    assert constants[0].value == 0.1
    assert mapping == {"gate": "SMU1", "drain": "SMU2"}


def test_recipe_to_sweep_custom_mapping():
    r = load_recipe("classic.idvg_basic")
    custom = {"gate": "SMU3", "drain": "SMU4"}
    sweep, constants, mapping = recipe_to_sweep(r, role_to_smu=custom)
    assert sweep.channel.channel_id == "SMU3"
    assert constants[0].channel.channel_id == "SMU4"
    assert mapping == custom


def test_rename_smu_to_role():
    import pandas as pd
    df = pd.DataFrame({"SMU1.V": [0, 1], "SMU1.I": [1e-12, 1e-12],
                       "SMU2.V": [0.1, 0.1], "SMU2.I": [0, 1e-3]})
    out = rename_smu_to_role(df, {"gate": "SMU1", "drain": "SMU2"})
    assert "gate.V" in out.columns
    assert "drain.I" in out.columns
    assert "SMU1.V" not in out.columns
