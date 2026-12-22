"""Independent PNG frames. Reuse only identified inputs and verified outputs."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import time

from workflow import GIB, MIN_FREE, preflight, resident_bytes


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def inputs(job, source, external, version, limits=None, spec=None):
    if spec is None:
        spec = json.loads(job.read_text(encoding="utf-8"))
    if set(spec) - {"first", "last", "files", "segments", "settings", "samples"}:
        raise ValueError("Unknown sequence field")
    hashes = {}

    def files(paths):
        if not isinstance(paths, list):
            raise ValueError("Expected a file list")
        result = {}
        for name in paths:
            path = (job.parent / name).resolve()
            if path not in hashes:
                hashes[path] = digest(path)
            result[str(path)] = hashes[path]
        return result

    def bounds(item):
        first, last = item["first"], item["last"]
        if type(first) is not int or type(last) is not int or first > last:
            raise ValueError("Invalid frame interval")
        return first, last

    start, end = bounds(spec)
    if limits and (start < limits[0] or end > limits[1]):
        raise ValueError("Frame range is outside the scene")
    scoped, segments = set(), []
    for part in spec.get("segments", []):
        a, b = bounds(part)
        if set(part) != {"first", "last", "files"} or not start <= a <= b <= end:
            raise ValueError("Expected an in-range segment with first, last and files")
        deps = files(part["files"])
        scoped.update(deps)
        segments.append((a, b, fingerprint(deps)))
    # A segment explicitly narrows automatic discovery. Explicit global files always win.
    common_files = files(sorted(external))
    common_files = {p: h for p, h in common_files.items() if p not in scoped}
    common_files.update(files(spec.get("files", [])))
    common = fingerprint([version, digest(source), common_files, spec.get("settings")])
    return {n: fingerprint([common, n, [key for a, b, key in segments if a <= n <= b]])
            for n in range(start, end + 1)}


def scan(root, keys, verify=False):
    valid, pending, rows = {}, {}, {}
    index = root / "manifest.jsonl"
    if index.is_file():
        with index.open("rb") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                    rows[row["frame"]] = row
                except (ValueError, KeyError, TypeError):
                    continue  # An interrupted last record cannot certify a frame.
    for n, key in keys.items():
        row = rows.get(n)
        image = root / f"{n:06d}.png"
        if row is None or row.get("key") != key:
            pending[n] = "missing_or_changed"
            continue
        try:
            stat = image.stat()
            if (image.is_symlink() or not image.is_file() or row["bytes"] != stat.st_size
                    or len(row["sha256"]) != 64
                    or not all(row[k] > 0 for k in ("bytes", "peak_rss_bytes", "seconds"))):
                raise ValueError("Invalid frame")
            if verify or row.get("mtime_ns") != stat.st_mtime_ns or row.get("ctime_ns") != stat.st_ctime_ns:
                if row["sha256"] != digest(image):
                    raise ValueError("Changed output")
            valid[n] = row
        except (KeyError, TypeError, ValueError, OSError):
            pending[n] = "damaged"
    return valid, pending


def budget(samples, count, free, available, reserve=0, ram_floor=0, resident=0):
    plan = dict(workers=1, free_bytes=free, remaining=count, capacity=0)
    if not count:
        return dict(plan, status="complete")
    if not samples:
        return dict(plan, status="sample_required")
    per_frame = math.ceil(max(row["bytes"] for row in samples) * 1.3)
    ram = max(ram_floor, math.ceil(max(row["peak_rss_bytes"] for row in samples) * 1.25))
    extra = max(0, ram - resident)
    usable = free - 2 * GIB - reserve - per_frame
    capacity = max(0, min(count, usable // per_frame))
    if available is None or available < MIN_FREE or extra > available * 0.8:
        status, capacity = "check_ram", 0
    elif not capacity:
        status = "check_disk"
    else:
        status = "batch" if capacity < count else "ready"
    return dict(plan, status=status, capacity=capacity, ram_bytes=ram, extra_ram_bytes=extra,
                frame_bytes=per_frame, disk_bytes=(count + 1) * per_frame + reserve,
                estimated_seconds=max(row["seconds"] for row in samples) * count)


def record(folder, row):
    stat = (folder / f"{row['frame']:06d}.png").stat()
    row.update(mtime_ns=stat.st_mtime_ns, ctime_ns=stat.st_ctime_ns)
    with (folder / "manifest.jsonl").open("a+b") as stream:
        # Separate an interrupted last line without rewriting any earlier records.
        prefix = b""
        if stream.seek(0, os.SEEK_END):
            stream.seek(-1, os.SEEK_END)
            if stream.read(1) != b"\n":
                prefix = b"\n"
        stream.write(prefix + json.dumps(row).encode("utf-8") + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def new_version(root, number, valid):
    # Stage immutable copies, never hard-link editable files to the previous version.
    target = root.parent / f"v{number:03d}"
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp)
        (stage / "manifest.jsonl").touch()
        for n, row in valid.items():
            image = root / f"{n:06d}.png"
            copy = stage / image.name
            shutil.copy2(image, copy)
            if digest(copy) != row["sha256"]:
                raise RuntimeError(f"Cannot safely reuse frame {n}")
            record(stage, row)
        stage.rename(target)
    return target


def render_frame(scene, folder, n):
    import bpy
    scene.frame_set(n)
    if "FINISHED" not in bpy.ops.render.render():
        raise RuntimeError(f"Render failed on frame {n}")
    target = folder / f"{n:06d}.png"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        image = Path(tmp) / target.name
        bpy.data.images["Render Result"].save_render(str(image), scene=scene)
        decoded = bpy.data.images.load(str(image), check_existing=False)
        try:
            r = scene.render
            expected = [max(1, v * r.resolution_percentage // 100)
                        for v in (r.resolution_x, r.resolution_y)]
            if list(decoded.size) != expected or not len(decoded.pixels):
                raise RuntimeError(f"Invalid frame {n}")
        finally:
            bpy.data.images.remove(decoded)
        os.link(image, target)  # Atomic publication without replacing an existing path.
    return target


def run(args, source, report, rss, memory_free):
    import bpy
    scene = bpy.context.scene
    render = scene.render
    job = args.sequence.resolve()
    spec = json.loads(job.read_text(encoding="utf-8"))
    editor = scene.sequence_editor
    strips = getattr(editor, "strips", getattr(editor, "sequences", ()))
    if (render.image_settings.file_format != "PNG" or render.use_multiview or render.use_border
            or render.use_sequencer and len(strips)
            or render.use_compositing and (getattr(scene, "compositing_node_group", None)
                                           or getattr(scene, "node_tree", None))):
        raise ValueError("Only independent, single-view, full-frame PNG is supported")
    if report["check_cache"] and not spec.get("files"):
        raise RuntimeError("Declare all external simulation cache inputs in files first")
    if report["unresolved"]:
        raise RuntimeError("Unverified dependencies: " + ", ".join(report["unresolved"]))
    version = [bpy.app.version_string, bpy.app.build_hash.decode(), report["engine"],
               report["hardware"].get("backend")]
    keys = inputs(job, source, report["external_files"], version,
                  (scene.frame_start, scene.frame_end), spec)
    first, last = spec["first"], spec["last"]
    samples = {first, (first + last) // 2, last, *spec.get("samples", [])}
    if any(type(n) is not int or n not in keys for n in samples):
        raise ValueError("Invalid sample frame")
    base = job.with_suffix("")
    versions = [int(p.name[1:]) for p in base.glob("v*") if p.name[1:].isdigit()]
    number = max(versions, default=0)
    folder = base / f"v{number or 1:03d}"
    index = folder / "manifest.jsonl"
    if number and (folder.is_symlink() or index.is_symlink() or not index.is_file()):
        raise RuntimeError("Use a dedicated, managed sequence directory")
    valid, pending = scan(folder, keys, args.verify)
    rotate = not number or any(os.path.lexists(folder / f"{n:06d}.png") for n in pending)
    copies = sum(row["bytes"] for row in valid.values()) if rotate else 0
    out = report["sequence"] = dict(root=str(folder), pending=pending, rendered=[],
                                    verification="sha256" if args.verify else "metadata")
    reserve = math.ceil(args.need_gib * GIB)
    high = {}

    def observe(row):
        for name in ("bytes", "seconds", "peak_rss_bytes"):
            high[name] = max(high.get(name, 0), row[name])

    for row in valid.values():
        observe(row)

    def estimate(before_render=False):
        available, resident = memory_free(), resident_bytes()
        free = (preflight(args, job.parent, available, resident) if before_render
                else shutil.disk_usage(job.parent).free)
        plan = budget([high] if high else [], len(pending), free, available,
                      reserve + copies, math.ceil(args.ram_gib * GIB), resident)
        out["samples_needed"] = sorted(samples.intersection(pending))
        if out["samples_needed"] and plan["status"] in ("batch", "ready"):
            plan.update(status="sample_required", capacity=0)
        out["budget"] = plan
        return plan

    estimate()
    if args.verify and pending:
        raise RuntimeError("Final verification failed: incomplete or stale frames")
    if args.sample is not None:
        if args.sample not in keys:
            raise ValueError("Sample outside frame interval")
        todo = [args.sample] if args.sample in pending else []
    elif args.approved_batch:
        if pending and not out["budget"]["capacity"]:
            raise RuntimeError("Batch blocked: " + out["budget"]["status"])
        todo = list(pending)[:min(args.approved_batch, out["budget"]["capacity"])]
    else:
        todo = []
    if todo and (report["unbaked"] or not scene.camera):
        raise RuntimeError("Resolve active unbaked simulations or missing camera first")
    if todo and out["budget"]["status"] in ("check_ram", "check_disk"):
        raise RuntimeError("Sample blocked: " + out["budget"]["status"])
    if todo and rotate:
        preflight(args, job.parent, memory_free(), resident_bytes())
        if shutil.disk_usage(job.parent).free < 2 * GIB + reserve + copies:
            raise RuntimeError("Insufficient disk for the next version")
        folder = new_version(folder, number + 1, valid)
        copies = 0
        out["root"] = str(folder)
    for n in todo:
        plan = estimate(before_render=True)
        if plan["status"] in ("check_ram", "check_disk") or (args.approved_batch and not plan["capacity"]):
            raise RuntimeError("Paused before next frame: " + plan["status"])
        start = time.monotonic()
        image = render_frame(scene, folder, n)
        row = dict(frame=n, key=keys[n], sha256=digest(image), bytes=image.stat().st_size,
                   seconds=time.monotonic() - start, peak_rss_bytes=rss())
        record(folder, row)
        observe(row)
        del pending[n]
        out["rendered"].append(n)
    if todo:
        estimate()
    out["files"] = {n: str(folder / f"{n:06d}.png") for n in keys if n not in pending}
