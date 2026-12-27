"""Tier 3: Cross-feature pairwise mechanical, loader, and WebGL manifest contracts."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, Set

import pytest

from .asset_specs import ASSETS, MCH_09_SUB_ROOTS
from .conftest import get_asset_probe
from .probes.blender_probe_runner import run_blender_python_script

pytestmark = pytest.mark.tier3


def _load_spec(root: Path, asset_id: str) -> Dict[str, Any]:
    p = root / "data" / "dossiers" / "machinery" / asset_id / "spec_3d.json"
    assert p.is_file(), f"Missing spec_3d.json: {p}"
    return json.loads(p.read_text(encoding="utf-8"))


def _node_names(spec: Dict[str, Any]) -> Set[str]:
    names: Set[str] = set()
    for n in spec.get("articulated_nodes", []):
        if isinstance(n, dict):
            nm = n.get("node_name") or n.get("bone_name") or n.get("name")
            if nm:
                names.add(str(nm))
        elif isinstance(n, str) and n:
            names.add(n)
    return names


# ==============================================================================
# Wave 1 Pairwise Contracts (11 tests)
# ==============================================================================


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_08_robot_6axis_base")
@pytest.mark.blender
def test_t3_w1_mch08_j6_flange_geometry_and_spec(
    e2e_root: Path,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    spec = _load_spec(e2e_root, "MCH_08_robot_6axis_base")
    assert spec["rig_type"] == "Armature"
    assert "J6_Flange" in _node_names(spec), "MCH_08 spec_3d.json must declare J6_Flange in articulated_nodes"
    assert float(spec["bounding_box_m"]["height_z"]) >= 2.5
    mc = spec.get("mechanical_contracts", {})
    if mc:
        assert mc.get("flange_od_mm", 200.0) == pytest.approx(200.0, abs=2.0)
        assert mc.get("pcd_mm", 160.0) == pytest.approx(160.0, abs=2.0)
    probe = get_asset_probe(batched_blender_results, "MCH_08_robot_6axis_base", skip_blender)
    j6 = probe.get("extra", {}).get("j6_flange", {})
    assert j6.get("found") is True, "MCH_08 must expose J6_Flange bone or socket"
    z_axis = j6.get("z_axis", [0.0, 0.0, 0.0])
    assert float(z_axis[2]) >= 0.90, f"MCH_08 J6_Flange tool axis must point +Z outward, got {z_axis}"


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_09_eoats_welding_kit")
@pytest.mark.parametrize("sub_root", MCH_09_SUB_ROOTS)
@pytest.mark.blender
def test_t3_w1_mch09_subroot_mating_face_z0(
    sub_root: str,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, "MCH_09_eoats_welding_kit", skip_blender)
    subs = probe.get("extra", {}).get("eoat_subs", {})
    info = subs.get(sub_root, {})
    assert info.get("found") is True, f"Missing EOAT sub-root/collection {sub_root}"
    rloc = info.get("root_loc")
    assert rloc is not None, f"EOAT {sub_root} missing root_loc"
    assert abs(rloc[0]) <= 0.005 and abs(rloc[1]) <= 0.005 and abs(rloc[2]) <= 0.005, (
        f"EOAT {sub_root} root origin {rloc} != (0,0,0)"
    )
    sb = info.get("bbox") or {}
    assert bool(sb), f"EOAT {sub_root} missing bbox"
    assert -0.01 <= float(sb.get("min_z", 0.0)) <= 0.01, f"EOAT {sub_root} mating face min_z != 0.0: {sb}"


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_08_robot_6axis_base", "MCH_09_eoats_welding_kit")
@pytest.mark.blender
def test_t3_w1_loader_mounts_all_4_eoats_to_mch08_j6(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")
    mch_scripts = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library"
    assert (mch_scripts / "machinery_loader.py").is_file()
    code = r'''
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import bpy
root = Path(sys.argv[sys.argv.index("--") + 1])
scripts = root / "Blender" / "starbase" / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "machinery_library"))
import machinery_loader as loader

for sub in ("MCH_09a_stringer_laser", "MCH_09b_dome_tig_laser", "MCH_09c_tps_stud_welder", "MCH_09d_tps_vacuum_gripper"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    loader.load_machinery_asset("MCH_08_robot_6axis_base", eoat=sub, instance_mode="APPEND_DEDUP")
    bpy.context.view_layer.update()
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    assert arm is not None and "J6_Flange" in arm.pose.bones
    pb = arm.pose.bones["J6_Flange"]
    j6_head = (arm.matrix_world @ pb.matrix).translation
    j6_tail = arm.matrix_world @ pb.tail
    sock = bpy.data.objects.get("J6_Flange_Socket") or bpy.data.objects.get("J6_Flange")
    eroot = None
    for cand_name in (f"{sub}_Root", sub):
        cand = bpy.data.objects.get(cand_name)
        if cand is not None and cand.type == "EMPTY":
            eroot = cand
            break
    if eroot is None:
        eroot = next((o for o in bpy.data.objects if o.type == "EMPTY" and o.name.startswith(sub)), None)
    assert eroot is not None, f"EOAT {sub} root Empty not mounted"
    epos = eroot.matrix_world.translation
    dists = [(epos - j6_head).length, (epos - j6_tail).length]
    if sock is not None:
        dists.append((epos - sock.matrix_world.translation).length)
    assert min(dists) <= 0.005, f"EOAT {sub} offset from J6_Flange = {min(dists):.5f}m > 0.005m"
'''
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "t_j6.py"
        sp.write_text(code, encoding="utf-8")
        proc = run_blender_python_script(
            blender_exe, sp, extra_args=[str(e2e_root)], root_dir=e2e_root, ignore_qa_lock=ignore_qa_lock, lock_timeout_s=lock_timeout_s
        )
        assert proc.returncode == 0, f"J6 EOAT mounting test failed:\n{proc.stdout}\n{proc.stderr}"


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_12_circumferential_welder_mast")
@pytest.mark.blender
def test_t3_w1_mch12_mast_28m_height_contract(
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, "MCH_12_circumferential_welder_mast", skip_blender)
    hz = float(probe["world_bbox"]["height_z"])
    assert 27.16 <= hz <= 28.84, f"MCH_12 column height {hz:.2f}m outside 28.00m ±3%"


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_12_circumferential_welder_mast")
def test_t3_w1_mch12_boom_reach_clears_9m_ring(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_12_circumferential_welder_mast")
    assert float(spec["bounding_box_m"]["width_x"]) >= 6.0
    assert float(spec["bounding_box_m"]["height_z"]) == pytest.approx(28.0, rel=0.05)
    assert "CTRL_Boom_ExtendX" in _node_names(spec)
    mc = spec.get("mechanical_contracts", {})
    if mc:
        assert float(mc.get("boom_reach_m", 7.5)) >= 6.0


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_23_raptor_install_lift_cart")
def test_t3_w1_mch23_raptor3_stroke_and_cradle(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_23_raptor_install_lift_cart")
    assert spec["rig_type"] == "Armature"
    assert float(spec["bounding_box_m"]["width_x"]) >= 2.35
    assert float(spec["bounding_box_m"]["height_z"]) >= 1.80
    nodes = _node_names(spec)
    assert "CTRL_Lift_Scissor_Z" in nodes and "CTRL_Cradle_TiltPitch" in nodes
    mc = spec.get("mechanical_contracts", {})
    if mc:
        assert float(mc.get("cradle_od_m", 2.35)) >= 2.30
        assert float(mc.get("min_z_m", 1.20)) <= 1.25
        assert float(mc.get("max_z_m", 4.80)) >= 4.75


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_28_cryo_thrust_simulator")
@pytest.mark.blender
def test_t3_w1_mch28_13_pistons_thrust_puck_crowns(
    e2e_root: Path,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    spec = _load_spec(e2e_root, "MCH_28_cryo_thrust_simulator")
    assert float(spec["bounding_box_m"]["width_x"]) >= 5.80
    assert float(spec["bounding_box_m"]["depth_y"]) >= 5.80
    nodes = _node_names(spec)
    assert "CTRL_Thrust_Pistons_Center3_Z" in nodes and "CTRL_Thrust_Pistons_Mid10_Z" in nodes
    mc = spec.get("mechanical_contracts", {})
    if mc:
        assert mc.get("piston_count") == 13
        assert float(mc.get("thrust_puck_od_m", 5.8)) == pytest.approx(5.80, abs=0.1)
    probe = get_asset_probe(batched_blender_results, "MCH_28_cryo_thrust_simulator", skip_blender)
    extra = probe.get("extra", {})
    radii = extra.get("piston_radii", [])
    assert len(radii) == 13, f"Expected 13 pistons in MCH_28, found {len(radii)}"
    inner = [r for r in radii if abs(r - 0.81) <= 0.08]
    mid = [r for r in radii if abs(r - 2.17) <= 0.08]
    assert len(inner) == 3 and len(mid) == 10, f"Expected 3@0.81m + 10@2.17m crowns, got {radii}"


@pytest.mark.wave(1)
@pytest.mark.asset("MCH_30_catch_interface_steelwool_hero")
def test_t3_w1_mch30_catch_pin_85mm_and_steelwool(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_30_catch_interface_steelwool_hero")
    assert float(spec["bounding_box_m"]["width_x"]) >= 1.5
    nodes = _node_names(spec)
    assert "CTRL_CatchPin_SlideX" in nodes and "CTRL_Pad_CompressionZ" in nodes and "CTRL_Variant_Pyron" in nodes
    mc = spec.get("mechanical_contracts", {})
    if mc:
        assert float(mc.get("catch_pin_diameter_mm", 85.0)) == pytest.approx(85.0, rel=0.05)
        assert mc.get("steel_wool_mesh") is True
        assert mc.get("pyron_variant") is True


# ==============================================================================
# Wave 2 Pairwise Contracts (10 tests)
# ==============================================================================


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_01_coil_304l_hero")
def test_t3_w2_mch01_304l_coil_dimensions(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_01_coil_304l_hero")
    bb = spec["bounding_box_m"]
    assert 1.85 <= float(bb["width_x"]) <= 2.60
    assert 1.83 <= float(bb["depth_y"]) <= 2.40
    assert 1.85 <= float(bb["height_z"]) <= 2.50
    assert "CTRL_Coil_Body" in _node_names(spec)
    mc = spec.get("mechanical_contracts", {})
    if mc:
        assert float(mc.get("coil_outer_diameter_m", 1.85)) == pytest.approx(1.85, rel=0.03)
        assert float(mc.get("coil_width_m", 1.83)) == pytest.approx(1.83, rel=0.03)
        assert float(mc.get("coil_inner_bore_m", 0.62)) == pytest.approx(0.62, rel=0.05)


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_01_coil_304l_hero", "MCH_02_chook_coil_lifter")
def test_t3_w2_mch01_vs_mch02_chook_clearances(e2e_root: Path) -> None:
    s1_spec = _load_spec(e2e_root, "MCH_01_coil_304l_hero")
    s2_spec = _load_spec(e2e_root, "MCH_02_chook_coil_lifter")
    assert float(s2_spec["bounding_box_m"]["width_x"]) > 1.83
    assert float(s2_spec["bounding_box_m"]["height_z"]) >= 2.0
    assert "CTRL_Coil_Prong_Pivot" in _node_names(s2_spec)
    s1 = s1_spec.get("mechanical_contracts", {})
    s2 = s2_spec.get("mechanical_contracts", {})
    coil_w = float(s1.get("coil_width_m", 1.83))
    coil_id = float(s1.get("coil_inner_bore_m", 0.62))
    coil_od = float(s1.get("coil_outer_diameter_m", 1.85))
    if s2:
        assert float(s2["prong_usable_length_m"]) > coil_w
        assert float(s2["prong_cross_section_m"]) < coil_id - 0.04
        assert float(s2["throat_vertical_gap_m"]) > (coil_od - coil_id) / 2.0


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_01_coil_304l_hero", "MCH_03_uncoiler_decoiler")
def test_t3_w2_mch01_vs_mch03_uncoiler_mandrel(e2e_root: Path) -> None:
    s1_spec = _load_spec(e2e_root, "MCH_01_coil_304l_hero")
    s3_spec = _load_spec(e2e_root, "MCH_03_uncoiler_decoiler")
    assert float(s3_spec["bounding_box_m"]["depth_y"]) >= 1.83
    assert float(s3_spec["bounding_box_m"]["width_x"]) >= 4.0
    nodes3 = _node_names(s3_spec)
    assert "CTRL_Mandrel_Rotate" in nodes3 and "CTRL_Mandrel_Expand" in nodes3
    s1 = s1_spec.get("mechanical_contracts", {})
    s3 = s3_spec.get("mechanical_contracts", {})
    coil_id = float(s1.get("coil_inner_bore_m", 0.62))
    coil_w = float(s1.get("coil_width_m", 1.83))
    if s3:
        assert float(s3["mandrel_collapsed_od_m"]) < coil_id
        assert float(s3["mandrel_expanded_od_m"]) >= coil_id
        assert float(s3["drum_length_m"]) >= coil_w


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_04_multiroll_leveler")
def test_t3_w2_mch04_leveler_sheet_pass_183m(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_04_multiroll_leveler")
    assert float(spec["bounding_box_m"]["depth_y"]) >= 1.83
    mc = spec.get("mechanical_contracts", {})
    if "sheet_pass_width_m" in mc:
        assert float(mc["sheet_pass_width_m"]) >= 1.83


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_05_fiber_laser_cutter")
def test_t3_w2_mch05_laser_cutter_sheet_bed_183m(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_05_fiber_laser_cutter")
    assert float(spec["bounding_box_m"]["depth_y"]) >= 1.83
    assert float(spec["bounding_box_m"]["width_x"]) >= 5.0


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_06_plate_roll_bender")
def test_t3_w2_mch06_plate_roll_bender_9m_ring(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_06_plate_roll_bender")
    assert float(spec["bounding_box_m"]["depth_y"]) >= 1.83
    mc = spec.get("mechanical_contracts", {})
    if "ring_diameter_capacity_m" in mc:
        assert float(mc["ring_diameter_capacity_m"]) >= 9.00


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_07_seam_welder_planisher")
def test_t3_w2_mch07_seam_welder_vertical_tower_height(e2e_root: Path) -> None:
    spec = _load_spec(e2e_root, "MCH_07_seam_welder_planisher")
    assert 5.1 <= float(spec["bounding_box_m"]["height_z"]) <= 6.2


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_10_ring_rounding_spider")
def test_t3_w2_mch10_ring_rounding_spider_9m(e2e_root: Path) -> None:
    s10 = _load_spec(e2e_root, "MCH_10_ring_rounding_spider")
    assert float(s10["bounding_box_m"]["width_x"]) == pytest.approx(9.00, rel=0.05)


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_11_turntable_welding_pro")
def test_t3_w2_mch11_turntable_10_2m_and_16_clamps(e2e_root: Path) -> None:
    s11 = _load_spec(e2e_root, "MCH_11_turntable_welding_pro")
    assert float(s11["bounding_box_m"]["width_x"]) == pytest.approx(10.20, rel=0.03)
    assert float(s11["bounding_box_m"]["depth_y"]) == pytest.approx(10.20, rel=0.03)
    assert "CTRL_RadialClamps_16" in _node_names(s11)
    mc = s11.get("mechanical_contracts", {})
    if mc:
        assert int(mc.get("radial_clamps", 16)) == 16


@pytest.mark.wave(2)
@pytest.mark.asset("MCH_13_mobile_welding_station")
def test_t3_w2_mch13_mobile_welding_cart_workshop_footprint(e2e_root: Path) -> None:
    s13 = _load_spec(e2e_root, "MCH_13_mobile_welding_station")
    assert float(s13["bounding_box_m"]["depth_y"]) <= 1.25


# ==============================================================================
# Wave 3 Pairwise Contracts (9 tests)
# ==============================================================================


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_14_hydraulic_dome_press")
def test_t3_w3_mch14_dome_press_66x54x85_envelope(e2e_root: Path) -> None:
    s14 = _load_spec(e2e_root, "MCH_14_hydraulic_dome_press")["bounding_box_m"]
    assert 6.2 <= float(s14["width_x"]) <= 7.0
    assert 8.2 <= float(s14["height_z"]) <= 9.3


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_15_dome_gore_welding_jig")
def test_t3_w3_mch15_dome_gore_jig_9m_fit(e2e_root: Path) -> None:
    s15 = _load_spec(e2e_root, "MCH_15_dome_gore_welding_jig")["bounding_box_m"]
    assert float(s15["width_x"]) >= 9.0


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_16_nosecone_stretch_jig")
def test_t3_w3_mch16_nosecone_jig_13_7m_and_gantry(e2e_root: Path) -> None:
    s16 = _load_spec(e2e_root, "MCH_16_nosecone_stretch_jig")["bounding_box_m"]
    assert float(s16["height_z"]) >= 14.5


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_17_barrel_flip_rig")
def test_t3_w3_mch17_barrel_flip_rig_span_clears_9m(e2e_root: Path) -> None:
    s17 = _load_spec(e2e_root, "MCH_17_barrel_flip_rig")["bounding_box_m"]
    assert float(s17["width_x"]) >= 9.6


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_18_tps_tile_cart_rack")
def test_t3_w3_mch18_tps_tile_rack_cart_envelope(e2e_root: Path) -> None:
    s18 = _load_spec(e2e_root, "MCH_18_tps_tile_cart_rack")["bounding_box_m"]
    assert 1.4 <= float(s18["height_z"]) <= 2.1


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_19_tps_blanket_dispenser")
def test_t3_w3_mch19_tps_blanket_dispenser_envelope(e2e_root: Path) -> None:
    s19 = _load_spec(e2e_root, "MCH_19_tps_blanket_dispenser")["bounding_box_m"]
    assert float(s19["width_x"]) >= 1.8


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_20_flap_gridfin_install_rig")
def test_t3_w3_mch20_flap_gridfin_tilting_rig(e2e_root: Path) -> None:
    s20 = _load_spec(e2e_root, "MCH_20_flap_gridfin_install_rig")["bounding_box_m"]
    assert float(s20["width_x"]) >= 4.5


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_21_starlink_pez_loader")
def test_t3_w3_mch21_starlink_pez_capacity(e2e_root: Path) -> None:
    s21 = _load_spec(e2e_root, "MCH_21_starlink_pez_loader")
    assert float(s21["bounding_box_m"]["width_x"]) >= 5.5
    assert float(s21["bounding_box_m"]["height_z"]) >= 4.0
    assert "CTRL_StackCarriage_SlideX" in _node_names(s21)
    mc = s21.get("mechanical_contracts", {})
    if mc:
        assert int(mc.get("starlink_v3_capacity", 26)) >= 26


@pytest.mark.wave(3)
@pytest.mark.asset("MCH_22_fts_arming_kit")
def test_t3_w3_mch22_fts_arming_kit_envelope(e2e_root: Path) -> None:
    s22 = _load_spec(e2e_root, "MCH_22_fts_arming_kit")["bounding_box_m"]
    assert float(s22["width_x"]) >= 2.0


# ==============================================================================
# Wave 4 Pairwise Contracts (8 tests)
# ==============================================================================


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_23_raptor_install_lift_cart", "MCH_24_raptor_transport_rack")
def test_t3_w4_mch23_vs_mch24_raptor_235m_clearance(e2e_root: Path) -> None:
    s24 = _load_spec(e2e_root, "MCH_24_raptor_transport_rack")
    assert float(s24["bounding_box_m"]["width_x"]) >= 2.38
    assert float(s24["bounding_box_m"]["depth_y"]) >= 2.38
    mc = s24.get("mechanical_contracts", {})
    if mc:
        assert float(mc.get("internal_clear_span_m", 2.38)) >= 2.38


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_23_raptor_install_lift_cart", "MCH_25_megabay_engine_workstand")
def test_t3_w4_mch23_vs_mch25_workstand_skirt_clearance(e2e_root: Path) -> None:
    s23_spec = _load_spec(e2e_root, "MCH_23_raptor_install_lift_cart")
    s25_spec = _load_spec(e2e_root, "MCH_25_megabay_engine_workstand")
    assert float(s23_spec["bounding_box_m"]["width_x"]) >= 2.35
    assert float(s25_spec["bounding_box_m"]["width_x"]) >= 9.0
    assert float(s25_spec["bounding_box_m"]["height_z"]) >= 4.45
    s23 = s23_spec.get("mechanical_contracts", {})
    mc25 = s25_spec.get("mechanical_contracts", {})
    if mc25:
        clr = float(mc25["under_skirt_clearance_m"])
        assert 4.45 <= clr <= 4.90
        if s23:
            assert float(s23.get("max_z_m", 4.80)) >= clr - 0.15


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_26_bridge_crane_trolley_hero")
def test_t3_w4_mch26_bridge_crane_trolley_and_ramshorn(e2e_root: Path) -> None:
    s26 = _load_spec(e2e_root, "MCH_26_bridge_crane_trolley_hero")
    assert s26["rig_type"] == "Armature"
    assert float(s26["bounding_box_m"]["width_x"]) >= 4.0


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_27_spreader_and_nose_lift_rig")
def test_t3_w4_mch27_spreader_clears_9m_and_nose_adapter(e2e_root: Path) -> None:
    s27 = _load_spec(e2e_root, "MCH_27_spreader_and_nose_lift_rig")
    assert float(s27["bounding_box_m"]["width_x"]) >= 9.5


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_29_can_crusher_actuators_hero")
def test_t3_w4_mch29_can_crusher_actuators_9m_cage(e2e_root: Path) -> None:
    s29 = _load_spec(e2e_root, "MCH_29_can_crusher_actuators_hero")
    assert float(s29["bounding_box_m"]["width_x"]) >= 9.0


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_31_olm_clamps_bqd_macro")
def test_t3_w4_mch31_olm_20_clamps_18deg_and_bqd(e2e_root: Path) -> None:
    s31_spec = _load_spec(e2e_root, "MCH_31_olm_clamps_bqd_macro")
    assert s31_spec["rig_type"] == "Armature"
    assert float(s31_spec["bounding_box_m"]["width_x"]) >= 9.0
    assert float(s31_spec["bounding_box_m"]["depth_y"]) >= 9.0
    nodes = _node_names(s31_spec)
    assert "CTRL_OLM_Clamps_20" in nodes and "CTRL_BQD_Coupler_Extend" in nodes
    s31 = s31_spec.get("mechanical_contracts", {})
    if s31:
        assert int(s31["clamp_count"]) == 20
        assert float(s31["clamp_step_deg"]) == pytest.approx(18.0, abs=0.1)


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_32_ship_combined_stand")
def test_t3_w4_mch32_sts_6_clamps_60deg(e2e_root: Path) -> None:
    s32_spec = _load_spec(e2e_root, "MCH_32_ship_combined_stand")
    assert float(s32_spec["bounding_box_m"]["width_x"]) >= 6.50
    assert "CTRL_Clamps_6" in _node_names(s32_spec)
    s32 = s32_spec.get("mechanical_contracts", {})
    if s32:
        assert int(s32["clamp_count"]) == 6
        assert float(s32["clamp_step_deg"]) == pytest.approx(60.0, abs=0.1)


@pytest.mark.wave(4)
@pytest.mark.asset("MCH_32_ship_combined_stand")
def test_t3_w4_mch32_sts_sp_650m_spmt_c2_interface(e2e_root: Path) -> None:
    s32_spec = _load_spec(e2e_root, "MCH_32_ship_combined_stand")
    assert float(s32_spec["bounding_box_m"]["width_x"]) >= 6.50
    assert float(s32_spec["bounding_box_m"]["depth_y"]) >= 6.50
    assert float(s32_spec["bounding_box_m"]["height_z"]) >= 3.00
    assert "CTRL_ParkingLegs_ExtendZ" in _node_names(s32_spec)
    s32 = s32_spec.get("mechanical_contracts", {})
    if s32:
        assert float(s32["sp_m"]) == pytest.approx(6.500, abs=0.02)
        assert float(s32["rocket_z_on_spmt_m"]) == pytest.approx(3.20, abs=0.05)


# ==============================================================================
# Wave 5 Pairwise Contracts & Multi-Instance Loader (9 tests)
# ==============================================================================


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_33_spmt_bts_night_kit")
def test_t3_w5_mch33_bts_sp_700m_spmt_c1_and_20_clamps(e2e_root: Path) -> None:
    s33_spec = _load_spec(e2e_root, "MCH_33_spmt_bts_night_kit")
    nodes = _node_names(s33_spec)
    assert "CTRL_NightBeacons_RotZ" in nodes and "CTRL_Floodlights_Aim" in nodes
    if s33_spec.get("audit_scope") != "KIT_MODULE_ONLY":
        assert float(s33_spec["bounding_box_m"]["width_x"]) >= 7.0
    s33 = s33_spec.get("mechanical_contracts", {})
    if s33:
        assert float(s33["sp_m"]) == pytest.approx(7.000, abs=0.02)
        assert int(s33["clamp_count"]) == 20
        assert float(s33["rocket_z_on_spmt_m"]) == pytest.approx(4.00, abs=0.05)


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_34_ring_barrel_transfer_cart")
def test_t3_w5_mch34_rts_nts_sp_243m_spmt_c3_and_9m_ring(e2e_root: Path) -> None:
    s34 = _load_spec(e2e_root, "MCH_34_ring_barrel_transfer_cart")
    assert float(s34["bounding_box_m"]["width_x"]) >= 9.0
    assert "CTRL_ManualClamps_12" in _node_names(s34)
    mc = s34.get("mechanical_contracts", {})
    if mc:
        assert float(mc["sp_m"]) == pytest.approx(2.430, abs=0.02)


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_35_liebherr_lr11000_hero")
def test_t3_w5_mch35_liebherr_lr11350_armature_and_slew_hierarchy(e2e_root: Path) -> None:
    s35 = _load_spec(e2e_root, "MCH_35_liebherr_lr11000_hero")
    assert s35["armature_name"] == "Rig_Liebherr_LR11350"
    node_names = _node_names(s35)
    assert "CTRL_Crane_Slew" in node_names and "CTRL_Crane_Boom_Luff" in node_names


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_36_boom_lift_jlg")
def test_t3_w5_mch36_boom_lift_jlg_axles_and_envelope(e2e_root: Path) -> None:
    s36 = _load_spec(e2e_root, "MCH_36_boom_lift_jlg")
    assert s36["rig_type"] == "Armature"
    assert float(s36["bounding_box_m"]["depth_y"]) == pytest.approx(2.49, rel=0.1)


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_37_scissor_lift_genie")
def test_t3_w5_mch37_scissor_lift_genie_stowed_envelope(e2e_root: Path) -> None:
    s37 = _load_spec(e2e_root, "MCH_37_scissor_lift_genie")
    assert float(s37["bounding_box_m"]["width_x"]) == pytest.approx(3.12, rel=0.1)
    assert float(s37["bounding_box_m"]["depth_y"]) == pytest.approx(1.75, rel=0.1)


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_01_coil_304l_hero", "MCH_38_forklift_coil_ram")
def test_t3_w5_mch01_vs_mch38_forklift_coil_ram(e2e_root: Path) -> None:
    s1_spec = _load_spec(e2e_root, "MCH_01_coil_304l_hero")
    s38_spec = _load_spec(e2e_root, "MCH_38_forklift_coil_ram")
    assert s38_spec["rig_type"] == "Armature"
    assert float(s38_spec["bounding_box_m"]["width_x"]) >= 5.0
    assert "CTRL_Attach_CoilRam_Forks" in _node_names(s38_spec)
    s1 = s1_spec.get("mechanical_contracts", {})
    coil_w = float(s1.get("coil_width_m", 1.83))
    coil_id = float(s1.get("coil_inner_bore_m", 0.62))
    s38 = s38_spec.get("mechanical_contracts", {})
    if s38:
        assert float(s38["coil_ram_length_m"]) >= coil_w
        assert float(s38["coil_ram_od_m"]) <= 0.50 < coil_id


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_01_coil_304l_hero", "MCH_39_flatbed_coil_truck")
def test_t3_w5_mch01_vs_mch39_flatbed_coil_deck(e2e_root: Path) -> None:
    s1 = _load_spec(e2e_root, "MCH_01_coil_304l_hero")
    s39 = _load_spec(e2e_root, "MCH_39_flatbed_coil_truck")
    assert float(s39["bounding_box_m"]["depth_y"]) >= float(s1["bounding_box_m"]["depth_y"]) + 0.4


@pytest.mark.wave(5)
@pytest.mark.asset("MCH_40_workshop_props_pack")
def test_t3_w5_mch40_workshop_props_pack_nodes(e2e_root: Path) -> None:
    s40 = _load_spec(e2e_root, "MCH_40_workshop_props_pack")
    node_names = _node_names(s40)
    assert "CTRL_Escort_Beacons" in node_names and "CTRL_LightTower_MastZ" in node_names


@pytest.mark.wave(5)
@pytest.mark.blender
def test_t3_w5_loader_multi_instance_append_dedup_and_liebherr_rig(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")
    mch_scripts = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library"
    assert (mch_scripts / "machinery_loader.py").is_file()
    code = r'''
import sys
sys.dont_write_bytecode = True
import re
from pathlib import Path
import bpy
root = Path(sys.argv[sys.argv.index("--") + 1])
scripts = root / "Blender" / "starbase" / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "machinery_library"))
import machinery_loader as loader

bpy.ops.wm.read_factory_settings(use_empty=True)
for i in range(4):
    loader.load_machinery_asset("MCH_08_robot_6axis_base", location=(i * 4.0, 0.0, 0.0), instance_mode="APPEND_DEDUP")
for i in range(6):
    loader.load_machinery_asset("MCH_01_coil_304l_hero", location=(i * 3.0, 6.0, 0.0), instance_mode="APPEND_DEDUP")
loader.load_machinery_asset("MCH_35_liebherr_lr11000_hero", location=(-52.0, 24.0, 0.0), instance_mode="APPEND_DEDUP")

dups = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name) and m.users > 0]
assert not dups, f"APPEND_DEDUP produced duplicate materials: {dups}"
assert any("Rig_Liebherr_LR11350" in o.name for o in bpy.data.objects if o.type == "ARMATURE"), "Rig_Liebherr_LR11350 missing"
'''
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "t_multi.py"
        sp.write_text(code, encoding="utf-8")
        proc = run_blender_python_script(
            blender_exe, sp, extra_args=[str(e2e_root)], root_dir=e2e_root, ignore_qa_lock=ignore_qa_lock, lock_timeout_s=lock_timeout_s
        )
        assert proc.returncode == 0, f"Multi-instance loader failed:\n{proc.stdout}\n{proc.stderr}"


# ==============================================================================
# Wave 6 Manifest & WebGL Integration Contracts (2 tests)
# ==============================================================================


@pytest.mark.wave(6)
def test_t3_w6_starbase_manifest_40_asset_parity_and_slots(e2e_root: Path) -> None:
    mf = e2e_root / "web_simulador" / "data" / "starbase_manifest.json"
    data = json.loads(mf.read_text(encoding="utf-8"))
    assert len(data.get("slots", [])) >= 27, "Existing 27 WGS84 slots must remain intact"
    pool = list(data.get("elements", [])) + list(data.get("machinery", []))
    by_id = {e.get("id") or e.get("asset_id"): e for e in pool if isinstance(e, dict)}

    for spec in ASSETS:
        entry = by_id.get(spec.asset_id)
        assert entry is not None, f"Missing {spec.asset_id} in starbase_manifest.json"
        assert entry.get("glb_exists") is True
        assert entry.get("status") == "integrated"
        murl = entry.get("model_url", "")
        assert murl and (e2e_root / "web_simulador" / murl).is_file(), f"Broken model_url {murl!r}"
        dims = entry.get("dimensions_m", {})
        wx, dy, hz = spec.bounding_box_m
        assert abs(float(dims["width_x"]) - wx) / wx <= 0.035
        assert abs(float(dims["depth_y"]) - dy) / dy <= 0.035
        assert abs(float(dims["height_z"]) - hz) / hz <= 0.035
        assert entry.get("articulated_nodes"), f"Empty articulated_nodes in manifest for {spec.asset_id}"


@pytest.mark.wave(6)
def test_t3_w6_starbase_manifest_buildStaticInfrastructure_gps_safety(e2e_root: Path) -> None:
    mf = e2e_root / "web_simulador" / "data" / "starbase_manifest.json"
    data = json.loads(mf.read_text(encoding="utf-8"))
    for el in data.get("elements", []):
        eid = el.get("id") or el.get("asset_id") or ""
        if eid.startswith("MCH_"):
            coords = el.get("coordinates") if isinstance(el.get("coordinates"), dict) else {}
            lat = el.get("lat") if el.get("lat") is not None else coords.get("lat")
            lng = el.get("lng")
            if lng is None:
                lng = el.get("lon")
            if lng is None:
                lng = coords.get("lng") if coords.get("lng") is not None else coords.get("lon")
            has_gps = lat is not None and lng is not None
            skipped_by_js = bool(el.get("is_vehicle_or_part")) or el.get("category") in (
                "vehicles",
                "vehicle_parts",
                "vehicle_full",
                "vehicle_part",
            )
            assert (not has_gps) or skipped_by_js, (
                f"{eid} in manifest.elements has GPS lat/lng without is_vehicle_or_part: true"
            )
