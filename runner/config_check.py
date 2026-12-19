"""
SUPERoCHIPS config check  ·  B_byo_cloud_code_draft_v1  ·  Claude B, 19 Dec 2026
DRAFT ONLY. NOT DEPLOYED.

Moved here unchanged from B_server_code_draft_v4/api/main.py (to_librelane_config and its tables),
because with "bring your own Google Cloud" there is no PADI server in the middle any more.
The runner now checks every setting itself, inside the user's own Cloud Run job, before LibreLane starts.
Only additions: check_files() and has_claude_key() at the bottom.
"""

from __future__ import annotations

import re
from typing import Dict, Optional

MAX_VERILOG_BYTES = 200_000     # a Tiny Tapeout tile design is far smaller than this
MAX_FILES = 20

# ---------------------------------------------------------------- the app's names -> LibreLane names
# Checked in B_librelane_variables_v1 against LibreLane 3.0.19.
RENAMES = {
    "PL_TIME_DRIVEN": "PL_TIMING_DRIVEN",          # old name, still accepted but deprecated
    "SYNTH_MAX_FANOUT": "MAX_FANOUT_CONSTRAINT",   # old name, still accepted but deprecated
}
ALLOWED_KEYS = {
    "DESIGN_NAME", "VERILOG_FILES", "CLOCK_PORT", "CLOCK_PERIOD", "PDK", "STD_CELL_LIBRARY",
    "FP_SIZING", "DIE_AREA", "FP_CORE_UTIL", "FP_ASPECT_RATIO", "PL_TARGET_DENSITY_PCT", "PL_TIMING_DRIVEN",
    "PL_ROUTABILITY_DRIVEN", "SYNTH_STRATEGY", "MAX_FANOUT_CONSTRAINT", "IO_PIN_PLACEMENT_MODE",
    "PDN_VPITCH", "PDN_HPITCH", "PDN_VWIDTH", "PDN_HWIDTH", "PDN_CORE_RING", "PDN_CORE_RING_VWIDTH",
    "PDN_CORE_RING_HWIDTH", "PDN_ENABLE_RAILS", "CTS_CLK_MAX_WIRE_LENGTH",
    "GRT_ADJUSTMENT", "DRT_OPT_ITERS", "RT_MIN_LAYER", "RT_MAX_LAYER",
    "BOTTOM_MARGIN_MULT", "TOP_MARGIN_MULT", "LEFT_MARGIN_MULT", "RIGHT_MARGIN_MULT",
}
# Size of one placement site (width x height, in µm) for each cell library, from each library's own LEF file:
#   sky130_fd_sc_hd/hdll: SITE unithd 0.46 x 2.72 · sky130_fd_sc_hs/ms/ls: SITE unit 0.48 x 3.33
#   gf180mcu_fd_sc_mcu7t5v0: SITE GF018hv5v_mcu_sc7 0.56 x 3.92 · gf180mcu_fd_sc_mcu9t5v0: SITE GF018hv5v_green_sc9 0.56 x 5.04
#   sg13g2_stdcell: SITE CoreSite 0.48 x 3.78
SITE_SIZE = {
    "sky130_fd_sc_hd": (0.46, 2.72), "sky130_fd_sc_hdll": (0.46, 2.72),
    "sky130_fd_sc_hs": (0.48, 3.33), "sky130_fd_sc_ms": (0.48, 3.33), "sky130_fd_sc_ls": (0.48, 3.33),
    "gf180mcu_fd_sc_mcu7t5v0": (0.56, 3.92), "gf180mcu_fd_sc_mcu9t5v0": (0.56, 5.04),
    "sg13g2_stdcell": (0.48, 3.78),
}
DEFAULT_LIB = {"sky130A": "sky130_fd_sc_hd", "gf180mcuD": "gf180mcu_fd_sc_mcu7t5v0", "ihp-sg13g2": "sg13g2_stdcell"}
PIN_MODES = {"matching", "annealing", "random_equidistant"}


def margin_mults(margin_um: float, std_cell_library: str) -> Dict[str, int]:
    """The app's core margin (µm) -> LibreLane margins, which count cell rows (top/bottom)
    and placement sites (left/right). Rounded to the nearest whole number, at least 1."""
    w, h = SITE_SIZE[std_cell_library]
    rows = max(1, round(margin_um / h))
    sites = max(1, round(margin_um / w))
    return {"BOTTOM_MARGIN_MULT": rows, "TOP_MARGIN_MULT": rows,
            "LEFT_MARGIN_MULT": sites, "RIGHT_MARGIN_MULT": sites}
