#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
config_paths.py
===============
Fuente única de verdad de rutas para scripts de Blender y pipeline de SimuladorStarship.
Carga automáticamente `.agents/skills/starbase-3d-pipeline/paths.json` y expone constantes
limpias listas para importar desde cualquier script.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
from pathlib import Path
from typing import Dict

_FALLBACK_PATHS_JSON = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
    r"\.agents\skills\starbase-3d-pipeline\paths.json"
)


def _locate_paths_json() -> Path:
    if "__file__" in globals():
        candidate = (
            Path(__file__).resolve().parents[3]
            / ".agents"
            / "skills"
            / "starbase-3d-pipeline"
            / "paths.json"
        )
        if candidate.is_file():
            return candidate
    if _FALLBACK_PATHS_JSON.is_file():
        return _FALLBACK_PATHS_JSON
    raise FileNotFoundError(f"No se encontró paths.json en {_FALLBACK_PATHS_JSON}")


PATHS_JSON_FILE: Path = _locate_paths_json()


def load_paths() -> Dict[str, str]:
    with PATHS_JSON_FILE.open("r", encoding="utf-8") as fh:
        return json.load(fh)


PATHS: Dict[str, str] = load_paths()


def get_path(key: str, *parts: str) -> str:
    """Devuelve una ruta absoluta (str) basada en una clave de paths.json."""
    base = PATHS[key]
    return os.path.join(base, *parts) if parts else base


def get_path_obj(key: str, *parts: str) -> Path:
    """Devuelve una ruta absoluta (pathlib.Path) basada en una clave de paths.json."""
    return Path(get_path(key, *parts))


# Raíces del workspace
PROJECT_ROOT: str = PATHS["project_root"]
SPACEX_EPISODES_ROOT: str = PATHS["spacex_episodes_root"]
SOPORTE_ROOT: str = PATHS["soporte_root"]

# Escenas y scripts de Blender
BLENDER_ROOT: str = PATHS["blender_root"]
BLENDER_SAVES_DIR: str = PATHS["blender_saves_dir"]
STARBASE_DIR: str = PATHS["blender_saves_dir"]
STARFACTORY_DIR: str = PATHS["blender_starfactory_dir"]
MASSEYS_DIR: str = PATHS["blender_masseys_dir"]
FLORIDA_DIR: str = PATHS["blender_florida_dir"]
BROWNSVILLE_DIR: str = PATHS["blender_brownsville_dir"]

# Simulador web y modelos GLB
SIMULATOR_APP_DIR: str = PATHS["simulator_app_dir"]
WEB_SIMULADOR_DIR: str = PATHS["simulator_app_dir"]
MODELS_ROOT: str = PATHS["models_root"]
STARBASE_MODELS_DIR: str = PATHS["starbase_models_dir"]
MANIFEST_JSON: str = PATHS["manifest_json"]
EPISODE_POSITIONS_JSON: str = PATHS["episode_positions_json"]

# Datos, referencias, renders, documentación y seguimiento
CATALOG_JSON: str = PATHS["catalog_json"]
DOSSIERS_DIR: str = PATHS["dossiers_dir"]
REFERENCIAS_DIR: str = PATHS["referencias_dir"]
RENDERS_DIR: str = PATHS["renders_dir"]
DOCS_DIR: str = PATHS["docs_dir"]
DOCS_BLOCK3_DIR: str = PATHS["docs_block3_dir"]
SEGUIMIENTO_DIR: str = PATHS["seguimiento_dir"]
ARCHIVO_DIR: str = PATHS["archivo_dir"]
ARCHIVED_DEMO_MAPLIBRE_DIR: str = PATHS["archived_demo_maplibre_dir"]
STATE_JSON: str = PATHS["state_json"]
TWEETS_DB: str = PATHS["tweets_db"]
TWITTER_VIDEOS_REPO: str = PATHS["twitter_videos_repo"]

# Maquinaria B23 / S43 (Oleadas 0-6), Texturas PBR y Backups
_DEFAULT_DERIVED_PATHS: Dict[str, str] = {
    "machinery_library_dir": os.path.join(PATHS["blender_saves_dir"], "machinery_library"),
    "machinery_scripts_dir": os.path.join(
        PATHS["blender_saves_dir"], "scripts", "machinery_library"
    ),
    "machinery_qa_dir": os.path.join(
        PATHS["blender_saves_dir"], "machinery_library", "qa_previews"
    ),
    "machinery_catalog_json": os.path.join(
        PATHS["project_root"], "data", "catalog", "machinery_b23_s43_catalog.json"
    ),
    "machinery_dossiers_dir": os.path.join(PATHS["dossiers_dir"], "machinery"),
    "machinery_state_md": os.path.join(
        PATHS["project_root"], "memory", "MACHINERY_PROJECT_STATE.md"
    ),
    "machinery_models_dir": os.path.join(PATHS["starbase_models_dir"], "machinery"),
    "textures_pbr_dir": os.path.join(PATHS["blender_root"], "textures_pbr"),
    "backups_blender_dir": os.path.join(PATHS["archivo_dir"], "backups_blender"),
}
for _k, _v in _DEFAULT_DERIVED_PATHS.items():
    PATHS.setdefault(_k, _v)

MACHINERY_LIBRARY_DIR: str = PATHS["machinery_library_dir"]
MACHINERY_SCRIPTS_DIR: str = PATHS["machinery_scripts_dir"]
MACHINERY_QA_DIR: str = PATHS["machinery_qa_dir"]
MACHINERY_CATALOG_JSON: str = PATHS["machinery_catalog_json"]
MACHINERY_DOSSIERS_DIR: str = PATHS["machinery_dossiers_dir"]
MACHINERY_STATE_MD: str = PATHS["machinery_state_md"]
MACHINERY_MODELS_DIR: str = PATHS["machinery_models_dir"]
TEXTURES_PBR_DIR: str = PATHS["textures_pbr_dir"]
BACKUPS_BLENDER_DIR: str = PATHS["backups_blender_dir"]

MACHINERY_FAMILY_DIRS: Dict[str, str] = {
    "W1": "W1_bobinas_rolado",
    "W2": "W2_robots_soldadura",
    "W3": "W3_domos_prensas",
    "W4": "W4_tps_flaps_payload",
    "W5": "W5_raptor_gruas",
    "W6": "W6_pruebas_captura",
    "W7": "W7_logistica_taller",
    "W8": "W8_block3_v3",
}


def get_machinery_family_dir(family: str) -> str:
    """Devuelve la carpeta absoluta de la familia de maquinaria W1..W8."""
    if family not in MACHINERY_FAMILY_DIRS:
        raise KeyError(f"Familia de maquinaria desconocida: {family!r}")
    return os.path.join(MACHINERY_LIBRARY_DIR, MACHINERY_FAMILY_DIRS[family])


def get_machinery_blend_path(asset_id: str, family: str) -> str:
    """Devuelve la ruta absoluta al .blend Perfil B del activo."""
    return os.path.join(get_machinery_family_dir(family), f"{asset_id}.blend")


def get_machinery_glb_path(asset_id: str) -> str:
    """Devuelve la ruta absoluta al .glb Perfil A WebGL del activo."""
    return os.path.join(MACHINERY_MODELS_DIR, f"{asset_id}.glb")


def get_machinery_dossier_dir(asset_id: str) -> str:
    """Devuelve la carpeta absoluta del dossier del activo."""
    return os.path.join(MACHINERY_DOSSIERS_DIR, asset_id)

