"""Pytest configuration, wave/tier/asset filtering, and batched read-only Blender probe fixtures."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import pytest

from .asset_specs import ASSETS, ASSETS_BY_ID, MASTER_SCENE_FILES, resolve_asset_filter
from .probes.blender_probe_runner import (
    DEFAULT_BLENDER_EXE,
    BlenderLockTimeoutError,
    run_batched_blend_inspection,
)

DEFAULT_CANONICAL_ROOT = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
)


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("machinery_e2e")
    group.addoption(
        "--wave",
        action="store",
        default=os.environ.get("MCH_E2E_WAVE", "all"),
        choices=["0", "1", "2", "3", "4", "5", "6", "all"],
        help="Milestone wave gate (cumulative 0..N unless --wave-exact is set).",
    )
    group.addoption(
        "--wave-exact",
        action="store_true",
        default=os.environ.get("MCH_E2E_WAVE_EXACT") == "1",
        help="Run only tests belonging exactly to --wave instead of 0..N.",
    )
    group.addoption(
        "--tier",
        action="store",
        default=os.environ.get("MCH_E2E_TIER", "all"),
        choices=["1", "2", "3", "4", "5", "1-5", "self", "all"],
        help="Filter by test tier.",
    )
    group.addoption(
        "--asset",
        action="append",
        default=[],
        help="Filter asset-specific tests by MCH_XX or full asset ID.",
    )
    group.addoption(
        "--root",
        action="store",
        default=os.environ.get("MCH_E2E_ROOT", str(DEFAULT_CANONICAL_ROOT)),
        help="Workspace SimuladorStarship root directory.",
    )
    group.addoption(
        "--skip-blender",
        action="store_true",
        default=os.environ.get("MCH_E2E_SKIP_BLENDER") == "1",
        help="Skip Blender subprocess probes.",
    )
    group.addoption(
        "--blender-exe",
        action="store",
        default=os.environ.get("MCH_E2E_BLENDER_EXE", str(DEFAULT_BLENDER_EXE)),
        help="Path to blender.exe.",
    )
    group.addoption(
        "--ignore-qa-lock",
        action="store_true",
        default=os.environ.get("MCH_E2E_IGNORE_QA_LOCK") == "1",
        help="Bypass passive wait for .blender_qa.lock.",
    )
    group.addoption(
        "--lock-timeout",
        action="store",
        type=float,
        default=float(os.environ.get("MCH_E2E_LOCK_TIMEOUT", "120.0")),
        help="Timeout in seconds waiting for .blender_qa.lock.",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "tier1: Tier 1 feature coverage tests")
    config.addinivalue_line("markers", "tier2: Tier 2 boundary and corner case tests")
    config.addinivalue_line("markers", "tier3: Tier 3 cross-feature pairwise contracts")
    config.addinivalue_line("markers", "tier4: Tier 4 master scene integration and hygiene")
    config.addinivalue_line("markers", "tier5: Tier 5 adversarial and deep verification tests")
    config.addinivalue_line("markers", "self_val: Isolated tmp_path self-validation harness")
    config.addinivalue_line("markers", "wave(n): Milestone wave index 0..6")
    config.addinivalue_line("markers", "asset(id): Specific machinery asset ID")
    config.addinivalue_line("markers", "blender: Requires headless Blender 5.1.2 execution")


def _active_waves(wave_opt: str, exact: bool) -> Set[int]:
    if wave_opt == "all":
        return {0, 1, 2, 3, 4, 5, 6}
    w = int(wave_opt)
    return {w} if exact else set(range(0, w + 1))


def pytest_collection_modifyitems(config: pytest.Config, items: List[pytest.Item]) -> None:
    tier_opt = config.getoption("--tier")
    wave_opt = config.getoption("--wave")
    wave_exact = config.getoption("--wave-exact")
    asset_tokens = list(config.getoption("--asset") or [])
    if not asset_tokens and os.environ.get("MCH_E2E_ASSETS"):
        asset_tokens = [t for t in os.environ["MCH_E2E_ASSETS"].split(",") if t.strip()]
    selected_assets = set(resolve_asset_filter(asset_tokens))
    allowed_waves = _active_waves(wave_opt, wave_exact)
    exclude_self = os.environ.get("MCH_E2E_EXCLUDE_SELF") == "1"

    selected: List[pytest.Item] = []
    deselected: List[pytest.Item] = []

    tier_marker_map = {
        "1": "tier1",
        "2": "tier2",
        "3": "tier3",
        "4": "tier4",
        "5": "tier5",
        "self": "self_val",
    }
    explicit_tier5_target = any(
        "test_tier5_adversarial" in str(a) for a in (getattr(config, "args", None) or [])
    )

    for item in items:
        is_self = item.get_closest_marker("self_val") is not None
        is_tier5 = item.get_closest_marker("tier5") is not None

        if tier_opt == "self":
            if is_self:
                selected.append(item)
            else:
                deselected.append(item)
            continue

        if tier_opt in ("1", "2", "3", "4", "5"):
            if item.get_closest_marker(tier_marker_map[tier_opt]) is None:
                deselected.append(item)
                continue
        elif tier_opt == "1-5":
            if is_self:
                deselected.append(item)
                continue
        else:
            # --tier all: Tiers 1-4 (596) unless test_tier5_adversarial was invoked directly
            if is_tier5 and not explicit_tier5_target:
                deselected.append(item)
                continue
            if is_self and (exclude_self or wave_opt != "all" or selected_assets):
                deselected.append(item)
                continue

        if not is_self:
            wave_marker = item.get_closest_marker("wave")
            if wave_marker is not None and wave_marker.args:
                item_waves = set(int(w) for w in wave_marker.args)
                if not (item_waves & allowed_waves):
                    deselected.append(item)
                    continue

            if selected_assets:
                asset_marker = item.get_closest_marker("asset")
                if asset_marker is None or not (set(asset_marker.args) & selected_assets):
                    deselected.append(item)
                    continue

        selected.append(item)

    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected


@pytest.fixture(scope="session")
def e2e_root(request: pytest.FixtureRequest) -> Path:
    return Path(request.config.getoption("--root")).resolve()


@pytest.fixture(scope="session")
def blender_exe(request: pytest.FixtureRequest) -> Path:
    return Path(request.config.getoption("--blender-exe"))


@pytest.fixture(scope="session")
def skip_blender(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--skip-blender"))


@pytest.fixture(scope="session")
def ignore_qa_lock(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--ignore-qa-lock"))


@pytest.fixture(scope="session")
def lock_timeout_s(request: pytest.FixtureRequest) -> float:
    return float(request.config.getoption("--lock-timeout"))


@pytest.fixture(scope="session")
def e2e_wave_set(request: pytest.FixtureRequest) -> Set[int]:
    return _active_waves(
        request.config.getoption("--wave"),
        bool(request.config.getoption("--wave-exact")),
    )


@pytest.fixture(scope="session")
def e2e_selected_assets(request: pytest.FixtureRequest) -> Set[str]:
    tokens = list(request.config.getoption("--asset") or [])
    if not tokens and os.environ.get("MCH_E2E_ASSETS"):
        tokens = [t for t in os.environ["MCH_E2E_ASSETS"].split(",") if t.strip()]
    return set(resolve_asset_filter(tokens))


@pytest.fixture(scope="session")
def batched_blender_results(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
    e2e_wave_set: Set[int],
    e2e_selected_assets: Set[str],
    request: pytest.FixtureRequest,
) -> Dict[str, Any]:
    """Run a single batched read-only Blender session for all active .blend targets."""
    if skip_blender:
        return {"skipped": True, "assets": {}, "master_scenes": {}}

    tier_opt = request.config.getoption("--tier")
    if tier_opt == "self":
        return {"skipped": True, "assets": {}, "master_scenes": {}}

    asset_entries: List[Dict[str, Any]] = []
    for spec in ASSETS:
        if spec.wave not in e2e_wave_set:
            continue
        if e2e_selected_assets and spec.asset_id not in e2e_selected_assets:
            continue
        blend_path = (
            e2e_root / "Blender" / "starbase" / "machinery_library" / spec.w_dir / f"{spec.asset_id}.blend"
        )
        if blend_path.is_file():
            asset_entries.append(
                {
                    "asset_id": spec.asset_id,
                    "blend_path": str(blend_path),
                    "expected_collection": f"ASSET_{spec.asset_id}",
                    "expected_root": f"{spec.asset_id}_Root",
                }
            )

    master_entries: List[Dict[str, Any]] = []
    if 6 in e2e_wave_set and tier_opt in ("2", "4", "1-5", "all") and not e2e_selected_assets:
        starbase_dir = e2e_root / "Blender" / "starbase"
        for mfile in MASTER_SCENE_FILES:
            cand = (
                starbase_dir / "video_production" / mfile
                if "video" in mfile.lower() or "Starfactory" in mfile
                else starbase_dir / mfile
            )
            if cand.is_file():
                master_entries.append({"scene_key": mfile, "blend_path": str(cand)})

    if not asset_entries and not master_entries:
        return {"skipped": False, "assets": {}, "master_scenes": {}}

    try:
        data = run_batched_blend_inspection(
            blender_exe=blender_exe,
            manifest={"assets": asset_entries, "master_scenes": master_entries},
            root_dir=e2e_root,
            ignore_qa_lock=ignore_qa_lock,
            lock_timeout_s=lock_timeout_s,
        )
        data["skipped"] = False
        return data
    except BlenderLockTimeoutError as exc:
        pytest.exit(f"QA_LOCK_TIMEOUT: {exc}", returncode=3)


def get_asset_probe(
    batched_blender_results: Dict[str, Any],
    asset_id: str,
    skip_blender: bool,
) -> Dict[str, Any]:
    if skip_blender or batched_blender_results.get("skipped"):
        pytest.skip("Skipped Blender inspection (--skip-blender)")
    res = batched_blender_results.get("assets", {}).get(asset_id)
    if res is None:
        return {"asset_id": asset_id, "exists": False}
    return res
