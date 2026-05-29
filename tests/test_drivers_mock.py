"""Mock driver + executor smoke tests."""
from __future__ import annotations

import pytest

from easymeas.drivers import create_driver, list_drivers
from easymeas.drivers.base import SmuChannel, SpotSetup, SweepSetup
from easymeas.engine.executor import run_sweep


# === Registry / 基本 I/O ===


def test_mock_and_b1500a_registered():
    drvs = list_drivers()
    assert "MOCK" in drvs
    assert "B1500A" in drvs


def test_mock_identify_and_capabilities():
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")
    assert "MOCK" in drv.identify()
    caps = drv.capabilities()
    assert caps.model == "MOCK"
    assert caps.smu_channels >= 2
    assert caps.supports_log_sweep is True
    drv.disconnect()


def test_mock_not_connected_raises():
    drv = create_driver("MOCK")
    gate = SmuChannel(channel_id="SMU1")
    sweep = SweepSetup(channel=gate, start=0.0, stop=1.0, points=11)
    with pytest.raises(RuntimeError):
        drv.run_sweep(sweep)


# === Sweep 行為 ===


def test_mock_idvg_sweep_shape_and_monotonic():
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")

    gate = SmuChannel(channel_id="SMU1", compliance=0.1)
    drain = SmuChannel(channel_id="SMU2", compliance=0.1)
    sweep = SweepSetup(channel=gate, start=0.0, stop=5.0, points=51)
    constants = [SpotSetup(channel=drain, value=0.1)]

    raw = drv.run_sweep(sweep, constants=constants)
    assert len(raw.data) == 51
    assert "SMU1.V" in raw.data.columns
    assert "SMU2.I" in raw.data.columns

    # Vgs > Vth=1V 後 Id 應該明顯大於 0
    last_id = raw.data["SMU2.I"].iloc[-1]
    first_id = raw.data["SMU2.I"].iloc[0]
    assert last_id > first_id
    assert last_id > 1e-4  # Id @ Vgs=5V, Vds=0.1V 應該 ~1.6mA 左右

    drv.disconnect()


# === Executor / capability 預檢 ===


def test_executor_with_mock_runs():
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")

    gate = SmuChannel(channel_id="SMU1", compliance=0.1)
    drain = SmuChannel(channel_id="SMU2", compliance=0.1)
    sweep = SweepSetup(channel=gate, start=0.0, stop=5.0, points=21)
    constants = [SpotSetup(channel=drain, value=0.1)]

    result = run_sweep(drv, sweep, constants=constants, recipe_id="test.idvg")
    assert result.recipe_id == "test.idvg"
    assert len(result.raw_data) == 21
    assert "MOCK" in result.instrument_idn

    drv.disconnect()


def test_executor_capability_check_too_many_channels():
    """MOCK 只有 4 SMU,故意要求 5 個應該報錯。"""
    class _TightMock:
        # 假裝 capabilities 只回 1 channel
        def capabilities(self_inner):
            from easymeas.drivers.base import InstrumentCapabilities
            return InstrumentCapabilities(model="TINY", smu_channels=1)
        def identify(self_inner): return "TINY"
        def run_sweep(self_inner, *a, **kw): raise RuntimeError("should not reach")

    gate = SmuChannel(channel_id="SMU1")
    sweep = SweepSetup(channel=gate, start=0.0, stop=1.0, points=11)
    constants = [
        SpotSetup(channel=SmuChannel(channel_id="SMU2"), value=0.1),
        SpotSetup(channel=SmuChannel(channel_id="SMU3"), value=0.1),
    ]

    with pytest.raises(RuntimeError, match="只有 1 個 SMU"):
        run_sweep(_TightMock(), sweep, constants=constants)  # type: ignore[arg-type]


# === MeasurementResult CSV ===


def test_result_to_csv(tmp_path):
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")
    gate = SmuChannel(channel_id="SMU1")
    drain = SmuChannel(channel_id="SMU2")
    sweep = SweepSetup(channel=gate, start=0.0, stop=2.0, points=11)
    result = run_sweep(drv, sweep, constants=[SpotSetup(channel=drain, value=0.1)],
                       recipe_id="test.csv")
    out = tmp_path / "result.csv"
    p = result.to_csv(out)
    assert p.exists()
    # utf-8-sig 含 BOM,讀檔指定 utf-8-sig 才不會多吃進
    text = p.read_text(encoding="utf-8-sig")
    assert "# recipe_id: test.csv" in text
    assert "SMU1.V" in text
    # 確認 BOM 存在 (raw bytes 開頭)
    assert p.read_bytes()[:3] == b"\xef\xbb\xbf"
    drv.disconnect()


# === Phase 2: on_point callback (即時 streaming) ===


def test_mock_on_point_callback_emits_each_point():
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")
    gate = SmuChannel(channel_id="SMU1")
    drain = SmuChannel(channel_id="SMU2")
    sweep = SweepSetup(channel=gate, start=0.0, stop=2.0, points=5)
    constants = [SpotSetup(channel=drain, value=0.1)]

    points: list[tuple[int, dict]] = []
    drv.run_sweep(sweep, constants=constants,
                  on_point=lambda i, row: points.append((i, row)))

    assert len(points) == 5
    assert points[0][0] == 0
    assert points[-1][0] == 4
    assert "SMU1.V" in points[0][1]
    assert "SMU2.I" in points[0][1]
    assert points[-1][1]["SMU1.V"] == pytest.approx(2.0)
    drv.disconnect()


def test_executor_forwards_on_point():
    drv = create_driver("MOCK")
    drv.connect("MOCK::FAKE")
    gate = SmuChannel(channel_id="SMU1")
    drain = SmuChannel(channel_id="SMU2")
    sweep = SweepSetup(channel=gate, start=0.0, stop=2.0, points=4)
    received_indices: list[int] = []
    result = run_sweep(
        drv, sweep, constants=[SpotSetup(channel=drain, value=0.1)],
        recipe_id="test.cb",
        on_point=lambda i, row: received_indices.append(i),
    )
    assert received_indices == [0, 1, 2, 3]
    assert len(result.raw_data) == 4
    drv.disconnect()
