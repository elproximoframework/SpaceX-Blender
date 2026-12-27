#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
download_pbr_and_foliage.py
===========================
1. Descarga sets de texturas PBR 2K (CC0) de PolyHaven + cielo HDRI 2K Pure Sky.
2. Genera atlas botanicos HD (1024x1024 RGBA + Normal + Roughness) para vegetacion
   subtropical realista de Florida y Texas:
     - foliage_pine_branch.png     (Pinus elliottii / Slash Pine)
     - foliage_oak_scrub.png       (Live Oak / Coastal Scrub)
     - foliage_sabal_frond.png     (Palmera Sabal palmetto pinnada)
     - foliage_marsh_grass.png     (Juncos, pasto costero y Saw Palmetto)
"""

import json
import math
import os
import random
import urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TEX_ROOT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\textures_pbr"
os.makedirs(TEX_ROOT, exist_ok=True)

HEADERS = {"User-Agent": "AntigravityStarbasePhotoreal/1.0"}

POLYHAVEN_TEXTURES = {
    "asphalt_aerial": "aerial_asphalt_01",
    "concrete_worn": "concrete_floor_worn_001",
    "concrete_clean": "concrete_floor_02",
    "gravel_trail": "rocky_trail_02",
    "coast_sand": "coast_sand_rocks_02",
    "beach_sand": "aerial_beach_01",
    "grass_ground": "leafy_grass",
    "pine_bark": "pine_bark",
    "metal_corrugated": "box_profile_metal_sheet",
    "metal_shutter": "painted_metal_shutter",
    "metal_plate": "metal_plate",
    "metal_rust": "rusty_metal_02",
}

POLYHAVEN_HDRIS = {
    "sky_florida_partly_cloudy": "kloofendal_48d_partly_cloudy_puresky",
    "sky_texas_clear": "kloofendal_43d_clear_puresky",
}


def fetch_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def download_file(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 4096:
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    with open(dst, "wb") as f:
        f.write(data)
    return True


def download_polyhaven_textures():
    manifest = {"textures": {}, "hdris": {}}
    for key, asset_id in POLYHAVEN_TEXTURES.items():
        print(f"[PBR] Fetching {key} ({asset_id})...", flush=True)
        files = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
        out_dir = os.path.join(TEX_ROOT, key)
        os.makedirs(out_dir, exist_ok=True)
        entry = {}
        for map_key, candidates in [
            ("diffuse", ["Diffuse"]),
            ("rough", ["Rough", "arm"]),
            ("nor_gl", ["nor_gl"]),
            ("ao", ["AO"]),
        ]:
            for cand in candidates:
                if cand not in files:
                    continue
                res_dict = files[cand]
                res = "2k" if "2k" in res_dict else ("1k" if "1k" in res_dict else next(iter(res_dict.keys())))
                fmt_dict = res_dict[res]
                fmt = "jpg" if "jpg" in fmt_dict else ("png" if "png" in fmt_dict else next(iter(fmt_dict.keys())))
                url = fmt_dict[fmt]["url"]
                dst = os.path.join(out_dir, f"{key}_{map_key}.{fmt}")
                downloaded = download_file(url, dst)
                entry[map_key] = dst
                print(f"    {'DL' if downloaded else 'OK'} {map_key} ({res}.{fmt}) -> {os.path.basename(dst)}", flush=True)
                break
        manifest["textures"][key] = entry

    for key, asset_id in POLYHAVEN_HDRIS.items():
        print(f"[HDRI] Fetching {key} ({asset_id})...", flush=True)
        files = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
        hdri_dict = files.get("hdri", {})
        res = "2k" if "2k" in hdri_dict else "1k"
        fmt = "exr" if "exr" in hdri_dict[res] else "hdr"
        url = hdri_dict[res][fmt]["url"]
        dst = os.path.join(TEX_ROOT, "hdri", f"{key}.{fmt}")
        downloaded = download_file(url, dst)
        manifest["hdris"][key] = dst
        print(f"    {'DL' if downloaded else 'OK'} {res}.{fmt} -> {os.path.basename(dst)}", flush=True)

    return manifest


def height_to_normal(height_arr, strength=2.2):
    """Convierte mapa de altura [0..1] a Normal Map OpenGL RGB uint8."""
    gy, gx = np.gradient(height_arr.astype(np.float32))
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(nx)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    r = np.clip((nx / norm * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    g = np.clip((ny / norm * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    b = np.clip((nz / norm * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(np.stack([r, g, b], axis=-1), mode="RGB")


def save_foliage_pair(name, rgba_img, height_img):
    fol_dir = os.path.join(TEX_ROOT, "foliage")
    os.makedirs(fol_dir, exist_ok=True)
    c_path = os.path.join(fol_dir, f"{name}.png")
    n_path = os.path.join(fol_dir, f"{name}_nor.png")
    rgba_img.save(c_path, "PNG")
    h_arr = np.asarray(height_img.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    n_img = height_to_normal(h_arr, strength=3.0)
    n_img.save(n_path, "PNG")
    print(f"[FOLIAGE] Generated {os.path.basename(c_path)} + normal", flush=True)
    return {"diffuse": c_path, "nor_gl": n_path}


def gen_pine_branch(size=1024):
    """Rama de Slash Pine (Pinus elliottii) con cientos de aciculas naturales."""
    rng = random.Random(101)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    h_img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    dh = ImageDraw.Draw(h_img)

    # Tallo central + 4 ramas laterales
    stems = [
        ((size * 0.50, size * 0.96), (size * 0.50, size * 0.14), 11),
        ((size * 0.50, size * 0.72), (size * 0.22, size * 0.42), 7),
        ((size * 0.50, size * 0.68), (size * 0.78, size * 0.38), 7),
        ((size * 0.50, size * 0.45), (size * 0.28, size * 0.20), 6),
        ((size * 0.50, size * 0.42), (size * 0.73, size * 0.18), 6),
    ]
    for p0, p1, w in stems:
        d.line([p0, p1], fill=(78, 56, 38, 255), width=w)
        dh.line([p0, p1], fill=190, width=w)

    # Fasciculos de aciculas finas a lo largo de cada rama
    for p0, p1, _ in stems:
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        base_ang = math.atan2(dy, dx)
        n_clusters = 34
        for i in range(4, n_clusters):
            t = i / n_clusters
            cx = p0[0] + dx * t + rng.uniform(-6, 6)
            cy = p0[1] + dy * t + rng.uniform(-6, 6)
            for _ in range(18):
                spread = rng.uniform(-1.25, 1.25)
                ang = base_ang + spread
                length = rng.uniform(55, 128) * (1.15 - 0.38 * t)
                ex = cx + math.cos(ang) * length
                ey = cy + math.sin(ang) * length
                shade = rng.uniform(0.72, 1.24)
                r = int(min(255, max(0, 38 * shade + rng.uniform(-5, 8))))
                g = int(min(255, max(0, 74 * shade + rng.uniform(-6, 10))))
                b = int(min(255, max(0, 30 * shade + rng.uniform(-4, 5))))
                w_n = rng.choice([2, 3, 3, 4])
                d.line([(cx, cy), (ex, ey)], fill=(r, g, b, 255), width=w_n)
                dh.line([(cx, cy), (ex, ey)], fill=int(130 + 95 * rng.random()), width=w_n)

    return save_foliage_pair("foliage_pine_branch", img, h_img)


def gen_oak_scrub(size=1024):
    """Rama de roble/matorral costero de Florida con hojas ovaladas y transparencia real."""
    rng = random.Random(202)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    h_img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    dh = ImageDraw.Draw(h_img)

    # Ramillas finas
    twigs = [
        ((size * 0.50, size * 0.94), (size * 0.48, size * 0.16), 9),
        ((size * 0.49, size * 0.72), (size * 0.18, size * 0.48), 6),
        ((size * 0.49, size * 0.66), (size * 0.82, size * 0.42), 6),
        ((size * 0.48, size * 0.48), (size * 0.24, size * 0.24), 5),
        ((size * 0.48, size * 0.44), (size * 0.76, size * 0.22), 5),
    ]
    for p0, p1, w in twigs:
        d.line([p0, p1], fill=(82, 66, 46, 255), width=w)
        dh.line([p0, p1], fill=150, width=w)

    def draw_leaf(cx, cy, ang, L, W, col, hval):
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for k in range(12):
            u = k / 12.0 * math.tau
            lx = (math.cos(u) * 0.5 + 0.5) * L
            ly = math.sin(u) * W * (0.85 + 0.25 * math.sin(u * 0.5))
            pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        d.polygon(pts, fill=col)
        dh.polygon(pts, fill=hval)
        # Nervio central sutil
        d.line([(cx, cy), (cx + L * 0.85 * ca, cy + L * 0.85 * sa)],
               fill=(min(255, col[0] + 18), min(255, col[1] + 22), min(255, col[2] + 10), 255), width=2)

    for p0, p1, _ in twigs:
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        base_ang = math.atan2(dy, dx)
        for i in range(3, 28):
            t = i / 28.0
            cx = p0[0] + dx * t + rng.uniform(-24, 24)
            cy = p0[1] + dy * t + rng.uniform(-24, 24)
            for _ in range(5):
                ang = base_ang + rng.uniform(-1.45, 1.45)
                L = rng.uniform(54, 108)
                W = L * rng.uniform(0.24, 0.36)
                shade = rng.uniform(0.68, 1.28)
                warm = rng.uniform(0.0, 1.0)
                r = int(min(255, (52 + 26 * warm) * shade))
                g = int(min(255, (86 + 18 * warm) * shade))
                b = int(min(255, (34 + 6 * warm) * shade))
                draw_leaf(cx + rng.uniform(-16, 16), cy + rng.uniform(-16, 16),
                          ang, L, W, (r, g, b, 255), int(120 + 115 * rng.random()))

    return save_foliage_pair("foliage_oak_scrub", img, h_img)


def gen_sabal_frond(size=1024):
    """Fronda pinnada/palmeada realista de Palmera Sabal de Florida."""
    rng = random.Random(303)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    h_img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    dh = ImageDraw.Draw(h_img)

    # Raquis central desde abajo (y=0.98) hasta la punta (y=0.06)
    x0 = size * 0.50
    d.line([(x0, size * 0.98), (x0, size * 0.10)], fill=(96, 114, 52, 255), width=14)
    dh.line([(x0, size * 0.98), (x0, size * 0.10)], fill=235, width=14)

    # 44 pares de foliolos largos, estrechos y ligeramente arqueados
    n_pairs = 44
    for i in range(n_pairs):
        t = i / (n_pairs - 1)  # 0=base, 1=punta
        y = size * (0.90 - t * 0.80)
        # Perfil eliptico de la fronda
        env = math.sin(math.pow(max(0.05, t), 0.75) * math.pi * 0.92)
        flen = size * (0.14 + 0.34 * env) * rng.uniform(0.92, 1.06)
        for side in (-1, 1):
            ang = -math.pi * 0.5 + side * (1.25 - 0.72 * t + rng.uniform(-0.06, 0.06))
            ca, sa = math.cos(ang), math.sin(ang)
            mid_x = x0 + ca * flen * 0.55
            mid_y = y + sa * flen * 0.55 - flen * 0.06
            tip_x = x0 + ca * flen
            tip_y = y + sa * flen + flen * 0.08 * (1.0 - 0.5 * t)
            # Ancho del foliolo en base y medio
            nx, ny = -sa, ca
            w0 = 6.5 * (1.0 - 0.35 * t)
            poly = [
                (x0 + nx * w0 * 0.5, y + ny * w0 * 0.5),
                (mid_x + nx * w0, mid_y + ny * w0),
                (tip_x, tip_y),
                (mid_x - nx * w0, mid_y - ny * w0),
                (x0 - nx * w0 * 0.5, y - ny * w0 * 0.5),
            ]
            shade = rng.uniform(0.78, 1.18)
            dry = 1.0 if rng.random() < 0.08 else 0.0
            r = int(min(255, (56 + 68 * dry) * shade))
            g = int(min(255, (96 + 22 * dry) * shade))
            b = int(min(255, (38 + 10 * dry) * shade))
            d.polygon(poly, fill=(r, g, b, 255))
            dh.polygon(poly, fill=int(150 + 80 * shade * 0.5))

    return save_foliage_pair("foliage_sabal_frond", img, h_img)


def gen_marsh_grass(size=1024):
    """Mata densa de juncos y hierba costera de Merritt Island / canales."""
    rng = random.Random(404)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    h_img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    dh = ImageDraw.Draw(h_img)

    for _ in range(180):
        bx = size * rng.uniform(0.10, 0.90)
        by = size * 0.99
        h = size * rng.uniform(0.32, 0.92)
        bend = rng.uniform(-0.32, 0.32) * h
        mx = bx + bend * 0.40
        my = by - h * 0.55
        tx = bx + bend
        ty = by - h
        w0 = rng.uniform(6, 13)
        poly = [
            (bx - w0 * 0.5, by),
            (mx - w0 * 0.35, my),
            (tx, ty),
            (mx + w0 * 0.35, my),
            (bx + w0 * 0.5, by),
        ]
        dry = rng.random()
        if dry < 0.28:
            col = (int(rng.uniform(115, 148)), int(rng.uniform(106, 132)), int(rng.uniform(58, 76)), 255)
        else:
            s = rng.uniform(0.70, 1.20)
            col = (int(58 * s), int(84 * s), int(38 * s), 255)
        d.polygon(poly, fill=col)
        dh.polygon(poly, fill=int(130 + 105 * rng.random()))

    return save_foliage_pair("foliage_marsh_grass", img, h_img)


def main():
    manifest = download_polyhaven_textures()
    manifest["foliage"] = {
        "pine_branch": gen_pine_branch(),
        "oak_scrub": gen_oak_scrub(),
        "sabal_frond": gen_sabal_frond(),
        "marsh_grass": gen_marsh_grass(),
    }
    mpath = os.path.join(TEX_ROOT, "pbr_manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"[DONE] Manifest saved to {mpath}")


if __name__ == "__main__":
    main()