PDK_LIBS = {
    "sky130A": {"sky130_fd_sc_hd", "sky130_fd_sc_hs", "sky130_fd_sc_ms", "sky130_fd_sc_ls", "sky130_fd_sc_hdll"},
    "gf180mcuD": {"gf180mcu_fd_sc_mcu7t5v0", "gf180mcu_fd_sc_mcu9t5v0"},
    "ihp-sg13g2": {"sg13g2_stdcell"},
}
PDK_LAYERS = {
    "sky130A": ["li1", "met1", "met2", "met3", "met4", "met5"],
    "gf180mcuD": ["Metal1", "Metal2", "Metal3", "Metal4", "Metal5"],
    "ihp-sg13g2": ["Metal1", "Metal2", "Metal3", "Metal4", "Metal5", "TopMetal1", "TopMetal2"],
}
SYNTH_STRATEGIES = {f"AREA {i}" for i in range(4)} | {f"DELAY {i}" for i in range(5)}
NAME_RX = re.compile(r"^[_a-zA-Z][_a-zA-Z0-9]*$")
FILE_RX = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,60}\.(v|sv|vh)$")


class ConfigError(ValueError):
    pass


def to_librelane_config(app_config: dict, verilog_names: list[str], app_extras: Optional[dict] = None) -> dict:
    """Make the final LibreLane config.json from what the app sends.

    app_config: the app's config.json (layout v4: LibreLane settings at the top),
                or the older {"librelane": {...}, "app": {...}} file (layout v2/v3).
    app_extras: optional {"FP_MARGIN_UM": <core margin in µm>}. With the old file, the app's FP_MARGIN is used.
    Old names are renamed. Anything unknown is refused, so nobody can sneak in other settings.
    """
    if not isinstance(app_config, dict):
        raise ConfigError("config must be a JSON object")
    if isinstance(app_config.get("librelane"), dict):
        block = app_config["librelane"]
        old_app = app_config.get("app")
        if app_extras is None and isinstance(old_app, dict) and "FP_MARGIN" in old_app:
            app_extras = {"FP_MARGIN_UM": old_app["FP_MARGIN"]}
    else:
        block = {k: v for k, v in app_config.items() if k != "meta"}
    cfg: Dict[str, object] = {}
    for key, value in block.items():
        key = RENAMES.get(key, key)
        if key not in ALLOWED_KEYS:
            raise ConfigError(f"setting not allowed: {key}")
        cfg[key] = value

    for need in ("DESIGN_NAME", "PDK", "CLOCK_PERIOD"):
        if need not in cfg:
            raise ConfigError(f"missing {need}")
    if not isinstance(cfg["DESIGN_NAME"], str) or not NAME_RX.match(cfg["DESIGN_NAME"]):
        raise ConfigError("DESIGN_NAME must be letters, digits and _")
    pdk = cfg["PDK"]
    if pdk not in PDK_LIBS:
        raise ConfigError(f"PDK must be one of {sorted(PDK_LIBS)}")
    if "STD_CELL_LIBRARY" in cfg and cfg["STD_CELL_LIBRARY"] not in PDK_LIBS[pdk]:
        raise ConfigError(f"STD_CELL_LIBRARY doesn't belong to {pdk}")
    if "SYNTH_STRATEGY" in cfg and cfg["SYNTH_STRATEGY"] not in SYNTH_STRATEGIES:
        raise ConfigError("unknown SYNTH_STRATEGY")
    layers = PDK_LAYERS[pdk]
    for k in ("RT_MIN_LAYER", "RT_MAX_LAYER"):
        if k in cfg and cfg[k] not in layers:
            # The app (v2/v3) only knows sky130 layer names; leave the PDK's own default instead.
            del cfg[k]
    if "RT_MIN_LAYER" in cfg and "RT_MAX_LAYER" in cfg:
        if layers.index(cfg["RT_MIN_LAYER"]) > layers.index(cfg["RT_MAX_LAYER"]):
            raise ConfigError("RT_MIN_LAYER is above RT_MAX_LAYER")
    for k, lo, hi in (("CLOCK_PERIOD", 1, 1000), ("FP_CORE_UTIL", 1, 99), ("PL_TARGET_DENSITY_PCT", 1, 100),
                      ("FP_ASPECT_RATIO", 0.1, 10), ("GRT_ADJUSTMENT", 0, 1), ("DRT_OPT_ITERS", 1, 64),
                      ("MAX_FANOUT_CONSTRAINT", 1, 100), ("CTS_CLK_MAX_WIRE_LENGTH", 0, 100000)):
        if k in cfg:
            v = cfg[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (lo <= v <= hi):
                raise ConfigError(f"{k} must be a number from {lo} to {hi}")
    for k, lo, hi in (("PDN_VPITCH", 1, 1000), ("PDN_HPITCH", 1, 1000), ("PDN_VWIDTH", 0.1, 50),
                      ("PDN_HWIDTH", 0.1, 50), ("PDN_CORE_RING_VWIDTH", 0.1, 50), ("PDN_CORE_RING_HWIDTH", 0.1, 50),
                      ("BOTTOM_MARGIN_MULT", 1, 1000), ("TOP_MARGIN_MULT", 1, 1000),
                      ("LEFT_MARGIN_MULT", 1, 10000), ("RIGHT_MARGIN_MULT", 1, 10000)):
        if k in cfg:
            v = cfg[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (lo <= v <= hi):
                raise ConfigError(f"{k} must be a number from {lo} to {hi}")
    if "IO_PIN_PLACEMENT_MODE" in cfg and cfg["IO_PIN_PLACEMENT_MODE"] not in PIN_MODES:
        raise ConfigError(f"IO_PIN_PLACEMENT_MODE must be one of {sorted(PIN_MODES)}")
    sizing = cfg.get("FP_SIZING", "relative")
    if sizing not in ("relative", "absolute"):
        raise ConfigError("FP_SIZING must be relative or absolute")
    if sizing == "absolute":
        area = cfg.get("DIE_AREA")
        parts = area.split() if isinstance(area, str) else area
        try:
            nums = [float(x) for x in parts]
        except Exception:
            raise ConfigError('DIE_AREA must be "0 0 width height" in µm')
        if len(nums) != 4 or nums[2] <= nums[0] or nums[3] <= nums[1] or max(nums) > 10000 or min(nums) < 0:
            raise ConfigError('DIE_AREA must be "0 0 width height" in µm')
        cfg.pop("FP_CORE_UTIL", None)       # not used with absolute sizing
    else:
        cfg.pop("DIE_AREA", None)           # not used with relative sizing
    for k in ("PL_TIMING_DRIVEN", "PL_ROUTABILITY_DRIVEN", "PDN_CORE_RING", "PDN_ENABLE_RAILS"):  # true/false only
        if k in cfg and not isinstance(cfg[k], bool):
            raise ConfigError(f"{k} must be true or false")
    if "CLOCK_PORT" in cfg and cfg["CLOCK_PORT"] is not None and not (
        isinstance(cfg["CLOCK_PORT"], str) and NAME_RX.match(cfg["CLOCK_PORT"])
    ):
        raise ConfigError("CLOCK_PORT must be a port name")
    # The app's core margin (µm), if it sent one
    if app_extras is not None and not isinstance(app_extras, dict):
        raise ConfigError("app_extras must be a JSON object")
    unknown = set(app_extras or {}) - {"FP_MARGIN_UM"}
    if unknown:
        raise ConfigError(f"unknown app_extras: {sorted(unknown)}")
    if app_extras and "FP_MARGIN_UM" in app_extras:
        m = app_extras["FP_MARGIN_UM"]
        if isinstance(m, bool) or not isinstance(m, (int, float)) or not (0 < m <= 500):
            raise ConfigError("FP_MARGIN_UM must be a number from 0 to 500 µm")
        cfg.update(margin_mults(m, cfg.get("STD_CELL_LIBRARY") or DEFAULT_LIB[pdk]))
    # The server decides where the Verilog lives, not the request.
    cfg["VERILOG_FILES"] = [f"dir::src/{n}" for n in verilog_names]
    cfg["meta"] = {"version": 2}   # LibreLane config format version 2 (the JSON default)
    return cfg


def check_files(names_and_sizes: Dict[str, int]) -> None:
    """The Verilog files the app uploaded: safe names, not too many, not too big."""
    if not names_and_sizes or len(names_and_sizes) > MAX_FILES:
        raise ConfigError(f"need 1 to {MAX_FILES} Verilog files")
    for name in names_and_sizes:
        if not FILE_RX.match(name):
            raise ConfigError(f"bad file name: {name}")
    if sum(names_and_sizes.values()) > MAX_VERILOG_BYTES:
        raise ConfigError("Verilog too big")


# Anthropic API keys start with "sk-ant-". A user's Claude key must never end up in the cloud files.
KEY_MARKER = b"sk-ant-"


def has_claude_key(data: bytes) -> bool:
    return KEY_MARKER in data
