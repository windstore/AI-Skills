"""Local launcher. One cooperating Blender process per user, no installed handlers."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

GIB = 1024 ** 3
SCRIPTS = Path(__file__).resolve().parent
MIN_FREE = GIB // 2
MODULES = ("sources", "assets/models", "shots", "renders", "reports")
GPU_BACKENDS = ("METAL", "CUDA", "OPTIX", "HIP", "ONEAPI")


def initialize(root):
    for name in MODULES:
        (root / name).mkdir(parents=True, exist_ok=True)
    handoff = root / "reports" / "handoff.md"
    if not handoff.exists():
        handoff.write_text("# 制作交接\n\n" + "".join(
            f"- {field}  \n" for field in (
                "当前工程与检查记录", "性能稳定版本及对比条件", "用户确认版本与授权范围",
                "资产版本与依赖", "可用缓存与待补帧段", "设备预算与风险", "下次恢复步骤")),
            encoding="utf-8")


@contextmanager
def exclusive():
    # An advisory OS lock is released even when the worker crashes.
    import fcntl
    path = Path(tempfile.gettempdir()) / f"blender-workflow-{os.getuid()}.lock"
    with open(path, "a", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW, 0o600)) as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A workflow job is already running. Wait for it to finish.")
        yield lock.fileno()


def read(*args):
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL,
                                       timeout=5).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def memory():
    mac = sys.platform == "darwin"
    ram = available = None
    if mac:
        ram = int(read("sysctl", "-n", "hw.memsize") or 0) or None
        stats = read("vm_stat")
        page = re.search(r"page size of (\d+)", stats)
        if page:
            available = int(page[1]) * sum(map(int, re.findall(
                r"Pages (?:free|inactive|speculative):\s+(\d+)", stats)))
    elif Path("/proc/meminfo").exists():
        info = dict(re.findall(r"(MemTotal|MemAvailable):\s+(\d+)", Path("/proc/meminfo").read_text()))
        ram = int(info["MemTotal"]) * 1024
        available = int(info["MemAvailable"]) * 1024 if "MemAvailable" in info else None

    if mac and available:
        pressure = read("sysctl", "-n", "kern.memorystatus_vm_pressure_level")
        if pressure == "4":
            available = 0
        elif pressure == "2":
            available //= 2
    return ram, available


def resident_bytes():
    # A historical peak cannot be subtracted from a new allocation estimate.
    value = read("ps", "-o", "rss=", "-p", str(os.getpid()))
    return int(value) * 1024 if value.isdigit() else 0


def peak_rss(children=False):
    if os.name == "posix":
        import resource
        who = resource.RUSAGE_CHILDREN if children else resource.RUSAGE_SELF
        return resource.getrusage(who).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def gpu_memory():
    value = read("nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits")
    return [[int(a), int(b)] for a, b in re.findall(r"(\d+),\s*(\d+)", value)]


def preflight(args, destination, available, resident=0):
    if args.vram_gib:
        if sys.platform == "darwin" and platform.machine() == "arm64":
            raise RuntimeError("Use a combined --ram-gib budget for unified memory")
        cards = gpu_memory()
        if not cards or args.vram_gib * 1024 > min(total - used for used, total in cards) * 0.8:
            raise RuntimeError("Unknown or insufficient dedicated VRAM")
    if (available is None or available < MIN_FREE
            or args.ram_gib * GIB - resident > available * 0.8):
        raise RuntimeError("Cannot fit RAM estimate within 80% of estimated available RAM")
    free = shutil.disk_usage(destination).free
    if free < (args.need_gib + 2) * GIB:
        raise RuntimeError("Insufficient disk for estimate plus 2 GiB reserve")
    return free


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     epilog="Use --init DIR alone to initialize a project.")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--build", type=Path, help="Trusted generator saving to BLEND_OUTPUT")
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--blend", type=Path)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--need-gib", type=float, default=0)
    parser.add_argument("--ram-gib", type=float, default=0)
    parser.add_argument("--project", type=Path)
    parser.add_argument("--evaluated", action="store_true")
    parser.add_argument("--gpu", action="store_true", help="Request GPU for diagnostic preview")
    parser.add_argument("--gpu-backend", type=str.upper, choices=GPU_BACKENDS,
                        help="Enable a Cycles GPU backend in memory only (no saved preferences)")
    parser.add_argument("--vram-gib", type=float, default=0)
    parser.add_argument("--sequence", type=Path)
    parser.add_argument("--verify", action="store_true", help="Rehash every output and require completeness")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--sample", type=int)
    action.add_argument("--approved-batch", type=int)
    args = parser.parse_args(argv)
    if args.verify and (not args.sequence or args.sample is not None or args.approved_batch is not None):
        parser.error("Use --verify with --sequence alone")
    if args.sequence and (args.preview or args.smoke):
        parser.error("Use sequence separately from previews")
    if args.gpu and not (args.preview or args.smoke):
        parser.error("--gpu is for diagnostic rendering only")
    if args.gpu_backend and not (args.gpu or args.sequence):
        parser.error("--gpu-backend requires --gpu or --sequence")
    if args.sample is not None or args.approved_batch is not None:
        if not args.sequence or (args.approved_batch is not None and args.approved_batch < 1):
            parser.error("Rendering requires --sequence and a positive batch size")
    if not all(0 <= n < float("inf") for n in (args.need_gib, args.ram_gib, args.vram_gib)):
        parser.error("Invalid resource estimate")
    if args.threads < 1 or (args.build and (not args.blend or args.sequence)):
        parser.error("Use positive threads and --build only with --blend, without --sequence")
    return args


def main():
    if sys.argv[1:2] == ["--init"] and len(sys.argv) == 3:
        if not sys.argv[2].strip():
            raise SystemExit("Set a non-empty project path")
        initialize(Path(sys.argv[2]))
        return
    args = parse(sys.argv[1:])
    if os.name != "posix":
        raise SystemExit("This launcher requires POSIX file locks")
    blender = os.environ.get("BLENDER") or shutil.which("blender")
    if not blender and sys.platform == "darwin":
        blender = "/Applications/Blender.app/Contents/MacOS/Blender"
    if not blender or args.threads < 1:
        raise SystemExit("Set BLENDER to the executable and use a positive thread count")
    base = [blender, "--background", "--factory-startup", "--disable-autoexec",
            "-t", str(args.threads), "--python-exit-code", "1", "-P"]
    with exclusive() as fd:
        env = dict(os.environ)
        env.pop("BLEND_GENERATOR_PEAK", None)
        args.out.mkdir(parents=True, exist_ok=True)
        preflight(args, args.out, memory()[1])
        if args.build:
            if os.path.lexists(args.blend) or not args.build.is_file():
                raise SystemExit("Use an existing generator and an unused destination")
            preflight(args, args.blend.parent, memory()[1])
            subprocess.run([*base, str(args.build.resolve())], check=True, pass_fds=(fd,),
                           env=dict(os.environ, BLEND_OUTPUT=str(args.blend.resolve())))
            if not args.blend.is_file():
                raise SystemExit("Generator did not save BLEND_OUTPUT")
            env["BLEND_GENERATOR_PEAK"] = str(peak_rss(children=True))
        result = subprocess.run([*base, str(SCRIPTS / "check.py"), "--", *sys.argv[1:]],
                                pass_fds=(fd,), env=env)
        sys.exit(result.returncode)


if __name__ == "__main__":
    main()
