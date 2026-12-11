# Initialize PipeSight on a new laptop

This is the starting point for continuing development. PipeSight is a local sewer CCTV review app with a Next.js frontend, FastAPI backend, SQLite review state, and YOLO11n inference. It groups defects, marks darkness and blur, imports a camera distance log, exports offline reinspection packets, and verifies coverage from a second pass.

## Quick start on Windows

Install Git, PowerShell, Python 3.11 or 3.12 using `uv`, Node.js 24, and FFmpeg with `ffprobe` and the `libx264` encoder on PATH. GPU support is optional. Open the private repository using the GitHub account that owns it.

```powershell
git clone https://github.com/SolvyrEryx/pipesight.git
cd pipesight
uv venv --python 3.11 .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
uv pip install --python $python --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
uv pip install --python $python -r backend/requirements.txt 'ultralytics==8.3.220' pytest httpx
npm.cmd --prefix frontend ci
```

Download **best.pt** from the repository’s private [handoff release](https://github.com/SolvyrEryx/pipesight/releases/tag/handoff-v1). Save it as `demo-assets/best.pt` in the checkout. It is the checkpoint tested for the demo. Keep its upstream dataset attribution with it.

```powershell
& .\scripts\start-pipesight.ps1 -Python $python -Device cpu -Checkpoint .\demo-assets\best.pt
```

Open [PipeSight](http://127.0.0.1:13137) and sign in with `MW-001` / `123456`. This login is a local fixture. The API is on [localhost port 18137](http://127.0.0.1:18137/docs). The launcher runs without Redis and stores state under `data/local`. On compatible NVIDIA hardware, install CUDA-enabled PyTorch and torchvision in the environment instead, verify `torch.cuda.is_available()`, and launch with `-Device 0`. Tesseract is optional for overlay OCR.

## Re-create the demo

Upload a short sewer MP4 and click **Start scan without location**. Go to **Inspections → Review findings**. Use **Download findings CSV** for the defect review. In the visibility lane, play a highlighted stretch, then **Flag for reinspection**.

Import a UTF-8 camera CSV with `timestamp_sec,distance_m` and an optional pipe ID. Timestamps are relative to that upload. For a controlled demo, select **Simulated demo readings**. The app interpolates between nearby readings and keeps unsupported distances blank. **Download offline handoff** builds a ZIP with the clips, evidence frames, CSV, and `index.html`. Extract the ZIP and open the index offline.

For repeat-pass testing, upload a second clip for the same pipe, give its log the matching pipe ID and the same measured or simulated designation, then open a flagged gap in the original. Choose the second scan, confirm a common distance origin, and compare. Full candidate coverage enables reviewer verification. Partial coverage remains open.

The original development workspace includes the edited Marblehead fixture, the matching simulated camera log and the Sheffield reference pair. To regenerate examples from source, follow [the fixture instructions](workspace/build.md). The notes in that directory preserve the original layout, where `pipesight/` was inside `coderush/`. Substitute the checkout paths above when following those notes. Source video and database rows can be recreated through the UI. Real paired surveys are still needed for accuracy validation.

## Continue developing

- [Progress and tested results](workspace/progress.md)
- [Build, training, data attribution, and test notes](workspace/build.md)
- [Product direction, sources, and datasets](workspace/direction.md)
- [Original development chat](chat-transcript.md)
- [Streamlit fallback source](workspace/README.md)

Frame analysis is in `backend/app/analysis`, distance projection in `backend/app/camera_distance.py`, repeat matching in `backend/app/repeat_pass.py`, and packet building in `backend/app/handoff.py`. The review timeline and repeat comparison are in `frontend/components`. Run backend tests with `& $python -m pytest -q`, then `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run lint`, and `npm.cmd --prefix frontend run test`. The browser suite uses `PIPESIGHT_TEST_VIDEO` and `PIPESIGHT_VISIBILITY_TEST_VIDEO` when set.

The fork is based on Christopher Böbel’s Sewer Inspection AI, upstream commit `5b261e04c21627ce9e99bb3abcb92e095989f973`, under [AGPL-3.0](LICENSE). GitHub visibility is private. Keep code, field footage, datasets and checkpoints under their applicable terms if sharing or deploying this project.
