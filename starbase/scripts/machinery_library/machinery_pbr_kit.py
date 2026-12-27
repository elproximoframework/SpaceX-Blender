#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
machinery_pbr_kit.py
====================
Librería PBR 100% original para Blender 5.1.2 (AgX) de la maquinaria B23 / S43.

Características clave:
- Acceso estricto al BSDF mediante `n.type == 'BSDF_PRINCIPLED'` (independiente del idioma).
- Índices numéricos explícitos en `ShaderNodeMix` (`inputs[6]`, `inputs[7]`, `outputs[2]`
  para RGBA; `inputs[2]`, `inputs[3]`, `outputs[0]` para FLOAT) — nunca `mix.inputs["A"]`.
- Resolución centralizada de `Blender/textures_pbr/` vía `config_paths.TEXTURES_PBR_DIR`.
- Doble perfil:
  - `CINEMA` (Perfil B): 304L `0.95-0.96` metálico + anisotropía + oil-canning, desgaste
    procedural en aristas (`Pointiness` + `TexNoise`), suciedad en hendiduras (`AO`),
    malla tejida inox 2D ortogonal, HMI/LED emisivos y franjas de seguridad.
  - `WEBGL` (Perfil A): `clamp_materials_for_webgl()` desvincula cadenas procedurales de
    `Base Color`/`Metallic`/`Roughness`/`Coat Weight`/`Anisotropic`, aplica `mch_base_hex`
    y fuerza `Metallic <= 0.50` y `Roughness >= 0.35` para exportación glTF 2.0 limpia.
- Reutilización por nombre exacto (`get_or_create_material`, `deduplicate_materials`) con
  `0` materiales duplicados `.001`.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
import re
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import bpy

# Asegurar importación de config_paths desde Blender/starbase/scripts/
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import config_paths  # noqa: E402

WEBGL_MAX_METALLIC: float = 0.50
WEBGL_MIN_ROUGHNESS: float = 0.35

_DUP_SUFFIX_RE = re.compile(r"^(?P<base>.+)\.\d{3}$")

INDUSTRIAL_PAINT_PALETTE: Dict[str, Dict[str, object]] = {
    "kuka_orange": {
        "hex": "#FF5500",
        "metallic": 0.16,
        "rough_min": 0.28,
        "rough_max": 0.44,
        "coat": 0.40,
    },
    "fanuc_yellow": {
        "hex": "#F5B800",
        "metallic": 0.16,
        "rough_min": 0.30,
        "rough_max": 0.46,
        "coat": 0.38,
    },
    "jlg_orange": {
        "hex": "#E85D1A",
        "metallic": 0.18,
        "rough_min": 0.32,
        "rough_max": 0.48,
        "coat": 0.35,
    },
    "genie_blue": {
        "hex": "#006BB6",
        "metallic": 0.18,
        "rough_min": 0.30,
        "rough_max": 0.46,
        "coat": 0.35,
    },
    "miller_blue": {
        "hex": "#005EB8",
        "metallic": 0.20,
        "rough_min": 0.30,
        "rough_max": 0.45,
        "coat": 0.35,
    },
    "liebherr_yellow": {
        "hex": "#F2B705",
        "metallic": 0.20,
        "rough_min": 0.32,
        "rough_max": 0.48,
        "coat": 0.35,
    },
    "liebherr_white": {
        "hex": "#E2E6EA",
        "metallic": 0.12,
        "rough_min": 0.30,
        "rough_max": 0.46,
        "coat": 0.35,
    },
    "spacex_slate": {
        "hex": "#2E353E",
        "metallic": 0.24,
        "rough_min": 0.34,
        "rough_max": 0.52,
        "coat": 0.25,
    },
    "spacex_white": {
        "hex": "#DFE5EC",
        "metallic": 0.10,
        "rough_min": 0.30,
        "rough_max": 0.46,
        "coat": 0.32,
    },
    "caution_yellow": {
        "hex": "#F0B400",
        "metallic": 0.12,
        "rough_min": 0.34,
        "rough_max": 0.50,
        "coat": 0.25,
    },
    "safety_red": {
        "hex": "#C82222",
        "metallic": 0.14,
        "rough_min": 0.30,
        "rough_max": 0.48,
        "coat": 0.35,
    },
    "dark_charcoal": {
        "hex": "#1D2126",
        "metallic": 0.28,
        "rough_min": 0.36,
        "rough_max": 0.54,
        "coat": 0.18,
    },
}

_PBR_MANIFEST_CACHE: Optional[dict] = None


