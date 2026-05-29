"""Recipe system — YAML schema + loader + inherits resolver.

差異化 #2 (Raytrex SOP 庫) 的基礎。Recipe 內容定義「要量什麼 + 要萃取什麼」,
讓 Raytrex 已調好的量測 SOP 可以變成檔案分享、版控、被客戶套用。
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Literal, Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ..drivers.base import SmuChannel, SpotSetup, SweepSetup


BUILTIN_RECIPES_DIR = Path(__file__).resolve().parents[1] / "recipes"

# === Role → SMU channel mapping ===
# MVP 階段固定映射;Phase 4 加 channel mapping UI 讓使用者自訂
DEFAULT_ROLE_TO_SMU: dict[str, str] = {
    "gate": "SMU1",
    "drain": "SMU2",
    "source": "SMU3",
    "bulk": "SMU4",
}


# === Pydantic schema ===


class ChannelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    mode: Literal["V_force_I_measure", "I_force_V_measure"] = "V_force_I_measure"
    compliance: float = 0.1


class SweepSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: str  # 對應 channels dict 的 key (e.g. 'gate')
    start: float
    stop: float
    points: int = Field(ge=2)
    step_mode: Literal["linear", "log"] = "linear"


class ConstantSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: str
    value: float


class ExtractionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    method: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    output_unit: Optional[str] = None


class CapabilityRequirements(BaseModel):
    model_config = ConfigDict(extra="allow")
    smu_channels: int = 1
    supports_linear_sweep: bool = True
    supports_log_sweep: bool = False


class Recipe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    recipe_id: str
    inherits: Optional[str] = None
    display_name: dict[str, str] = Field(default_factory=dict)
    description: dict[str, str] = Field(default_factory=dict)
    required_capabilities: CapabilityRequirements = Field(
        default_factory=CapabilityRequirements
    )
    channels: dict[str, ChannelSpec] = Field(default_factory=dict)
    primary_sweep: SweepSpec
    constants: list[ConstantSpec] = Field(default_factory=list)
    measure: list[str] = Field(default_factory=list)
    extraction: list[ExtractionSpec] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


# === Loader ===


def _recipe_id_to_path(recipe_id: str, search_dir: Path = BUILTIN_RECIPES_DIR) -> Path:
    """'application.vth_max_gm' → recipes/application/vth_max_gm.yaml"""
    parts = recipe_id.split(".")
    if len(parts) < 2:
        raise ValueError(
            f"Recipe id 必須包含 category.name 至少兩段,例如 'classic.idvg_basic';得到 {recipe_id!r}"
        )
    category = parts[0]
    name = ".".join(parts[1:])
    return search_dir / category / f"{name}.yaml"


def _load_raw_yaml(recipe_id_or_path: str | Path) -> dict[str, Any]:
    """載入 yaml 為 dict,不做 pydantic 驗證 (留給 caller)。"""
    p = Path(recipe_id_or_path)
    if not p.exists():
        # 試 built-in recipe id
        p = _recipe_id_to_path(str(recipe_id_or_path))
        if not p.exists():
            raise FileNotFoundError(
                f"找不到 recipe: {recipe_id_or_path} "
                f"(也試了 {p})"
            )
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Recipe yaml 必須是 mapping,在 {p}")
    return data


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursive merge — override 蓋掉 base 的同 key,dict 則遞迴 merge。
    list 採整體替換 (避免合併語意不清)。
    """
    out = copy.deepcopy(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_recipe(
    recipe_id_or_path: str | Path,
    search_dir: Path | None = None,
) -> Recipe:
    """載入 recipe (含 inherits 解析)。"""
    raw = _load_raw_yaml(recipe_id_or_path)
    raw = _resolve_inherits(raw, search_dir or BUILTIN_RECIPES_DIR, _visited=set())
    return Recipe.model_validate(raw)


def _resolve_inherits(
    raw: dict[str, Any],
    search_dir: Path,
    _visited: set[str],
) -> dict[str, Any]:
    parent_id = raw.get("inherits")
    if not parent_id:
        raw.pop("inherits", None)
        return raw
    if parent_id in _visited:
        raise ValueError(f"Recipe inherits 形成循環: {parent_id}")
    _visited.add(parent_id)

    parent_raw = _load_raw_yaml(parent_id)
    parent_raw = _resolve_inherits(parent_raw, search_dir, _visited)
    merged = _deep_merge(parent_raw, raw)
    merged.pop("inherits", None)
    # 子 recipe 應該用自己的 id
    merged["recipe_id"] = raw["recipe_id"]
    return merged


def list_builtin_recipes(search_dir: Path | None = None) -> list[str]:
    """掃描內建 recipe library,回傳所有 recipe_id 清單。"""
    base = search_dir or BUILTIN_RECIPES_DIR
    if not base.exists():
        return []
    ids: list[str] = []
    for yml in base.rglob("*.yaml"):
        try:
            data = yaml.safe_load(yml.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "recipe_id" in data:
                ids.append(data["recipe_id"])
        except Exception:
            continue
    return sorted(ids)


# === Recipe → driver call mapping ===


def recipe_to_sweep(
    recipe: Recipe,
    role_to_smu: Optional[dict[str, str]] = None,
) -> tuple[SweepSetup, list[SpotSetup], dict[str, str]]:
    """把 Recipe 轉成 driver.run_sweep() 所需參數。

    回傳: (sweep, constants, role_to_smu_used)
    role_to_smu_used 用來把 raw_data 欄位 (SMU1.V) 重命名回 role (gate.V),
    讓 extraction inputs 可以引用 role-based 欄位。
    """
    mapping = dict(role_to_smu) if role_to_smu else dict(DEFAULT_ROLE_TO_SMU)

    sweep_role = recipe.primary_sweep.channel
    if sweep_role not in recipe.channels:
        raise ValueError(f"primary_sweep.channel='{sweep_role}' 未定義於 channels")
    sweep_ch_spec = recipe.channels[sweep_role]
    sweep_ch = SmuChannel(
        channel_id=mapping.get(sweep_role, sweep_role),
        mode=sweep_ch_spec.mode,
        compliance=sweep_ch_spec.compliance,
    )
    sweep = SweepSetup(
        channel=sweep_ch,
        start=recipe.primary_sweep.start,
        stop=recipe.primary_sweep.stop,
        points=recipe.primary_sweep.points,
        step_mode=recipe.primary_sweep.step_mode,
    )

    constants: list[SpotSetup] = []
    for c in recipe.constants:
        if c.channel not in recipe.channels:
            raise ValueError(f"constant.channel='{c.channel}' 未定義於 channels")
        spec = recipe.channels[c.channel]
        ch = SmuChannel(
            channel_id=mapping.get(c.channel, c.channel),
            mode=spec.mode,
            compliance=spec.compliance,
        )
        constants.append(SpotSetup(channel=ch, value=c.value))

    used = {role: mapping.get(role, role) for role in recipe.channels.keys()}
    return sweep, constants, used


def rename_smu_to_role(df, role_to_smu: dict[str, str]):
    """把 raw_data 欄位從 SMU1.V 改名為 gate.V (依 mapping)。"""
    smu_to_role = {v: k for k, v in role_to_smu.items()}
    rename: dict[str, str] = {}
    for col in df.columns:
        if "." in col:
            ch_id, suffix = col.rsplit(".", 1)
            if ch_id in smu_to_role:
                rename[col] = f"{smu_to_role[ch_id]}.{suffix}"
    return df.rename(columns=rename) if rename else df
