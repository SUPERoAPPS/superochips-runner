"""
SUPERoCHIPS LibreLane runner  ·  superochips-runner (from B_byo_cloud_code_draft_v2)  ·  Claude B, 19 Dec 2026
Added for the real test runs (A_USER_APPROVED_2253): status.json also records peak_memory_mb, the most memory
LibreLane used, as measured by the operating system, so real runs report measured numbers.
DRAFT ONLY. NOT DEPLOYED. Not yet run inside the LibreLane container.

"Bring your own Google Cloud" version. It runs as a Cloud Run *job* in the USER'S OWN project.
The user's own bucket is mounted at /data (Cloud Run "Cloud Storage volume mount").

Change from B_server_code_draft_v4: there is no PADI server any more, so the tablet app uploads
the files straight into the user's bucket, and THIS script checks them before LibreLane starts:
  runs/<run id>/input/app_config.json   the app's config.json, exactly as the app made it
  runs/<run id>/input/app_extras.json   optional, e.g. {"FP_MARGIN_UM": 12}
  runs/<run id>/input/src/*.v           the Verilog
  runs/<run id>/status.json             this script keeps it up to date
  runs/<run id>/output/...              this script copies the results here

Argument: the run's folder inside the bucket, e.g. runs/20261219-224500-ab12cd
"""

from __future__ import annotations

import json
import os
import re
import resource
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config_check import ConfigError, check_files, has_claude_key, to_librelane_config  # noqa: E402

DATA = os.environ.get("DATA_DIR", "/data")
PDK_ROOT = os.environ.get("PDK_ROOT", "/pdks")
WORK = os.environ.get("WORK_DIR", "/tmp/work")
LIBRELANE = os.environ.get("LIBRELANE_CMD", "librelane")
RUN_RX = re.compile(r"^runs/[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")
# Results worth keeping. The full run folder can be large, so only these are copied back.
KEEP_SUFFIXES = (".gds", ".def", ".lef", ".nl.v", ".pnl.v", ".spef", ".sdf", ".lib", ".json", ".rpt", ".log", ".png")


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def write_status(run_dir: str, **fields) -> None:
    path = os.path.join(run_dir, "status.json")
    try:
        with open(path) as f:
            status = json.load(f)
    except Exception:
        status = {}
    status.update(fields)
    status["updated"] = now()
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(status, f, indent=2)
    os.replace(tmp, path)


def build_command(design_dir: str, cfg: dict) -> list[str]:
    cmd = [LIBRELANE, "--pdk-root", PDK_ROOT, "--pdk", str(cfg["PDK"])]
    if cfg.get("STD_CELL_LIBRARY"):
        cmd += ["--scl", str(cfg["STD_CELL_LIBRARY"])]
    cmd += ["--run-tag", "run", "--overwrite", os.path.join(design_dir, "config.json")]
    return cmd


def copy_results(design_dir: str, out_dir: str) -> list[str]:
    copied = []
    final = os.path.join(design_dir, "runs", "run", "final")
    for root, _, files in os.walk(final):
        for name in files:
            if name.endswith(KEEP_SUFFIXES):
                src = os.path.join(root, name)
                rel = os.path.relpath(src, final)
                dst = os.path.join(out_dir, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                copied.append(rel)
    cand = os.path.join(final, "metrics.json")
    if os.path.exists(cand):
        shutil.copy2(cand, os.path.join(out_dir, "metrics.json"))
    return copied


def read_inputs(input_dir: str):
    """Read and check everything the app uploaded. Raises ConfigError if anything is wrong."""
    def load(name, required):
        p = os.path.join(input_dir, name)
        if not os.path.exists(p):
            if required:
                raise ConfigError(f"missing {name}")
            return None
        raw = open(p, "rb").read()
        if has_claude_key(raw):
            raise ConfigError(f"{name} seems to contain a Claude key; refused")
        try:
            return json.loads(raw)
        except ValueError:
            raise ConfigError(f"{name} is not valid JSON")

    app_config = load("app_config.json", True)
    app_extras = load("app_extras.json", False)
    src = os.path.join(input_dir, "src")
    if not os.path.isdir(src):
        raise ConfigError("missing src folder")
    sizes = {}
    for name in sorted(os.listdir(src)):
        p = os.path.join(src, name)
        if os.path.islink(p) or not os.path.isfile(p):
            raise ConfigError(f"bad file: {name}")
        sizes[name] = os.path.getsize(p)
    check_files(sizes)
    for name in sizes:
        if has_claude_key(open(os.path.join(src, name), "rb").read()):
            raise ConfigError(f"{name} seems to contain a Claude key; refused")
    cfg = to_librelane_config(app_config, sorted(sizes), app_extras)
    return cfg, sorted(sizes)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not RUN_RX.match(argv[1]):
        print("usage: run_job.py runs/<yyyymmdd-hhmmss-xxxxxx>", file=sys.stderr)
        return 2
    run_dir = os.path.join(DATA, argv[1])
    input_dir = os.path.join(run_dir, "input")
    try:
        cfg, names = read_inputs(input_dir)
    except ConfigError as e:
        write_status(run_dir, state="refused", message=str(e))
        return 3

    # Work on the container's own disk, not on the bucket: LibreLane writes many small files.
    design_dir = os.path.join(WORK, "design")
    shutil.rmtree(design_dir, ignore_errors=True)
    os.makedirs(os.path.join(design_dir, "src"))
    for n in names:
        shutil.copy2(os.path.join(input_dir, "src", n), os.path.join(design_dir, "src", n))
    with open(os.path.join(design_dir, "config.json"), "w") as f:
        json.dump(cfg, f, indent=2)

    write_status(run_dir, state="running", started=now())
    log_path = os.path.join(WORK, "librelane.log")
    t0 = time.time()
    with open(log_path, "w") as log:
        rc = subprocess.call(build_command(design_dir, cfg), cwd=design_dir, stdout=log, stderr=subprocess.STDOUT)
    seconds = round(time.time() - t0)

    out_dir = os.path.join(run_dir, "output")
    os.makedirs(out_dir, exist_ok=True)
    shutil.copy2(log_path, os.path.join(out_dir, "librelane.log"))
    shutil.copy2(os.path.join(design_dir, "config.json"), os.path.join(out_dir, "config.json"))
    copied = copy_results(design_dir, out_dir)
    # ru_maxrss is in KiB on Linux: the largest memory any finished child process (LibreLane and its tools) used.
    peak_mb = round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024)
    write_status(run_dir, state="finished" if rc == 0 else "failed", exit_code=rc,
                 seconds=seconds, files=len(copied), peak_memory_mb=peak_mb)
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
