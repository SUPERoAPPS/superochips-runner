"""Local tests for the draft runner with a FAKE librelane command (the real one isn't installed here)."""
import json, os, subprocess, sys, tempfile, textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "..", "runner", "run_job.py")
RUN = "runs/20261219-224500-ab12cd"

FAKE = textwrap.dedent('''\
    #!/bin/sh
    echo "ARGS: $@"
    mkdir -p runs/run/final/gds
    echo '{"design__instance__count": 42}' > runs/run/final/metrics.json
    echo GDS > runs/run/final/gds/c.gds
    echo junk > runs/run/final/huge.tmp
    ''')


def setup(t, config, extras=None, files=None):
    data, work = os.path.join(t, "data"), os.path.join(t, "work")
    run = os.path.join(data, RUN)
    os.makedirs(os.path.join(run, "input/src"))
    json.dump(config, open(os.path.join(run, "input/app_config.json"), "w"))
    if extras is not None:
        json.dump(extras, open(os.path.join(run, "input/app_extras.json"), "w"))
    for name, text in (files or {"c.v": "module c; endmodule\n"}).items():
        open(os.path.join(run, "input/src", name), "w").write(text)
    fake = os.path.join(t, "librelane")
    open(fake, "w").write(FAKE)
    os.chmod(fake, 0o755)
    env = dict(os.environ, DATA_DIR=data, WORK_DIR=work, LIBRELANE_CMD=fake, PDK_ROOT="/pdks")
    return run, env


def run_it(env, arg=RUN):
    return subprocess.call([sys.executable, RUNNER, arg], env=env)


GOOD = {"PDK": "gf180mcuD", "STD_CELL_LIBRARY": "gf180mcu_fd_sc_mcu7t5v0", "DESIGN_NAME": "c",
        "CLOCK_PERIOD": 20, "SYNTH_MAX_FANOUT": 8, "meta": {"version": 2}}


def test_good_run_checks_config_then_runs():
    with tempfile.TemporaryDirectory() as t:
        run, env = setup(t, GOOD, {"FP_MARGIN_UM": 12})
        assert run_it(env) == 0
        st = json.load(open(os.path.join(run, "status.json")))
        assert st["state"] == "finished" and st["exit_code"] == 0
        assert isinstance(st["peak_memory_mb"], int) and st["peak_memory_mb"] >= 0
        out = os.path.join(run, "output")
        assert json.load(open(os.path.join(out, "metrics.json")))["design__instance__count"] == 42
        assert open(os.path.join(out, "gds/c.gds")).read() == "GDS\n"
        assert not os.path.exists(os.path.join(out, "huge.tmp"))
        final_cfg = json.load(open(os.path.join(out, "config.json")))
        assert final_cfg["MAX_FANOUT_CONSTRAINT"] == 8 and "SYNTH_MAX_FANOUT" not in final_cfg
        assert final_cfg["VERILOG_FILES"] == ["dir::src/c.v"]
        assert final_cfg["BOTTOM_MARGIN_MULT"] == 3 and final_cfg["LEFT_MARGIN_MULT"] == 21  # 12/3.92, 12/0.56
        log = open(os.path.join(out, "librelane.log")).read()
        assert "--pdk-root /pdks --pdk gf180mcuD --scl gf180mcu_fd_sc_mcu7t5v0 --run-tag run --overwrite" in log


def test_bad_setting_is_refused_and_librelane_never_starts():
    with tempfile.TemporaryDirectory() as t:
        run, env = setup(t, dict(GOOD, RUN_TAG="x"))
        assert run_it(env) == 3
        st = json.load(open(os.path.join(run, "status.json")))
        assert st["state"] == "refused" and "RUN_TAG" in st["message"]
        assert not os.path.exists(os.path.join(run, "output"))


def test_claude_key_anywhere_is_refused():
    with tempfile.TemporaryDirectory() as t:
        run, env = setup(t, GOOD, files={"c.v": "// sk-ant-api03-xxxx\nmodule c; endmodule\n"})
        assert run_it(env) == 3
        assert "Claude key" in json.load(open(os.path.join(run, "status.json")))["message"]
    with tempfile.TemporaryDirectory() as t:
        run, env = setup(t, dict(GOOD, DESIGN_NAME="sk-ant-x"))
        assert run_it(env) == 3


def test_bad_file_names_and_folders():
    with tempfile.TemporaryDirectory() as t:
        run, env = setup(t, GOOD, files={"c.v": "module c; endmodule\n", "evil.sh": "rm -rf /\n"})
        assert run_it(env) == 3
        assert "bad file name" in json.load(open(os.path.join(run, "status.json")))["message"]
    with tempfile.TemporaryDirectory() as t:
        run, env = setup(t, GOOD)
        for bad in ("../etc", "runs/../x", "/runs/20261219-224500-ab12cd", "runs/x", "users/a/runs/b"):
            assert run_it(env, bad) == 2
