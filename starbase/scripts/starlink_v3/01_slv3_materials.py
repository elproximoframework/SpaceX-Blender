# -*- coding: utf-8 -*-
"""
01_slv3_materials.py
====================
Biblioteca oficial de materiales PBR (Perfil B Cinema — Cycles / BLENDER_EEVEE)
para el satélite Starlink V3 en Blender 5.1.2.

Cumple estrictamente:
  - Acceso a Principled BSDF por `n.type == "BSDF_PRINCIPLED"` (independiente del idioma)
  - API Blender 5.1.2 (`ShaderNodeMix` RGBA/FLOAT, `Specular IOR Level`, `Coat Weight`,
    `Emission Color` / `Emission Strength`)
  - Valores Linear RGB verificados contra `INFORME_MAESTRO_STARLINK_V3_BLENDER.md` (Sec. 5.2)
  - Cero materiales duplicados `.001` (`bpy.data.materials.get(name) or ...`)
"""
from __future__ import annotations

import bpy


def _s2l(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h: str) -> tuple[float, float, float, float]:
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (_s2l(r), _s2l(g), _s2l(b), 1.0)


def _init_mat(name: str):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1100, 0)
    bsdf_node = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_node.location = (760, 0)
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf


def _mix_in(mx, name: str):
    return next(s for s in mx.inputs if s.name == name and s.enabled)


def _mix_out(mx):
    return next(s for s in mx.outputs if s.enabled)


def _set_if(bsdf, sock: str, value) -> None:
    if sock in bsdf.inputs:
        bsdf.inputs[sock].default_value = value


