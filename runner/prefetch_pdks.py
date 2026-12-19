"""
Download the three PDKs into the image while it is being built, so a chip run
doesn't wait for (or pay for) the download every time.
Uses the same PDK versions and download site as LibreLane itself
(librelane/pdk_hashes.yaml and https://fossi-foundation.github.io/ciel-releases).
DRAFT ONLY. Not yet run.
"""
import os
import ciel
from ciel.source import StaticWebDataSource
from librelane.common.misc import get_pdk_hash

PDK_ROOT = os.environ.get("PDK_ROOT", "/pdks")
SOURCE = StaticWebDataSource("https://fossi-foundation.github.io/ciel-releases")
# (PDK variant, extra cell libraries the app offers besides the default one)
WANTED = [
    ("sky130A", ["sky130_fd_sc_hs", "sky130_fd_sc_ms", "sky130_fd_sc_ls", "sky130_fd_sc_hdll"]),
    ("gf180mcuD", ["gf180mcu_fd_sc_mcu9t5v0"]),
    ("ihp-sg13g2", []),
]

home = ciel.get_ciel_home(PDK_ROOT)
for variant, extra in WANTED:
    family = next(f for f in ciel.Family.by_name.values() if variant in f.variants)
    version = ciel.fetch(home, family.name, get_pdk_hash(variant), data_source=SOURCE,
                         include_libraries=["default", *extra])
    print("ready:", variant, version.name)