def _srgb_channel_to_linear(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear_rgba(
    hex_str: str, alpha: float = 1.0
) -> Tuple[float, float, float, float]:
    """Convierte un color hexadecimal sRGB (#RRGGBB) a tupla RGBA lineal."""
    cleaned = hex_str.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Color hex inválido: {hex_str!r}")
    r = _srgb_channel_to_linear(int(cleaned[0:2], 16) / 255.0)
    g = _srgb_channel_to_linear(int(cleaned[2:4], 16) / 255.0)
    b = _srgb_channel_to_linear(int(cleaned[4:6], 16) / 255.0)
    return (r, g, b, float(alpha))


def _ensure_use_nodes(mat: bpy.types.Material) -> None:
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True


def get_principled_bsdf(mat: bpy.types.Material) -> bpy.types.ShaderNodeBsdfPrincipled:
    """Devuelve el nodo BSDF_PRINCIPLED buscando estrictamente por `n.type`."""
    _ensure_use_nodes(mat)
    if mat.node_tree is None:
        raise ValueError(f"Material {mat.name!r} no tiene node_tree")
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    raise ValueError(f"Material {mat.name!r} no contiene un nodo BSDF_PRINCIPLED")


def _get_output_node(mat: bpy.types.Material) -> bpy.types.ShaderNodeOutputMaterial:
    for n in mat.node_tree.nodes:
        if n.type == "OUTPUT_MATERIAL":
            return n
    out = mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    return out


def _reset_material_tree(
    mat: bpy.types.Material,
) -> Tuple[
    bpy.types.NodeTree,
    bpy.types.ShaderNodeBsdfPrincipled,
    bpy.types.ShaderNodeOutputMaterial,
]:
    _ensure_use_nodes(mat)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (460, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (160, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return nt, bsdf, out


def _set_bsdf_input(
    bsdf: bpy.types.Node, socket_name: str, value: object
) -> None:
    if socket_name in bsdf.inputs:
        bsdf.inputs[socket_name].default_value = value


def _mix_rgba(
    nt: bpy.types.NodeTree,
    factor_socket: Optional[bpy.types.NodeSocket] = None,
    factor_val: float = 0.5,
    color_a: Optional[Tuple[float, float, float, float]] = None,
    color_b: Optional[Tuple[float, float, float, float]] = None,
    loc: Tuple[int, int] = (0, 0),
) -> bpy.types.Node:
    """Crea ShaderNodeMix en modo RGBA usando índices numéricos explícitos (6, 7 -> 2)."""
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.clamp_factor = True
    mix.location = loc
    mix.inputs[0].default_value = factor_val
    if factor_socket is not None:
        nt.links.new(factor_socket, mix.inputs[0])
    if color_a is not None:
        mix.inputs[6].default_value = color_a
    if color_b is not None:
        mix.inputs[7].default_value = color_b
    return mix


def _mix_float(
    nt: bpy.types.NodeTree,
    factor_socket: Optional[bpy.types.NodeSocket] = None,
    factor_val: float = 0.5,
    val_a: float = 0.0,
    val_b: float = 1.0,
    loc: Tuple[int, int] = (0, 0),
) -> bpy.types.Node:
    """Crea ShaderNodeMix en modo FLOAT usando índices numéricos explícitos (2, 3 -> 0)."""
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "FLOAT"
    mix.clamp_factor = True
    mix.location = loc
    mix.inputs[0].default_value = factor_val
    if factor_socket is not None:
        nt.links.new(factor_socket, mix.inputs[0])
    mix.inputs[2].default_value = float(val_a)
    mix.inputs[3].default_value = float(val_b)
    return mix


def validate_material_nodes(mat: bpy.types.Material) -> List[str]:
    """Valida que un material tenga OUTPUT_MATERIAL conectado, BSDF_PRINCIPLED y 0 nodos rotos."""
    errors: List[str] = []
    if mat is None:
        return ["Material es None"]
    if not getattr(mat, "use_nodes", True) or mat.node_tree is None:
        return [f"{mat.name}: sin node_tree"]

    nodes = mat.node_tree.nodes
    outs = [n for n in nodes if n.type == "OUTPUT_MATERIAL"]
    if not outs:
        errors.append(f"{mat.name}: falta nodo OUTPUT_MATERIAL")
    else:
        if not any(o.inputs["Surface"].is_linked for o in outs):
            errors.append(f"{mat.name}: OUTPUT_MATERIAL.Surface sin enlace")

    bsdfs = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
    if not bsdfs:
        errors.append(f"{mat.name}: falta nodo BSDF_PRINCIPLED")

    for n in nodes:
        if n.type == "TEX_IMAGE" and n.image is None:
            errors.append(f"{mat.name}: nodo TEX_IMAGE ({n.name}) sin imagen")
        elif n.type == "GROUP" and n.node_tree is None:
            errors.append(f"{mat.name}: nodo GROUP ({n.name}) sin node_tree")
        elif n.type == "REROUTE" and not n.inputs[0].is_linked and n.outputs[0].is_linked:
            errors.append(f"{mat.name}: nodo REROUTE roto ({n.name})")

    for lk in mat.node_tree.links:
        if not lk.is_valid:
            errors.append(
                f"{mat.name}: enlace inválido {lk.from_node.name} -> {lk.to_node.name}"
            )
    return errors


def get_textures_pbr_dir() -> Path:
    """Resuelve Blender/textures_pbr/ exclusivamente mediante config_paths."""
    pbr_dir = getattr(
        config_paths,
        "TEXTURES_PBR_DIR",
        os.path.join(config_paths.BLENDER_ROOT, "textures_pbr"),
    )
    return Path(pbr_dir)


def load_pbr_manifest(force_reload: bool = False) -> dict:
    """Carga y cachea Blender/textures_pbr/pbr_manifest.json."""
    global _PBR_MANIFEST_CACHE
    if _PBR_MANIFEST_CACHE is not None and not force_reload:
        return _PBR_MANIFEST_CACHE
    manifest_path = get_textures_pbr_dir() / "pbr_manifest.json"
    if not manifest_path.is_file():
        _PBR_MANIFEST_CACHE = {"textures": {}, "hdris": {}, "foliage": {}}
        return _PBR_MANIFEST_CACHE
    with manifest_path.open("r", encoding="utf-8") as fh:
        _PBR_MANIFEST_CACHE = json.load(fh)
    return _PBR_MANIFEST_CACHE


def _resolve_tex_set_map(tex_key: str, map_name: str) -> Optional[Path]:
    """Resuelve la ruta de un mapa ('diffuse'|'rough'|'nor_gl'|'ao') bajo TEXTURES_PBR_DIR."""
    pbr_dir = get_textures_pbr_dir()
    manifest = load_pbr_manifest()
    entry = manifest.get("textures", {}).get(tex_key, {})
    raw_path = entry.get(map_name)
    if raw_path:
        cand = Path(raw_path)
        if cand.is_file():
            return cand
        rel_cand = pbr_dir / tex_key / cand.name
        if rel_cand.is_file():
            return rel_cand
    fallback = pbr_dir / tex_key / f"{tex_key}_{map_name}.jpg"
    if fallback.is_file():
        return fallback
    return None


def load_image_cached(
    filepath: str | Path, colorspace: str = "sRGB"
) -> Optional[bpy.types.Image]:
    """Carga una imagen reutilizando bloques existentes en bpy.data.images por ruta normalizada."""
    if filepath is None:
        return None
    p = Path(filepath)
    if not p.is_file():
        return None
    target_norm = os.path.normcase(os.path.normpath(str(p.resolve())))
    for img in bpy.data.images:
        if not img.filepath:
            continue
        try:
            existing_norm = os.path.normcase(
                os.path.normpath(str(Path(bpy.path.abspath(img.filepath)).resolve()))
            )
        except Exception:
            existing_norm = os.path.normcase(os.path.normpath(img.filepath))
        if existing_norm == target_norm:
            if hasattr(img, "colorspace_settings"):
                img.colorspace_settings.name = colorspace
            return img

    img = bpy.data.images.load(str(p), check_existing=True)
    if hasattr(img, "colorspace_settings"):
        img.colorspace_settings.name = colorspace
    return img


def _add_tex_image_node(
    nt: bpy.types.NodeTree,
    tex_key: str,
    map_name: str,
    colorspace: str,
    vec_socket: bpy.types.NodeSocket,
    loc: Tuple[int, int],
    box_blend: float = 0.25,
) -> Optional[bpy.types.Node]:
    path = _resolve_tex_set_map(tex_key, map_name)
    if path is None:
        return None
    img = load_image_cached(path, colorspace=colorspace)
    if img is None:
        return None
    node = nt.nodes.new("ShaderNodeTexImage")
    node.image = img
    node.projection = "BOX"
    node.projection_blend = box_blend
    node.location = loc
    nt.links.new(vec_socket, node.inputs["Vector"])
    return node


def _store_material_metadata(
    mat: bpy.types.Material,
    profile: str,
    hex_color: str,
    cinema_metallic: float,
    cinema_roughness: float,
    is_emissive: bool = False,
) -> None:
    mat["mch_profile"] = profile
    mat["mch_base_hex"] = hex_color
    mat["mch_cinema_metallic"] = float(cinema_metallic)
    mat["mch_cinema_roughness"] = float(cinema_roughness)
    mat["mch_is_emissive"] = bool(is_emissive)


def get_or_create_material(
    name: str,
    builder_fn: Callable[[bpy.types.Material, str], None],
    profile: str = "CINEMA",
    force_rebuild: bool = False,
) -> bpy.types.Material:
    """Obtiene un material por nombre exacto o lo construye si no existe o cambió de perfil."""
    profile_norm = profile.upper()
    if profile_norm not in ("CINEMA", "WEBGL"):
        raise ValueError(f"Perfil PBR desconocido: {profile!r}")

    existing = bpy.data.materials.get(name)
    if existing is not None:
        if (
            not force_rebuild
            and existing.get("mch_profile") == profile_norm
            and not validate_material_nodes(existing)
        ):
            return existing
        mat = existing
    else:
        mat = bpy.data.materials.new(name=name)

    builder_fn(mat, profile_norm)
    if profile_norm == "WEBGL":
        clamp_materials_for_webgl([mat])
    return mat


def clamp_materials_for_webgl(
    materials: Optional[Iterable[bpy.types.Material]] = None,
    max_metallic: float = WEBGL_MAX_METALLIC,
    min_roughness: float = WEBGL_MIN_ROUGHNESS,
    keep_image_textures: bool = False,
) -> int:
    """Adapta materiales al Perfil A WebGL: desvincula cadenas procedurales y fuerza
    Metallic <= max_metallic (0.50) y Roughness >= min_roughness (0.35).
    Devuelve la cantidad de materiales procesados."""
    target_mats = list(materials) if materials is not None else list(bpy.data.materials)
    processed = 0

    for mat in target_mats:
        if mat is None or mat.library is not None:
            continue
        _ensure_use_nodes(mat)
        if mat.node_tree is None:
            continue
        try:
            bsdf = get_principled_bsdf(mat)
        except ValueError:
            continue

        nt = mat.node_tree
        sockets_to_strip = [
            "Base Color",
            "Metallic",
            "Roughness",
            "Coat Weight",
            "Coat Roughness",
            "Anisotropic",
            "Normal",
            "Specular IOR Level",
            "Emission Color",
            "Transmission Weight",
            "Alpha",
            "Sheen Weight",
        ]
        for sname in sockets_to_strip:
            if sname not in bsdf.inputs:
                continue
            sock = bsdf.inputs[sname]
            if not sock.is_linked:
                continue
            if keep_image_textures and sname in ("Base Color", "Normal"):
                if any(lk.from_node.type == "TEX_IMAGE" for lk in sock.links):
                    continue
            for lk in list(sock.links):
                nt.links.remove(lk)

        # Restaurar Base Color (y Emission Color si es emisivo) desde metadato si existe
        base_hex = mat.get("mch_base_hex")
        if isinstance(base_hex, str) and base_hex.startswith("#") and len(base_hex) == 7:
            rgba = hex_to_linear_rgba(base_hex)
            _set_bsdf_input(bsdf, "Base Color", rgba)
            if mat.get("mch_is_emissive") and "Emission Color" in bsdf.inputs:
                _set_bsdf_input(bsdf, "Emission Color", rgba)
            mat.diffuse_color = rgba

        # Clamp estricto Metallic <= 0.50 y Roughness >= 0.35
        raw_met = mat.get("mch_cinema_metallic")
        if raw_met is None and "Metallic" in bsdf.inputs:
            raw_met = float(bsdf.inputs["Metallic"].default_value)
        clamped_met = min(float(raw_met if raw_met is not None else 0.0), max_metallic)
        clamped_met = max(0.0, clamped_met)

        raw_rough = mat.get("mch_cinema_roughness")
        if raw_rough is None and "Roughness" in bsdf.inputs:
            raw_rough = float(bsdf.inputs["Roughness"].default_value)
        clamped_rough = max(float(raw_rough if raw_rough is not None else 0.45), min_roughness)
        clamped_rough = min(1.0, clamped_rough)

        _set_bsdf_input(bsdf, "Metallic", clamped_met)
        _set_bsdf_input(bsdf, "Roughness", clamped_rough)
        _set_bsdf_input(bsdf, "Coat Weight", 0.0)
        _set_bsdf_input(bsdf, "Anisotropic", 0.0)
        if "Transmission Weight" in bsdf.inputs:
            # Evitar transmisivo costoso o transparente inesperado en WebGL estándar
            if float(bsdf.inputs["Transmission Weight"].default_value) > 0.05:
                _set_bsdf_input(bsdf, "Alpha", 0.65)
            _set_bsdf_input(bsdf, "Transmission Weight", 0.0)

        mat.metallic = clamped_met
        mat.roughness = clamped_rough
        mat["mch_profile"] = "WEBGL"
        processed += 1

    return processed


def deduplicate_materials(
    objects: Optional[Iterable[bpy.types.Object]] = None,
) -> int:
    """Elimina duplicados .001 remapeando slots al material base canónico.
    Devuelve la cantidad de bloques duplicados eliminados."""
    target_objs = list(objects) if objects is not None else list(bpy.data.objects)
    remapped = 0

    for obj in target_objs:
        if obj is None or obj.type != "MESH" or obj.data is None:
            continue
        mesh = obj.data
        for idx, mat in enumerate(list(mesh.materials)):
            if mat is None:
                continue
            m = _DUP_SUFFIX_RE.match(mat.name)
            if not m:
                continue
            base_name = m.group("base")
            canonical = bpy.data.materials.get(base_name)
            if canonical is not None and canonical is not mat:
                mesh.materials[idx] = canonical
                remapped += 1
            elif canonical is None:
                mat.name = base_name
                remapped += 1

        for slot in obj.material_slots:
            if slot.material is None:
                continue
            m = _DUP_SUFFIX_RE.match(slot.material.name)
            if not m:
                continue
            base_name = m.group("base")
            canonical = bpy.data.materials.get(base_name)
            if canonical is not None and canonical is not slot.material:
                slot.material = canonical
                remapped += 1
            elif canonical is None:
                slot.material.name = base_name
                remapped += 1

    removed = 0
    for mat in list(bpy.data.materials):
        if _DUP_SUFFIX_RE.match(mat.name) and mat.users == 0:
            bpy.data.materials.remove(mat)
            removed += 1
    return max(remapped, removed)


# ==============================================================================
# CONSTRUCTORES DE MATERIALES ESPECIALIZADOS
# ==============================================================================


def make_steel_304l_mat(
    name: str = "MCH_Mat_Steel_304L",
    profile: str = "CINEMA",
    brushed_scale: float = 14.0,
    oil_canning_strength: float = 0.024,
    metallic: float = 0.96,
    rough_min: float = 0.16,
    rough_max: float = 0.28,
    anisotropic: float = 0.55,
) -> bpy.types.Material:
    """Acero inoxidable 304L cepillado con oil-canning procedural y anisotropía (Perfil B)."""
    base_hex = "#B7C0CA"

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(base_hex)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", metallic)
        _set_bsdf_input(bsdf, "Roughness", 0.5 * (rough_min + rough_max))
        _set_bsdf_input(bsdf, "Anisotropic", anisotropic)
        _set_bsdf_input(bsdf, "Anisotropic Rotation", 0.25)
        mat.diffuse_color = rgba
        mat.metallic = metallic
        mat.roughness = 0.5 * (rough_min + rough_max)

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-900, 0)

            # Cepillado direccional fino
            mapping = nt.nodes.new("ShaderNodeMapping")
            mapping.location = (-720, 120)
            mapping.inputs["Scale"].default_value = (1.0, 1.0, brushed_scale)
            nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])

            brush_noise = nt.nodes.new("ShaderNodeTexNoise")
            brush_noise.location = (-520, 120)
            brush_noise.inputs["Scale"].default_value = 42.0
            brush_noise.inputs["Detail"].default_value = 8.0
            brush_noise.inputs["Roughness"].default_value = 0.62
            nt.links.new(mapping.outputs["Vector"], brush_noise.inputs["Vector"])

            # Variación cromática sutil y rugosidad
            col_mix = _mix_rgba(
                nt,
                factor_socket=brush_noise.outputs["Fac"],
                color_a=hex_to_linear_rgba("#ABB5C0"),
                color_b=hex_to_linear_rgba("#C6CFD8"),
                loc=(-260, 200),
            )
            nt.links.new(col_mix.outputs[2], bsdf.inputs["Base Color"])

            mr_rough = nt.nodes.new("ShaderNodeMapRange")
            mr_rough.location = (-260, 0)
            mr_rough.inputs["From Min"].default_value = 0.25
            mr_rough.inputs["From Max"].default_value = 0.75
            mr_rough.inputs["To Min"].default_value = rough_min
            mr_rough.inputs["To Max"].default_value = rough_max
            nt.links.new(brush_noise.outputs["Fac"], mr_rough.inputs["Value"])
            nt.links.new(mr_rough.outputs["Result"], bsdf.inputs["Roughness"])

            # Micro-ondulación térmica (oil-canning) + grano fino
            oil_noise = nt.nodes.new("ShaderNodeTexNoise")
            oil_noise.location = (-520, -180)
            oil_noise.inputs["Scale"].default_value = 2.6
            oil_noise.inputs["Detail"].default_value = 3.0
            oil_noise.inputs["Roughness"].default_value = 0.45
            nt.links.new(tc.outputs["Object"], oil_noise.inputs["Vector"])

            bump_mix = _mix_float(
                nt,
                factor_val=0.22,
                val_a=0.0,
                val_b=1.0,
                loc=(-300, -180),
            )
            nt.links.new(oil_noise.outputs["Fac"], bump_mix.inputs[2])
            nt.links.new(brush_noise.outputs["Fac"], bump_mix.inputs[3])

            bump = nt.nodes.new("ShaderNodeBump")
            bump.location = (-80, -180)
            bump.inputs["Strength"].default_value = oil_canning_strength
            bump.inputs["Distance"].default_value = 0.015
            nt.links.new(bump_mix.outputs[0], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        _store_material_metadata(
            mat,
            prof,
            base_hex,
            cinema_metallic=metallic,
            cinema_roughness=0.5 * (rough_min + rough_max),
        )

    return get_or_create_material(name, _build, profile=profile)


def make_chrome_rod_mat(
    name: str = "MCH_Mat_Chrome_Rod",
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Vástago hidráulico de cromo duro rectificado."""
    base_hex = "#D8DFE6"

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(base_hex)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.98)
        _set_bsdf_input(bsdf, "Roughness", 0.08)
        _set_bsdf_input(bsdf, "Anisotropic", 0.30)
        mat.diffuse_color = rgba
        mat.metallic = 0.98
        mat.roughness = 0.08

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-680, -80)
            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.location = (-460, -80)
            noise.inputs["Scale"].default_value = 60.0
            noise.inputs["Detail"].default_value = 4.0
            nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.location = (-220, -80)
            mr.inputs["To Min"].default_value = 0.05
            mr.inputs["To Max"].default_value = 0.12
            nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        _store_material_metadata(
            mat, prof, base_hex, cinema_metallic=0.98, cinema_roughness=0.08
        )

    return get_or_create_material(name, _build, profile=profile)


def make_brass_copper_mat(
    name: str = "MCH_Mat_Brass_Fitting",
    variant: str = "brass",
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Racores SAE de latón o barras/boquillas de cobre."""
    is_copper = variant.lower() == "copper"
    base_hex = "#B86B43" if is_copper else "#C69A3C"
    rough = 0.24 if is_copper else 0.26

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(base_hex)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.94)
        _set_bsdf_input(bsdf, "Roughness", rough)
        mat.diffuse_color = rgba
        mat.metallic = 0.94
        mat.roughness = rough

        if prof == "CINEMA":
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.location = (-480, 120)
            ao.samples = 8
            ao.inputs["Distance"].default_value = 0.12
            ao.inputs["Color"].default_value = rgba

            dark_rgba = hex_to_linear_rgba("#6E4224" if is_copper else "#74591D")
            mix_ao = _mix_rgba(
                nt,
                factor_socket=ao.outputs["AO"],
                color_a=dark_rgba,
                color_b=rgba,
                loc=(-200, 120),
            )
            nt.links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])

        _store_material_metadata(
            mat, prof, base_hex, cinema_metallic=0.94, cinema_roughness=rough
        )

    return get_or_create_material(name, _build, profile=profile)