def build_slv3_chassis_black_cfrp() -> bpy.types.Material:
    """1. SLV3_Chassis_Black_CFRP — Chasis compuesto CFRP negro con micro-tejido."""
    m, nt, bsdf = _init_mat("SLV3_Chassis_Black_CFRP")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-860, 80)

    brick = nt.nodes.new("ShaderNodeTexBrick"); brick.location = (-520, 180)
    brick.offset = 0.5
    brick.inputs["Color1"].default_value = hex_lin("#16181C")
    brick.inputs["Color2"].default_value = hex_lin("#22262D")
    brick.inputs["Mortar"].default_value = hex_lin("#121418")
    brick.inputs["Scale"].default_value = 280.0
    brick.inputs["Mortar Size"].default_value = 0.04
    brick.inputs["Mortar Smooth"].default_value = 0.25
    brick.inputs["Row Height"].default_value = 0.5
    brick.inputs["Brick Width"].default_value = 0.5
    nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-520, -140)
    noi.inputs["Scale"].default_value = 14.0
    noi.inputs["Detail"].default_value = 5.0
    noi.inputs["Roughness"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])

    mix_col = nt.nodes.new("ShaderNodeMix"); mix_col.data_type = "RGBA"; mix_col.location = (-160, 180)
    _mix_in(mix_col, "Factor").default_value = 0.28
    nt.links.new(brick.outputs["Color"], _mix_in(mix_col, "A"))
    _mix_in(mix_col, "B").default_value = hex_lin("#22262D")
    nt.links.new(_mix_out(mix_col), bsdf.inputs["Base Color"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (120, -40)
    mr_rgh.inputs["To Min"].default_value = 0.36
    mr_rgh.inputs["To Max"].default_value = 0.44
    nt.links.new(noi.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (420, -220)
    bump.inputs["Strength"].default_value = 0.015
    bump.inputs["Distance"].default_value = 0.003
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Metallic", 0.06)
    _set_if(bsdf, "IOR", 1.50)
    _set_if(bsdf, "Specular IOR Level", 0.55)
    _set_if(bsdf, "Coat Weight", 0.18)
    _set_if(bsdf, "Coat Roughness", 0.18)
    m.diffuse_color = hex_lin("#1B1E24")
    return m


def build_slv3_solar_blanket_cells() -> bpy.types.Material:
    """2. SLV3_Solar_Blanket_Cells — Doble retícula UV (4 tiras paralelas × 32 columnas) + Coat 0.85."""
    m, nt, bsdf = _init_mat("SLV3_Solar_Blanket_Cells")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-960, 100)

    # Mapeo UV canónico: U = [0..1] a lo largo de los 19.0 m (32 columnas de celdas),
    # V = [0..1] a lo ancho de los 2.4 m (4 tiras longitudinales cosidas en paralelo).
    b_cell = nt.nodes.new("ShaderNodeTexBrick"); b_cell.location = (-520, 260)
    b_cell.offset = 0.0
    b_cell.inputs["Color1"].default_value = hex_lin("#0D1E42")
    b_cell.inputs["Color2"].default_value = hex_lin("#112754")
    b_cell.inputs["Mortar"].default_value = hex_lin("#828E9F")
    b_cell.inputs["Scale"].default_value = 1.0
    b_cell.inputs["Mortar Size"].default_value = 0.0038
    b_cell.inputs["Mortar Smooth"].default_value = 0.15
    # 32 columnas en U (Brick Width = 1/32 = 0.03125), 16 filas finas en V (Row Height = 1/16 = 0.0625)
    b_cell.inputs["Brick Width"].default_value = 1.0 / 32.0
    b_cell.inputs["Row Height"].default_value = 1.0 / 16.0
    nt.links.new(tc.outputs["UV"], b_cell.inputs["Vector"])

    # Macro-costuras: 4 tiras longitudinales en V (1 costura central gruesa + 2 finas) y 4 macro-secciones en U
    b_seg = nt.nodes.new("ShaderNodeTexBrick"); b_seg.location = (-520, -120)
    b_seg.offset = 0.0
    b_seg.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    b_seg.inputs["Color2"].default_value = (0.95, 0.96, 0.99, 1.0)
    b_seg.inputs["Mortar"].default_value = hex_lin("#6F7D91")
    b_seg.inputs["Scale"].default_value = 1.0
    b_seg.inputs["Mortar Size"].default_value = 0.0032
    b_seg.inputs["Mortar Smooth"].default_value = 0.12
    b_seg.inputs["Brick Width"].default_value = 1.0 / 4.0
    b_seg.inputs["Row Height"].default_value = 1.0 / 4.0
    nt.links.new(tc.outputs["UV"], b_seg.inputs["Vector"])

    mix_col = nt.nodes.new("ShaderNodeMix"); mix_col.data_type = "RGBA"; mix_col.blend_type = "MULTIPLY"
    mix_col.location = (-140, 240)
    _mix_in(mix_col, "Factor").default_value = 0.45
    nt.links.new(b_cell.outputs["Color"], _mix_in(mix_col, "A"))
    nt.links.new(b_seg.outputs["Color"], _mix_in(mix_col, "B"))
    nt.links.new(_mix_out(mix_col), bsdf.inputs["Base Color"])

    comb_fac = nt.nodes.new("ShaderNodeMath"); comb_fac.operation = "MAXIMUM"; comb_fac.use_clamp = True
    comb_fac.location = (-140, -40)
    nt.links.new(b_cell.outputs["Fac"], comb_fac.inputs[0])
    nt.links.new(b_seg.outputs["Fac"], comb_fac.inputs[1])

    mix_met = nt.nodes.new("ShaderNodeMix"); mix_met.data_type = "FLOAT"; mix_met.location = (180, 60)
    _mix_in(mix_met, "A").default_value = 0.18
    _mix_in(mix_met, "B").default_value = 0.88
    nt.links.new(comb_fac.outputs["Value"], _mix_in(mix_met, "Factor"))
    nt.links.new(_mix_out(mix_met), bsdf.inputs["Metallic"])

    mix_rgh = nt.nodes.new("ShaderNodeMix"); mix_rgh.data_type = "FLOAT"; mix_rgh.location = (180, -140)
    _mix_in(mix_rgh, "A").default_value = 0.16
    _mix_in(mix_rgh, "B").default_value = 0.26
    nt.links.new(comb_fac.outputs["Value"], _mix_in(mix_rgh, "Factor"))
    nt.links.new(_mix_out(mix_rgh), bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (440, -240)
    bump.inputs["Strength"].default_value = 0.025
    bump.inputs["Distance"].default_value = 0.004
    bump.invert = True
    nt.links.new(comb_fac.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "IOR", 1.52)
    _set_if(bsdf, "Specular IOR Level", 0.62)
    _set_if(bsdf, "Anisotropic", 0.15)
    _set_if(bsdf, "Coat Weight", 0.85)
    _set_if(bsdf, "Coat Roughness", 0.06)
    _set_if(bsdf, "Coat IOR", 1.50)
    m.diffuse_color = hex_lin("#0D1E42")
    return m


def build_slv3_phased_array_white_dielectric() -> bpy.types.Material:
    """3. SLV3_PhasedArray_White_Dielectric — 3× phased arrays nadir (6 sub-placas satinadas)."""
    m, nt, bsdf = _init_mat("SLV3_PhasedArray_White_Dielectric")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-860, 80)

    brick = nt.nodes.new("ShaderNodeTexBrick"); brick.location = (-500, 180)
    brick.offset = 0.0
    brick.inputs["Color1"].default_value = hex_lin("#D8DCE2")
    brick.inputs["Color2"].default_value = hex_lin("#E3E7ED")
    brick.inputs["Mortar"].default_value = hex_lin("#BAC1CB")
    brick.inputs["Scale"].default_value = 42.0
    brick.inputs["Mortar Size"].default_value = 0.015
    brick.inputs["Mortar Smooth"].default_value = 0.15
    brick.inputs["Row Height"].default_value = 0.5
    brick.inputs["Brick Width"].default_value = 0.5
    nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-500, -120)
    noi.inputs["Scale"].default_value = 24.0
    noi.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["UV"], noi.inputs["Vector"])

    mix_col = nt.nodes.new("ShaderNodeMix"); mix_col.data_type = "RGBA"; mix_col.location = (-160, 180)
    _mix_in(mix_col, "Factor").default_value = 0.25
    nt.links.new(brick.outputs["Color"], _mix_in(mix_col, "A"))
    _mix_in(mix_col, "B").default_value = hex_lin("#E3E7ED")
    nt.links.new(_mix_out(mix_col), bsdf.inputs["Base Color"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (120, -40)
    mr_rgh.inputs["To Min"].default_value = 0.42
    mr_rgh.inputs["To Max"].default_value = 0.52
    nt.links.new(noi.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (420, -200)
    bump.inputs["Strength"].default_value = 0.008
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Metallic", 0.00)
    _set_if(bsdf, "IOR", 1.48)
    _set_if(bsdf, "Specular IOR Level", 0.45)
    _set_if(bsdf, "Coat Weight", 0.08)
    _set_if(bsdf, "Coat Roughness", 0.25)
    m.diffuse_color = hex_lin("#DCE0E6")
    return m


def build_slv3_backhaul_dish_radome() -> bpy.types.Material:
    """4. SLV3_Backhaul_Dish_Radome — Reflector parabólico aluminio satinado radial."""
    m, nt, bsdf = _init_mat("SLV3_Backhaul_Dish_Radome")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-820, 60)

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-480, -40)
    noi.inputs["Scale"].default_value = 40.0
    noi.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (120, 0)
    mr_rgh.inputs["To Min"].default_value = 0.28
    mr_rgh.inputs["To Max"].default_value = 0.34
    nt.links.new(noi.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    tan = nt.nodes.new("ShaderNodeTangent"); tan.location = (120, -180)
    tan.direction_type = "RADIAL"
    tan.axis = "Z"
    if "Tangent" in bsdf.inputs:
        nt.links.new(tan.outputs["Tangent"], bsdf.inputs["Tangent"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (420, -240)
    bump.inputs["Strength"].default_value = 0.010
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noi.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Base Color", hex_lin("#C8CFD8"))
    _set_if(bsdf, "Metallic", 0.78)
    _set_if(bsdf, "IOR", 1.50)
    _set_if(bsdf, "Specular IOR Level", 0.50)
    _set_if(bsdf, "Coat Weight", 0.15)
    _set_if(bsdf, "Coat Roughness", 0.14)
    _set_if(bsdf, "Anisotropic", 0.28)
    m.diffuse_color = hex_lin("#C8CFD8")
    return m


def build_slv3_isl_optics_lens() -> bpy.types.Material:
    """5. SLV3_ISL_Optics_Lens — Lente óptica con recubrimiento AR Fresnel azul-cian."""
    m, nt, bsdf = _init_mat("SLV3_ISL_Optics_Lens")
    lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.location = (-340, 120)
    lw.inputs["Blend"].default_value = 0.35

    mix_col = nt.nodes.new("ShaderNodeMix"); mix_col.data_type = "RGBA"; mix_col.location = (80, 140)
    _mix_in(mix_col, "A").default_value = hex_lin("#071320")
    _mix_in(mix_col, "B").default_value = hex_lin("#1B6496")
    nt.links.new(lw.outputs["Fresnel"], _mix_in(mix_col, "Factor"))
    nt.links.new(_mix_out(mix_col), bsdf.inputs["Base Color"])

    _set_if(bsdf, "Metallic", 0.00)
    _set_if(bsdf, "Roughness", 0.035)
    _set_if(bsdf, "IOR", 1.52)
    _set_if(bsdf, "Specular IOR Level", 0.90)
    _set_if(bsdf, "Coat Weight", 1.00)
    _set_if(bsdf, "Coat Roughness", 0.02)
    m.diffuse_color = hex_lin("#113A58")
    return m


def build_slv3_isl_housing_anodized() -> bpy.types.Material:
    """6. SLV3_ISL_Housing_Anodized — Carcasas gimbal ISL, brazos backhaul, subreflectores y SADA."""
    m, nt, bsdf = _init_mat("SLV3_ISL_Housing_Anodized")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-800, 60)

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-460, 40)
    noi.inputs["Scale"].default_value = 35.0
    noi.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])

    mix_col = nt.nodes.new("ShaderNodeMix"); mix_col.data_type = "RGBA"; mix_col.location = (-100, 160)
    _mix_in(mix_col, "A").default_value = hex_lin("#2D323A")
    _mix_in(mix_col, "B").default_value = hex_lin("#3B414B")
    nt.links.new(noi.outputs["Fac"], _mix_in(mix_col, "Factor"))
    nt.links.new(_mix_out(mix_col), bsdf.inputs["Base Color"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (120, -40)
    mr_rgh.inputs["To Min"].default_value = 0.30
    mr_rgh.inputs["To Max"].default_value = 0.38
    nt.links.new(noi.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (420, -200)
    bump.inputs["Strength"].default_value = 0.014
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noi.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Metallic", 0.88)
    _set_if(bsdf, "IOR", 1.50)
    _set_if(bsdf, "Specular IOR Level", 0.50)
    _set_if(bsdf, "Anisotropic", 0.35)
    m.diffuse_color = hex_lin("#333942")
    return m


def build_slv3_mli_kapton_gold() -> bpy.types.Material:
    """7. SLV3_MLI_Kapton_Gold — Mantas térmicas MLI Kapton oro arrugado."""
    m, nt, bsdf = _init_mat("SLV3_MLI_Kapton_Gold")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-780, 0)

    vor = nt.nodes.new("ShaderNodeTexVoronoi"); vor.feature = "SMOOTH_F1"; vor.location = (-480, 140)
    vor.inputs["Scale"].default_value = 18.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-480, -140)
    noi.inputs["Scale"].default_value = 45.0
    noi.inputs["Detail"].default_value = 5.0
    noi.inputs["Distortion"].default_value = 0.45
    nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])

    mix_h = nt.nodes.new("ShaderNodeMix"); mix_h.data_type = "FLOAT"; mix_h.location = (-180, -40)
    _mix_in(mix_h, "Factor").default_value = 0.45
    nt.links.new(vor.outputs["Distance"], _mix_in(mix_h, "A"))
    nt.links.new(noi.outputs["Fac"], _mix_in(mix_h, "B"))

    mix_c = nt.nodes.new("ShaderNodeMix"); mix_c.data_type = "RGBA"; mix_c.location = (120, 160)
    _mix_in(mix_c, "A").default_value = hex_lin("#C8962E")
    _mix_in(mix_c, "B").default_value = hex_lin("#DFB048")
    nt.links.new(_mix_out(mix_h), _mix_in(mix_c, "Factor"))
    nt.links.new(_mix_out(mix_c), bsdf.inputs["Base Color"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (120, -40)
    mr_rgh.inputs["To Min"].default_value = 0.22
    mr_rgh.inputs["To Max"].default_value = 0.30
    nt.links.new(_mix_out(mix_h), mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (380, -200)
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.006
    nt.links.new(_mix_out(mix_h), bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Metallic", 0.94)
    _set_if(bsdf, "IOR", 1.50)
    _set_if(bsdf, "Specular IOR Level", 0.50)
    _set_if(bsdf, "Coat Weight", 0.20)
    _set_if(bsdf, "Coat Roughness", 0.15)
    _set_if(bsdf, "Anisotropic", 0.15)
    m.diffuse_color = hex_lin("#C8962E")
    return m


def build_slv3_radiator_white_thermal() -> bpy.types.Material:
    """8. SLV3_Radiator_White_Thermal — Radiadores AZ-93, pod lateral y barras punta/raíz de ala."""
    m, nt, bsdf = _init_mat("SLV3_Radiator_White_Thermal")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-780, 40)

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-440, 0)
    noi.inputs["Scale"].default_value = 18.0
    noi.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (120, 0)
    mr_rgh.inputs["To Min"].default_value = 0.38
    mr_rgh.inputs["To Max"].default_value = 0.46
    nt.links.new(noi.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (420, -180)
    bump.inputs["Strength"].default_value = 0.008
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noi.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Base Color", hex_lin("#E8EBEF"))
    _set_if(bsdf, "Metallic", 0.00)
    _set_if(bsdf, "IOR", 1.48)
    _set_if(bsdf, "Specular IOR Level", 0.50)
    _set_if(bsdf, "Coat Weight", 0.25)
    _set_if(bsdf, "Coat Roughness", 0.18)
    m.diffuse_color = hex_lin("#E8EBEF")
    return m


def build_slv3_hall_thruster_ceramic_bn() -> bpy.types.Material:
    """9. SLV3_Hall_Thruster_Ceramic_BN — Canal cerámico BN-SiO2 de propulsores Hall."""
    m, nt, bsdf = _init_mat("SLV3_Hall_Thruster_Ceramic_BN")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-760, 40)

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-420, 0)
    noi.inputs["Scale"].default_value = 80.0
    noi.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (100, 0)
    mr_rgh.inputs["To Min"].default_value = 0.62
    mr_rgh.inputs["To Max"].default_value = 0.68
    nt.links.new(noi.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (400, -180)
    bump.inputs["Strength"].default_value = 0.012
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noi.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Base Color", hex_lin("#D9D5CC"))
    _set_if(bsdf, "Metallic", 0.00)
    _set_if(bsdf, "IOR", 1.65)
    _set_if(bsdf, "Specular IOR Level", 0.40)
    m.diffuse_color = hex_lin("#D9D5CC")
    return m


def build_slv3_hall_argon_plume() -> bpy.types.Material:
    """10. SLV3_Hall_Argon_Plume — Cono translúcido de plasma Hall de Argón azul-violeta."""
    m, nt, bsdf = _init_mat("SLV3_Hall_Argon_Plume")
    lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.location = (-520, -60)
    lw.inputs["Blend"].default_value = 0.45

    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-860, -260)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-600, -260)
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    # Fade longitudinal suave cuadrático a lo largo del cono (V=0 base brillante -> V=1 punta transparente)
    mr_len = nt.nodes.new("ShaderNodeMapRange"); mr_len.location = (-360, -260)
    mr_len.clamp = True
    mr_len.inputs["From Min"].default_value = 0.0
    mr_len.inputs["From Max"].default_value = 1.0
    mr_len.inputs["To Min"].default_value = 1.0
    mr_len.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Y"], mr_len.inputs["Value"])

    pow_len = nt.nodes.new("ShaderNodeMath"); pow_len.operation = "POWER"; pow_len.use_clamp = True
    pow_len.location = (-140, -260)
    pow_len.inputs[1].default_value = 1.8
    nt.links.new(mr_len.outputs["Result"], pow_len.inputs[0])

    # Facing Fresnel suavizado (núcleo azul-violeta eléctrico traslúcido, sin saturar a blanco)
    mr_face = nt.nodes.new("ShaderNodeMapRange"); mr_face.location = (-240, -60)
    mr_face.clamp = True
    mr_face.inputs["From Min"].default_value = 0.0
    mr_face.inputs["From Max"].default_value = 0.85
    mr_face.inputs["To Min"].default_value = 0.36
    mr_face.inputs["To Max"].default_value = 0.0
    nt.links.new(lw.outputs["Facing"], mr_face.inputs["Value"])

    mult = nt.nodes.new("ShaderNodeMath"); mult.operation = "MULTIPLY"; mult.use_clamp = True
    mult.location = (120, -140)
    nt.links.new(mr_face.outputs["Result"], mult.inputs[0])
    nt.links.new(pow_len.outputs["Value"], mult.inputs[1])
    nt.links.new(mult.outputs["Value"], bsdf.inputs["Alpha"])

    _set_if(bsdf, "Base Color", hex_lin("#487BFF"))
    _set_if(bsdf, "Metallic", 0.00)
    _set_if(bsdf, "Roughness", 0.15)
    _set_if(bsdf, "IOR", 1.00)
    _set_if(bsdf, "Specular IOR Level", 0.00)
    _set_if(bsdf, "Emission Color", hex_lin("#487BFF"))
    _set_if(bsdf, "Emission Strength", 11.5)
    m.diffuse_color = (0.28, 0.48, 1.0, 0.35)
    return m


