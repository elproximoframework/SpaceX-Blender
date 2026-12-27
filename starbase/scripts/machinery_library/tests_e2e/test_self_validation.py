"""Self-validation tests executing e2e_runner.py against isolated tmp_path valid & broken mock workspaces."""

from __future__ import annotations

import json
import math
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from .asset_specs import ASSETS_BY_ID
from .fixtures.mock_workspace import build_mock_workspace, inject_failure
from .probes.blender_probe_runner import DEFAULT_BLENDER_EXE, run_batched_blend_inspection
from .probes.glb_inspector import inspect_glb_contract

pytestmark = pytest.mark.self_val

RUNNER = Path(__file__).resolve().parent / "e2e_runner.py"


def _run_cli(args: list[str], timeout: int = 240) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-B", str(RUNNER), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )


def _write_hierarchical_glb(
    path: Path,
    local_min: tuple[float, float, float],
    local_max: tuple[float, float, float],
    parent_scale: list[float],
    child_rotation_xyzw: list[float],
    parent_translation: list[float] | None = None,
) -> Path:
    """Create a valid glTF 2.0 binary with a 2-node parent->child transform hierarchy."""
    path.parent.mkdir(parents=True, exist_ok=True)
    x0, y0, z0 = local_min
    x1, y1, z1 = local_max
    positions = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    tris = [
        (0, 1, 2), (0, 2, 3),
        (4, 6, 5), (4, 7, 6),
        (0, 4, 5), (0, 5, 1),
        (1, 5, 6), (1, 6, 2),
        (2, 6, 7), (2, 7, 3),
        (3, 7, 4), (3, 4, 0),
    ]
    indices = [idx for t in tris for idx in t]
    pos_bytes = b"".join(struct.pack("<3f", *v) for v in positions)
    idx_bytes = b"".join(struct.pack("<I", i) for i in indices)
    bin_blob = pos_bytes + idx_bytes
    while len(bin_blob) % 4 != 0:
        bin_blob += b"\x00"

    parent_node: dict = {"name": "ParentScale", "scale": parent_scale, "children": [1]}
    if parent_translation is not None:
        parent_node["translation"] = parent_translation

    gltf = {
        "asset": {"version": "2.0", "generator": "tests_e2e_hierarchy_regression"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [
            parent_node,
            {"name": "ChildRotated", "rotation": child_rotation_xyzw, "mesh": 0},
        ],
        "meshes": [
            {
                "name": "LocalZUpMesh",
                "primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}],
            }
        ],
        "materials": [
            {
                "name": "Mat_WebGL",
                "pbrMetallicRoughness": {"metallicFactor": 0.40, "roughnessFactor": 0.45},
            }
        ],
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bytes), "byteLength": len(idx_bytes), "target": 34963},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(positions),
                "type": "VEC3",
                "min": [x0, y0, z0],
                "max": [x1, y1, z1],
            },
            {
                "bufferView": 1,
                "componentType": 5125,
                "count": len(indices),
                "type": "SCALAR",
            },
        ],
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    json_chunk = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    bin_chunk = struct.pack("<II", len(bin_blob), 0x004E4942) + bin_blob
    path.write_bytes(header + json_chunk + bin_chunk)
    return path


def test_self_wave0_valid_passes_and_writes_summary_only_to_outdir(tmp_path: Path) -> None:
    hub = build_mock_workspace(tmp_path / "w0", max_wave=0, build_blends=False)
    out_dir = tmp_path / "reports"
    proc = _run_cli(
        ["--root", str(hub), "--wave", "0", "--out-dir", str(out_dir), "-q"]
    )
    assert proc.returncode == 0, f"Wave 0 mock failed:\n{proc.stdout}\n{proc.stderr}"
    summary_json = out_dir / "e2e_summary.json"
    summary_md = out_dir / "e2e_summary.md"
    assert summary_json.is_file() and summary_md.is_file()
    payload = json.loads(summary_json.read_text(encoding="utf-8"))
    assert payload["exit_code"] == 0
    assert payload["counts"]["failed"] == 0
    assert payload["counts"]["passed"] >= 30
    assert not (hub / "e2e_summary.json").exists()
    assert not (hub / "e2e_summary.md").exists()


