"""Authoritative specification registry for all 48 machinery assets (MCH_01-MCH_48) and 53 features (F1-F53)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


FAMILY_DIRS: Dict[str, str] = {
    "W1": "W1_bobinas_rolado",
    "W2": "W2_robots_soldadura",
    "W3": "W3_domos_prensas",
    "W4": "W4_tps_flaps_payload",
    "W5": "W5_raptor_gruas",
    "W6": "W6_pruebas_captura",
    "W7": "W7_logistica_taller",
    "W8": "W8_block3_v3",
}

REQUIRED_SPEC_KEYS: Tuple[str, ...] = (
    "asset_id",
    "name",
    "family",
    "wave",
    "priority",
    "collection_name",
    "root_empty",
    "bounding_box_m",
    "base_z_m",
    "origin_m",
    "rig_type",
    "armature_name",
    "articulated_nodes",
    "triangle_budget_perfil_b",
    "triangle_budget_perfil_a_max",
    "parts_breakdown",
    "materials",
    "exports",
    "reference_images",
)

MCH_09_SUB_ROOTS: Tuple[str, ...] = (
    "MCH_09a_stringer_laser",
    "MCH_09b_dome_tig_laser",
    "MCH_09c_tps_stud_welder",
    "MCH_09d_tps_vacuum_gripper",
)

MASTER_SCENE_FILES: Tuple[str, ...] = (
    "Starfactory_Produccion_Video.blend",
    "megabay_1.blend",
    "megabay_2.blend",
    "starbase_rollout_gse_video.blend",
)

STARFACTORY_STATIONS: Dict[str, Tuple[float, float, float]] = {
    "ST01_Bobinas_Acero_304L": (82.0, 22.0, 0.0),
    "ST02_Linea_Rolado_Soldadura_Anillos": (44.0, 22.0, 0.0),
    "ST03_Celda_Robots_Stringers": (6.0, 22.0, 0.0),
    "ST04_Prensa_Hidraulica_Domos": (-32.0, 22.0, 0.0),
    "ST05_Celda_Robotica_TPS": (-68.0, 22.0, 0.0),
    "ST06_Integracion_Raptor3": (-228.0, 64.0, 0.0),
}

# Patterns for originality, copyright, and Blender 5.1.2 static hygiene checks
FORBIDDEN_EXTERNAL_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?\b(?:sketchfab\.com|cgtrader\.com|turbosquid\.com|blendswap\.com|"
    r"blend_swap|blenderkit\.com|printables\.com|thingiverse\.com|grabcad\.com|cults3d\.com|"
    r"polyhaven\.com|ambientcg\.com|artstation\.com|patreon\.com|gumroad\.com|youtube\.com|"
    r"youtu\.be|x\.com|twitter\.com|github\.com|gitlab\.com)\b",
    re.IGNORECASE,
)

FORBIDDEN_IMPORTER_RE = re.compile(
    r"\b(blenderkit|import_scene\.(?:obj|fbx|gltf|x3d)|wm\.(?:obj|fbx|gltf|stl|ply)_import|addons_y_externos)\b"
)

FORBIDDEN_LICENSE_RE = re.compile(
    r"\b(CC[- ]?BY[- ]?(?:NC|ND|SA)?|CC0|Attribution\s+Required|All\s+Rights\s+Reserved|Non[- ]?Commercial)\b",
    re.IGNORECASE,
)

FORBIDDEN_ATTRIBUTION_RE = re.compile(
    r"\b(copied\s+from|adapted\s+from|credit(?:s)?\s+to|modeled\s+by|"
    r"created\s+by\s+(?!SpaceX|NASA|SpaceX\s+Starbase|SimuladorStarship)|"
    r"author\s*:|modelo\s+1:100\s*#\d+)\b",
    re.IGNORECASE,
)

FORBIDDEN_SOCIAL_HANDLE_RE = re.compile(
    r"(?<![A-Za-z0-9_.])@(?!dataclass\b|staticmethod\b|property\b|classmethod\b|abstractmethod\b|pytest\b|functools\b|contextlib\b|typing\b)[A-Za-z0-9_]{3,}"
)

FORBIDDEN_LEGACY_PATH_RE = re.compile(
    r"(Soporte/Blender|Soporte\\Blender|prototipos/01_simulador_orbital|Noticias/SpaceX/blender_starfactory)"
)

FORBIDDEN_LOCALIZED_NODE_RE = re.compile(
    r"\.nodes(?:\[|\s*\.get\s*\(\s*)[\"'](?:Principled BSDF|BSDF Principista|Material Output)[\"'](?:\]|\s*[\),])"
)

ALLOWED_RENDER_IMAGE_PARENTS: Tuple[str, ...] = (
    "audit_keyframes",
    "capturas_acero_304l",
    "qa_previews",
    "capturas_fase5_sets",
)

RESIDUAL_FRAME_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"^\d{4,}\.(?:png|exr|jpg|jpeg|tif|tiff)$", re.IGNORECASE),
    re.compile(r"^frame[_-]?\d+\.(?:png|exr|jpg|jpeg|tif|tiff)$", re.IGNORECASE),
    re.compile(r"^render[_-]?\d+\.(?:png|exr|jpg|jpeg|tif|tiff)$", re.IGNORECASE),
)

FORBIDDEN_ROOT_PREFIXES: Tuple[str, ...] = ("referencias_", "blender_", "renders_")


def is_whitelisted_render_image(path) -> bool:
    """Return True only for genuinely whitelisted render preview artifacts.
    Inside audit_keyframes/, only named audit keyframes (e.g. audit_*.png) are whitelisted;
    numeric render frames (0001.png, frame_0001.png, render_0001.png) are NOT whitelisted.
    """
    parts = getattr(path, "parts", ())
    name = getattr(path, "name", str(path))
    if not any(part in ALLOWED_RENDER_IMAGE_PARENTS for part in parts):
        return False
    if "audit_keyframes" in parts:
        return not any(pat.match(name) for pat in RESIDUAL_FRAME_PATTERNS)
    return True


_PY_DECORATOR_LINE_RE = re.compile(r"^\s*@[A-Za-z_][A-Za-z0-9_.]*(?:\s*\(.*)?$")


def scan_originality_text(text: str, check_importer: bool = False) -> List[str]:
    """Scan markdown or Python text for copyright, external asset, creator handle, or Blender 5.1.2 violations."""
    hits: List[str] = []
    if FORBIDDEN_EXTERNAL_URL_RE.search(text):
        hits.append("forbidden_external_url")
    if FORBIDDEN_LICENSE_RE.search(text):
        hits.append("forbidden_license_marker")
    if FORBIDDEN_ATTRIBUTION_RE.search(text):
        hits.append("forbidden_attribution_phrase")

    handle_text = (
        "\n".join(ln for ln in text.splitlines() if not _PY_DECORATOR_LINE_RE.match(ln))
        if check_importer
        else text
    )
    if FORBIDDEN_SOCIAL_HANDLE_RE.search(handle_text):
        hits.append("forbidden_social_handle")

    if FORBIDDEN_LEGACY_PATH_RE.search(text):
        hits.append("forbidden_legacy_path")
    if check_importer:
        if FORBIDDEN_IMPORTER_RE.search(text):
            hits.append("forbidden_3d_importer")
        if FORBIDDEN_LOCALIZED_NODE_RE.search(text):
            hits.append("forbidden_localized_node_lookup")
    return hits


@dataclass(frozen=True)
class AssetSpec:
    feature_num: int
    asset_id: str
    short_id: str
    name: str
    family: str
    w_dir: str
    wave: int
    milestone: str
    priority: str
    tri_budget_b: Tuple[int, int]
    tri_max_a: int
    rig_type: str
    armature_name: Optional[str]
    bounding_box_m: Tuple[float, float, float]
    articulated_nodes: Tuple[str, ...]
    legacy_highpoly_allowed: bool = False


@dataclass(frozen=True)
class FeatureSpec:
    feature_num: int
    feature_id: str
    wave: int
    milestone: str
    description: str
    asset_id: Optional[str] = None


def _mk_asset(
    feature_num: int,
    asset_id: str,
    name: str,
    family: str,
    wave: int,
    milestone: str,
    priority: str,
    tri_budget_b: Tuple[int, int],
    rig_type: str,
    bounding_box_m: Tuple[float, float, float],
    articulated_nodes: Tuple[str, ...],
    armature_name: Optional[str] = None,
    legacy_highpoly_allowed: bool = False,
) -> AssetSpec:
    short_id = "_".join(asset_id.split("_")[:2])
    resolved_armature = armature_name
    if rig_type == "Armature" and not resolved_armature:
        resolved_armature = f"Rig_{short_id}"
    return AssetSpec(
        feature_num=feature_num,
        asset_id=asset_id,
        short_id=short_id,
        name=name,
        family=family,
        w_dir=FAMILY_DIRS[family],
        wave=wave,
        milestone=milestone,
        priority=priority,
        tri_budget_b=tri_budget_b,
        tri_max_a=60000,
        rig_type=rig_type,
        armature_name=resolved_armature,
        bounding_box_m=bounding_box_m,
        articulated_nodes=articulated_nodes,
        legacy_highpoly_allowed=legacy_highpoly_allowed,
    )


ASSETS: Tuple[AssetSpec, ...] = (
    # Wave 1 (P0) - Features 4..9
    _mk_asset(
        4,
        "MCH_08_robot_6axis_base",
        "6-Axis Heavy Industrial Robot Base",
        "W2",
        1,
        "M2",
        "P0",
        (35000, 120000),
        "Armature",
        (2.20, 1.50, 3.90),
        ("J1_Base", "J2_Shoulder", "J3_Elbow", "J4_Forearm", "J5_Wrist", "J6_Flange", "Axis7_Rail"),
        armature_name="Rig_MCH_08",
    ),
    _mk_asset(
        5,
        "MCH_09_eoats_welding_kit",
        "Modular 4-EOAT Welding & TPS Kit",
        "W2",
        1,
        "M2",
        "P0",
        (35000, 120000),
        "CTRL_Empty",
        (2.40, 1.20, 1.10),
        MCH_09_SUB_ROOTS,
    ),
    _mk_asset(
        6,
        "MCH_12_circumferential_welder_mast",
        "28m Column & Boom Circumferential Welder Mast",
        "W2",
        1,
        "M2",
        "P0",
        (35000, 120000),
        "Armature",
        (8.50, 4.20, 28.00),
        ("CTRL_Mast_BaseRotateZ", "CTRL_Carriage_Z", "CTRL_Boom_ExtendX", "CTRL_WeldHead_Pitch"),
        armature_name="Rig_MCH_12",
    ),
    _mk_asset(
        7,
        "MCH_23_raptor_install_lift_cart",
        "Raptor 3 Self-Propelled Hydraulic Install Lift Cart",
        "W5",
        1,
        "M2",
        "P0",
        (35000, 120000),
        "Armature",
        (2.80, 1.80, 2.40),
        ("CTRL_Lift_Scissor_Z", "CTRL_Cradle_TiltPitch", "CTRL_Cradle_Roll", "CTRL_Wheels_Steer"),
        armature_name="Rig_MCH_23",
    ),
    _mk_asset(
        8,
        "MCH_28_cryo_thrust_simulator",
        "13-Piston Hydraulic Cryo Thrust Simulator",
        "W6",
        1,
        "M2",
        "P0",
        (35000, 120000),
        "Armature",
        (6.80, 6.80, 4.20),
        ("CTRL_Thrust_Pistons_Center3_Z", "CTRL_Thrust_Pistons_Mid10_Z", "CTRL_N2_Manifold_Valves"),
        armature_name="Rig_MCH_28",
    ),
    _mk_asset(
        9,
        "MCH_30_catch_interface_steelwool_hero",
        "85mm Macro V3 Catch Interface & Steel-Wool Mesh Pad",
        "W6",
        1,
        "M2",
        "P0",
        (35000, 120000),
        "CTRL_Empty",
        (2.40, 1.60, 1.80),
        ("CTRL_CatchPin_SlideX", "CTRL_Pad_CompressionZ", "CTRL_PusherArm_Extend", "CTRL_Variant_Pyron"),
    ),
    # Wave 2 (P1) - Features 10..19
    _mk_asset(
        10,
        "MCH_01_coil_304l_hero",
        "304L Stainless Steel Coil & Cradle",
        "W1",
        2,
        "M3",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (2.10, 1.90, 2.05),
        ("CTRL_Coil_Body", "CTRL_Unroll_Strip"),
    ),
    _mk_asset(
        11,
        "MCH_02_chook_coil_lifter",
        "25t C-Hook Coil Lifter",
        "W1",
        2,
        "M3",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (2.60, 0.80, 2.40),
        ("CTRL_Lift_Shackle", "CTRL_CHook_Swivel", "CTRL_Coil_Prong_Pivot"),
    ),
    _mk_asset(
        12,
        "MCH_03_uncoiler_decoiler",
        "25t Hydraulic Uncoiler & Coil Car",
        "W1",
        2,
        "M3",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (5.50, 3.20, 2.80),
        ("CTRL_Mandrel_Rotate", "CTRL_Mandrel_Expand", "CTRL_CoilCar_TravelX", "CTRL_Snubber_Arm"),
    ),
    _mk_asset(
        13,
        "MCH_04_multiroll_leveler",
        "Multi-Roll Precision Sheet Leveler",
        "W1",
        2,
        "M3",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (4.80, 3.00, 2.30),
        ("CTRL_UpperHead_Z", "CTRL_WorkRolls_Rot", "CTRL_EntryGuide_Adjust"),
    ),
    _mk_asset(
        14,
        "MCH_05_fiber_laser_cutter",
        "CNC Fiber Laser Cutting Gantry",
        "W1",
        2,
        "M3",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (7.50, 3.60, 2.80),
        ("CTRL_Gantry_X", "CTRL_Carriage_Y", "CTRL_LaserHead_Z", "CTRL_DragChain_Flex"),
    ),
    _mk_asset(
        15,
        "MCH_06_plate_roll_bender",
        "3/4-Roll Industrial Plate Roll Bender",
        "W1",
        2,
        "M3",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (5.50, 3.50, 3.00),
        ("CTRL_TopRoll_Rot", "CTRL_SideRoll_L", "CTRL_SideRoll_R", "CTRL_DropEnd_Latch", "CTRL_RingGuide_Arm"),
    ),
    _mk_asset(
        16,
        "MCH_07_seam_welder_planisher",
        "Vertical Longitudinal Seam Welder & Planisher",
        "W1",
        2,
        "M3",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (3.20, 2.40, 5.60),
        ("CTRL_WeldCarriage_Z", "CTRL_Planisher_Roller", "CTRL_NDT_UT_Scanner", "CTRL_ClampingFingers"),
    ),
    _mk_asset(
        17,
        "MCH_10_ring_rounding_spider",
        "Internal Radial Ring-Rounding Spider Jig",
        "W2",
        2,
        "M3",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (9.00, 9.00, 1.85),
        ("CTRL_CentralHub_Z", "CTRL_RadialArms_Extend"),
    ),
    _mk_asset(
        18,
        "MCH_11_turntable_welding_pro",
        "10.2m Motorized Welding Turntable",
        "W2",
        2,
        "M3",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (10.20, 10.20, 0.72),
        ("CTRL_Turntable_RotateZ", "CTRL_RadialClamps_16"),
    ),
    _mk_asset(
        19,
        "MCH_13_mobile_welding_station",
        "Mobile Workshop Welding Cart",
        "W2",
        2,
        "M3",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (1.60, 0.95, 1.65),
        ("CTRL_Wheels_Front", "CTRL_Wheels_Rear", "CTRL_BoomWireFeeder_Swing", "CTRL_Torch_Handle"),
    ),
    # Wave 3 (P1) - Features 20..28
    _mk_asset(
        20,
        "MCH_14_hydraulic_dome_press",
        "4-Column Giant Hydraulic Dome Press",
        "W3",
        3,
        "M4",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (6.60, 5.40, 8.75),
        ("CTRL_HydraulicRam_Z", "CTRL_AuxCylinders_Z", "CTRL_SafetyGate"),
    ),
    _mk_asset(
        21,
        "MCH_15_dome_gore_welding_jig",
        "Rotary Dome Gore Assembly & Orbital Welding Jig",
        "W3",
        3,
        "M4",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (9.20, 9.20, 4.50),
        ("CTRL_JigTable_RotateZ", "CTRL_OrbitalArm_Pitch", "CTRL_GoreClamps"),
    ),
    _mk_asset(
        22,
        "MCH_16_nosecone_stretch_jig",
        "9.0m Nosecone Assembly Jig & Header Gantry",
        "W3",
        3,
        "M4",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (10.50, 10.50, 15.25),
        ("CTRL_LevelPlatforms_Adjust", "CTRL_HeaderGantry_Z", "CTRL_HeaderHoist_Y"),
    ),
    _mk_asset(
        23,
        "MCH_17_barrel_flip_rig",
        "180-Deg Barrel/Dome Flipping Spreader Beam",
        "W3",
        3,
        "M4",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (10.00, 2.20, 4.00),
        ("CTRL_MainLift_Hook", "CTRL_Flip_Rotate180", "CTRL_ClampingShoes"),
    ),
    _mk_asset(
        24,
        "MCH_18_tps_tile_cart_rack",
        "Inclined Hexagonal TPS Tile Rack Cart",
        "W4",
        3,
        "M4",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (1.85, 1.15, 1.75),
        ("CTRL_Casters_Swivel", "CTRL_PinDrawer_SlideX", "CTRL_TrayTilt"),
    ),
    _mk_asset(
        25,
        "MCH_19_tps_blanket_dispenser",
        "TPS Thermal Blanket Dispenser & Optical Scanner",
        "W4",
        3,
        "M4",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (2.20, 1.10, 1.65),
        ("CTRL_BlanketRoll_Rot", "CTRL_CutterBar_Slide", "CTRL_HandheldScanner"),
    ),
    _mk_asset(
        26,
        "MCH_20_flap_gridfin_install_rig",
        "Tilting Lift & Install Rig for Flaps & Grid Fins",
        "W4",
        3,
        "M4",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (5.20, 3.20, 3.60),
        ("CTRL_TiltCradle_Pitch", "CTRL_LevelingJacks_4", "CTRL_LiftBeam_Adjust"),
    ),
    _mk_asset(
        27,
        "MCH_21_starlink_pez_loader",
        "Cleanroom Starlink V3 PEZ Dispenser Loader",
        "W4",
        3,
        "M4",
        "P1",
        (35000, 120000),
        "CTRL_Empty",
        (6.50, 3.50, 5.00),
        ("CTRL_StackCarriage_SlideX", "CTRL_LiftStage_Z", "CTRL_Stabilizers"),
    ),
    _mk_asset(
        28,
        "MCH_22_fts_arming_kit",
        "FTS Arming Cart, Pelican Cases & Laser Tracker",
        "W4",
        3,
        "M4",
        "P1",
        (8000, 35000),
        "CTRL_Empty",
        (3.20, 2.20, 1.80),
        ("CTRL_TrackerHead_Azimuth", "CTRL_TrackerHead_Elevation", "CTRL_CartLid_Open"),
    ),
    # Wave 4 (P2) - Features 29..35
    _mk_asset(
        29,
        "MCH_24_raptor_transport_rack",
        "Modular Raptor 3 SL/RVac Transport Rack",
        "W5",
        4,
        "M5",
        "P2",
        (8000, 35000),
        "CTRL_Empty",
        (2.70, 2.70, 2.60),
        ("CTRL_UpperRetentionFrame_Open", "CTRL_SL_RVac_AdapterRing"),
    ),
    _mk_asset(
        30,
        "MCH_25_megabay_engine_workstand",
        "Elevated MegaBay Engine Mounting Workstand",
        "W5",
        4,
        "M5",
        "P2",
        (35000, 120000),
        "CTRL_Empty",
        (11.20, 11.20, 5.90),
        ("CTRL_RetractableWalkways", "CTRL_PitFloodlights_Tilt", "CTRL_AccessGate"),
    ),
    _mk_asset(
        31,
        "MCH_26_bridge_crane_trolley_hero",
        "Overhead Bridge Crane Trolley & Ramshorn Hook",
        "W5",
        4,
        "M5",
        "P2",
        (35000, 120000),
        "Armature",
        (4.80, 4.20, 3.20),
        ("CTRL_Trolley_BridgeX", "CTRL_Hoist_DrumRot", "CTRL_HookBlock_Z", "CTRL_Ramshorn_SwivelZ"),
        armature_name="Rig_MCH_26",
    ),
    _mk_asset(
        32,
        "MCH_27_spreader_and_nose_lift_rig",
        "Booster Spreader Upgrade & Ship Nosecone Lift Adapter",
        "W5",
        4,
        "M5",
        "P2",
        (35000, 120000),
        "CTRL_Empty",
        (10.20, 10.20, 4.50),
        ("CTRL_BoosterSpreader_Shackles", "CTRL_NoseLift_Adapter", "CTRL_SlingTension"),
    ),
    _mk_asset(
        33,
        "MCH_29_can_crusher_actuators_hero",
        "Can Crusher Macro Hydraulic Actuators & Load Cells",
        "W6",
        4,
        "M5",
        "P2",
        (35000, 120000),
        "CTRL_Empty",
        (9.60, 9.60, 4.50),
        ("CTRL_AxialPistons_Z", "CTRL_LoadCell_Collar"),
    ),
    _mk_asset(
        34,
        "MCH_31_olm_clamps_bqd_macro",
        "20 OLM-B Hold-Down Clamps & BQD/SQD Macro Coupler",
        "W6",
        4,
        "M5",
        "P2",
        (35000, 120000),
        "Armature",
        (11.20, 11.20, 3.20),
        ("CTRL_OLM_Clamps_20", "CTRL_BQD_Coupler_Extend", "CTRL_BQD_Visor_Tilt"),
        armature_name="Rig_MCH_31",
    ),
    _mk_asset(
        35,
        "MCH_32_ship_combined_stand",
        "Ship Combined Transport & Static-Fire Stand (STS)",
        "W6",
        4,
        "M5",
        "P2",
        (35000, 120000),
        "CTRL_Empty",
        (10.00, 9.80, 3.20),
        ("CTRL_Clamps_6", "CTRL_ParkingLegs_ExtendZ", "CTRL_AccessPlatform"),
    ),
    # Wave 5 (P2) - Features 36..43
    _mk_asset(
        36,
        "MCH_33_spmt_bts_night_kit",
        "SPMT + Booster Transport Stand Upgrade & Night Escort Kit",
        "W7",
        5,
        "M5",
        "P2",
        (8000, 35000),
        "CTRL_Empty",
        (22.00, 11.40, 5.60),
        ("CTRL_SPMT_Steering", "CTRL_NightBeacons_RotZ", "CTRL_Floodlights_Aim", "CTRL_BTS_Legs_8"),
        legacy_highpoly_allowed=True,
    ),
    _mk_asset(
        37,
        "MCH_34_ring_barrel_transfer_cart",
        "Ring / Barrel / Nosecone Transfer Cart (RTS/NTS)",
        "W7",
        5,
        "M5",
        "P2",
        (8000, 35000),
        "CTRL_Empty",
        (9.60, 9.60, 2.50),
        ("CTRL_WheelBogies_Roll", "CTRL_ManualClamps_12", "CTRL_ParkingLegs_4"),
    ),
    _mk_asset(
        38,
        "MCH_35_liebherr_lr11000_hero",
        "Liebherr LR 11000 / LR 11350 Heavy Crawler Crane",
        "W7",
        5,
        "M5",
        "P2",
        (35000, 120000),
        "Armature",
        (18.00, 11.00, 82.00),
        ("CTRL_Crane_Slew", "CTRL_Crane_Boom_Luff", "CTRL_Crane_Jib_Luff", "CTRL_Crane_Derrick_Luff", "CTRL_Crane_Hook_Z"),
        armature_name="Rig_Liebherr_LR11350",
    ),
    _mk_asset(
        39,
        "MCH_36_boom_lift_jlg",
        "Telescopic / Articulated Boom Lift (JLG 1350SJP)",
        "W7",
        5,
        "M5",
        "P2",
        (35000, 120000),
        "Armature",
        (11.86, 2.49, 3.05),
        ("CTRL_Chassis_AxlesExtend", "CTRL_Turret_SlewZ", "CTRL_MainBoom_LuffY", "CTRL_Boom_Extend", "CTRL_Jib_Pitch", "CTRL_Basket_Level"),
        armature_name="Rig_MCH_36",
    ),
    _mk_asset(
        40,
        "MCH_37_scissor_lift_genie",
        "Rough-Terrain Scissor Lift (Genie GS-4069 RT)",
        "W7",
        5,
        "M5",
        "P2",
        (8000, 35000),
        "Armature",
        (3.12, 1.75, 2.74),
        ("CTRL_Scissor_LiftZ", "CTRL_Deck_ExtendX", "CTRL_Stabilizers_4", "CTRL_Wheels_Steer"),
        armature_name="Rig_MCH_37",
    ),
    _mk_asset(
        41,
        "MCH_38_forklift_coil_ram",
        "Heavy 16t Forklift with Coil Ram & Forks",
        "W7",
        5,
        "M5",
        "P2",
        (35000, 120000),
        "Armature",
        (7.44, 2.54, 3.57),
        ("CTRL_RearAxle_Steer", "CTRL_Mast_Tilt", "CTRL_Carriage_LiftZ", "CTRL_Attach_CoilRam_Forks"),
        armature_name="Rig_MCH_38",
    ),
    _mk_asset(
        42,
        "MCH_39_flatbed_coil_truck",
        "Class 8 Sleeper Truck & Flatbed Coil Trailer",
        "W7",
        5,
        "M5",
        "P2",
        (35000, 120000),
        "Armature",
        (19.50, 2.58, 3.95),
        ("CTRL_FifthWheel_ArticulateZ", "CTRL_Tractor_Wheels", "CTRL_Trailer_Wheels", "CTRL_LandingGear_Z"),
        armature_name="Rig_MCH_39",
    ),
    _mk_asset(
        43,
        "MCH_40_workshop_props_pack",
        "Modular Workshop & Night Escort Props Pack",
        "W7",
        5,
        "M5",
        "P2",
        (8000, 120000),
        "CTRL_Empty",
        (8.00, 6.00, 4.50),
        ("CTRL_Escort_Beacons", "CTRL_LightTower_MastZ", "CTRL_ToolCart_Drawers", "CTRL_HMI_Screen"),
    ),
    _mk_asset(
        44,
        "MCH_41_tps_pin_welding_station",
        "Estación Robotizada CNC de Soldadura de Pines TPS por Descarga Capacitiva (Doble Cabezal)",
        "W4",
        3,
        "M3",
        "P1",
        (25000, 45000),
        "CTRL_Empty",
        (3.31, 2.63, 7.20),
        (
            "CTRL_Carriage_Lower_Z",
            "CTRL_HeadLower_Y",
            "CTRL_GunLower_Plunge",
            "CTRL_Carriage_Upper_Z",
            "CTRL_HeadUpper_Y",
            "CTRL_GunUpper_Plunge",
        ),
    ),
    _mk_asset(
        45,
        "MCH_42_header_tank_weld_test_cell",
        "Celda de Soldadura Orbital y Prueba de Estanqueidad de Header Tanks (LOX/CH4)",
        "W8",
        4,
        "M4",
        "P1",
        (1000, 18000),
        "CTRL_Empty",
        (6.80, 6.40, 5.20),
        ("CTRL_OrbitalDomeClamp", "CTRL_He_Sniffer_Z", "CTRL_CryoManifold_Valves"),
    ),
    _mk_asset(
        46,
        "MCH_43_transfer_tube_roller_welder",
        "Bancada de Rodillos y Soldadura Longitudinal de Tubo de Transferencia CH4 (34.5 m)",
        "W8",
        4,
        "M4",
        "P1",
        (1000, 18000),
        "CTRL_Empty",
        (36.00, 4.20, 3.80),
        ("CTRL_RollerBeds_Sync", "CTRL_SeamCarriage_X", "CTRL_UT_HoopScanner"),
    ),
    _mk_asset(
        47,
        "MCH_44_cnc_downcomer_bender_cell",
        "Celda CNC Curvadora por Mandril para Downcomers Criogénicos Ship V3",
        "W8",
        4,
        "M4",
        "P1",
        (1000, 18000),
        "Armature_And_CTRL",
        (14.00, 4.60, 3.40),
        ("Rig_MCH_44", "CTRL_Mandrel_FeedX", "CTRL_BendDie_RotZ", "CTRL_He_MassSpec_Probe"),
        armature_name="Rig_MCH_44",
    ),
    _mk_asset(
        48,
        "MCH_45_flap_structural_hinge_jig",
        "Útil Estructural y Dinamómetro de Bisagras para Aletas Ship V3",
        "W8",
        4,
        "M4",
        "P1",
        (1000, 18000),
        "CTRL_Empty",
        (7.50, 5.00, 4.20),
        ("CTRL_HingeDyno_Rot", "CTRL_ActuatorBench_Load", "CTRL_GapSeal_Gauge"),
    ),
    _mk_asset(
        49,
        "MCH_46_hsr_truss_alignment_jig",
        "Útil Metrológico Láser de Alineación de Celosía Warren HSR (40 Puntales)",
        "W8",
        4,
        "M4",
        "P1",
        (1000, 18000),
        "CTRL_Empty",
        (10.50, 10.50, 4.80),
        ("CTRL_StrutClamp_40", "CTRL_LaserMetrology_Head", "CTRL_AxialRam_Test"),
    ),
    _mk_asset(
        50,
        "MCH_47_gridfin_waffle_actuator_rig",
        "Banco de Pruebas de Aletas Rejilla Waffle, Catch-Pin 300t y Actuadores CH4",
        "W8",
        4,
        "M4",
        "P1",
        (1000, 18000),
        "CTRL_Empty",
        (7.80, 4.80, 4.40),
        ("CTRL_FinSweep_20Deg", "CTRL_CatchPin_300t_Cell", "CTRL_CH4_DriveTest"),
    ),
    _mk_asset(
        51,
        "MCH_48_payload_bay_outfitting_gantry",
        "Pórtico de Integración de Bahías de Carga y Variantes Ship V3/V4",
        "W8",
        4,
        "M4",
        "P1",
        (1000, 18000),
        "CTRL_Empty",
        (12.00, 10.50, 18.20),
        ("CTRL_LaserCut_Leeward_Z", "CTRL_DoorPositioner_Arm", "CTRL_CabinSeal_TestRig"),
    ),
)

ASSETS_BY_ID: Dict[str, AssetSpec] = {a.asset_id: a for a in ASSETS}
ASSETS_BY_SHORT_ID: Dict[str, AssetSpec] = {a.short_id: a for a in ASSETS}

FEATURES: Tuple[FeatureSpec, ...] = (
    FeatureSpec(1, "INFRA_PATHS_CATALOG_STATE", 0, "M1", "Paths, catalog, state & unified spec_3d.json schema"),
    FeatureSpec(2, "INFRA_PBR_GEO_KITS", 0, "M1", "machinery_pbr_kit.py & machinery_geo_utils.py dual-profile & BMesh"),
    FeatureSpec(3, "INFRA_AUDIT_AND_LOADER", 0, "M1", "audit_machinery_asset.py & machinery_loader.py"),
    *[
        FeatureSpec(a.feature_num, a.asset_id, a.wave, a.milestone, a.name, asset_id=a.asset_id)
        for a in ASSETS
    ],
    FeatureSpec(52, "MASTER_SCENE_INTEGRATION_CLEANUP", 6, "M6", "Master scene backups, blockout replacement, manifest & hygiene"),
    FeatureSpec(53, "E2E_VERIFICATION_AND_TIER5", 6, "M7", "Full E2E verification & Tier 5 adversarial hardening"),
)


def resolve_asset_filter(tokens: List[str]) -> List[str]:
    """Resolve CLI --asset tokens (e.g. 'MCH_08' or full 'MCH_08_robot_6axis_base') to canonical IDs."""
    if not tokens:
        return []
    resolved: List[str] = []
    for raw in tokens:
        tok = raw.strip()
        if tok in ASSETS_BY_ID:
            resolved.append(tok)
        elif tok in ASSETS_BY_SHORT_ID:
            resolved.append(ASSETS_BY_SHORT_ID[tok].asset_id)
        else:
            matches = [aid for aid in ASSETS_BY_ID if aid.startswith(tok)]
            if len(matches) == 1:
                resolved.append(matches[0])
            else:
                resolved.append(tok)
    return resolved


def validate_spec_dict(data: dict, expected_asset: Optional[AssetSpec] = None) -> List[str]:
    """Validate a spec_3d.json payload against the unified schema and asset contract."""
    errors: List[str] = []
    for key in REQUIRED_SPEC_KEYS:
        if key not in data:
            errors.append(f"Missing required spec_3d.json key: {key}")
    if errors:
        return errors

    aid = data.get("asset_id")
    if expected_asset is not None:
        if aid != expected_asset.asset_id:
            errors.append(f"asset_id mismatch: got {aid!r}, expected {expected_asset.asset_id!r}")
        if data.get("family") != expected_asset.family:
            errors.append(f"family mismatch: got {data.get('family')!r}, expected {expected_asset.family!r}")
        if data.get("wave") != expected_asset.wave:
            errors.append(f"wave mismatch: got {data.get('wave')!r}, expected {expected_asset.wave!r}")
        if data.get("priority") != expected_asset.priority:
            errors.append(f"priority mismatch: got {data.get('priority')!r}, expected {expected_asset.priority!r}")
        if data.get("collection_name") != f"ASSET_{expected_asset.asset_id}":
            errors.append(f"collection_name must be ASSET_{expected_asset.asset_id}, got {data.get('collection_name')!r}")
        if data.get("root_empty") != f"{expected_asset.asset_id}_Root":
            errors.append(f"root_empty must be {expected_asset.asset_id}_Root, got {data.get('root_empty')!r}")
        if data.get("rig_type") != expected_asset.rig_type:
            errors.append(f"rig_type mismatch: got {data.get('rig_type')!r}, expected {expected_asset.rig_type!r}")
        if expected_asset.armature_name and data.get("armature_name") != expected_asset.armature_name:
            errors.append(f"armature_name mismatch: got {data.get('armature_name')!r}, expected {expected_asset.armature_name!r}")

    bbox = data.get("bounding_box_m")
    if not isinstance(bbox, dict) or not all(k in bbox for k in ("width_x", "depth_y", "height_z")):
        errors.append("bounding_box_m must be dict with width_x, depth_y, height_z")
    else:
        for axis in ("width_x", "depth_y", "height_z"):
            val = bbox.get(axis)
            if not isinstance(val, (int, float)) or val <= 0:
                errors.append(f"bounding_box_m.{axis} must be > 0, got {val!r}")

    if data.get("base_z_m") != 0.0:
        errors.append(f"base_z_m must be 0.0, got {data.get('base_z_m')!r}")
    if data.get("origin_m") != [0.0, 0.0, 0.0] and data.get("origin_m") != [0, 0, 0]:
        errors.append(f"origin_m must be [0.0, 0.0, 0.0], got {data.get('origin_m')!r}")

    if data.get("rig_type") not in ("Armature", "CTRL_Empty", "Armature_And_CTRL"):
        errors.append(f"rig_type must be Armature, CTRL_Empty, or Armature_And_CTRL, got {data.get('rig_type')!r}")

    nodes = data.get("articulated_nodes")
    if not isinstance(nodes, list) or len(nodes) == 0:
        errors.append("articulated_nodes must be a non-empty list")
    else:
        for idx, node in enumerate(nodes):
            if not isinstance(node, dict) or not (
                node.get("node_name") or node.get("bone_name") or node.get("name")
            ):
                errors.append(
                    f"articulated_nodes[{idx}] must be dict with node_name, bone_name, or name"
                )

    tb = data.get("triangle_budget_perfil_b")
    if not isinstance(tb, list) or len(tb) != 2 or tb[0] <= 0 or tb[1] < tb[0]:
        errors.append(f"triangle_budget_perfil_b invalid: {tb!r}")
    elif expected_asset is not None:
        if expected_asset.legacy_highpoly_allowed:
            valid_legacy_budgets = ([8000, 35000], [35000, 120000], [8000, 120000])
            if list(tb) not in valid_legacy_budgets and not (
                data.get("reused_legacy_highpoly") and tb[0] >= 8000
            ):
                errors.append(
                    f"triangle_budget_perfil_b mismatch for {expected_asset.asset_id}: got {tb!r}"
                )
        elif tuple(tb) != expected_asset.tri_budget_b:
            errors.append(
                f"triangle_budget_perfil_b mismatch: got {tb!r}, expected {list(expected_asset.tri_budget_b)!r}"
            )

    t_max_a = data.get("triangle_budget_perfil_a_max")
    if not isinstance(t_max_a, int) or t_max_a > 60000 or t_max_a <= 0:
        errors.append(f"triangle_budget_perfil_a_max must be <= 60000, got {t_max_a!r}")

    exports = data.get("exports")
    if not isinstance(exports, dict) or not all(
        k in exports for k in ("blend_path", "glb_rel_path", "qa_sheet_path")
    ):
        errors.append("exports must contain blend_path, glb_rel_path, qa_sheet_path")

    return errors
