# Starfactory & Complejo de Producción de Starbase en Blender 5.1.2

> [!NOTE]
> Esta guía reemplaza al antiguo documento obsoleto `CONTEXTO_SUBAGENTES.md` (archivado en [`_archivo/docs_obsoletos/CONTEXTO_SUBAGENTES_starfactory_20261124.md`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/_archivo/docs_obsoletos/CONTEXTO_SUBAGENTES_starfactory_20261124.md)). Toda la sede reside ahora en la ruta canónica `D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\`.

---

## 1. Escenas Maestras y Rutas Canónicas

- **Escena maestra del complejo:** [`Starfactory_SpaceX.blend`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/Starfactory_SpaceX.blend)
- **Recorrido animado 10 s:** [`Starfactory_SpaceX_animacion_10s.blend`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/Starfactory_SpaceX_animacion_10s.blend)
- **Motor y versión:** **Blender 5.1.2** (`BLENDER_EEVEE` para vistas rápidas/tiempo real, `CYCLES` para planos cinema). Reglas completas en [`.agents/rules/blender-5-1-2-rules.md`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/.agents/rules/blender-5-1-2-rules.md).
- **Rutas compartidas:** Importa siempre desde [`Blender/starbase/scripts/config_paths.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starbase/scripts/config_paths.py) (`STARFACTORY_DIR`, `STARBASE_DIR`, `REFERENCIAS_DIR`, `RENDERS_DIR`).
- **Referencias visuales:** Todas las carpetas `referencias_*` se consultan y guardan exclusivamente en [`Soporte/SimuladorStarship/referencias/`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/referencias) (p. ej. `referencias_starfactory/`, `referencias_bays_parking/`, `referencias_spmts/`).
- **Versión de producción de vídeo con maquinaria interna (6 estaciones):** [`Blender/starbase/video_production/Starfactory_Produccion_Video.blend`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starbase/video_production/Starfactory_Produccion_Video.blend).

---

## 2. Sistema de Coordenadas (`1 unidad = 1,0 metro`, Z-up)

- **Orientación de ejes:**
  - `+X` = **Noreste (NE)** · `-X` = **Suroeste (SW)**
  - `-Y` = **Sureste (SE, fachada Highway 4)** · `+Y` = **Noroeste (NW, hacia Mega Bays)**
  - `Z = 0.0` = nivel de losa/pavimento (terreno general `SF_Terreno` en `Z ≈ -0.35 m`).
- **Huella de edificios y viales principales:**
  - **Starfactory:** `X ∈ [-125, 141]`, `Y ∈ [-72, 70]`. Fachada frontal SE negra en `Y = -72`, muro SW en `X = -125`. Alturas escalonadas: nave frontal `24 m` (`Y: -72..-26`), central `18,3 m` (`Y: -26..22`), trasera `14,5 m` (`Y: 22..70`).
  - **Edificio de Oficinas (*SpaceX Starbase Office*):** `X ∈ [90, 162]`, `Y ∈ [-75, -26]` (5 plantas, muro cortina y logotipo X iluminado).
  - **Gigabay (Mega Bay 3):** `X ∈ [-215, -133]`, `Y ∈ [-72, 6]`, altura cornisa `116 m` (integrada desde [`Blender/starbase/gigabay.blend`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starbase/gigabay.blend) con 24 celdas y 2 grúas puente de 400 t).
  - **Mega Bay 1 (`MB1_`, Boosters):** `X ∈ [-182, -144]`, `Y ∈ [18, 58]`, cornisa `81,5 m`, portón vertical `16 × 68 m` hacia el NE (`X = -144`).
  - **Mega Bay 2 (`MB_`, Starships + High Bar):** `X ∈ [-118, -80]`, `Y ∈ [70.5, 110.5]`, adosada al muro NW de Starfactory, cornisa `81,5 m`.
  - **Parking Garage (6 niveles + Mural de Marte):** `X ∈ [-272, -230]`, `Y ∈ [-72, 30]` (`tex_mars_mural.png`).
  - **Highway 4 y franja verde:** Calzada en `Y ∈ [-101, -88]`; césped con palmeras en `Y ≈ -88..-74.5`.
  - **Explanada NW (SPMTs):** `X ∈ [-25, 90]`, `Y ∈ [78, 112]`.

---

## 3. Arquitectura Modular de Scripts

### 3.1 Módulos Base (`sf_common.py` + `sf_01`–`sf_08` + `build_all.py`)

