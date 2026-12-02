"""Run in Blender 4.2+: blender -b prepared.blend --disable-autoexec --python-exit-code 1 --python render-blender-pair.py -- output asset-id split.
Use a trusted, manually prepared scene with camera, lights and packed textures.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import bpy

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("asset_id")
    parser.add_argument("split", choices=("train", "validation", "test"))
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--license", required=True, choices=("CC0-1.0", "CC-BY-4.0", "CC-BY-3.0"))
    parser.add_argument("--credit", required=True)
    parser.add_argument("--frame", type=int, default=1)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=400)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--appearance-teacher", action="store_true", help="Controlled area-light softness ablation")
    parser.add_argument("--skin-ablation", action="store_true", help="Additionally disable input skin subsurface; experimental")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.skin_ablation and not args.appearance_teacher:
        parser.error("--skin-ablation requires --appearance-teacher")
    if not (64 <= args.width <= 1920 and 64 <= args.height <= 1080 and 32 <= args.samples <= 1024):
        parser.error("invalid size or sample count")
    if not args.asset_id.strip() or not args.credit.strip() or not args.source_url.startswith("https://"):
        parser.error("asset provenance required")
    if not bpy.data.filepath:
        raise RuntimeError("Save the prepared scene first")
    source = Path(bpy.data.filepath)
    scene = bpy.context.scene
    if not scene.camera or not any(o.type == "LIGHT" for o in scene.objects):
        raise RuntimeError("Prepared camera and lighting required")
    if not any(o.type == "MESH" for o in scene.objects):
        raise RuntimeError("Prepared mesh required")
    missing = [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file]
    if missing:
        raise RuntimeError("Pack external textures first: " + ", ".join(missing))
    args.output.mkdir(parents=True, exist_ok=False)
    scene.frame_set(args.frame)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.use_border = False
    scene.render.use_multiview = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    scene.render.image_settings.color_depth = "32"
    scene.render.image_settings.exr_codec = "ZIP"
    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.seed = 137
    scene.cycles.use_animated_seed = False
    for layer in scene.view_layers:
        layer.use_pass_z = True
        layer.use_pass_normal = True
        layer.use_pass_diffuse_color = True
        layer.use_pass_object_index = True
    # Deliberately keep camera, geometry, material and lights identical.
    # Only transport depth changes; this is an indirect-light teacher, not a game renderer.
    profiles = {
        "both": dict(max_bounces=2, diffuse_bounces=0, glossy_bounces=1, transmission_bounces=1, transparent_max_bounces=8),
        "transport": dict(max_bounces=2, diffuse_bounces=0, glossy_bounces=1, transmission_bounces=1, transparent_max_bounces=8),
        "softness": dict(max_bounces=12, diffuse_bounces=6, glossy_bounces=6, transmission_bounces=8, transparent_max_bounces=8),
        "medium": dict(max_bounces=6, diffuse_bounces=2, glossy_bounces=3, transmission_bounces=4, transparent_max_bounces=8),
        "target": dict(max_bounces=12, diffuse_bounces=6, glossy_bounces=6, transmission_bounces=8, transparent_max_bounces=8),
    }
    # Optional appearance teacher: fixed geometry/albedo/light position and power,
    # but vary source radius and skin subsurface transport explicitly.
    # This is a controlled appearance ablation, NOT a DLSS 5 teacher.
    area_sizes = [(o.data, o.data.size, o.data.size_y) for o in scene.objects if o.type == "LIGHT" and o.data.type == "AREA"]
    skin_nodes = []
    for mat in bpy.data.materials:
        if mat.name == "Scan skin proxy" and mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    socket = node.inputs.get("Subsurface Weight")
                    if socket and not socket.is_linked:
                        skin_nodes.append((socket, socket.default_value))
    if args.appearance_teacher and not area_sizes:
        raise RuntimeError("Appearance mode requires area lights")
    if args.skin_ablation and not skin_nodes:
        raise RuntimeError("Skin ablation requires an explicit Scan skin proxy material")
    appearance = {}
    files = {}
    for name, profile in profiles.items():
        if args.appearance_teacher:
            factor = {"both":.08,"transport":1.0,"softness":.08,"medium":.55,"target":1.0}[name]
            for light, size, size_y in area_sizes:
                light.size = max(0.01, size * factor)
                light.size_y = max(0.01, size_y * factor)
            for socket, original in skin_nodes:
                socket.default_value = 0.0 if args.skin_ablation and name == "low" else original
            appearance[name] = {"area_size_factor": factor, "subsurface_weights": [s.default_value for s, _ in skin_nodes]}
        for key, value in profile.items():
            setattr(scene.cycles, key, value)
        path = args.output / (name + ".exr")
        scene.render.filepath = str(path.resolve())
        bpy.ops.render.render(write_still=True)
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError("Render missing: " + str(path))
        files[name] = {"file": path.name, "sha256": digest(path), "bytes": path.stat().st_size}
    manifest = {
        "schema": 3, "asset_id": args.asset_id, "split": args.split,
        "source_url": args.source_url, "license": args.license, "credit": args.credit,
        "scene_sha256": digest(source), "frame": args.frame, "width": args.width, "height": args.height,
        "blender": bpy.app.version_string, "encoding": "scene-linear multilayer EXR",
        "samples": args.samples, "profiles": profiles, "files": files,
        "quality_ladder": ["both","transport","softness","medium","target"], "appearance_teacher": args.appearance_teacher, "skin_ablation": args.skin_ablation, "appearance_profiles": appearance,
        "geometry_passes_requested": ["Depth", "Normal", "DiffCol", "IndexOB"],
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("Pair complete:", args.output)

if __name__ == "__main__":
    main()