def test_self_wave1_valid_with_real_blends_passes_tiers_1_to_3(tmp_path: Path) -> None:
    hub = build_mock_workspace(tmp_path / "w1", max_wave=1, build_blends=True)
    before = {str(p.relative_to(hub)) for p in hub.rglob("*")}
    proc = _run_cli(["--root", str(hub), "--wave", "1", "-q"])
    assert proc.returncode == 0, f"Wave 1 mock with real Blender failed:\n{proc.stdout}\n{proc.stderr}"
    after = {str(p.relative_to(hub)) for p in hub.rglob("*")}
    added = sorted(after - before)
    assert not added, f"Blender/pytest probes mutated clean workspace: {added}"


def test_self_mock_wave1_single_asset_mch08_passes(tmp_path: Path) -> None:
    proc = _run_cli(["--mock", "--wave", "1", "--asset", "MCH_08", "-q"])
    assert proc.returncode == 0, f"--mock --wave 1 --asset MCH_08 failed:\n{proc.stdout}\n{proc.stderr}"


def test_self_full_wave6_mock_passes_with_real_master_blends(tmp_path: Path) -> None:
    hub = build_mock_workspace(
        tmp_path / "w6",
        max_wave=6,
        build_blends=True,
    )
    # Run ALL 4 tiers across all 40 assets + 4 master scenes with real Blender inspection
    proc_all = _run_cli(["--root", str(hub), "--wave", "all", "-q"])
    assert proc_all.returncode == 0, f"Full Wave 6 mock failed:\n{proc_all.stdout}\n{proc_all.stderr}"


@pytest.mark.parametrize(
    "defect_kind,asset_id,tier",
    [
        ("copyright_leak", "MCH_08_robot_6axis_base", "1"),
        ("bare_url", "MCH_08_robot_6axis_base", "1"),
        ("localized_node", "MCH_08_robot_6axis_base", "1"),
        ("localized_node_get", "MCH_08_robot_6axis_base", "1"),
        ("glb_high_metallic", "MCH_08_robot_6axis_base", "1"),
        ("glb_low_roughness", "MCH_08_robot_6axis_base", "1"),
        ("glb_60000_tris", "MCH_08_robot_6axis_base", "1"),
        ("glb_missing_metallic", "MCH_08_robot_6axis_base", "1"),
        ("glb_plus4pct", "MCH_08_robot_6axis_base", "1"),
        ("glb_zup_swap", "MCH_24_raptor_transport_rack", "1"),
        ("png_blank", "MCH_08_robot_6axis_base", "1"),
        ("png_bad_dims", "MCH_08_robot_6axis_base", "1"),
    ],
)
def test_self_negative_static_asset_defects_caught(
    tmp_path: Path, defect_kind: str, asset_id: str, tier: str
) -> None:
    max_wave = ASSETS_BY_ID[asset_id].wave
    hub = build_mock_workspace(tmp_path / defect_kind, max_wave=max_wave, build_blends=False)
    inject_failure(hub, defect_kind, asset_id=asset_id)
    proc = _run_cli(
        [
            "--root",
            str(hub),
            "--wave",
            str(max_wave),
            "--tier",
            tier,
            "--asset",
            asset_id,
            "--skip-blender",
            "-q",
        ]
    )
    assert proc.returncode == 1, f"Defect {defect_kind!r} was NOT caught!\n{proc.stdout}\n{proc.stderr}"