def make_bare_metal_mat(
    name: str,
    hex_color: str = "#3B4048",
    metallic: float = 0.88,
    rough_min: float = 0.28,
    rough_max: float = 0.48,
    tex_key: str = "metal_plate",
    bump_strength: float = 0.04,
    ao_strength: float = 0.35,
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Acero estructural, fundición, galvanizado o cable metálico con AO y mapa PBR."""

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(hex_color)
        avg_rough = 0.5 * (rough_min + rough_max)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", metallic)
        _set_bsdf_input(bsdf, "Roughness", avg_rough)
        mat.diffuse_color = rgba
        mat.metallic = metallic
        mat.roughness = avg_rough

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-980, 0)
            mapping = nt.nodes.new("ShaderNodeMapping")
            mapping.location = (-780, 0)
            mapping.inputs["Scale"].default_value = (1.6, 1.6, 1.6)
            nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])

            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.location = (-560, -40)
            noise.inputs["Scale"].default_value = 9.0
            noise.inputs["Detail"].default_value = 6.0
            nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

            rough_tex = _add_tex_image_node(
                nt,
                tex_key,
                "rough",
                "Non-Color",
                mapping.outputs["Vector"],
                (-560, -240),
            )
            rough_src = rough_tex.outputs["Color"] if rough_tex else noise.outputs["Fac"]

            mr_r = nt.nodes.new("ShaderNodeMapRange")
            mr_r.location = (-260, -100)
            mr_r.inputs["To Min"].default_value = rough_min
            mr_r.inputs["To Max"].default_value = rough_max
            nt.links.new(rough_src, mr_r.inputs["Value"])
            nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.location = (-560, 180)
            ao.samples = 8
            ao.inputs["Distance"].default_value = 0.35

            ao_factor = nt.nodes.new("ShaderNodeMath")
            ao_factor.operation = "POWER"
            ao_factor.location = (-360, 180)
            ao_factor.inputs[1].default_value = max(0.5, 1.0 + ao_strength * 2.0)
            nt.links.new(ao.outputs["AO"], ao_factor.inputs[0])

            grime_col = (
                rgba[0] * 0.38,
                rgba[1] * 0.38,
                rgba[2] * 0.38,
                1.0,
            )
            mix_col = _mix_rgba(
                nt,
                factor_socket=ao_factor.outputs["Value"],
                color_a=grime_col,
                color_b=rgba,
                loc=(-180, 180),
            )
            nt.links.new(mix_col.outputs[2], bsdf.inputs["Base Color"])

            bump = nt.nodes.new("ShaderNodeBump")
            bump.location = (-60, -260)
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.01
            nt.links.new(rough_src, bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        _store_material_metadata(
            mat,
            prof,
            hex_color,
            cinema_metallic=metallic,
            cinema_roughness=avg_rough,
        )

    return get_or_create_material(name, _build, profile=profile)


def make_industrial_paint_mat(
    name: str,
    hex_color: str,
    wear_amount: float = 0.22,
    grime_ao_strength: float = 0.35,
    metallic: float = 0.22,
    rough_min: float = 0.32,
    rough_max: float = 0.52,
    coat_weight: float = 0.35,
    tex_key: str = "metal_plate",
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Pintura industrial con desgaste en aristas (Pointiness + TexNoise), suciedad AO y textura metal_plate."""

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        paint_rgba = hex_to_linear_rgba(hex_color)
        steel_rgba = hex_to_linear_rgba("#767E88")
        grime_rgba = hex_to_linear_rgba("#1E2023")
        avg_rough = 0.5 * (rough_min + rough_max)

        _set_bsdf_input(bsdf, "Base Color", paint_rgba)
        _set_bsdf_input(bsdf, "Metallic", metallic)
        _set_bsdf_input(bsdf, "Roughness", avg_rough)
        _set_bsdf_input(bsdf, "Coat Weight", coat_weight)
        _set_bsdf_input(bsdf, "Coat Roughness", 0.18)
        mat.diffuse_color = paint_rgba
        mat.metallic = metallic
        mat.roughness = avg_rough

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-1150, 0)
            mapping = nt.nodes.new("ShaderNodeMapping")
            mapping.location = (-950, -60)
            mapping.inputs["Scale"].default_value = (1.4, 1.4, 1.4)
            nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])

            geom = nt.nodes.new("ShaderNodeNewGeometry")
            geom.location = (-950, 260)

            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.location = (-950, 100)
            noise.inputs["Scale"].default_value = 18.0
            noise.inputs["Detail"].default_value = 7.0
            noise.inputs["Roughness"].default_value = 0.65
            nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

            # Máscara de arista desgastada: Pointiness * 0.7 + Noise * 0.3
            edge_mix = _mix_float(
                nt,
                factor_val=0.35,
                val_a=0.5,
                val_b=0.5,
                loc=(-720, 220),
            )
            nt.links.new(geom.outputs["Pointiness"], edge_mix.inputs[2])
            nt.links.new(noise.outputs["Fac"], edge_mix.inputs[3])

            wear_ramp = nt.nodes.new("ShaderNodeMapRange")
            wear_ramp.location = (-520, 220)
            wear_ramp.clamp = True
            threshold = max(0.51, 0.62 - wear_amount * 0.25)
            wear_ramp.inputs["From Min"].default_value = threshold
            wear_ramp.inputs["From Max"].default_value = min(0.88, threshold + 0.08)
            wear_ramp.inputs["To Min"].default_value = 0.0
            wear_ramp.inputs["To Max"].default_value = max(0.0, min(1.0, wear_amount * 2.2))
            nt.links.new(edge_mix.outputs[0], wear_ramp.inputs["Value"])

            # Suciedad AO en hendiduras
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.location = (-720, 40)
            ao.samples = 8
            ao.inputs["Distance"].default_value = 0.40

            ao_ramp = nt.nodes.new("ShaderNodeMapRange")
            ao_ramp.location = (-520, 40)
            ao_ramp.clamp = True
            ao_ramp.inputs["From Min"].default_value = 0.25
            ao_ramp.inputs["From Max"].default_value = 0.95
            ao_ramp.inputs["To Min"].default_value = max(0.0, 1.0 - grime_ao_strength)
            ao_ramp.inputs["To Max"].default_value = 1.0
            nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Value"])

            mix_grime = _mix_rgba(
                nt,
                factor_socket=ao_ramp.outputs["Result"],
                color_a=grime_rgba,
                color_b=paint_rgba,
                loc=(-300, 120),
            )
            mix_chip = _mix_rgba(
                nt,
                factor_socket=wear_ramp.outputs["Result"],
                color_a=None,
                color_b=steel_rgba,
                loc=(-100, 160),
            )
            nt.links.new(mix_grime.outputs[2], mix_chip.inputs[6])
            nt.links.new(mix_chip.outputs[2], bsdf.inputs["Base Color"])

            # Metalicidad sube en aristas peladas
            mix_met = _mix_float(
                nt,
                factor_socket=wear_ramp.outputs["Result"],
                val_a=metallic,
                val_b=0.88,
                loc=(-100, 0),
            )
            nt.links.new(mix_met.outputs[0], bsdf.inputs["Metallic"])

            # Rugosidad y relieve desde metal_plate
            rough_tex = _add_tex_image_node(
                nt,
                tex_key,
                "rough",
                "Non-Color",
                mapping.outputs["Vector"],
                (-720, -220),
            )
            rough_src = rough_tex.outputs["Color"] if rough_tex else noise.outputs["Fac"]

            mr_r = nt.nodes.new("ShaderNodeMapRange")
            mr_r.location = (-300, -180)
            mr_r.inputs["To Min"].default_value = rough_min
            mr_r.inputs["To Max"].default_value = rough_max
            nt.links.new(rough_src, mr_r.inputs["Value"])
            nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

            bump = nt.nodes.new("ShaderNodeBump")
            bump.location = (-100, -240)
            bump.inputs["Strength"].default_value = 0.035
            bump.inputs["Distance"].default_value = 0.008
            nt.links.new(rough_src, bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        _store_material_metadata(
            mat,
            prof,
            hex_color,
            cinema_metallic=metallic,
            cinema_roughness=avg_rough,
        )

    return get_or_create_material(name, _build, profile=profile)


def make_rubber_mat(
    name: str = "MCH_Mat_Rubber_Tire",
    variant: str = "tire",
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Caucho vulcanizado mate para neumáticos, mangueras hidráulicas y topes."""
    v = variant.lower()
    hex_map = {
        "tire": "#181A1D",
        "hose": "#131518",
        "pad": "#202328",
    }
    rough_map = {
        "tire": 0.82,
        "hose": 0.62,
        "pad": 0.76,
    }
    base_hex = hex_map.get(v, "#181A1D")
    base_rough = rough_map.get(v, 0.78)

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(base_hex)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.0)
        _set_bsdf_input(bsdf, "Roughness", base_rough)
        mat.diffuse_color = rgba
        mat.metallic = 0.0
        mat.roughness = base_rough

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-680, -80)
            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.location = (-460, -80)
            noise.inputs["Scale"].default_value = 35.0 if v == "tire" else 22.0
            noise.inputs["Detail"].default_value = 6.0
            nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.location = (-220, -20)
            mr.inputs["To Min"].default_value = max(0.45, base_rough - 0.08)
            mr.inputs["To Max"].default_value = min(0.95, base_rough + 0.08)
            nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

            bump = nt.nodes.new("ShaderNodeBump")
            bump.location = (-80, -180)
            bump.inputs["Strength"].default_value = 0.045
            bump.inputs["Distance"].default_value = 0.005
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        _store_material_metadata(
            mat, prof, base_hex, cinema_metallic=0.0, cinema_roughness=base_rough
        )

    return get_or_create_material(name, _build, profile=profile)


def make_woven_steel_mesh_mat(
    name: str = "MCH_Mat_Steel_Mesh_Woven",
    weave_scale: float = 45.0,
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Almohadilla de malla tejida de acero inoxidable mediante Wave 2D ortogonal (X + Y)."""
    base_hex = "#9BA4AE"

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(base_hex)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.93)
        _set_bsdf_input(bsdf, "Roughness", 0.34)
        mat.diffuse_color = rgba
        mat.metallic = 0.93
        mat.roughness = 0.34

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-920, 0)

            wave_x = nt.nodes.new("ShaderNodeTexWave")
            wave_x.location = (-680, 140)
            wave_x.wave_type = "BANDS"
            wave_x.bands_direction = "X"
            wave_x.wave_profile = "SIN"
            wave_x.inputs["Scale"].default_value = weave_scale
            wave_x.inputs["Distortion"].default_value = 1.6
            wave_x.inputs["Detail"].default_value = 3.0
            nt.links.new(tc.outputs["UV"], wave_x.inputs["Vector"])

            wave_y = nt.nodes.new("ShaderNodeTexWave")
            wave_y.location = (-680, -120)
            wave_y.wave_type = "BANDS"
            wave_y.bands_direction = "Y"
            wave_y.wave_profile = "SIN"
            wave_y.inputs["Scale"].default_value = weave_scale
            wave_y.inputs["Distortion"].default_value = 1.6
            wave_y.inputs["Detail"].default_value = 3.0
            nt.links.new(tc.outputs["UV"], wave_y.inputs["Vector"])

            weave_max = nt.nodes.new("ShaderNodeMath")
            weave_max.operation = "MAXIMUM"
            weave_max.location = (-440, 20)
            nt.links.new(wave_x.outputs["Fac"], weave_max.inputs[0])
            nt.links.new(wave_y.outputs["Fac"], weave_max.inputs[1])

            col_mix = _mix_rgba(
                nt,
                factor_socket=weave_max.outputs["Value"],
                color_a=hex_to_linear_rgba("#383E46"),
                color_b=hex_to_linear_rgba("#C2CAD3"),
                loc=(-200, 140),
            )
            nt.links.new(col_mix.outputs[2], bsdf.inputs["Base Color"])

            mr_r = nt.nodes.new("ShaderNodeMapRange")
            mr_r.location = (-200, -40)
            mr_r.inputs["To Min"].default_value = 0.48
            mr_r.inputs["To Max"].default_value = 0.24
            nt.links.new(weave_max.outputs["Value"], mr_r.inputs["Value"])
            nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

            bump = nt.nodes.new("ShaderNodeBump")
            bump.location = (-20, -200)
            bump.inputs["Strength"].default_value = 0.42
            bump.inputs["Distance"].default_value = 0.008
            nt.links.new(weave_max.outputs["Value"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        _store_material_metadata(
            mat, prof, base_hex, cinema_metallic=0.93, cinema_roughness=0.34
        )

    return get_or_create_material(name, _build, profile=profile)


def make_emissive_hmi_mat(
    name: str = "MCH_Mat_HMI_Screen",
    variant: str = "hmi",
    emit_hex: str = "#1CA8FF",
    emit_strength: float = 2.6,
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Pantallas HMI de operador y balizas LED de estado."""
    v = variant.lower()
    defaults = {
        "hmi": ("#0F2B46", "#1CA8FF", 2.4),
        "led_amber": ("#593400", "#FF9D00", 6.0),
        "led_green": ("#0C441E", "#19E65A", 5.0),
        "led_red": ("#520B0B", "#FF2929", 5.5),
        "led_white": ("#CFD9E3", "#F4F8FF", 7.0),
    }
    base_hex, def_emit_hex, def_strength = defaults.get(
        v, ("#0F2B46", emit_hex, emit_strength)
    )
    actual_emit_hex = emit_hex if v == "hmi" and emit_hex != "#1CA8FF" else def_emit_hex
    actual_strength = emit_strength if v == "hmi" and emit_strength != 2.6 else def_strength

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        base_rgba = hex_to_linear_rgba(base_hex)
        emit_rgba = hex_to_linear_rgba(actual_emit_hex)
        _set_bsdf_input(bsdf, "Base Color", base_rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.05)
        _set_bsdf_input(bsdf, "Roughness", 0.16 if prof == "CINEMA" else 0.36)
        _set_bsdf_input(bsdf, "Emission Color", emit_rgba)
        _set_bsdf_input(
            bsdf,
            "Emission Strength",
            actual_strength if prof == "CINEMA" else min(actual_strength, 2.0),
        )
        mat.diffuse_color = emit_rgba
        mat.metallic = 0.05
        mat.roughness = 0.16 if prof == "CINEMA" else 0.36

        if prof == "CINEMA" and v == "hmi":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-720, -140)
            wave = nt.nodes.new("ShaderNodeTexWave")
            wave.location = (-500, -140)
            wave.wave_type = "BANDS"
            wave.bands_direction = "Y"
            wave.inputs["Scale"].default_value = 18.0
            nt.links.new(tc.outputs["UV"], wave.inputs["Vector"])

            em_mix = _mix_rgba(
                nt,
                factor_socket=wave.outputs["Fac"],
                color_a=hex_to_linear_rgba("#0A385C"),
                color_b=emit_rgba,
                loc=(-220, -140),
            )
            nt.links.new(em_mix.outputs[2], bsdf.inputs["Emission Color"])

        _store_material_metadata(
            mat,
            prof,
            actual_emit_hex,
            cinema_metallic=0.05,
            cinema_roughness=0.16,
            is_emissive=True,
        )

    return get_or_create_material(name, _build, profile=profile)


def make_safety_sign_mat(
    name: str = "MCH_Mat_Hazard_Stripes",
    variant: str = "stripes",
    stripe_scale: float = 6.0,
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Franjas diagonales negro/amarillo, placas de advertencia y placas WLL."""
    v = variant.lower()
    rep_hex = "#E8B000" if v in ("stripes", "warning_placard") else "#2C323B"

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rep_rgba = hex_to_linear_rgba(rep_hex)
        _set_bsdf_input(bsdf, "Base Color", rep_rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.12 if v != "wll_plate" else 0.45)
        _set_bsdf_input(bsdf, "Roughness", 0.38)
        mat.diffuse_color = rep_rgba
        mat.metallic = 0.12 if v != "wll_plate" else 0.45
        mat.roughness = 0.38

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-780, 0)
            if v == "stripes":
                wave = nt.nodes.new("ShaderNodeTexWave")
                wave.location = (-540, 60)
                wave.wave_type = "BANDS"
                wave.bands_direction = "DIAGONAL"
                wave.wave_profile = "SAW"
                wave.inputs["Scale"].default_value = stripe_scale
                nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

                mr = nt.nodes.new("ShaderNodeMapRange")
                mr.location = (-340, 60)
                mr.clamp = True
                mr.inputs["From Min"].default_value = 0.48
                mr.inputs["From Max"].default_value = 0.52
                nt.links.new(wave.outputs["Fac"], mr.inputs["Value"])

                mix = _mix_rgba(
                    nt,
                    factor_socket=mr.outputs["Result"],
                    color_a=hex_to_linear_rgba("#16181B"),
                    color_b=hex_to_linear_rgba("#F2B800"),
                    loc=(-140, 60),
                )
                nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
            elif v == "warning_placard":
                vor = nt.nodes.new("ShaderNodeTexVoronoi")
                vor.location = (-540, 60)
                vor.inputs["Scale"].default_value = 12.0
                nt.links.new(tc.outputs["UV"], vor.inputs["Vector"])
                mix = _mix_rgba(
                    nt,
                    factor_socket=vor.outputs["Distance"],
                    color_a=hex_to_linear_rgba("#F0B400"),
                    color_b=hex_to_linear_rgba("#C82222"),
                    loc=(-200, 60),
                )
                nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
            else:
                # Placa WLL metálica grabada
                noise = nt.nodes.new("ShaderNodeTexNoise")
                noise.location = (-540, 60)
                noise.inputs["Scale"].default_value = 28.0
                nt.links.new(tc.outputs["UV"], noise.inputs["Vector"])
                mix = _mix_rgba(
                    nt,
                    factor_socket=noise.outputs["Fac"],
                    color_a=hex_to_linear_rgba("#232830"),
                    color_b=hex_to_linear_rgba("#AEB7C2"),
                    loc=(-200, 60),
                )
                nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

        _store_material_metadata(
            mat,
            prof,
            rep_hex,
            cinema_metallic=0.12 if v != "wll_plate" else 0.45,
            cinema_roughness=0.38,
        )

    return get_or_create_material(name, _build, profile=profile)


def make_industrial_glass_mat(
    name: str = "MCH_Mat_Cab_Glass",
    tint_hex: str = "#14222C",
    roughness: float = 0.06,
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Cristal laminado de cabina de grúa/carretilla o visor protector."""

    def _build(mat: bpy.types.Material, prof: str) -> None:
        _, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(tint_hex, alpha=0.55)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.0)
        _set_bsdf_input(bsdf, "Roughness", roughness if prof == "CINEMA" else 0.35)
        _set_bsdf_input(bsdf, "IOR", 1.50)
        if prof == "CINEMA":
            _set_bsdf_input(bsdf, "Transmission Weight", 0.72)
            _set_bsdf_input(bsdf, "Coat Weight", 0.4)
        else:
            _set_bsdf_input(bsdf, "Alpha", 0.65)
        mat.diffuse_color = rgba
        mat.metallic = 0.0
        mat.roughness = roughness if prof == "CINEMA" else 0.35

        _store_material_metadata(
            mat,
            prof,
            tint_hex,
            cinema_metallic=0.0,
            cinema_roughness=roughness,
        )

    return get_or_create_material(name, _build, profile=profile)


def make_organic_workshop_mat(
    name: str,
    hex_color: str,
    roughness: float = 0.75,
    bump_scale: float = 16.0,
    bump_strength: float = 0.08,
    profile: str = "CINEMA",
) -> bpy.types.Material:
    """Material mate para cunas de madera técnica o insertos de espuma EVA/poliuretano."""

    def _build(mat: bpy.types.Material, prof: str) -> None:
        nt, bsdf, _ = _reset_material_tree(mat)
        rgba = hex_to_linear_rgba(hex_color)
        _set_bsdf_input(bsdf, "Base Color", rgba)
        _set_bsdf_input(bsdf, "Metallic", 0.0)
        _set_bsdf_input(bsdf, "Roughness", roughness)
        mat.diffuse_color = rgba
        mat.metallic = 0.0
        mat.roughness = roughness

        if prof == "CINEMA":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-680, -60)
            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.location = (-460, -60)
            noise.inputs["Scale"].default_value = bump_scale
            noise.inputs["Detail"].default_value = 6.0
            nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

            bump = nt.nodes.new("ShaderNodeBump")
            bump.location = (-120, -140)
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.01
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        _store_material_metadata(
            mat, prof, hex_color, cinema_metallic=0.0, cinema_roughness=roughness
        )

    return get_or_create_material(name, _build, profile=profile)


def build_machinery_materials(
    profile: str = "CINEMA",
) -> Dict[str, bpy.types.Material]:
    """Construye o reutiliza el diccionario maestro de materiales de maquinaria B23/S43."""
    p = profile.upper()
    mats: Dict[str, bpy.types.Material] = {
        "steel_304l": make_steel_304l_mat("MCH_Mat_Steel_304L", profile=p),
        "chrome_rod": make_chrome_rod_mat("MCH_Mat_Chrome_Rod", profile=p),
        "brass": make_brass_copper_mat("MCH_Mat_Brass_Fitting", variant="brass", profile=p),
        "copper": make_brass_copper_mat("MCH_Mat_Copper_Weld", variant="copper", profile=p),
        "structural_steel": make_bare_metal_mat(
            "MCH_Mat_Structural_Steel",
            hex_color="#3A4048",
            metallic=0.86,
            rough_min=0.30,
            rough_max=0.48,
            profile=p,
        ),
        "cast_iron": make_bare_metal_mat(
            "MCH_Mat_Cast_Iron",
            hex_color="#25292E",
            metallic=0.82,
            rough_min=0.38,
            rough_max=0.58,
            bump_strength=0.06,
            profile=p,
        ),
        "galvanized": make_bare_metal_mat(
            "MCH_Mat_Galvanized",
            hex_color="#9CA4AC",
            metallic=0.88,
            rough_min=0.26,
            rough_max=0.42,
            profile=p,
        ),
        "wire_rope": make_bare_metal_mat(
            "MCH_Mat_Wire_Rope",
            hex_color="#535A63",
            metallic=0.88,
            rough_min=0.32,
            rough_max=0.50,
            bump_strength=0.08,
            profile=p,
        ),
        "rubber_tire": make_rubber_mat("MCH_Mat_Rubber_Tire", variant="tire", profile=p),
        "rubber_hose": make_rubber_mat("MCH_Mat_Rubber_Hose", variant="hose", profile=p),
        "steel_mesh_woven": make_woven_steel_mesh_mat("MCH_Mat_Steel_Mesh_Woven", profile=p),
        "hmi_screen": make_emissive_hmi_mat("MCH_Mat_HMI_Screen", variant="hmi", profile=p),
        "led_amber": make_emissive_hmi_mat("MCH_Mat_LED_Amber", variant="led_amber", profile=p),
        "led_green": make_emissive_hmi_mat("MCH_Mat_LED_Green", variant="led_green", profile=p),
        "led_red": make_emissive_hmi_mat("MCH_Mat_LED_Red", variant="led_red", profile=p),
        "hazard_stripes": make_safety_sign_mat("MCH_Mat_Hazard_Stripes", variant="stripes", profile=p),
        "safety_sign": make_safety_sign_mat("MCH_Mat_Safety_Sign", variant="warning_placard", profile=p),
        "wll_plate": make_safety_sign_mat("MCH_Mat_WLL_Plate", variant="wll_plate", profile=p),
        "cab_glass": make_industrial_glass_mat("MCH_Mat_Cab_Glass", profile=p),
        "wood_cradle": make_organic_workshop_mat(
            "MCH_Mat_Wood_Cradle",
            hex_color="#8A653E",
            roughness=0.78,
            bump_scale=12.0,
            bump_strength=0.06,
            profile=p,
        ),
        "foam_dark": make_organic_workshop_mat(
            "MCH_Mat_Foam_Dark",
            hex_color="#1A1D22",
            roughness=0.88,
            bump_scale=40.0,
            bump_strength=0.04,
            profile=p,
        ),
    }

    paint_name_map = {
        "kuka_orange": "MCH_Mat_Kuka_Orange",
        "fanuc_yellow": "MCH_Mat_Fanuc_Yellow",
        "jlg_orange": "MCH_Mat_JLG_Orange",
        "genie_blue": "MCH_Mat_Genie_Blue",
        "miller_blue": "MCH_Mat_Miller_Blue",
        "liebherr_yellow": "MCH_Mat_Liebherr_Yellow",
        "liebherr_white": "MCH_Mat_Liebherr_White",
        "spacex_slate": "MCH_Mat_SpaceX_Slate",
        "spacex_white": "MCH_Mat_SpaceX_White",
        "caution_yellow": "MCH_Mat_Caution_Yellow",
        "safety_red": "MCH_Mat_Safety_Red",
    }
    for key, mat_name in paint_name_map.items():
        spec = INDUSTRIAL_PAINT_PALETTE[key]
        mats[key] = make_industrial_paint_mat(
            mat_name,
            hex_color=str(spec["hex"]),
            metallic=float(spec["metallic"]),
            rough_min=float(spec["rough_min"]),
            rough_max=float(spec["rough_max"]),
            coat_weight=float(spec["coat"]),
            profile=p,
        )

    return mats
