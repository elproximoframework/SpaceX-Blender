#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_ship_v3_audit_8x.py
==========================
Generates the 14 fast BLENDER_EEVEE (or optional CYCLES) AgX technical visual
audit captures for Starship V3 Modular (S43) covering all sides and details.
Non-destructive (--copy-on-read default True; never modifies or saves over the .blend).

Usage:
  blender.exe --background --factory-startup --python-exit-code 1 \
    --python render_ship_v3_audit_8x.py -- --shots all --engine BLENDER_EEVEE --res-scale 1.0 --copy-on-read
"""

from __future__ import annotations

import argparse
import contextlib
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import bpy  # type: ignore
from mathutils import Vector  # type: ignore

SCRIPTS_STARBASE_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_STARBASE_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_STARBASE_DIR))

import config_paths  # noqa: E402

STARBASE_DIR = Path(config_paths.STARBASE_DIR)
DOSSIERS_DIR = Path(config_paths.DOSSIERS_DIR)
BLENDER_ROOT = Path(config_paths.BLENDER_ROOT)
TEXTURES_PBR_DIR = Path(config_paths.TEXTURES_PBR_DIR)

EPF_DIR = Path(r"d:\ElProximoFramework\core\motion_engine\blender_core")
if EPF_DIR.is_dir() and str(EPF_DIR) not in sys.path:
    sys.path.insert(0, str(EPF_DIR))
try:
    import epf_blender as epf  # type: ignore
except Exception:
    epf = None

RIG_PROPS = [
    "BellyFlop_AllFlaps",
    "Gimbal_Pitch_Deg",
    "Gimbal_Yaw_Deg",
    "PEZ_Door_Open",
    "SQD_Door_Open",
    "Starlink_Eject_Progress",
    "Throttle_SL3",
    "Throttle_RVac3",
    "Cryo_Frost",
    "Reentry_Soot",
    "Reentry_Glow",
]

SHOT_SPECS = [
    {
        "id": 1,
        "filename": "01_leeward_full.png",
        "res": (1080, 1620),
        "lens": 38.0,
        "cam_loc": (24.0, 56.0, 27.0),
        "target": (0.0, 0.0, 26.0),
        "frame": 1,
        "rig": {},
        "lighting": "exterior",
        "xray": None,
    },
    {
        "id": 2,
        "filename": "02_windward_tps_hex.png",
        "res": (1080, 1620),
        "lens": 38.0,
        "cam_loc": (-20.0, -56.0, 27.0),
        "target": (0.0, 0.0, 26.0),
        "frame": 1,
        "rig": {},
        "lighting": "windward_rim",
        "xray": None,
    },
    {
        "id": 3,
        "filename": "03_aft_engines_skirt_closeup.png",
        "res": (1600, 1200),
        "lens": 28.0,
        "cam_loc": (4.2, -5.8, -4.8),
        "target": (0.0, 0.0, 3.6),
        "frame": 1,
        "rig": {},
        "lighting": "engine_bay",
        "xray": None,
    },
    {
        "id": 4,
        "filename": "04_catch_fittings_closeup.png",
        "res": (1600, 1200),
        "lens": 45.0,
        "cam_loc": (9.5, -2.0, 39.1),
        "target": (4.3, 0.2, 39.3),
        "frame": 1,
        "rig": {},
        "lighting": "exterior",
        "xray": None,
    },
    {
        "id": 5,
        "filename": "05_pez_inward_door_starlink.png",
        "res": (1600, 1200),
        "lens": 45.0,
        "cam_loc": (5.5, 11.0, 36.2),
        "target": (0.0, 2.5, 35.2),
        "frame": 1,
        "rig": {"PEZ_Door_Open": 1.0, "Starlink_Eject_Progress": 0.65},
        "lighting": "pez_bay",
        "xray": None,
    },
    {
        "id": 6,
        "filename": "06_xray_4_downcomers_lox.png",
        "res": (1200, 1600),
        "lens": 34.0,
        "cam_loc": (14.0, -15.0, 14.5),
        "target": (0.0, 0.0, 13.8),
        "frame": 1,
        "rig": {},
        "lighting": "xray_studio",
        "xray": "downcomers",
    },
    {
        "id": 7,
        "filename": "07_xray_nosecone_headers.png",
        "res": (1200, 1600),
        "lens": 40.0,
        "cam_loc": (12.0, 9.2, 46.5),
        "target": (0.0, 0.0, 45.5),
        "frame": 1,
        "rig": {},
        "lighting": "xray_studio",
        "xray": "nosecone_headers",
    },
    {
        "id": 8,
        "filename": "08_exploded_modular_s43.png",
        "res": (1200, 1800),
        "lens": 36.0,
        "cam_loc": (56.0, 74.0, 46.0),
        "target": (0.0, 0.0, 35.0),
        "frame": 60,
        "rig": {},
        "lighting": "exterior",
        "xray": None,
    },
    {
        "id": 9,
        "filename": "09_flank_plus_x_full.png",
        "res": (1080, 1620),
        "lens": 36.0,
        "cam_loc": (65.0, 0.0, 26.0),
        "target": (0.0, 0.0, 26.0),
        "frame": 1,
        "rig": {},
        "lighting": "flank_dual",
        "xray": None,
    },
    {
        "id": 10,
        "filename": "10_flank_minus_x_full.png",
        "res": (1080, 1620),
        "lens": 36.0,
        "cam_loc": (-65.0, 0.0, 26.0),
        "target": (0.0, 0.0, 26.0),
        "frame": 1,
        "rig": {},
        "lighting": "flank_dual",
        "xray": None,
    },
    {
        "id": 11,
        "filename": "11_three_quarter_hero.png",
        "res": (1200, 1800),
        "lens": 36.0,
        "cam_loc": (24.0, 34.0, -18.0),
        "target": (0.0, 0.0, 23.0),
        "frame": 1,
        "rig": {},
        "lighting": "hero_low",
        "xray": None,
    },
    {
        "id": 12,
        "filename": "12_sqd_raceways_aft_rcs_closeup.png",
        "res": (1600, 1200),
        "lens": 34.0,
        "cam_loc": (0.0, 14.5, 2.8),
        "target": (0.0, 4.2, 2.8),
        "frame": 1,
        "rig": {"SQD_Door_Open": 1.0},
        "lighting": "sqd_detail",
        "xray": None,
    },
    {
        "id": 13,
        "filename": "13_fwd_flaps_hinges_closeup.png",
        "res": (1200, 1600),
        "lens": 38.0,
        "cam_loc": (8.5, 13.5, 45.2),
        "target": (2.8, 1.2, 44.6),
        "frame": 1,
        "rig": {},
        "lighting": "exterior",
        "xray": None,
    },
    {
        "id": 14,
        "filename": "14_aft_flaps_hinges_closeup.png",
        "res": (1200, 1600),
        "lens": 38.0,
        "cam_loc": (16.0, 11.5, 6.5),
        "target": (5.2, 0.0, 6.1),
        "frame": 1,
        "rig": {},
        "lighting": "flank_dual",
        "xray": None,
    },
]


@contextlib.contextmanager
def open_blend_readonly(blend_path: Path, copy_on_read: bool):
    if not blend_path.is_file():
        raise FileNotFoundError(f"Blend file not found: {blend_path}")
    if copy_on_read:
        with tempfile.TemporaryDirectory(prefix="ship_v3_audit_blend_") as tmpdir:
            tmp_blend = Path(tmpdir) / blend_path.name
            shutil.copy2(blend_path, tmp_blend)
            bpy.ops.wm.open_mainfile(filepath=str(tmp_blend), load_ui=False)
            try:
                yield tmp_blend
            finally:
                bpy.ops.wm.read_factory_settings(use_empty=True)
    else:
        bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False)
        try:
            yield blend_path
        finally:
            bpy.ops.wm.read_factory_settings(use_empty=True)


def configure_eevee_agx(scene: Any, samples: int) -> None:
    scene.render.engine = "BLENDER_EEVEE"
    eevee = scene.eevee
    eevee.taa_render_samples = max(1, samples)
    eevee.use_taa_reprojection = True
    if hasattr(eevee, "use_raytracing"):
        eevee.use_raytracing = True
    if hasattr(eevee, "ray_tracing_method"):
        eevee.ray_tracing_method = "SCREEN"
    if hasattr(eevee, "ray_tracing_options"):
        rto = eevee.ray_tracing_options
        rto.resolution_scale = "2"
        rto.trace_max_roughness = 0.65
        rto.use_denoise = True
    if hasattr(eevee, "use_fast_gi"):
        eevee.use_fast_gi = True
    if hasattr(eevee, "gi_cubemap_resolution"):
        eevee.gi_cubemap_resolution = "512"
    if hasattr(eevee, "use_shadows"):
        eevee.use_shadows = True
    if hasattr(eevee, "shadow_ray_count"):
        eevee.shadow_ray_count = 1
    if hasattr(eevee, "shadow_step_count"):
        eevee.shadow_step_count = 6
    if hasattr(eevee, "shadow_resolution_scale"):
        eevee.shadow_resolution_scale = 1.0

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "NONE"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"


def configure_cycles_agx(scene: Any, samples: int) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.samples = max(1, samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.adaptive_min_samples = min(16, max(1, samples))
    scene.cycles.transparent_max_bounces = 16
    scene.cycles.max_bounces = 12
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 12
    scene.cycles.use_denoising = True

    use_optix = False
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        optix_devs = [d for d in prefs.devices if d.type == "OPTIX"]
        if optix_devs:
            for d in prefs.devices:
                d.use = (d.type == "OPTIX")
            scene.cycles.device = "GPU"
            scene.cycles.denoiser = "OPTIX"
            scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
            use_optix = True
    except Exception:
        use_optix = False

    if not use_optix:
        scene.cycles.device = "CPU"
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"


def _get_or_create_audit_coll(scene: Any) -> Any:
    col = bpy.data.collections.get("_AUDIT_8X_STAGE")
    if col is None:
        col = bpy.data.collections.new("_AUDIT_8X_STAGE")
        scene.collection.children.link(col)
    return col


def _aim_object(obj: Any, loc: Tuple[float, float, float], target: Tuple[float, float, float]) -> None:
    obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _make_light(
    name: str,
    ltype: str,
    energy: float,
    color: Tuple[float, float, float],
    loc: Tuple[float, float, float],
    target: Tuple[float, float, float],
    coll: Any,
    size: float = 8.0,
    angle_deg: float = 2.0,
) -> Any:
    ldata = bpy.data.lights.new(name=name, type=ltype)
    ldata.energy = energy
    ldata.color = color
    if ltype == "SUN":
        ldata.angle = math.radians(angle_deg)
    elif ltype == "AREA":
        ldata.size = size
    lobj = bpy.data.objects.new(name, ldata)
    coll.objects.link(lobj)
    _aim_object(lobj, loc, target)
    return lobj


def _build_exterior_world(scene: Any) -> Any:
    world = bpy.data.worlds.new("_Audit_Exterior_World")
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")

    hdri_path = TEXTURES_PBR_DIR / "hdri" / "sky_texas_clear.exr"
    if not hdri_path.is_file():
        hdri_path = BLENDER_ROOT / "textures_pbr" / "hdri" / "sky_texas_clear.exr"

    if hdri_path.is_file():
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdri_path), check_existing=True)
        try:
            env.image.colorspace_settings.name = "Linear Rec.709"
        except Exception:
            pass
        bg.inputs["Strength"].default_value = 1.05
        lp = nt.nodes.new("ShaderNodeLightPath")
        bg_cam = nt.nodes.new("ShaderNodeBackground")
        bg_cam.inputs["Color"].default_value = (0.18, 0.23, 0.30, 1.0)
        bg_cam.inputs["Strength"].default_value = 1.0
        mix_s = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        nt.links.new(lp.outputs["Is Camera Ray"], mix_s.inputs["Fac"])
        nt.links.new(bg.outputs["Background"], mix_s.inputs[1])
        nt.links.new(bg_cam.outputs["Background"], mix_s.inputs[2])
        nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])
    else:
        bg.inputs["Color"].default_value = (0.24, 0.30, 0.38, 1.0)
        bg.inputs["Strength"].default_value = 1.35
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    scene.world = world
    return world


def _build_xray_studio_world(scene: Any) -> Any:
    if epf is not None and hasattr(epf, "setup_world_studio_light"):
        return epf.setup_world_studio_light(
            scene,
            bg_top=(0.72, 0.78, 0.86),
            bg_horizon=(0.92, 0.95, 0.98),
            env_strength=0.65,
        )
    world = bpy.data.worlds.new("_Audit_XRay_Studio")
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.78, 0.83, 0.90, 1.0)
    bg.inputs["Strength"].default_value = 0.80
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    scene.world = world
    return world


def _get_xray_glass_mat() -> Any:
    mat = bpy.data.materials.get("_Audit_XRay_Shell_Glass")
    if mat is None:
        if epf is not None and hasattr(epf, "make_clear_glass"):
            mat = epf.make_clear_glass(
                "_Audit_XRay_Shell_Glass",
                tint_rgb=(0.72, 0.86, 0.96),
                roughness=0.06,
                alpha=0.13,
                edge_rgb=(0.08, 0.42, 0.68),
                edge_strength=0.45,
            )
        else:
            mat = bpy.data.materials.new("_Audit_XRay_Shell_Glass")
            nt = mat.node_tree
            nt.nodes.clear()
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            bsdf.inputs["Base Color"].default_value = (0.72, 0.86, 0.96, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.04
            bsdf.inputs["Roughness"].default_value = 0.06
            bsdf.inputs["Alpha"].default_value = 0.13
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = True
    if hasattr(mat, "use_transparency_overlap"):
        mat.use_transparency_overlap = False
    return mat


def _xray_targets(mode: str) -> List[Any]:
    if mode == "downcomers":
        # Override AX_Ring_R03/R04, A3/A2/CX rings, welds, stringers, leeward patches/raceways, and TPS shields/blankets; keep downcomers, domes & slosh baffles opaque
        pat = re.compile(
            r"^(AX_Ring_R0[34]|AX_WaveWeld_R0[34]|AX_Weld_R02_R03|AX_Weld_R03_R04|AX_MiniStringer_WeldBelt|"
            r"AX_Weld_AftDome_Belt|AX_Aft_Dome_YRing|AX_Compression_Ring_3|AX_Internal_Stringers_72x|"
            r"A3_Ring_R\d{2}|A2_Ring_R\d{2}|CX_Ring_R1[23]|"
            r"(AX|A3|A2|CX)_TPS_Shield.*|(AX|A3|A2|CX)_TPS_Leeward_Patch_[RL]|"
            r"(AX|A3|A2|CX)_Raceway_Leeward_[RL]|"
            r"(A3|A2)_(Weld|WaveWeld|Internal_Stringers).*|A3_AftFlap_HDoubler_[RL]|"
            r"A3_Side_QD_Port_R|A3_LOX_Cryo_Vent_Port|CX_Side_QD_Port_[RL]|"
            r"CX_(Weld_R12_R13|WaveWeld_R1[23]|Internal_Stringers_64x|Internal_Frame_Lower|Common_Dome_YRing|CommonDome_.*))$"
        )
    elif mode == "nosecone_headers":
        # Override NC/PL upper shell, TPS shields, stringers, exterior vents/RCS/catch/S43 decals; keep Header Tanks, perforated skirt, and pipes opaque
        pat = re.compile(
            r"^(NC_Cone_Course_\d{2}|NC_Nose_Cap|NC_TPS_Shield.*|NC_Weld_Level_\d{2}|"
            r"PL_Ring_R21|PL_TPS_Shield.*|PL_Weld_R20_R21|PL_WaveWeld_R21|"
            r"NC_Internal_Stringers|NC_TPS_Leeward_Patch_[RL]|NC_Leeward_Vent_.*|"
            r"NC_RCS_Thruster_.*|NC_Header_Cryo_Vent|NC_Tip_Vent_Cap|"
            r"NC_V3_Catch_Pin_Hero_[RL]|NC_Catch_Double8_Port_[RL]|NC_Decal_S43_[RL]|"
            r"PL_Leeward_Vent_[RL])$"
        )
    else:
        return []
    return [o for o in bpy.data.objects if o.type == "MESH" and pat.match(o.name)]


def _xray_hide_targets(mode: str) -> List[Any]:
    if mode == "downcomers":
        pat = re.compile(r"^(Ship_Aft_Flap_[RL]|Ship_AftFlap_(Aerocover|GapSeal|Clevis_Hinges)_[RL])$")
    elif mode == "nosecone_headers":
        pat = re.compile(r"^(Ship_Fwd_Flap_[RL](_GapSeal|_Hinge_Actuators)?|NC_FwdFlap_ActuatorAsm_[RL]|NC_Avionics_Battery_Racks)$")
    else:
        return []
    return [o for o in bpy.data.objects if pat.match(o.name)]


def _setup_audit_lights(stage_coll: Any) -> Dict[str, Any]:
    # Disable any legacy studio lights from the .blend so our lighting is deterministic
    for ob in bpy.data.objects:
        if ob.type == "LIGHT":
            ob.hide_render = True

    lights = {
        "key_sun": _make_light(
            "_Audit_Key_Sun", "SUN", 2.8, (1.0, 0.98, 0.94),
            (30.0, 30.0, 50.0), (0.0, 0.0, 26.0), stage_coll, angle_deg=1.8,
        ),
        "fill_area": _make_light(
            "_Audit_Fill_Area", "AREA", 4500.0, (0.85, 0.92, 1.0),
            (-26.0, 28.0, 28.0), (0.0, 0.0, 26.0), stage_coll, size=22.0,
        ),
        "rim_area": _make_light(
            "_Audit_Rim_Area", "AREA", 6000.0, (1.0, 0.96, 0.92),
            (22.0, -32.0, 34.0), (0.0, 0.0, 26.0), stage_coll, size=20.0,
        ),
        "windward_grazing": _make_light(
            "_Audit_Windward_Grazing", "AREA", 9000.0, (1.0, 0.97, 0.92),
            (-28.0, -24.0, 32.0), (0.0, 0.0, 26.0), stage_coll, size=24.0,
        ),
        "windward_sun": _make_light(
            "_Audit_Windward_Sun", "SUN", 2.4, (1.0, 0.97, 0.93),
            (-32.0, -36.0, 42.0), (0.0, 0.0, 26.0), stage_coll, angle_deg=8.0,
        ),
        "engine_bay_fill": _make_light(
            "_Audit_EngineBay_Fill", "AREA", 1800.0, (1.0, 0.98, 0.95),
            (0.0, 1.2, -5.8), (0.0, 0.0, 4.0), stage_coll, size=5.5,
        ),
        "pez_bay_fill": _make_light(
            "_Audit_PezBay_Fill", "AREA", 2200.0, (0.96, 0.98, 1.0),
            (3.0, 9.5, 35.8), (0.0, 1.5, 35.5), stage_coll, size=4.0,
        ),
        "sqd_cavity_fill": _make_light(
            "_Audit_SQDCavity_Fill", "AREA", 250.0, (0.98, 0.99, 1.0),
            (1.8, 9.5, 2.2), (0.0, 4.1, 2.5), stage_coll, size=3.0,
        ),
    }
    return lights


def render_shots(
    blend_path: Path,
    out_dir: Path,
    shot_ids: List[int],
    samples: int,
    res_scale: float,
    copy_on_read: bool,
    engine: str = "BLENDER_EEVEE",
) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered_paths: List[Path] = []

    with open_blend_readonly(blend_path, copy_on_read):
        scene = bpy.context.scene
        if engine == "CYCLES":
            configure_cycles_agx(scene, samples=samples)
        else:
            configure_eevee_agx(scene, samples=samples)
        stage_coll = _get_or_create_audit_coll(scene)
        lights = _setup_audit_lights(stage_coll)

        cam_data = bpy.data.cameras.new("_Audit_Camera_Data")
        cam_data.clip_start = 0.05
        cam_data.clip_end = 1000.0
        cam_obj = bpy.data.objects.new("_Audit_Camera", cam_data)
        stage_coll.objects.link(cam_obj)
        scene.camera = cam_obj

        rig = bpy.data.objects.get("Rig_Starship_V3")
        ctrl = rig.pose.bones.get("CTRL_Ship_Flight") if (rig and rig.pose) else None
        xray_glass = _get_xray_glass_mat()
        ext_world = _build_exterior_world(scene)
        xray_world = _build_xray_studio_world(scene)

        def _reset_state() -> None:
            scene.frame_set(1)
            if ctrl is not None:
                for p in RIG_PROPS:
                    if p in ctrl:
                        ctrl[p] = 0.0
                rig.update_tag()
                scene.frame_set(scene.frame_current)
            bpy.context.view_layer.update()

        spec_by_id = {s["id"]: s for s in SHOT_SPECS}
        for sid in shot_ids:
            spec = spec_by_id[sid]
            saved_mats: Dict[str, List[Any]] = {}
            saved_shadows: Dict[str, bool] = {}
            saved_hide_render: Dict[str, bool] = {}
            saved_rig: Dict[str, Any] = {}
            try:
                _reset_state()
                scene.frame_set(spec["frame"])
                if ctrl is not None:
                    for k, v in spec["rig"].items():
                        if k in ctrl:
                            saved_rig[k] = ctrl[k]
                            ctrl[k] = float(v)
                    rig.update_tag()
                    scene.frame_set(spec["frame"])
                bpy.context.view_layer.update()

                # Lighting preset per shot
                lmode = spec["lighting"]
                lights["windward_grazing"].hide_render = lmode not in ("windward_rim", "flank_dual")
                lights["windward_sun"].hide_render = lmode not in ("windward_rim", "flank_dual")
                lights["engine_bay_fill"].hide_render = lmode not in ("engine_bay", "hero_low")
                lights["pez_bay_fill"].hide_render = (lmode != "pez_bay")
                lights["sqd_cavity_fill"].hide_render = (lmode != "sqd_detail")
                if lmode == "xray_studio":
                    scene.world = xray_world
                    lights["key_sun"].data.energy = 1.6
                    lights["fill_area"].data.energy = 3200.0
                    lights["rim_area"].data.energy = 3500.0
                else:
                    scene.world = ext_world
                    lights["key_sun"].data.energy = 2.8
                    lights["fill_area"].data.energy = 4500.0
                    lights["rim_area"].data.energy = 6000.0

                # Temporary X-Ray glass overrides & selective occlusion hiding
                if spec["xray"]:
                    for ob in _xray_targets(spec["xray"]):
                        saved_mats[ob.name] = list(ob.data.materials)
                        if hasattr(ob, "visible_shadow"):
                            saved_shadows[ob.name] = bool(ob.visible_shadow)
                            ob.visible_shadow = False
                        ob.data.materials.clear()
                        ob.data.materials.append(xray_glass)
                    for ob in _xray_hide_targets(spec["xray"]):
                        saved_hide_render[ob.name] = bool(ob.hide_render)
                        ob.hide_render = True

                # Camera & resolution
                w = max(64, int(round(spec["res"][0] * res_scale)))
                h = max(64, int(round(spec["res"][1] * res_scale)))
                scene.render.resolution_x = w
                scene.render.resolution_y = h
                scene.render.resolution_percentage = 100
                cam_data.lens = spec["lens"]
                _aim_object(cam_obj, spec["cam_loc"], spec["target"])

                out_file = out_dir / spec["filename"]
                scene.render.filepath = str(out_file)
                print(f"[AUDIT] Rendering shot {spec['id']}: {out_file.name} ({w}x{h}, {engine}, {samples} spp)...")
                bpy.ops.render.render(write_still=True)
                rendered_paths.append(out_file)
            finally:
                # Restore materials, shadows & rig state cleanly so shots never leak
                for ob_name, orig_mats in saved_mats.items():
                    ob = bpy.data.objects.get(ob_name)
                    if ob and ob.data:
                        ob.data.materials.clear()
                        for m in orig_mats:
                            ob.data.materials.append(m)
                for ob_name, orig_shadow in saved_shadows.items():
                    ob = bpy.data.objects.get(ob_name)
                    if ob and hasattr(ob, "visible_shadow"):
                        ob.visible_shadow = orig_shadow
                for ob_name, orig_hide in saved_hide_render.items():
                    ob = bpy.data.objects.get(ob_name)
                    if ob is not None:
                        ob.hide_render = orig_hide
                if ctrl is not None and saved_rig:
                    for k, orig_val in saved_rig.items():
                        if k in ctrl:
                            ctrl[k] = orig_val
                _reset_state()

    return rendered_paths


def parse_shots_arg(val: str) -> List[int]:
    norm = val.strip().lower()
    if norm == "all":
        return [s["id"] for s in SHOT_SPECS]
    if norm == "core8":
        return [s["id"] for s in SHOT_SPECS if s["id"] <= 8]
    max_sid = len(SHOT_SPECS)
    ids = []
    for part in val.split(","):
        p = part.strip()
        if not p:
            continue
        sid = int(p)
        if sid < 1 or sid > max_sid:
            raise ValueError(f"Invalid shot id {sid}; expected 1..{max_sid}")
        if sid not in ids:
            ids.append(sid)
    if not ids:
        raise ValueError("No shots selected.")
    return ids


def main() -> int:
    raw_argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Capture 14 BLENDER_EEVEE (or optional CYCLES) AgX audit shots for Starship V3 Modular.")
    ap.add_argument("--shots", default="all", help="Comma-separated shot IDs (1..14), 'core8', or 'all'")
    ap.add_argument("--blend", type=Path, default=STARBASE_DIR / "ship_v3_modular.blend")
    ap.add_argument("--out-dir", type=Path, default=DOSSIERS_DIR / "ship_v3_modular" / "renders")
    ap.add_argument("--engine", choices=["BLENDER_EEVEE", "CYCLES"], default="BLENDER_EEVEE")
    ap.add_argument("--samples", type=int, default=None, help="Render samples (default: 24 for BLENDER_EEVEE, 96 for CYCLES)")
    ap.add_argument("--res-scale", type=float, default=1.0)
    ap.add_argument("--copy-on-read", action=argparse.BooleanOptionalAction, default=True)
    args = ap.parse_args(raw_argv)

    samples = args.samples if args.samples is not None else (96 if args.engine == "CYCLES" else 24)
    shot_ids = parse_shots_arg(args.shots)
    rendered = render_shots(
        blend_path=args.blend,
        out_dir=args.out_dir,
        shot_ids=shot_ids,
        samples=samples,
        res_scale=args.res_scale,
        copy_on_read=args.copy_on_read,
        engine=args.engine,
    )
    print(f"[AUDIT] Completed {len(rendered)} render(s) in {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
