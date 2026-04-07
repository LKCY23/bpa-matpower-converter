from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import (  # noqa: E402
    apply_converter_transformer_tap_positions,
    apply_bus_bs_offsets,
    build_matpower_ready_case,
    convert,
    fold_station_link_buses,
    savecase,
)

def main() -> None:
    source = ROOT / "data" / "2016fd.dat"
    out_ready = ROOT / "output" / "case2016fd_matpower_ready.m"
    out_ready_pre_jzhz = ROOT / "output" / "case2016fd_matpower_ready_pre_jzhz.m"
    out_ready_with_bd_losses = ROOT / "output" / "case2016fd_matpower_ready_with_bd_losses.m"
    out_ready_nolplus = ROOT / "output" / "case2016fd_matpower_ready_nolplus.m"
    out_ready_jzhz_tap75 = ROOT / "output" / "case2016fd_matpower_ready_jzhz_tap75.m"
    out_ready_jzhz_tap100 = ROOT / "output" / "case2016fd_matpower_ready_jzhz_tap100.m"
    out_ready_jzhz_axbz_taps = ROOT / "output" / "case2016fd_matpower_ready_jzhz_axbz_taps.m"
    out_ready_family_taps = ROOT / "output" / "case2016fd_matpower_ready_family_taps.m"
    out_ready_foldlinks = ROOT / "output" / "case2016fd_matpower_ready_foldlinks.m"
    out_ready_jzhz_combo75 = ROOT / "output" / "case2016fd_matpower_ready_jzhz_combo75.m"
    out_ready_jzhz_bzxr_struct = ROOT / "output" / "case2016fd_matpower_ready_jzhz_bzxr_struct.m"
    out_ready_jzhz_bzxr_struct_shunt = ROOT / "output" / "case2016fd_matpower_ready_jzhz_bzxr_struct_shunt.m"
    out_ready_hlz = ROOT / "output" / "case2016fd_matpower_ready_hlz.m"
    out_ready_single = ROOT / "output" / "case2016fd_matpower_ready_single_ref.m"
    out_ready_hlz_single = ROOT / "output" / "case2016fd_matpower_ready_hlz_single_ref.m"

    base = convert(str(source), validate=False)
    ready_pre_jzhz = build_matpower_ready_case(base, add_line_plus_shunts=True)
    ready_nolplus = build_matpower_ready_case(base, add_line_plus_shunts=False)
    ready = build_matpower_ready_case(base, add_line_plus_shunts=True, apply_jzhz_combo=True)
    ready_with_bd_losses = build_matpower_ready_case(
        base,
        add_line_plus_shunts=True,
        add_bd_converter_losses=True,
        add_bd_dcline_limits=True,
        apply_jzhz_combo=True,
    )
    ready_jzhz_tap75 = apply_converter_transformer_tap_positions(ready_pre_jzhz, {'JINZ': 0.75, 'HUIZ': 0.75})
    ready_jzhz_tap100 = apply_converter_transformer_tap_positions(ready_pre_jzhz, {'JINZ': 1.0, 'HUIZ': 1.0})
    ready_jzhz_axbz_taps = apply_converter_transformer_tap_positions(
        ready_pre_jzhz,
        {
            'JINZ': 0.75,
            'HUIZ': 0.75,
            'ANSH': 0.30,
            'XR': 0.30,
            'BA': 0.36,
            'ZQ': 0.32,
        },
    )
    ready_family_taps = apply_converter_transformer_tap_positions(
        ready_pre_jzhz,
        {
            'JINZ': 0.85,
            'HUIZ': 0.85,
            'ANSH': 0.31,
            'XR': 0.31,
            'ZQ': 0.32,
            'BA': 0.36,
            'YN01': 0.28,
            'GD01': 0.32,
            'YN02': 0.28,
            'GD02': 0.32,
        },
    )
    ready_foldlinks = fold_station_link_buses(ready_pre_jzhz)
    ready_jzhz_combo75 = fold_station_link_buses(
        apply_converter_transformer_tap_positions(
            ready_pre_jzhz,
            {'JINZ': 0.75, 'HUIZ': 0.75},
        ),
        target_hlz_names={'JINZ-HLZ', 'HUIZ-HLZ'},
    )
    ready_jzhz_bzxr_struct = fold_station_link_buses(
        ready_jzhz_combo75,
        target_hlz_names={'BA-HLZ', 'ZQ-HLZ', 'XR-HLZ'},
    )
    ready_jzhz_bzxr_struct_shunt = apply_bus_bs_offsets(
        ready_jzhz_bzxr_struct,
        {
            '4ANS51': -90.0,
            'BAOAN=': -148.0,
        },
    )
    ready_hlz = build_matpower_ready_case(base, add_line_plus_shunts=True, dcline_use_hlz_terminals=True)
    ready_single = build_matpower_ready_case(
        base,
        add_line_plus_shunts=True,
        enforce_single_ref_bus=True,
        preferred_ref_name='YANTAG1',
    )
    ready_hlz_single = build_matpower_ready_case(
        base,
        add_line_plus_shunts=True,
        dcline_use_hlz_terminals=True,
        enforce_single_ref_bus=True,
        preferred_ref_name='YANTAG1',
    )

    savecase(ready, str(out_ready))
    savecase(ready_pre_jzhz, str(out_ready_pre_jzhz))
    savecase(ready_with_bd_losses, str(out_ready_with_bd_losses))
    savecase(ready_nolplus, str(out_ready_nolplus))
    savecase(ready_jzhz_tap75, str(out_ready_jzhz_tap75))
    savecase(ready_jzhz_tap100, str(out_ready_jzhz_tap100))
    savecase(ready_jzhz_axbz_taps, str(out_ready_jzhz_axbz_taps))
    savecase(ready_family_taps, str(out_ready_family_taps))
    savecase(ready_foldlinks, str(out_ready_foldlinks))
    savecase(ready_jzhz_combo75, str(out_ready_jzhz_combo75))
    savecase(ready_jzhz_bzxr_struct, str(out_ready_jzhz_bzxr_struct))
    savecase(ready_jzhz_bzxr_struct_shunt, str(out_ready_jzhz_bzxr_struct_shunt))
    savecase(ready_hlz, str(out_ready_hlz))
    savecase(ready_single, str(out_ready_single))
    savecase(ready_hlz_single, str(out_ready_hlz_single))

    print(f"wrote {out_ready}")
    print(f"wrote {out_ready_pre_jzhz}")
    print(f"wrote {out_ready_with_bd_losses}")
    print(f"wrote {out_ready_nolplus}")
    print(f"wrote {out_ready_jzhz_tap75}")
    print(f"wrote {out_ready_jzhz_tap100}")
    print(f"wrote {out_ready_jzhz_axbz_taps}")
    print(f"wrote {out_ready_family_taps}")
    print(f"wrote {out_ready_foldlinks}")
    print(f"wrote {out_ready_jzhz_combo75}")
    print(f"wrote {out_ready_jzhz_bzxr_struct}")
    print(f"wrote {out_ready_jzhz_bzxr_struct_shunt}")
    print(f"wrote {out_ready_hlz}")
    print(f"wrote {out_ready_single}")
    print(f"wrote {out_ready_hlz_single}")
    print(f"ready branches={len(ready.branches)} dclines={len(ready.dclines)}")
    print(f"ready_pre_jzhz branches={len(ready_pre_jzhz.branches)} dclines={len(ready_pre_jzhz.dclines)}")
    print(f"ready_with_bd_losses branches={len(ready_with_bd_losses.branches)} dclines={len(ready_with_bd_losses.dclines)}")
    print(f"ready_nolplus branches={len(ready_nolplus.branches)} dclines={len(ready_nolplus.dclines)}")
    print(f"ready_jzhz_tap75 branches={len(ready_jzhz_tap75.branches)} dclines={len(ready_jzhz_tap75.dclines)}")
    print(f"ready_jzhz_tap100 branches={len(ready_jzhz_tap100.branches)} dclines={len(ready_jzhz_tap100.dclines)}")
    print(f"ready_jzhz_axbz_taps branches={len(ready_jzhz_axbz_taps.branches)} dclines={len(ready_jzhz_axbz_taps.dclines)}")
    print(f"ready_family_taps branches={len(ready_family_taps.branches)} dclines={len(ready_family_taps.dclines)}")
    print(f"ready_foldlinks branches={len(ready_foldlinks.branches)} dclines={len(ready_foldlinks.dclines)}")
    print(f"ready_jzhz_combo75 branches={len(ready_jzhz_combo75.branches)} dclines={len(ready_jzhz_combo75.dclines)}")
    print(f"ready_jzhz_bzxr_struct branches={len(ready_jzhz_bzxr_struct.branches)} dclines={len(ready_jzhz_bzxr_struct.dclines)}")
    print(f"ready_jzhz_bzxr_struct_shunt branches={len(ready_jzhz_bzxr_struct_shunt.branches)} dclines={len(ready_jzhz_bzxr_struct_shunt.dclines)}")
    print(f"ready_hlz branches={len(ready_hlz.branches)} dclines={len(ready_hlz.dclines)}")
    print(f"ready_single branches={len(ready_single.branches)} dclines={len(ready_single.dclines)}")
    print(f"ready_hlz_single branches={len(ready_hlz_single.branches)} dclines={len(ready_hlz_single.dclines)}")


if __name__ == "__main__":
    main()