| Script | Colección / Función |
| :--- | :--- |
| [`sf_common.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_common.py) | Helpers compartidos (`get_coll`, `clear_coll`, `mat_basic`, `mat_banded`, `mat_curtain_glass`, `add_ribs`, `box`, `bm_box`, `bm_beam`, `bm_cyl`, `mesh_from_bm`, `instance`, `M`) |
| [`sf_01_exterior.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_01_exterior.py) | `SF_Exterior`: materiales base y envolvente exterior de Starfactory (fachadas, portones, cubiertas) |
| [`sf_02_interior.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_02_interior.py) | `SF_Estructura_Interior`: 170 pilares en celosía, vigas carrileras, 18 puentes grúa amarillos doble viga y luminarias |
| [`sf_03_oficinas.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_03_oficinas.py) | Edificio de oficinas de 5 plantas con muro cortina, voladizo, marquesina y logotipo X |
| [`sf_04_entorno.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_04_entorno.py) | `SF_Entorno` + `SF_Camaras`: terreno, Highway 4, palmeras, plaza de oficinas, Cybertrucks, cielo y cámaras base |
| [`sf_05_megabay.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_05_megabay.py) | Estructura exterior base de Mega Bay 1 y Mega Bay 2 |
| [`sf_06_gigabay.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_06_gigabay.py) | Volumetría base de la Gigabay (reemplazable por el interior detallado vía `integrar_gigabay_detallada.py`) |
| [`sf_07_parking.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_07_parking.py) | Parking Garage de 6 niveles, contrafuerte blanco y Mural de Marte |
| [`sf_08_spmts.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/sf_08_spmts.py) | `SF_SPMTs`: 10 configuraciones reales de transportadores SPMT Scheuerle/KAMAG/Goldhofer/Cometto |
| [`build_all.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/build_all.py) | Reconstruye secuencialmente `sf_01` a `sf_07` en la escena activa |

### 3.2 Scripts de Upgrade (MegaBays, Gigabay, Iluminación y Flota Dic 2026)

| Script | Propósito |
| :--- | :--- |
| [`actualizar_interiores_megabays.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/actualizar_interiores_megabays.py) | Construye los interiores detallados de Mega Bay 1 (Boosters) y Mega Bay 2 (Starships + High Bar) con portones telescópicos y exporta copias standalone en `Blender/starbase/megabay_{1,2}.blend` |
| [`actualizar_plataformas_circulares_mb2.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/actualizar_plataformas_circulares_mb2.py) | Sustituye pedestales de Mega Bay 2 por 5 plataformas circulares industriales elevadas (`Ø 11,8 m`) con barandillas y mordazas |
| [`integrar_gigabay_detallada.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/integrar_gigabay_detallada.py) | Inserta la Gigabay completa (`24` celdas + grúas 400 t + puertas telescópicas) desde `Blender/starbase/gigabay.blend` |
| [`poblar_flota_starbase_dic2026.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/poblar_flota_starbase_dic2026.py) | Puebla la colección `SF_Flota_Dic2026` según [`data/episodes/estado_flota_actual_bays.json`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/data/episodes/estado_flota_actual_bays.json) (`S40`/`B24` en Gigabay, `B23`/`B25`/`B26` en MB1, `S42`/`S44`/`S45`/`S46` en MB2, `S47`–`S51` + `HLS Cabin 1` en Starfactory) |
| [`corregir_iluminacion_interior_megabays.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/corregir_iluminacion_interior_megabays.py) | Elimina artefactos de bandas/cortes en los escudos térmicos de MB2 y fuselajes de MB1 |
| [`aplicar_cielo_atardecer_starbase.py`](file:///D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/aplicar_cielo_atardecer_starbase.py) | Aplica el cielo procedural crepuscular de Starbase (alternativa al HDRI de `Blender/textures_pbr/hdri/`) |

---

## 4. Patrón de Ejecución y Convenciones de Trabajo

Para ejecutar un módulo parcial dentro de Blender 5.1.2 (vía consola Python, `--background` o MCP `execute_blender_code`):

```python
import os
SF_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory"
g = {"SF_DIR": SF_DIR, "__name__": "sf"}
exec(open(os.path.join(SF_DIR, "sf_05_megabay.py"), encoding="utf-8").read(), g)
```

### Reglas de Mantenimiento
1. **Aislamiento por colección:** Trabaja siempre en una colección dedicada hija de `STARFACTORY` (`clear_coll("SF_...")`) con prefijo propio de objetos y materiales; no borres colecciones ajenas.
2. **Instanciación ligera:** Usa `instance()` para pilares, luminarias, barandillas y elementos repetidos.
3. **Cámaras y renders de auditoría:** Añade cámaras nuevas dentro de `SF_Camaras` sin alterar las existentes; guarda capturas de verificación en subcarpetas ordenadas (como `capturas_flota_dic2026/` o `capturas_auditoria_vehiculos/`) y compila cualquier vídeo final `.mp4` en `Soporte/SimuladorStarship/renders/` borrando los PNG temporales.
4. **Rutas y enlaces:** Nunca escribas rutas hacia la antigua carpeta raíz `Noticias/SpaceX/blender_starfactory/`. Usa `config_paths.STARFACTORY_DIR` o la ruta canónica `Soporte/SimuladorStarship/Blender/starfactory/`.
