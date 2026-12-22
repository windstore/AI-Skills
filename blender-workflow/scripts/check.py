"""Run inside a fresh background Blender process. See ../SKILL.md."""
from array import array
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import struct
import sys
import tempfile
import time

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import sequence

from workflow import gpu_memory, memory, parse, peak_rss, preflight, read, resident_bytes


def hardware(gpu_backend=None):
    ram, available = memory()
    shared = sys.platform == "darwin" and platform.machine() == "arm64"
    cpu = read("sysctl", "-n", "machdep.cpu.brand_string") if sys.platform == "darwin" else platform.processor()
    result = dict(os=platform.system(), cpu=cpu, threads=os.cpu_count(),
                  ram_bytes=ram, available_estimate_bytes=available,
                  unified_memory=True if shared else None, blender=bpy.app.version_string)
    cycles = bpy.context.preferences.addons.get("cycles")
    if cycles:
        prefs = cycles.preferences
        if gpu_backend:
            valid = {item.identifier for item in prefs.bl_rna.properties["compute_device_type"].enum_items}
            if gpu_backend not in valid:
                raise RuntimeError(f"Unsupported Cycles GPU backend on this build: {gpu_backend}")
            prefs.compute_device_type = gpu_backend
            prefs.refresh_devices()
            for device in prefs.devices:
                device.use = device.type == gpu_backend
        else:
            prefs.refresh_devices()
        result.update(backend=prefs.compute_device_type,
                      devices=[(d.name, d.type, d.use) for d in prefs.devices])
    result["gpu_used_total_mib"] = gpu_memory()
    result["suggested_ram_bytes"] = int(available * 0.8) if available else None
    return result


def project_size(root, exclude):
    if not root.is_dir():
        raise ValueError("Missing project directory")
    total, seen = 0, set()
    def fail(exc):
        raise exc
    for parent, dirs, files in os.walk(root, onerror=fail):
        dirs[:] = [d for d in dirs if d != ".git" and Path(parent, d) != exclude]
        for file in files:
            path = Path(parent, file)
            if path.is_symlink() or not path.is_file():
                continue
            info = path.stat()
            key = (info.st_dev, info.st_ino)
            if key not in seen:
                total += info.st_size
                seen.add(key)
    return total


def evaluated_metrics():
    graph = bpy.context.evaluated_depsgraph_get()
    instances = faces = 0
    for item in graph.object_instances:
        instances += int(item.is_instance)
        if item.object.type == "MESH":
            faces += len(item.object.data.polygons)
    return dict(evaluated_instances=instances, evaluated_faces=faces)


def duplicate_candidates(meshes):
    # Avoid copying unique geometry. Fingerprints exclude attributes and materials.
    groups = defaultdict(list)
    for m in meshes:
        groups[len(m.vertices), len(m.edges), len(m.loops), len(m.polygons)].append(m)
    hashes = defaultdict(list)
    skipped = []
    for sizes, group in groups.items():
        if len(group) == 1:
            continue
        if max(sizes) > 1_000_000:
            skipped.extend(m.name_full for m in group)
            continue
        for m in group:
            digest = hashlib.sha256()
            for data, key, kind, width in (
                (m.vertices, "co", "f", 3), (m.edges, "vertices", "i", 2),
                (m.loops, "vertex_index", "i", 1), (m.polygons, "loop_total", "i", 1)
            ):
                buf = array(kind, [0]) * (len(data) * width)
                data.foreach_get(key, buf)
                digest.update(buf)
            hashes[sizes, digest.digest()].append(m.name_full)
    return [names for names in hashes.values() if len(names) > 1], skipped


def image_size(img):
    if img.has_data:
        return list(img.size)
    if img.source != "FILE" or img.packed_file:
        return None
    # Limit reads to headers. Do not force Blender to decode unloaded images.
    try:
        with open(bpy.path.abspath(img.filepath, library=img.library), "rb") as file:
            header = file.read(24)
            if header.startswith(b"\x89PNG\r\n\x1a\n") and len(header) == 24:
                return list(struct.unpack(">II", header[16:]))
            if header.startswith(b"\xff\xd8"):
                file.seek(2)
                while file.tell() < 2**20:
                    prefix, tag, length = struct.unpack(">BBH", file.read(4))
                    if prefix != 255 or length < 2 or tag in (0xDA, 0xD9):
                        break
                    if tag in (0xC0, 0xC1, 0xC2):
                        height, width = struct.unpack(">xHH", file.read(5))
                        return [width, height]
                    file.seek(length - 2, 1)
    except (OSError, struct.error):
        pass
    return None


