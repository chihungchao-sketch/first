"""EasyMeas CLI entry point.

範例:
    # 列出 VISA 上可見的儀器
    python -m easymeas list-resources

    # 列出已註冊的 driver
    python -m easymeas list-drivers

    # Mock 跑 IDVG sweep
    python -m easymeas sweep --driver MOCK --resource MOCK::FAKE -o out.csv

    # 真機 (例:B1500A via LAN)
    python -m easymeas sweep --driver B1500A \\
        --resource TCPIP0::169.254.55.157::hislip0::INSTR \\
        --vg-start 0 --vg-stop 5 --points 51 --vd 0.1 -o idvg.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .drivers import create_driver, list_drivers
from .drivers.base import SmuChannel, SpotSetup, SweepSetup
from .engine.executor import run_sweep


def cmd_list_resources(args: argparse.Namespace) -> None:
    import pyvisa

    rm = pyvisa.ResourceManager()
    print(f"VISA backend: {rm.visalib}")
    resources = rm.list_resources()
    if not resources:
        print("(沒有發現任何 VISA 資源)")
        return
    print("發現的資源:")
    for r in resources:
        print(f"  {r}")


def cmd_list_drivers(args: argparse.Namespace) -> None:
    drivers = list_drivers()
    print("已註冊 driver:")
    for d in drivers:
        print(f"  {d}")


def cmd_gui(args: argparse.Namespace) -> None:
    """啟動 PyQt5 GUI。"""
    from .ui.app import run_app
    raise SystemExit(run_app(language=args.language))


def cmd_list_recipes(args: argparse.Namespace) -> None:
    """列出內建 recipe library。"""
    from .engine.recipe import list_builtin_recipes
    recipes = list_builtin_recipes()
    if not recipes:
        print("(no recipes found)")
        return
    print("內建 recipe:")
    for r in recipes:
        print(f"  {r}")


def cmd_run_recipe(args: argparse.Namespace) -> None:
    """跑一個 recipe (含自動萃取)。"""
    from .engine.executor import run_recipe
    from .engine.recipe import load_recipe

    if args.driver not in list_drivers():
        print(f"錯誤:未知 driver '{args.driver}'。已註冊: {list_drivers()}",
              file=sys.stderr)
        sys.exit(2)

    recipe = load_recipe(args.recipe)
    driver = create_driver(args.driver)
    driver.connect(args.resource)
    print(f"已連線: {driver.identify()}")
    print(f"執行 recipe: {recipe.recipe_id}")
    if recipe.display_name:
        zh = recipe.display_name.get("zh_TW") or recipe.display_name.get("en", "")
        if zh:
            print(f"  ({zh})")

    result = run_recipe(driver, recipe)
    print(f"sweep 完成 — {len(result.raw_data)} 點")

    if result.extracted:
        print()
        print("=== 萃取參數 ===")
        for k, v in result.extracted.items():
            print(f"  {k}: {v}")

    if args.output:
        out_path = Path(args.output)
        result.to_csv(out_path)
        print(f"已存檔: {out_path.resolve()}")

    driver.disconnect()


def cmd_sweep(args: argparse.Namespace) -> None:
    if args.driver not in list_drivers():
        print(f"錯誤:未知 driver '{args.driver}'。已註冊: {list_drivers()}",
              file=sys.stderr)
        sys.exit(2)

    driver = create_driver(args.driver)
    driver.connect(args.resource)
    print(f"已連線: {driver.identify()}")

    gate = SmuChannel(
        channel_id=args.gate_channel,
        mode="V_force_I_measure",
        compliance=args.gate_compliance,
    )
    drain = SmuChannel(
        channel_id=args.drain_channel,
        mode="V_force_I_measure",
        compliance=args.drain_compliance,
    )

    sweep = SweepSetup(
        channel=gate,
        start=args.vg_start,
        stop=args.vg_stop,
        points=args.points,
        step_mode="linear",
    )
    constants = [SpotSetup(channel=drain, value=args.vd)]

    result = run_sweep(driver, sweep, constants=constants, recipe_id="cli.idvg")
    print(f"sweep 完成 — {len(result.raw_data)} 點")
    print(result.raw_data.head())

    out_path = Path(args.output)
    result.to_csv(out_path)
    print(f"已存檔: {out_path.resolve()}")

    driver.disconnect()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="easymeas",
        description="EasyMeas — cross-instrument 半導體量測 CLI",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_lr = sub.add_parser("list-resources", help="列出 VISA 上可見的儀器")
    p_lr.set_defaults(func=cmd_list_resources)

    p_ld = sub.add_parser("list-drivers", help="列出已註冊 driver")
    p_ld.set_defaults(func=cmd_list_drivers)

    p_sw = sub.add_parser("sweep", help="跑一次 IDVG sweep")
    p_sw.add_argument("--driver", required=True, help="儀器型號 (MOCK / B1500A)")
    p_sw.add_argument("--resource", default="MOCK::FAKE",
                      help="VISA resource string (MOCK driver 可隨意)")
    p_sw.add_argument("--gate-channel", default="SMU1")
    p_sw.add_argument("--drain-channel", default="SMU2")
    p_sw.add_argument("--vg-start", type=float, default=0.0)
    p_sw.add_argument("--vg-stop", type=float, default=5.0)
    p_sw.add_argument("--points", type=int, default=51)
    p_sw.add_argument("--vd", type=float, default=0.1)
    p_sw.add_argument("--gate-compliance", type=float, default=0.1)
    p_sw.add_argument("--drain-compliance", type=float, default=0.1)
    p_sw.add_argument("-o", "--output", default="sweep_result.csv",
                      help="CSV 輸出路徑")
    p_sw.set_defaults(func=cmd_sweep)

    p_gui = sub.add_parser("gui", help="啟動 GUI")
    p_gui.add_argument(
        "--language", default="zh_TW", choices=["zh_TW", "en"],
        help="UI 介面語言",
    )
    p_gui.set_defaults(func=cmd_gui)

    p_lr = sub.add_parser("list-recipes", help="列出內建 recipe")
    p_lr.set_defaults(func=cmd_list_recipes)

    p_rr = sub.add_parser("run", help="跑一個 recipe (含自動萃取)")
    p_rr.add_argument("--recipe", required=True,
                      help="Recipe id (e.g. 'application.vth_max_gm') 或 yaml 檔路徑")
    p_rr.add_argument("--driver", required=True, help="儀器型號 (MOCK / B1500A)")
    p_rr.add_argument("--resource", default="MOCK::FAKE",
                      help="VISA resource string")
    p_rr.add_argument("-o", "--output", default=None,
                      help="CSV 輸出路徑 (可省略)")
    p_rr.set_defaults(func=cmd_run_recipe)

    return p


def _force_utf8_stdio() -> None:
    """Windows PowerShell 預設 cp950 會把中文輸出變亂碼,強制 UTF-8。"""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        enc = getattr(stream, "encoding", "") or ""
        if enc.lower() == "utf-8":
            continue
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass


def main(argv: list[str] | None = None) -> None:
    _force_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
