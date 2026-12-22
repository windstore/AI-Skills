"""Integration test for a fresh, disposable Blender background process."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import bpy


def test(out):
    check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/check.py"))["main"]

    texture_paths = check.__globals__["texture_paths"]
    tiled = SimpleNamespace(source="TILED", tiles=[SimpleNamespace(number=n) for n in (1001, 1012)])
    assert [f.name for f in texture_paths(tiled, out / "map.<UDIM>.png")] == ["map.1001.png", "map.1012.png"]
    assert texture_paths(tiled, out / "map.<UVTILE>.png")[-1].name == "map.u2_v2.png"

    def run(*args, error=None):
        argv = sys.argv
        sys.argv = ["blender", "--", "--out", str(out), *map(str, args)]
        try:
            with redirect_stdout(io.StringIO()):
                check()
        except RuntimeError as exc:
            if error and error in str(exc):
                return
            raise
        finally:
            sys.argv = argv
        assert not error, error

    run("--smoke", "--need-gib", 100000, error="Insufficient disk")
    run("--smoke", "--ram-gib", 100000, error="RAM estimate")
    run("--smoke")
    smoke = json.loads((out / "smoke.json").read_text())
    source = Path(smoke["source"])
    sample = source.with_name("preview.png")
    assert sample.stat().st_size > 1000
    bpy.ops.wm.read_factory_settings(use_empty=False)
    run("--smoke")
    assert json.loads((out / "smoke.json").read_text())["delta"]["object_faces"] == 0

    bpy.ops.wm.read_factory_settings(use_empty=False)
    run("--blend", source, "--evaluated", "--project", out / smoke["run"])
    bpy.ops.wm.read_factory_settings(use_empty=False)
    run("--blend", source)
    bpy.ops.wm.read_factory_settings(use_empty=False)
    run("--blend", source, "--evaluated", "--project", out / smoke["run"])
    deep = out / "latest-evaluated.json"
    assert json.loads(deep.read_text())["delta"]["evaluated_faces"] == 0
    cube = bpy.data.objects["Cube"]
    for shared in (True, False):
        obj = cube.copy()
        if not shared:
            obj.data = cube.data.copy()
        bpy.context.scene.collection.objects.link(obj)
    cube.modifiers.new("Subd", "SUBSURF")
    cube.modifiers.new("Cloth", "CLOTH")
    image = bpy.data.images.load(str(sample))
    node = bpy.context.scene.world.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    second = out / "second.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(second))

    bpy.ops.wm.read_factory_settings(use_empty=False)
    run("--blend", second, "--evaluated", "--project", out / smoke["run"])
    baseline = (out / "latest.json").read_text()
    report = json.loads(deep.read_text())
    metrics = report["metrics"]
    assert metrics["evaluated_faces"] > 18 and metrics["project_bytes"] >= source.stat().st_size
    assert report["changes"]["modifier_settings"]
    assert metrics["shared_mesh_uses"] == metrics["duplicate_groups"] == 1
    assert metrics["unique_faces"] == 12 and metrics["object_faces"] == 18
    assert metrics["max_texture_px"] == 320 and metrics["unbaked"] == 1
    assert metrics["modifier_candidates"] == 2 and "objects" in report["growth"]
    assert report["delta"]["objects"] == 2 and "preview_s" not in metrics

    bpy.ops.wm.read_factory_settings(use_empty=False)
    sample.rename(sample.with_suffix(".hidden"))
    run("--blend", second, error="Preflight failed")
    assert (out / "latest.json").read_text() == baseline
    bpy.ops.wm.read_factory_settings(use_empty=False)
    run("--blend", second, "--preview", error="Preflight failed")
    assert (out / "latest.json").read_text() == baseline
    bpy.ops.wm.read_factory_settings(use_empty=False)
    scene = bpy.context.scene
    disabled = bpy.data.objects["Cube"].modifiers.new("Disabled", "CLOTH")
    disabled.show_render = disabled.show_viewport = False
    unused = bpy.data.images.load(str(sample.with_suffix(".hidden")))
    unused.use_fake_user = True
    unused.filepath = str(out / "unused.png")
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = 64
    scene.render.image_settings.file_format = "PNG"
    shot = out / "shot.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(shot))
    bpy.ops.wm.read_factory_settings(use_empty=False)
    run("--blend", shot)
    info = json.loads((out / "latest.json").read_text())
    assert not info["unbaked"] and info["disabled_modifiers"]
    assert "unused_missing" in info["issues"]["WARNING"] and not info["issues"]["ERROR"]
    job = out / "job.json"
    job.write_text(json.dumps({"first": 1, "last": 5, "segments": [
        {"first": 4, "last": 4, "files": ["prop.txt"]}]}))
    prop = out / "prop.txt"
    prop.write_text("v1")

    def frames(*args, error=None):
        bpy.ops.wm.read_factory_settings(use_empty=False)
        run("--blend", shot, "--sequence", job, *args, error=error)
        return json.loads((out / "sequence.json").read_text())["sequence"]

    assert frames()["budget"]["status"] == "sample_required"
    frames("--approved-batch", 2, error="sample_required")
    assert frames("--sample", 1)["rendered"] == [1]
    with (out / "job/v001/manifest.jsonl").open("ab") as stream:
        stream.write(b'{"frame":2,"key":"partial')
    frames("--approved-batch", 2, error="sample_required")
    assert frames("--sample", 3)["samples_needed"] == [5]
    assert set(frames()["files"]) == {"1", "3"}
    assert frames("--sample", 5)["samples_needed"] == []
    # Simulate another application consuming RAM as soon as the first batch frame lands.
    frame2 = out / "job/v001/000002.png"
    def memory_during_batch():
        return 16*1024**3, (400*1024**2 if frame2.exists() else 8*1024**3)

    with patch.dict(check.__globals__, memory=memory_during_batch):
        frames("--approved-batch", 2, error="RAM estimate")
    assert frame2.is_file() and not frame2.with_name("000004.png").exists()
    result = frames("--approved-batch", 2)
    assert result["rendered"] == [4] and not result["pending"]
    assert frames("--approved-batch", 2)["rendered"] == []
    assert frames("--verify")["verification"] == "sha256"
    first = Path(result["files"]["1"])
    second = Path(result["files"]["2"])
    fourth = Path(result["files"]["4"])
    assert first.name == "000001.png" and first.parent.name == "v001"
    assert (first.parent / "manifest.jsonl").is_file()
    copy = out / "renamed.blend"
    shutil.copyfile(shot, copy)
    shot = copy
    assert not frames()["pending"]
    second.write_bytes(b"damaged")
    prop.write_text("v2")
    assert frames()["pending"] == {"2": "damaged", "4": "missing_or_changed"}
    frames("--verify", error="Final verification failed")
    repaired = frames("--approved-batch", 2)
    assert repaired["rendered"] == [2, 4] and not repaired["pending"]
    reuse = Path(repaired["files"]["1"])
    assert reuse.parent.name == "v002" and reuse.read_bytes() == first.read_bytes()
    assert not reuse.samefile(first) and fourth.exists() and second.read_bytes() == b"damaged"
    reuse.rename(reuse.with_suffix(".missing"))
    assert frames()["pending"] == {"1": "damaged"}
    assert frames("--sample", 1)["rendered"] == [1]
    assert not frames("--verify")["pending"]

    # A linked image sequence actually affects the pixels. Verify red -> green.
    bpy.ops.wm.read_factory_settings(use_empty=False)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = 32
    for n, color in enumerate(((1,0,0,1), (0,1,0,1)), 1):
        image = bpy.data.images.new("plate", width=8, height=8)
        image.pixels[:] = list(color)*64
        image.filepath_raw = str(out / f"plate{n:04d}.png")
        image.file_format = "PNG"
        image.save()
        bpy.data.images.remove(image)
    plate = out / "plate0001.png"
    tree = scene.world.node_tree
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(str(plate))
    node.image.source = "SEQUENCE"
    node.image_user.frame_duration = 2
    node.image_user.use_auto_refresh = True
    tree.links.new(node.outputs["Color"], tree.nodes["Background"].inputs["Color"])
    shot = out / "sequence.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(shot))
    job = out / "plate.json"
    job.write_text('{"first":1,"last":2}')
    red = frames("--sample", 1)
    shutil.copyfile(out / "plate0002.png", plate)
    green = frames("--sample", 1)
    assert green["rendered"] == [1]
    old = bpy.data.images.load(red["files"]["1"]).pixels[:3]
    new = bpy.data.images.load(green["files"]["1"]).pixels[:3]
    assert old[0] > old[1] and new[1] > new[0], (old,new)
    (out / "plate0002.png").rename(out / "missing.png")
    frames(error="Unverified dependencies")
    print("PASS: red to green", list(old), list(new))
    print("PASS: budgets, smoke, audit, growth, missing asset, resume, partial repair")


if __name__ == "__main__":
    if not bpy.app.background or bpy.data.filepath or not __debug__:
        raise RuntimeError("Use a fresh background Blender process with assertions enabled")
    with tempfile.TemporaryDirectory() as directory:
        test(Path(directory))