def scene_dependencies(scene):
    """Walk the ID references from this scene, excluding unrelated retained assets."""
    links = defaultdict(set)
    for data, users in bpy.data.user_map().items():
        for user in users:
            links[user].add(data)
    active, todo = set(), [scene, scene.world, *scene.objects]
    while todo:
        item = todo.pop()
        if item is None or item in active:
            continue
        active.add(item)
        todo.extend(links.get(item, ()))
        if item.library:
            todo.append(item.library)
    return active


def texture_paths(image, path):
    if image.source == "TILED":
        if "<UDIM>" not in path.name and "<UVTILE>" not in path.name:
            return []
        result = []
        for tile in image.tiles:
            v, u = divmod(tile.number - 1001, 10)
            name = path.name.replace("<UDIM>", str(tile.number)).replace("<UVTILE>", f"u{u+1}_v{v+1}")
            result.append(path.with_name(name))
        return result
    if image.source == "SEQUENCE":
        match = re.fullmatch(r"(.*?)(\d+)(\.[^.]+)", path.name)
        if not match or not path.parent.is_dir():
            return []
        prefix, number, suffix = match.groups()
        pattern = re.compile(re.escape(prefix) + r"(\d{" + str(len(number)) + r",})" + re.escape(suffix))
        # Include the entire detected sequence. Never assume one scene frame = one source frame.
        siblings = [f for f in path.parent.iterdir() if pattern.fullmatch(f.name)]
        return sorted(set([path, *siblings]))
    return [path]


def resources(scene):
    active = scene_dependencies(scene)
    missing, unused, unknown, external = set(), set(), set(), set()
    textures, unchecked = {}, []
    durations = defaultdict(int)
    for owner in active:
        tree = owner if isinstance(owner, bpy.types.NodeTree) else getattr(owner, "node_tree", None)
        if tree:
            for node in tree.nodes:
                image = getattr(node, "image", None)
                user = getattr(node, "image_user", None)
                if image and user and image.source == "SEQUENCE":
                    durations[image] = max(durations[image], user.frame_duration)
    for item in [*bpy.data.libraries, *bpy.data.images, *bpy.data.sounds,
                 *bpy.data.movieclips, *bpy.data.fonts, *bpy.data.cache_files, *bpy.data.volumes]:
        path = item.filepath
        if not path or path == "<builtin>":
            continue
        image = isinstance(item, bpy.types.Image)
        if image and item.source not in {"FILE", "MOVIE", "TILED", "SEQUENCE"}:
            continue
        if getattr(item, "packed_file", None):
            if image and item.source in {"TILED", "SEQUENCE"} and item in active:
                unknown.add(item.name_full)
            continue
        absolute = Path(bpy.path.abspath(path, library=item.library))
        if item not in active:
            if not absolute.is_file() and "<UDIM>" not in path and "<UVTILE>" not in path:
                unused.add(str(absolute))
            continue
        paths = texture_paths(item, absolute) if image else [absolute]
        if (not paths or len(paths) < durations.get(item, 0) or getattr(item, "is_sequence", False)
                or (not image and getattr(item, "source", "") == "SEQUENCE")):
            unknown.add(item.name_full)
        for file in paths:
            external.add(str(file.resolve()))
            if not file.is_file():
                missing.add(str(file))
    for img in bpy.data.images:
        if img not in active:
            continue
        size = image_size(img)
        if size:
            textures[img.name_full] = size
        elif img.source in {"FILE", "MOVIE", "TILED", "SEQUENCE"}:
            unchecked.append(img.name_full)
    return dict(external_files=sorted(external), missing_files=sorted(missing),
                unused_missing=sorted(unused), unresolved=sorted(unknown),
                image_sizes=textures, check_images=unchecked)


