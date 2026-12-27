# SpaceX-Blender

Escenas 3D, vehículos, maquinaria y scripts en **Blender** usados en el canal de YouTube **El Próximo Framework en el Espacio**.

Este repositorio es público para que la comunidad pueda descargar los modelos, explorarlos por dentro, modificarlos o usarlos para aprender y hacer sus propios renders.

---

## Cómo descargar

### Opción fácil (sin Git)
1. Arriba a la derecha pulsa el botón verde **`<> Code`**.
2. Selecciona **`Download ZIP`**.
3. Descomprime el archivo en tu ordenador.

### Opción con Git
```bash
git clone https://github.com/elproximoframework/SpaceX-Blender.git
```

> El repositorio ocupa unos **685 MB** en total (contiene **81 archivos `.blend`** y **161 scripts de Python**).

### ¿Necesitas descargar solo un archivo `.blend`?
Puedes navegar por las carpetas en GitHub, abrir cualquier `.blend` y pulsar **`Download raw file`** (el icono de descarga a la derecha).

---

## Requisitos

- **Blender 5.1** o superior (recomendado **5.1.2**, gratuito en [blender.org](https://www.blender.org/download/)).
- Los motores compatibles según la escena son **EEVEE** y **Cycles**.

---

## ¿Qué incluye cada carpeta?

| Carpeta | Contenido |
| :--- | :--- |
| **`starbase/`** | Modelos principales de Starbase (Texas): nave `ship_v3_modular.blend`, satélite `starlink_v3_hero.blend`, `megabay_1.blend`, `megabay_2.blend`, componentes de **Pad 2** (torre, *chopsticks*, brazo *SQD*, *OLM* y animación de 10 s), módulos de **Massey's**, barcaza *You'll Thank Me Later* y piezas sueltas de prueba. |
| **`starbase/machinery_library/`** | **48 máquinas y equipos industriales** separados en 8 bloques (`W1` a `W8`): bobinas y rolado, robots de soldadura, prensas de domos, TPS/flaps/Starlink PEZ, manejo de Raptor y grúas, bancos de prueba, logística (SPMT, Liebherr, elevadores) y equipos Block 3/V3. |
| **`starbase/video_production/`** | Escenas listas para vídeo (`starbase_rollout_gse_video.blend`, `starship_orbit_reentry_video.blend` y librería VFX `starship_vfx_library_v3.blend`). |
| **`starfactory/`** | Animación de 10 s del complejo Starfactory (`Starfactory_SpaceX_animacion_10s.blend`), scripts modulares (`sf_01`–`sf_08`), mural y README propio. |
| **`masseys/`** | Animación de 10 s de Massey's Test Site (`Masseys_SpaceX_animacion_10s.blend`) y scripts de generación (`ms_00`–`ms_06`). |
| **`florida/`** | Escenas completas de Florida: `lc39a_florida.blend`, `roberts_road_florida.blend`, `roberts_road_florida_gigabay_izado.blend` y `puerto_florida_descarga_booster.blend`. |
| **`brownsville/`** | Puerto de Brownsville con la barcaza RORO *YTML* (`escena_puerto_brownsville_b24_ytml.blend` y su versión `_Cinema.blend`). |
| **`starbase/scripts/`** | Scripts de Python usados para generar y exportar los modelos de forma paramétrica. |
| **`textures_pbr/`** | Manifiesto de texturas (`pbr_manifest.json`). Las imágenes PBR y mapas HDRI pesados no se suben para mantener el repositorio ligero. |
| **`addons_y_externos/`** | Incluye únicamente `blender_mcp_addon.py`, copia del addon open-source *MCP for Blender* creado por Siddharth Ahuja (`github.com/ahujasid/blender-mcp`). |

---

## Recomendados para empezar

Si no sabes cuál abrir primero, estos son los más completos e independientes:

1. `starbase/ship_v3_modular.blend` — Starship Block 3 / V3 modular.
2. `starbase/starlink_v3_hero.blend` — Satélite Starlink V3 riggeado.
3. `starbase/pad2_complex_assembly.blend` — Conjunto de lanzamiento de Pad 2.
4. `starbase/megabay_1.blend` y `starbase/megabay_2.blend` — MegaBays de ensamblaje.
5. `florida/lc39a_florida.blend` — Plataforma LC-39A en Florida.
6. `florida/roberts_road_florida_gigabay_izado.blend` — Roberts Road / Gigabay de Florida.
7. `brownsville/escena_puerto_brownsville_b24_ytml_Cinema.blend` — Puerto de Brownsville y barcaza *YTML*.

---

## Notas importantes

- **Solo modelos propios:** este repositorio contiene únicamente los **81 archivos `.blend` 100 % nativos** del proyecto. Las escenas antiguas o derivadas de modelos externos de terceros han quedado fuera intencionadamente para evitar problemas de licencias.
- **Tamaño de algunos `.blend`:** las escenas de `florida/` y `brownsville/` pesan entre **81 y 98 MB** porque llevan geometría y texturas empaquetadas; pueden tardar unos segundos en abrirse en equipos modestos.
- **Uso de scripts:** los scripts `.py` internos están pensados para el entorno de producción del canal (algunos incluyen rutas locales de Windows), así que para explorar los modelos basta con abrir directamente los archivos `.blend` en Blender.

---

¡Gracias por formar parte de la comunidad de **El Próximo Framework en el Espacio**! Si haces algún render, mejora o animación con estos modelos, compártelo y cuéntanoslo en los comentarios del canal.
