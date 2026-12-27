#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
register_machinery_manifest.py
==============================
Registra los 40 activos de maquinaria Cinema Hero / WebGL (`MCH_01`–`MCH_40`)
en `web_simulador/data/starbase_manifest.json` bajo la clave de nivel superior
`"machinery"`, preservando intactos `version`, `slots` (27+ slots WGS84),
`vehicle_models` y todos los `elements` existentes (sin volcar maquinaria de
fábrica en `elements` ni en coordenadas GPS exteriores).

Uso:
    python -B Blender/starbase/scripts/machinery_library/register_machinery_manifest.py
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import config_paths as cp  # noqa: E402


def _iso_utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Se esperaba un objeto JSON en {path}")
    return data


def _build_machinery_entry(
    cat_entry: Dict[str, Any],
    spec: Dict[str, Any],
    web_dir: Path,
    models_machinery_dir: Path,
    timestamp: str,
) -> Dict[str, Any]:
    asset_id = str(cat_entry["asset_id"])
    spec_asset_id = str(spec.get("asset_id", ""))
    if spec_asset_id != asset_id:
        raise ValueError(f"asset_id divergente en spec_3d.json: {spec_asset_id!r} != {asset_id!r}")

    bbox = spec.get("bounding_box_m")
    if not isinstance(bbox, dict):
        raise ValueError(f"{asset_id}: falta bounding_box_m en spec_3d.json")
    dimensions_m = {
        "width_x": float(bbox["width_x"]),
        "depth_y": float(bbox["depth_y"]),
        "height_z": float(bbox["height_z"]),
    }
    for dim_key, dim_val in dimensions_m.items():
        if dim_val <= 0.0:
            raise ValueError(f"{asset_id}: dimensión inválida {dim_key}={dim_val}")

    articulated_nodes = spec.get("articulated_nodes")
    if not isinstance(articulated_nodes, list) or len(articulated_nodes) == 0:
        raise ValueError(f"{asset_id}: articulated_nodes vacío o inválido en spec_3d.json")

    model_url = f"models/starbase/machinery/{asset_id}.glb"
    expected_glb_in_models = models_machinery_dir / f"{asset_id}.glb"
    expected_glb_from_url = web_dir / model_url
    if not expected_glb_in_models.is_file():
        raise FileNotFoundError(f"Falta archivo GLB en {expected_glb_in_models}")
    if not expected_glb_from_url.is_file():
        raise FileNotFoundError(f"model_url no resuelve en disco: {expected_glb_from_url}")

    return {
        "id": asset_id,
        "asset_id": asset_id,
        "index": int(cat_entry["index"]),
        "name": str(spec["name"]),
        "family": str(spec["family"]),
        "family_dir": str(cat_entry["family_dir"]),
        "wave": int(cat_entry["wave"]),
        "priority": str(spec["priority"]),
        "zone": "machinery_library",
        "category": "machinery",
        "is_vehicle_or_part": True,
        "lat": None,
        "lng": None,
        "alt_m": 0.0,
        "heading_deg": 0.0,
        "scale": 1.0,
        "model_url": model_url,
        "dimensions_m": dimensions_m,
        "rig_type": str(spec["rig_type"]),
        "armature_name": spec.get("armature_name"),
        "articulated_nodes": articulated_nodes,
        "triangles_perfil_a": int(cat_entry["triangles_perfil_a"]),
        "glb_exists": True,
        "status": "integrated",
        "target_scenes": list(cat_entry.get("target_scenes", [])),
        "updated_at": timestamp,
    }