def inspect_scene():
    scene = bpy.context.scene
    objects = scene.objects
    meshes = {o.data for o in objects if o.type == "MESH"}
    copies, skipped = duplicate_candidates(meshes)
    costly, unbaked, review = [], [], []
    details, faces, particles, curves = {}, {}, 0, 0
    disabled = []
    for obj in objects:
        if obj.type == "MESH":
            faces[obj.name_full] = len(obj.data.polygons)
        if obj.type == "CURVES":
            curves += len(obj.data.points)
        for mod in obj.modifiers:
            label = f"{obj.name_full}/{mod.name} ({mod.type})"
            if not mod.show_render:
                disabled.append(label)
                continue
            if mod.type in {"SUBSURF", "MULTIRES", "ARRAY", "BOOLEAN", "REMESH",
                            "NODES", "CLOTH", "FLUID", "DYNAMIC_PAINT", "PARTICLE_SYSTEM"}:
                costly.append(label)
                details[label] = {k: getattr(mod, k) for k in
                                  ("show_render", "show_viewport", "levels", "render_levels", "count")
                                  if hasattr(mod, k)}
            cache = getattr(mod, "point_cache", None)
            if cache and not cache.is_baked:
                unbaked.append(label)
            if cache and cache.is_baked and (cache.use_disk_cache or cache.use_external):
                review.append(label)
            if mod.type == "FLUID" and mod.domain_settings:
                domain = mod.domain_settings
                details[label]["resolution"] = domain.resolution_max
                if getattr(domain, "has_cache_baked_data", None) is False:
                    unbaked.append(label)
            if mod.type in {"FLUID", "DYNAMIC_PAINT"} or (mod.type == "NODES" and getattr(mod, "bakes", ())):
                review.append(label)
        for ps in obj.particle_systems:
            if any(getattr(m, "particle_system", None) == ps and not m.show_render for m in obj.modifiers):
                continue
            particles += ps.settings.count
            if ps.settings.type != "HAIR":
                cache = ps.point_cache
            elif getattr(ps, "use_hair_dynamics", False) and getattr(ps, "cloth", None):
                cache = ps.cloth.point_cache
            else:
                cache = None
            if cache:
                if not cache.is_baked:
                    unbaked.append(f"{obj.name_full}/{ps.name}")
                elif cache.use_disk_cache or cache.use_external:
                    review.append(f"{obj.name_full}/{ps.name}")
    world = scene.rigidbody_world
    if world and world.enabled:
        if not world.point_cache.is_baked:
            unbaked.append("rigid_body_world")
        elif world.point_cache.use_disk_cache or world.point_cache.use_external:
            review.append("rigid_body_world")
    deps = resources(scene)
    textures = deps["image_sizes"]
    metrics = dict(particle_parents=particles, hair_curve_points=curves,
                   materials=len(bpy.data.materials), actions=len(bpy.data.actions),
                   shared_materials=sum(m.users > 1 + m.use_fake_user for m in bpy.data.materials),
                   shared_actions=sum(a.users > 1 + a.use_fake_user for a in bpy.data.actions),
                   objects=len(objects), meshes=len(meshes),
                   unique_faces=sum(len(m.polygons) for m in meshes),
                   object_faces=sum(len(o.data.polygons) for o in objects if o.type == "MESH"),
                   shared_mesh_uses=sum(o.type == "MESH" for o in objects) - len(meshes),
                   instancers=sum(o.is_instancer for o in objects),
                   max_texture_px=max((max(v) for v in textures.values()), default=0),
                   modifier_candidates=len(costly), unbaked=len(unbaked),
                   duplicate_groups=len(copies))
    largest = sorted(faces.items(), key=lambda pair: pair[1], reverse=True)[:10]
    return dict(**deps, disabled_modifiers=disabled, largest_meshes=dict(largest),
                modifier_settings=details, scene=scene.name, engine=scene.render.engine, frame=scene.frame_current,
                metrics=metrics, duplicates=copies, unhashed=skipped, modifiers=costly,
                unbaked=unbaked, check_cache=review)


def preview(folder, gpu=False):
    scene = bpy.context.scene
    r = scene.render
    r.engine = "CYCLES"
    scene.cycles.device = "GPU" if gpu else "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False
    r.resolution_x, r.resolution_y, r.resolution_percentage = 320, 180, 100
    r.use_compositing = r.use_sequencer = r.use_border = r.use_multiview = False
    r.image_settings.file_format = "PNG"
    target = folder / "preview.png"
    start = time.monotonic()
    if "FINISHED" not in bpy.ops.render.render():
        raise RuntimeError("Render failed")
    bpy.data.images["Render Result"].save_render(str(target), scene=scene)
    with target.open("rb") as stream:
        header = stream.read(24)
    if header[:8] != b"\x89PNG\r\n\x1a\n" or header[16:24] != bytes.fromhex("00000140000000b4"):
        raise RuntimeError("Invalid preview")
    return time.monotonic() - start


