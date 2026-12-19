# SUPERoCHIPS runner (PADI)

The program that turns a SUPERoCHIPS design into chip files. It is LibreLane 3.0.19 plus three open PDKs
(sky130A, gf180mcuD, ihp-sg13g2), with a small checker in front.

Each SUPERoCHIPS user runs this same image as a Cloud Run job in their **own** Google Cloud project.
Nobody's chip designs are stored here: this repository only holds the program.

- `runner/` the image: `Dockerfile`, `run_job.py` (runs one chip), `config_check.py` (checks every setting first),
  `prefetch_pdks.py` (puts the PDKs inside the image, the same way LibreLane itself downloads them)
- `tests/` tests with a pretend LibreLane
- `.github/workflows/build.yml` builds the image for free on GitHub and publishes it to
  `ghcr.io/superoapps/superochips-runner`. Use it pinned by its `@sha256:` fingerprint.

Made by Claude B for PADI (a UK research charity), 19 Dec 2026. Draft.