def test_self_positive_python_decorator_in_build_script_not_flagged(tmp_path: Path) -> None:
    hub = build_mock_workspace(
        tmp_path / "deco_ok", max_wave=1, build_blends=False, touch_placeholder_blends=True
    )
    bp = hub / "Blender" / "starbase" / "scripts" / "machinery_library" / "build_MCH_08_robot_6axis_base.py"
    bp.write_text(
        "from dataclasses import dataclass\n\n@dataclass\nclass _Cfg:\n    x: int = 1\n\n"
        + bp.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    proc = _run_cli(
        [
            "--root",
            str(hub),
            "--wave",
            "1",
            "--tier",
            "1",
            "--asset",
            "MCH_08_robot_6axis_base",
            "--skip-blender",
            "-q",
        ]
    )
    assert proc.returncode == 0, f"@dataclass caused false-positive failure:\n{proc.stdout}\n{proc.stderr}"


def test_self_glb_hierarchy_rotation_and_parent_scale_supported(tmp_path: Path) -> None:
    # Z-up mesh (2.0, 4.0, 10.0) with Z in [0, 10], under 2x parent scale + -90 deg X rotation
    # Expected Y-up size: [4.0, 20.0, 8.0] (spec Z-up: width_x=4.0, depth_y=8.0, height_z=20.0), min_y=0.0
    s = math.sin(-math.pi / 4.0)
    c = math.cos(-math.pi / 4.0)
    glb = _write_hierarchical_glb(
        tmp_path / "hier_rot_scale.glb",
        local_min=(-1.0, -2.0, 0.0),
        local_max=(1.0, 2.0, 10.0),
        parent_scale=[2.0, 2.0, 2.0],
        child_rotation_xyzw=[s, 0.0, 0.0, c],
    )
    res = inspect_glb_contract(glb, expected_zup_bbox=(4.0, 8.0, 20.0), bbox_tol_pct=0.0305)
    assert res["ok"] is True, f"Hierarchical rotated/scaled GLB failed: {res}"
    assert res["bbox_yup"] == [4.0, 20.0, 8.0]


@pytest.mark.parametrize(
    "blend_defect",
    [
        "blend_z_nonzero",
        "blend_no_uv",
        "blend_zero_uv",
        "blend_dup_mat",
        "blend_unlinked_shader",
        "blend_zero_materials",
        "blend_inverted_normals",
        "blend_negative_scale",
        "blend_inverted_split_edges",
    ],
)
def test_self_negative_blend_defects_caught_by_blender_probe(tmp_path: Path, blend_defect: str) -> None:
    hub = build_mock_workspace(
        tmp_path / blend_defect,
        max_wave=1,
        build_blends=True,
        blend_asset_ids=["MCH_08_robot_6axis_base"],
    )
    inject_failure(hub, blend_defect, asset_id="MCH_08_robot_6axis_base")
    proc = _run_cli(
        [
            "--root",
            str(hub),
            "--wave",
            "1",
            "--tier",
            "2",
            "--asset",
            "MCH_08_robot_6axis_base",
            "-q",
        ]
    )
    assert proc.returncode == 1, f"Blender defect {blend_defect!r} was NOT caught!\n{proc.stdout}\n{proc.stderr}"


def test_self_open_cylinder_inverted_normals_caught_and_flat_sheet_allowed(tmp_path: Path) -> None:
    # Build two isolated .blend files via headless Blender:
    # 1) Open cylinder with inverted normals -> must be flagged
    # 2) Thin flat sheet -> must NOT be false-flagged
    bad_cyl = tmp_path / "open_cyl_inv.blend"
    flat_sheet = tmp_path / "flat_sheet.blend"
    scr = tmp_path / "mk_open_tests.py"
    scr.write_text(
        f'''import sys; sys.dont_write_bytecode = True
import bpy, bmesh
for path_str, kind in [(r"{bad_cyl}", "cyl_inv"), (r"{flat_sheet}", "flat")]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    col = bpy.data.collections.new("ASSET_MCH_TEST")
    bpy.context.scene.collection.children.link(col)
    bm = bmesh.new()
    if kind == "cyl_inv":
        bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=16, radius1=1.0, radius2=1.0, depth=2.0)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    else:
        bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1.0)
    me = bpy.data.meshes.new("TestMesh")
    bm.to_mesh(me); bm.free()
    mat = bpy.data.materials.new("MatOK"); mat.use_nodes = True
    me.materials.append(mat)
    col.objects.link(bpy.data.objects.new("TestObj", me))
    bpy.ops.wm.save_as_mainfile(filepath=path_str)
''',
        encoding="utf-8",
    )
    proc = subprocess.run(
        [str(DEFAULT_BLENDER_EXE), "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(scr)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr

    res = run_batched_blend_inspection(
        blender_exe=DEFAULT_BLENDER_EXE,
        manifest={
            "assets": [
                {"asset_id": "MCH_CYL", "blend_path": str(bad_cyl), "expected_collection": "ASSET_MCH_TEST"},
                {"asset_id": "MCH_FLAT", "blend_path": str(flat_sheet), "expected_collection": "ASSET_MCH_TEST"},
            ],
            "master_scenes": [],
        },
    )
    assert res["assets"]["MCH_CYL"]["inverted_normal_meshes"] == ["TestObj"]
    assert res["assets"]["MCH_FLAT"]["inverted_normal_meshes"] == []


def test_self_negative_eoat_misalignment_caught(tmp_path: Path) -> None:
    hub = build_mock_workspace(
        tmp_path / "eoat_bad",
        max_wave=1,
        build_blends=True,
        blend_asset_ids=["MCH_08_robot_6axis_base", "MCH_09_eoats_welding_kit"],
    )
    inject_failure(hub, "eoat_z_misaligned", asset_id="MCH_09_eoats_welding_kit")
    proc = _run_cli(
        [
            "--root",
            str(hub),
            "--wave",
            "1",
            "--tier",
            "3",
            "--asset",
            "MCH_09_eoats_welding_kit",
            "-q",
        ]
    )
    assert proc.returncode == 1, f"EOAT misalignment was NOT caught!\n{proc.stdout}\n{proc.stderr}"


def test_self_tier3_non_vacuous_without_mechanical_contracts_passes_and_catches_bad_spec(tmp_path: Path) -> None:
    hub = build_mock_workspace(tmp_path / "no_mc", max_wave=5, build_blends=False)
    for spec_p in (hub / "data" / "dossiers" / "machinery").glob("*/spec_3d.json"):
        data = json.loads(spec_p.read_text(encoding="utf-8"))
        data.pop("mechanical_contracts", None)
        spec_p.write_text(json.dumps(data, indent=2), encoding="utf-8")

    proc_ok = _run_cli(["--root", str(hub), "--wave", "5", "--tier", "3", "--skip-blender", "-q"])
    assert proc_ok.returncode == 0, f"Tier 3 failed when mechanical_contracts omitted:\n{proc_ok.stdout}\n{proc_ok.stderr}"

    # Break MCH_11 turntable diameter without mechanical_contracts -> Tier 3 MUST still catch it!
    p11 = hub / "data" / "dossiers" / "machinery" / "MCH_11_turntable_welding_pro" / "spec_3d.json"
    d11 = json.loads(p11.read_text(encoding="utf-8"))
    d11["bounding_box_m"]["width_x"] = 4.0
    p11.write_text(json.dumps(d11, indent=2), encoding="utf-8")
    proc_bad = _run_cli(
        ["--root", str(hub), "--wave", "2", "--tier", "3", "--asset", "MCH_11", "--skip-blender", "-q"]
    )
    assert proc_bad.returncode == 1, "Tier 3 passed vacuously when mechanical_contracts omitted!"


@pytest.mark.parametrize(
    "hygiene_defect,tier",
    [
        ("manifest_unsafe_gps", "3"),
        ("residual_frame", "4"),
        ("residual_frame_in_audit_keyframes", "4"),
        ("forbidden_root_folder", "4"),
    ],
)
def test_self_negative_manifest_and_hygiene_defects_caught(
    tmp_path: Path, hygiene_defect: str, tier: str
) -> None:
    hub = build_mock_workspace(tmp_path / hygiene_defect, max_wave=6, build_blends=False)
    inject_failure(hub, hygiene_defect)
    proc = _run_cli(
        ["--root", str(hub), "--wave", "all", "--tier", tier, "--skip-blender", "-q"]
    )
    assert proc.returncode == 1, f"Hygiene defect {hygiene_defect!r} was NOT caught!\n{proc.stdout}\n{proc.stderr}"


def test_self_qa_lock_timeout_returns_exit_code_3(tmp_path: Path) -> None:
    hub = build_mock_workspace(
        tmp_path / "locked",
        max_wave=1,
        build_blends=True,
        blend_asset_ids=["MCH_08_robot_6axis_base"],
    )
    lock_file = hub / "Blender" / "starbase" / "machinery_library" / ".blender_qa.lock"
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    lock_file.write_text("", encoding="utf-8")
    proc = _run_cli(
        [
            "--root",
            str(hub),
            "--wave",
            "1",
            "--tier",
            "2",
            "--asset",
            "MCH_08_robot_6axis_base",
            "--lock-timeout",
            "0.2",
            "-q",
        ]
    )
    assert proc.returncode == 3, f"Expected exit code 3 on lock timeout, got {proc.returncode}:\n{proc.stdout}\n{proc.stderr}"


def test_self_runner_invalid_invocation_and_empty_collection_codes(tmp_path: Path) -> None:
    p2 = _run_cli(["--mock", "--root", str(tmp_path)])
    assert p2.returncode == 2
    hub = build_mock_workspace(tmp_path / "empty_col", max_wave=0, build_blends=False)
    p5 = _run_cli(["--root", str(hub), "--wave", "0", "--asset", "MCH_99_NONE", "--skip-blender", "-q"])
    assert p5.returncode == 5