def main():
    args = parse(sys.argv[sys.argv.index("--") + 1:])
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Start a fresh background process without a blend file")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.sequence and args.sequence.resolve() == out / "sequence.json":
        raise ValueError("Keep the sequence job separate from the report directory")
    host = hardware(args.gpu_backend)
    available = host["available_estimate_bytes"]
    if (args.gpu or args.gpu_backend) and not any(
            t != "CPU" and t == host.get("backend") and use
            for _, t, use in host.get("devices", [])):
        raise RuntimeError(
            "No enabled GPU for the Cycles backend; pass --gpu-backend if factory startup defaults to NONE")
    free = preflight(args, out, available, resident_bytes())
    folder = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=out))
    source = args.blend.resolve() if args.blend else folder / "test.blend"
    if args.smoke:
        bpy.ops.wm.save_as_mainfile(filepath=str(source))
    start = time.monotonic()
    if "FINISHED" not in bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False):
        raise RuntimeError("Cannot open blend")
    elapsed = time.monotonic() - start
    report = inspect_scene()
    report.update(source=str(source), hardware=host, free_bytes=free,
                  disk_estimate_gib=args.need_gib, ram_estimate_gib=args.ram_gib,
                  vram_estimate_gib=args.vram_gib, smoke=args.smoke)
    metrics = report["metrics"]
    metrics.update(blend_bytes=source.stat().st_size, load_s=elapsed)
    if args.project:
        if args.project.resolve() == out:
            raise ValueError("Use a separate reports directory")
        metrics["project_bytes"] = project_size(args.project.resolve(), out)
    errors = list(report["missing_files"])
    if args.build and os.environ.get("BLEND_GENERATOR_PEAK"):
        metrics["build_peak_rss_bytes"] = int(os.environ["BLEND_GENERATOR_PEAK"])
    scene = bpy.context.scene
    r = scene.render
    kind = "smoke" if args.smoke else "preview" if args.preview else "sequence" if args.sequence else "latest"
    mode = kind + ("-gpu" if args.gpu else "") + ("-evaluated" if args.evaluated else "")
    conditions = dict(mode=mode, scene=scene.name, frame=scene.frame_current, layer=bpy.context.view_layer.name,
                      engine=r.engine, device=scene.cycles.device if hasattr(scene, "cycles") else None,
                      size=[r.resolution_x, r.resolution_y, r.resolution_percentage],
                      samples=scene.cycles.samples if r.engine == "CYCLES" else None,
                      threads=args.threads, blender=bpy.app.build_hash.decode(), cpu=host["cpu"],
                      devices=host.get("devices"), backend=host.get("backend"), os=host["os"],
                      project=bool(args.project), build=bool(args.build),
                      sequence=str(args.sequence.resolve()) if args.sequence else None,
                      sample_frame=args.sample, batch_limit=args.approved_batch,
                      action="sample" if args.sample is not None else "batch" if args.approved_batch
                      else "verify" if args.verify else "inspect")
    report["conditions"] = conditions
    if args.gpu or (args.sequence and conditions["device"] == "GPU"):
        report["gpu_execution"] = "requested; actual device and fallback need log verification"
    report["gpu_after_load_mib"] = gpu_memory()
    try:
        if args.evaluated and not errors:
            metrics.update(evaluated_metrics())
        if args.sequence and not errors:
            sequence.run(args, source, report, peak_rss, lambda: memory()[1])
        if args.smoke or args.preview:
            if not scene.camera:
                errors.append("Missing camera")
            if not errors:
                preflight(args, out, memory()[1], resident_bytes())
                metrics["preview_s"] = preview(folder, args.gpu)
                report["preview"] = "Cycles " + ("GPU requested" if args.gpu else "CPU") + " 320x180 4 spp"
                report["preview_bytes"] = (folder / "preview.png").stat().st_size
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        errors.append(str(exc))
    if args.smoke and (metrics["unique_faces"] != 6 or metrics["objects"] != 3):
        errors.append("Unexpected factory scene")
    metrics["peak_rss_bytes"] = peak_rss()
    snapshots = [host["gpu_used_total_mib"], report["gpu_after_load_mib"], gpu_memory()]
    if any(snapshots):
        metrics["gpu_max_observed_mib"] = max(used for cards in snapshots for used, total in cards)
    baseline = out / (mode + ".json")
    history = out / "baselines"
    history.mkdir(exist_ok=True)
    pointer = history / sequence.fingerprint(conditions)
    report.update(errors=errors, delta={}, growth=[])
    previous = out / pointer.read_text() / "report.json" if pointer.exists() else None
    if previous and previous.is_file():
        prev = json.loads(previous.read_text(encoding="utf-8"))
        report["previous"] = prev["run"]
        report["changes"] = {}
        for field in ("largest_meshes", "modifier_settings", "image_sizes"):
            old_values = prev.get(field, {})
            report["changes"][field] = {k: v for k, v in report[field].items() if v != old_values.get(k)}
        for key, value in metrics.items():
            old = prev["metrics"].get(key)
            if old is not None:
                report["delta"][key] = value - old
                if value > old * 1.25 and (not key.endswith("_s") or value - old > 0.5):
                    report["growth"].append(key)
    report["issues"] = {
        "ERROR": errors,
        "WARNING": [k for k in ("unused_missing", "unresolved", "duplicates", "unbaked",
                                "check_cache", "check_images", "unhashed", "growth") if report[k]],
        "INFO": ["metrics", "conditions"] + (["disabled_modifiers"] if report["disabled_modifiers"] else [])
    }
    report["run"] = folder.name
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    (folder / "report.json").write_text(payload, encoding="utf-8")
    print(folder, payload)
    if errors:
        raise RuntimeError("Preflight failed: " + ", ".join(errors) + " — " + str(folder))
    temp = folder / "baseline.tmp"
    temp.write_text(payload, encoding="utf-8")
    temp.replace(baseline)
    temp.write_text(folder.name)
    temp.replace(pointer)


if __name__ == "__main__":
    main()
