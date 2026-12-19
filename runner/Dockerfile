# SUPERoCHIPS LibreLane runner image · B_byo_cloud_code_draft_v1 · DRAFT, NOT BUILT, NOT DEPLOYED
# PADI would build this ONCE and publish it. Every user's own Cloud Run job runs this same image.
# Starts from the official LibreLane image (Yosys, OpenROAD, Magic, KLayout, Netgen, Verilator inside).
# The version is pinned so results don't change by surprise.
FROM ghcr.io/librelane/librelane:3.0.19

ENV PDK_ROOT=/pdks \
    DATA_DIR=/data \
    WORK_DIR=/tmp/work

COPY prefetch_pdks.py config_check.py run_job.py /app/
# Put the PDKs inside the image (several GB). Makes the image big but every run faster.
RUN python3 /app/prefetch_pdks.py

ENTRYPOINT ["python3", "/app/run_job.py"]