def build_slv3_pez_rail_lug_steel() -> bpy.types.Material:
    """11. SLV3_PEZ_Rail_Lug_Steel — 4× orejetas/patines laterales PEZ y placas C D A B."""
    m, nt, bsdf = _init_mat("SLV3_PEZ_Rail_Lug_Steel")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-920, 40)

    mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-680, 40)
    mp.inputs["Scale"].default_value = (1.0, 12.0, 1.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noi = nt.nodes.new("ShaderNodeTexNoise"); noi.location = (-420, 40)
    noi.inputs["Scale"].default_value = 40.0
    noi.inputs["Detail"].default_value = 6.0
    nt.links.new(mp.outputs["Vector"], noi.inputs["Vector"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (100, 0)
    mr_rgh.inputs["To Min"].default_value = 0.24
    mr_rgh.inputs["To Max"].default_value = 0.32
    nt.links.new(noi.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (400, -180)
    bump.inputs["Strength"].default_value = 0.016
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noi.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Base Color", hex_lin("#9AA1AA"))
    _set_if(bsdf, "Metallic", 0.94)
    _set_if(bsdf, "IOR", 1.50)
    _set_if(bsdf, "Specular IOR Level", 0.50)
    _set_if(bsdf, "Anisotropic", 0.45)
    m.diffuse_color = hex_lin("#9AA1AA")
    return m


def build_slv3_test_campod_ribbed_al() -> bpy.types.Material:
    """12. SLV3_Test_CamPod_Ribbed_Al — Variante F13/F14 (4 pods acanalados VOESTA-NFF0014)."""
    m, nt, bsdf = _init_mat("SLV3_Test_CamPod_Ribbed_Al")
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-860, 40)

    wave = nt.nodes.new("ShaderNodeTexWave"); wave.location = (-480, 100)
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 26.0
    wave.inputs["Distortion"].default_value = 0.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange"); mr_rgh.location = (100, 0)
    mr_rgh.inputs["To Min"].default_value = 0.26
    mr_rgh.inputs["To Max"].default_value = 0.34
    nt.links.new(wave.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    tan = nt.nodes.new("ShaderNodeTangent"); tan.location = (100, -160)
    tan.direction_type = "RADIAL"
    tan.axis = "Z"
    if "Tangent" in bsdf.inputs:
        nt.links.new(tan.outputs["Tangent"], bsdf.inputs["Tangent"])

    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (420, -220)
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_if(bsdf, "Base Color", hex_lin("#AEB4BC"))
    _set_if(bsdf, "Metallic", 0.93)
    _set_if(bsdf, "IOR", 1.50)
    _set_if(bsdf, "Specular IOR Level", 0.50)
    _set_if(bsdf, "Anisotropic", 0.60)
    m.diffuse_color = hex_lin("#AEB4BC")
    return m


def build_slv3_isl_laser_beam() -> bpy.types.Material:
    """Material auxiliar emisor para los haces ópticos ISL 400 Gbps (controlado por isl_active)."""
    m, nt, bsdf = _init_mat("SLV3_ISL_Laser_Beam")
    lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.location = (-340, -60)
    lw.inputs["Blend"].default_value = 0.35

    mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (-60, -60)
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.42
    mr.inputs["To Max"].default_value = 0.02
    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Alpha"])

    _set_if(bsdf, "Base Color", hex_lin("#4FC8FF"))
    _set_if(bsdf, "Metallic", 0.00)
    _set_if(bsdf, "Roughness", 0.10)
    _set_if(bsdf, "Specular IOR Level", 0.00)
    _set_if(bsdf, "Emission Color", hex_lin("#4FC8FF"))
    _set_if(bsdf, "Emission Strength", 7.5)
    m.diffuse_color = (0.30, 0.78, 1.0, 0.35)
    return m


def build_all_slv3_materials() -> dict[str, bpy.types.Material]:
    """Construye y devuelve el diccionario completo de materiales SLV3_* sin duplicados."""
    return {
        "cfrp": build_slv3_chassis_black_cfrp(),
        "solar": build_slv3_solar_blanket_cells(),
        "phased": build_slv3_phased_array_white_dielectric(),
        "dish": build_slv3_backhaul_dish_radome(),
        "lens": build_slv3_isl_optics_lens(),
        "anodized": build_slv3_isl_housing_anodized(),
        "mli": build_slv3_mli_kapton_gold(),
        "radiator": build_slv3_radiator_white_thermal(),
        "ceramic_bn": build_slv3_hall_thruster_ceramic_bn(),
        "argon_plume": build_slv3_hall_argon_plume(),
        "pez_steel": build_slv3_pez_rail_lug_steel(),
        "campod_al": build_slv3_test_campod_ribbed_al(),
        "isl_beam": build_slv3_isl_laser_beam(),
    }