def register_machinery_manifest(
    timestamp: Optional[str] = None,
    dry_run: bool = False,
    expected_count: int = 48,
) -> Dict[str, Any]:
    manifest_path = Path(cp.MANIFEST_JSON)
    catalog_path = Path(cp.MACHINERY_CATALOG_JSON)
    web_dir = Path(cp.WEB_SIMULADOR_DIR)
    models_machinery_dir = Path(cp.MACHINERY_MODELS_DIR)
    ts = timestamp or _iso_utc_now()

    manifest = _load_json(manifest_path)
    catalog = _load_json(catalog_path)

    slots = manifest.get("slots")
    if not isinstance(slots, dict) or len(slots) < 27:
        raise ValueError(
            f"starbase_manifest.json debe conservar >= 27 slots WGS84 (actual: {len(slots) if isinstance(slots, dict) else type(slots).__name__})"
        )

    elements = manifest.get("elements")
    if not isinstance(elements, list):
        raise ValueError("starbase_manifest.json: 'elements' debe ser una lista")
    mch_in_elements = [
        e.get("id") or e.get("asset_id")
        for e in elements
        if isinstance(e, dict) and str(e.get("id") or e.get("asset_id") or "").startswith("MCH_")
    ]
    if mch_in_elements:
        raise ValueError(f"Se encontraron entradas MCH_* indebidas en 'elements': {mch_in_elements}")

    cat_assets = catalog.get("assets", [])
    if not isinstance(cat_assets, list) or len(cat_assets) != expected_count:
        raise ValueError(f"Se esperaban {expected_count} activos en el catálogo, encontrados {len(cat_assets)}")
    cat_assets_sorted = sorted(cat_assets, key=lambda item: int(item["index"]))

    machinery_entries: List[Dict[str, Any]] = []
    seen_ids = set()
    for cat_entry in cat_assets_sorted:
        asset_id = str(cat_entry["asset_id"])
        if asset_id in seen_ids:
            raise ValueError(f"asset_id duplicado en catálogo: {asset_id}")
        seen_ids.add(asset_id)

        spec_path = Path(cp.get_machinery_dossier_dir(asset_id)) / "spec_3d.json"
        if not spec_path.is_file():
            raise FileNotFoundError(f"Falta spec_3d.json: {spec_path}")
        spec = _load_json(spec_path)

        entry = _build_machinery_entry(
            cat_entry=cat_entry,
            spec=spec,
            web_dir=web_dir,
            models_machinery_dir=models_machinery_dir,
            timestamp=ts,
        )

        # Validación explícita de paridad dimensiones vs spec_3d.json
        for dim_k in ("width_x", "depth_y", "height_z"):
            if entry["dimensions_m"][dim_k] != float(spec["bounding_box_m"][dim_k]):
                raise ValueError(f"{asset_id}: discrepancia dimensions_m[{dim_k}]")

        machinery_entries.append(entry)

    if len(machinery_entries) != expected_count:
        raise ValueError(f"Se esperaban {expected_count} entradas en machinery, construidas {len(machinery_entries)}")

    # Preservar claves existentes en orden determinista y actualizar updated_at + machinery
    updated_manifest: Dict[str, Any] = {}
    for k, v in manifest.items():
        if k == "machinery":
            continue
        updated_manifest[k] = ts if k == "updated_at" else v
    if "updated_at" not in updated_manifest:
        updated_manifest["updated_at"] = ts
    updated_manifest["machinery"] = machinery_entries

    if not dry_run:
        payload = json.dumps(updated_manifest, indent=2, ensure_ascii=False) + "\n"
        manifest_path.write_text(payload, encoding="utf-8")

    return {
        "manifest_path": str(manifest_path),
        "updated_at": updated_manifest["updated_at"],
        "version": updated_manifest.get("version"),
        "slots_count": len(updated_manifest["slots"]),
        "vehicle_models_count": len(updated_manifest.get("vehicle_models", {})),
        "elements_count": len(updated_manifest["elements"]),
        "machinery_count": len(updated_manifest["machinery"]),
        "dry_run": dry_run,
    }


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--timestamp",
        default=None,
        help="Timestamp ISO-8601 opcional para updated_at (por defecto UTC actual)",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Validar sin escribir starbase_manifest.json",
    )
    return ap.parse_args(list(argv))


def main() -> int:
    args = _parse_args(sys.argv[1:])
    summary = register_machinery_manifest(timestamp=args.timestamp, dry_run=args.dry_run)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
