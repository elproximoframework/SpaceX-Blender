import argparse
import math
import os
import sys
import time
import bpy
import mathutils


BASE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX"
OUT_ROOT = os.path.join(
    BASE_DIR,
    r"Soporte\SimuladorStarship\data\dossiers\animaciones_sitios_10s",
)

FPS = 30
DURATION_SEC = 10
TOTAL_FRAMES = FPS * DURATION_SEC  # 300 frames (1..300)


def catmull_rom_vec(pts, u):
    """Evaluate a centripetal-like Catmull-Rom spline through 3D points for u in [0, 1]."""
    n = len(pts)
    if n == 1:
        return mathutils.Vector(pts[0])
    u = max(0.0, min(1.0, u))
    scaled = u * (n - 1)
    idx = min(int(math.floor(scaled)), n - 2)
    t = scaled - idx

    p0 = mathutils.Vector(pts[max(0, idx - 1)])
    p1 = mathutils.Vector(pts[idx])
    p2 = mathutils.Vector(pts[idx + 1])
    p3 = mathutils.Vector(pts[min(n - 1, idx + 2)])

    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


def catmull_rom_scalar(vals, u):
    pts = [(v, 0.0, 0.0) for v in vals]
    return catmull_rom_vec(pts, u).x


def gentle_ease(u):
    """Subtle sinusoidal ease-in/out blended with linear (keeps drone cruising smoothly)."""
    u = max(0.0, min(1.0, u))
    sine = 0.5 - 0.5 * math.cos(math.pi * u)
    return 0.55 * u + 0.45 * sine


