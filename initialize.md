# Initialize PipeSight on a new laptop

This is the starting point for continuing development. PipeSight is a local sewer CCTV review app with a Next.js frontend, FastAPI backend, SQLite review state, and YOLO11n inference. It groups defects, marks darkness and blur, imports a camera distance log, exports offline reinspection packets, and verifies coverage from a second pass.

## Quick start on Windows

Install Git, PowerShell, `uv`, Node.js 24, and FFmpeg with `ffprobe` and the `libx264` encoder on PATH. The commands below install a Python 3.11 environment. GPU support is optional.

```powershell
git clone https://github.com/SolvyrEryx/pipesight.git
cd pipesight
uv venv --python 3.11 .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
uv pip install --python $python --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
uv pip install --python $python -r backend/requirements.txt 'ultralytics==8.3.220' pytest httpx
npm.cmd --prefix frontend ci
```

Fetch the tested checkpoint from the public GitHub release and verify its checksum:

```powershell
$null = New-Item -ItemType Directory -Force demo-assets
Invoke-WebRequest 'https://github.com/SolvyrEryx/pipesight/releases/download/handoff-v1/best.pt' -OutFile demo-assets/best.pt
$expected = '8c5d574826aed2e8e4c6243e36cad938b08547410e0eac352525f556cdb336e2'
if ((Get-FileHash demo-assets/best.pt -Algorithm SHA256).Hash -ne $expected) { throw 'Checkpoint checksum mismatch.' }
& .\scripts\start-pipesight.ps1 -Python $python -Device cpu -Checkpoint .\demo-assets\best.pt
```

Open [PipeSight](http://127.0.0.1:13137) and sign in with `MW-001` / `123456`. This login is a local fixture. The API is on [localhost port 18137](http://127.0.0.1:18137/docs). The launcher runs without Redis and stores state under `data/local`. On compatible NVIDIA hardware, install CUDA-enabled PyTorch and torchvision in the environment instead, verify `torch.cuda.is_available()`, and launch with `-Device 0`. Tesseract is optional for overlay OCR.

## Re-create the demo

Upload a short sewer MP4 and click **Start scan without location**. Go to **Inspections → Review findings**. Use **Download findings CSV** for the defect review. In the visibility lane, play a highlighted stretch, then **Flag for reinspection**.

Import a UTF-8 camera CSV with `timestamp_sec,distance_m` and an optional pipe ID. Timestamps are relative to that upload. For a controlled demo, select **Simulated demo readings**. The app interpolates between nearby readings and keeps unsupported distances blank. **Download offline handoff** builds a ZIP with the clips, evidence frames, CSV, and `index.html`. Extract the ZIP and open the index offline.

For repeat-pass testing, upload a second clip for the same pipe, give its log the matching pipe ID and the same measured or simulated designation, then open a flagged gap in the original. Choose the second scan, confirm a common distance origin, and compare. Full candidate coverage enables reviewer verification. Partial coverage remains open.

Run `& .\scripts\prepare-demo.ps1` from the checkout for the Marblehead video, edited visibility fixture, and simulated log in `demo-assets`. Upload both videos, give both imports the pipe ID `DEMO-PIPE-07`, and mark both logs simulated. Flag the dark interval in `visibility-edited-demo.mp4`, then choose `marblehead-cctv.mp4` as the repeat. These two versions of the same recording test the workflow. Independent paired surveys are still needed for accuracy validation. [Public footage source](https://resump.org/public-sewer-inspections/)

The checkout includes the training scripts, selection manifest, evaluation, and source links. Download the labeled images again if you want to retrain. The full training dataset, generated runtime state, and machine-specific dependencies are outside the clone. The notes in `workspace/` preserve the original laptop layout, where `pipesight/` was inside `coderush/`. Use this guide for setup, and use [the original build notes](workspace/build.md) for provenance and training commands.

## Continue developing

- [Progress and tested results](workspace/progress.md)
- [Build, training, data attribution, and test notes](workspace/build.md)
- [Product direction, sources, and datasets](workspace/direction.md)
- [Original development chat](chat-transcript.md)
- [Streamlit fallback source](workspace/README.md)

Frame analysis is in `backend/app/analysis`, distance projection in `backend/app/camera_distance.py`, repeat matching in `backend/app/repeat_pass.py`, and packet building in `backend/app/handoff.py`. The review timeline and repeat comparison are in `frontend/components`. Run backend tests with `& $python -m pytest -q`, then `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run lint`, and `npm.cmd --prefix frontend run test`. The browser suite uses `PIPESIGHT_TEST_VIDEO` and `PIPESIGHT_VISIBILITY_TEST_VIDEO` when set.

The fork is based on Christopher Böbel’s Sewer Inspection AI, upstream commit `5b261e04c21627ce9e99bb3abcb92e095989f973`, under [AGPL-3.0](LICENSE). Keep code, field footage, datasets and checkpoints under their applicable terms if sharing or deploying this project.