def setup_pad2_sky(scene):
    """Upgrade flat grey AssemblyWorld on Pad 2 copy to crisp daytime sky matching Starfactory/Massey's."""
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("Pad2_Anim_World")
        scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (400, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (180, 0)
    bg.inputs["Strength"].default_value = 0.28
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.location = (-120, 0)
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = False
    sky.sun_elevation = math.radians(32.0)
    sky.sun_rotation = math.radians(130.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.25
    if hasattr(sky, "aerosol_density"):
        sky.aerosol_density = 1.15
    if hasattr(sky, "ozone_density"):
        sky.ozone_density = 1.4
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Balance sun energy so white concrete & tower have rich contrast and crisp shadows
    for obj in bpy.data.objects:
        if obj.type == "LIGHT" and obj.data.type == "SUN":
            obj.data.energy = 2.6

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -1.05


def fix_starfactory_textures():
    """Repoint moved reference texture so Parking Garage Mars mural renders cleanly."""
    moved_mural = os.path.join(
        BASE_DIR,
        r"Soporte\SimuladorStarship\referencias\referencias_bays_parking\01_parking_garage_mars_mural_full.jpeg",
    )
    for img in bpy.data.images:
        if "01_parking_garage_mars_mural_full" in img.name or "referencias_bays_parking" in img.filepath:
            if os.path.exists(moved_mural):
                img.filepath = moved_mural
                try:
                    img.reload()
                except Exception:
                    pass


SITES = {
    "pad2": {
        "src_blend": os.path.join(
            BASE_DIR,
            r"Soporte\SimuladorStarship\Blender\starbase\pad2_complex_assembly.blend",
        ),
        "out_blend": os.path.join(
            BASE_DIR,
            r"Soporte\SimuladorStarship\Blender\starbase\pad2_animacion_10s.blend",
        ),
        "frames_dir": os.path.join(OUT_ROOT, "frames_pad2"),
        "preview_dir": os.path.join(OUT_ROOT, "previews_pad2"),
        # Smooth SE -> E -> NE aerial ascending reveal of Pad 2 Tower (full 147m height), Chopsticks, OLM Trench, Tank Farm & Starhopper
        "cam_pts": [
            (175.0, -185.0, 58.0),
            (225.0, -55.0, 108.0),
            (235.0, 115.0, 152.0),
            (185.0, 285.0, 182.0),
        ],
        "tgt_pts": [
            (-8.0, 12.0, 68.0),
            (-15.0, 35.0, 62.0),
            (-35.0, 95.0, 48.0),
            (-45.0, 125.0, 42.0),
        ],
        "lens_pts": [26.0, 26.0, 26.0, 26.0],
        "clip_end": 5000.0,
        "post_load": "pad2",
    },
    "starfactory": {
        "src_blend": os.path.join(
            BASE_DIR,
            r"Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX_autosave_20261119.blend",
        ),
        "out_blend": os.path.join(
            BASE_DIR,
            r"Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX_animacion_10s.blend",
        ),
        "frames_dir": os.path.join(OUT_ROOT, "frames_starfactory"),
        "preview_dir": os.path.join(OUT_ROOT, "previews_starfactory"),
        # Sweeping drone pass along Highway 4: SpaceX Offices -> Starfactory -> Gigabay & Mega Bays -> Full Complex + SPMTs
        "cam_pts": [
            (255.0, -165.0, 34.0),
            (128.0, -268.0, 78.0),
            (-55.0, -330.0, 130.0),
            (-248.0, -285.0, 158.0),
        ],
        "tgt_pts": [
            (82.0, -34.0, 18.0),
            (-22.0, -12.0, 34.0),
            (-118.0, 4.0, 48.0),
            (-125.0, 18.0, 46.0),
        ],
        "lens_pts": [29.0, 27.0, 27.0, 27.0],
        "clip_end": 5000.0,
        "post_load": "starfactory",
    },
    "masseys": {
        "src_blend": os.path.join(
            BASE_DIR,
            r"blender_masseys\Masseys_SpaceX.blend",
        ),
        "out_blend": os.path.join(
            BASE_DIR,
            r"blender_masseys\Masseys_SpaceX_animacion_10s.blend",
        ),
        "frames_dir": os.path.join(OUT_ROOT, "frames_masseys"),
        "preview_dir": os.path.join(OUT_ROOT, "previews_masseys"),
        # Smooth Rio Grande peninsula sweep: Super/Can Crusher & LOX Tank Farm -> Cryo Stands -> Static Fire Tower & Trench
        "cam_pts": [
            (142.0, 162.0, 62.0),
            (182.0, 42.0, 84.0),
            (136.0, -110.0, 98.0),
            (46.0, -242.0, 114.0),
        ],
        "tgt_pts": [
            (26.0, 52.0, 12.0),
            (12.0, -22.0, 10.0),
            (-38.0, -110.0, 16.0),
            (-48.0, -126.0, 15.0),
        ],
        "lens_pts": [32.0, 32.0, 31.0, 30.0],
        "clip_end": 20000.0,
        "post_load": "masseys",
    },
}


def build_camera_rig(scene, cfg):
    # Remove any previous animation camera/target if re-running
    for name in ("CAM_Anim_10s", "TGT_Anim_10s"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)

    tgt = bpy.data.objects.new("TGT_Anim_10s", None)
    tgt.empty_display_type = "SPHERE"
    tgt.empty_display_size = 4.0
    scene.collection.objects.link(tgt)

    cam_data = bpy.data.cameras.new("CAM_Anim_10s")
    cam_data.clip_start = 0.5
    cam_data.clip_end = cfg["clip_end"]
    cam_data.sensor_width = 36.0
    cam = bpy.data.objects.new("CAM_Anim_10s", cam_data)
    scene.collection.objects.link(cam)

    track = cam.constraints.new(type="TRACK_TO")
    track.target = tgt
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    scene.camera = cam
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.fps = FPS
    scene.render.fps_base = 1.0

    # Bake smooth Catmull-Rom positions every frame for 100% deterministic, zero-wobble motion
    for f in range(1, TOTAL_FRAMES + 1):
        u_raw = (f - 1) / float(TOTAL_FRAMES - 1)
        u = gentle_ease(u_raw)
        c_pos = catmull_rom_vec(cfg["cam_pts"], u)
        t_pos = catmull_rom_vec(cfg["tgt_pts"], u)
        lens = catmull_rom_scalar(cfg["lens_pts"], u)

        cam.location = c_pos
        cam.keyframe_insert(data_path="location", frame=f)

        tgt.location = t_pos
        tgt.keyframe_insert(data_path="location", frame=f)

        cam_data.lens = lens
        cam_data.keyframe_insert(data_path="lens", frame=f)

    # Set linear interpolation between per-frame samples (already analytically eased)
    for id_obj in (cam, tgt, cam_data):
        if id_obj.animation_data and id_obj.animation_data.action:
            action = id_obj.animation_data.action
            for layer in getattr(action, "layers", []):
                for strip in getattr(layer, "strips", []):
                    for bag in getattr(strip, "channelbags", []):
                        for fc in bag.fcurves:
                            for kp in fc.keyframe_points:
                                kp.interpolation = "LINEAR"

    scene.frame_set(1)
    return cam, tgt


def configure_eevee(scene, width, height, samples=16):
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15
    scene.eevee.taa_render_samples = samples
    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = False
    if hasattr(scene.eevee, "use_shadow_jitter_viewport"):
        scene.eevee.use_shadow_jitter_viewport = False


def process_site(site_key, preview_only=False, render_frames=False, start_frame=1, end_frame=TOTAL_FRAMES):
    cfg = SITES[site_key]
    print(f"\n==================== SITE: {site_key.upper()} ====================", flush=True)
    bpy.ops.wm.open_mainfile(filepath=cfg["src_blend"])
    scene = bpy.context.scene

    if cfg["post_load"] == "pad2":
        setup_pad2_sky(scene)
    elif cfg["post_load"] == "starfactory":
        fix_starfactory_textures()

    build_camera_rig(scene, cfg)
    configure_eevee(scene, 1920, 1080, samples=16)

    # Save standalone animated .blend copy (never overwrites original)
    os.makedirs(os.path.dirname(cfg["out_blend"]), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=cfg["out_blend"])
    print(f"Saved animated blend: {cfg['out_blend']}", flush=True)

    if preview_only:
        os.makedirs(cfg["preview_dir"], exist_ok=True)
        configure_eevee(scene, 1280, 720, samples=16)
        for f in (1, 100, 200, 300):
            t0 = time.time()
            scene.frame_set(f)
            out_png = os.path.join(cfg["preview_dir"], f"{site_key}_f{f:03d}.png")
            scene.render.filepath = out_png
            bpy.ops.render.render(write_still=True)
            print(f"  Preview {site_key} f{f:03d} -> {out_png} ({time.time()-t0:.2f}s)", flush=True)

    if render_frames:
        os.makedirs(cfg["frames_dir"], exist_ok=True)
        configure_eevee(scene, 1920, 1080, samples=16)
        t_start = time.time()
        f0 = max(1, start_frame)
        f1 = min(TOTAL_FRAMES, end_frame)
        for f in range(f0, f1 + 1):
            scene.frame_set(f)
            out_png = os.path.join(cfg["frames_dir"], f"frame_{f:04d}.png")
            scene.render.filepath = out_png
            bpy.ops.render.render(write_still=True)
            if f == f0 or f % 30 == 0 or f == f1:
                elapsed = time.time() - t_start
                done = f - f0 + 1
                rate = elapsed / done
                rem = rate * (f1 - f)
                print(
                    f"  [{site_key}] frame {f:03d}/{f1:03d} | {rate:.2f}s/f | elapsed {elapsed:.1f}s | eta {rem:.1f}s",
                    flush=True,
                )


def main():
    argv = sys.argv
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", choices=["pad2", "starfactory", "masseys", "all"], default="all")
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--render-frames", action="store_true")
    parser.add_argument("--start-frame", type=int, default=1)
    parser.add_argument("--end-frame", type=int, default=TOTAL_FRAMES)
    args = parser.parse_args(args_list)

    targets = ["pad2", "starfactory", "masseys"] if args.site == "all" else [args.site]
    for s in targets:
        process_site(
            s,
            preview_only=args.preview_only,
            render_frames=args.render_frames,
            start_frame=args.start_frame,
            end_frame=args.end_frame,
        )


if __name__ == "__main__":
    main()
