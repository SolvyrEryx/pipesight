# PipeSight build handoff

## Run the full-stack demo

The active demo is the [PipeSight fork](pipesight/), based on Christopher Böbel’s AGPL-3.0 [Sewer Inspection AI](https://github.com/ChrBoebel/sewer-inspection-ai) at commit `5b261e04c21627ce9e99bb3abcb92e095989f973`. The earlier [Streamlit prototype](README.md) remains a tested path for stills and short videos. The original training data, grouped split and checkpoint still live in `data`, `prepared`, and `runs` at the workspace root.

From `E:\AI-KIRO-CODEX\coderush` in PowerShell:

```powershell
& .\pipesight\scripts\start-pipesight.ps1
```

Open [PipeSight](http://127.0.0.1:13137). The API is on [port 18137](http://127.0.0.1:18137/docs). If both are already listening, use the running instance. Use **MW-001 / 123456** to sign in, choose an MP4, and select **Start scan without location** to keep the walkthrough local. From **Inspections**, open the new row, review the evidence frame or play the excerpt, confirm or reject it, and download **Download findings CSV**. The login is a demo fixture. Keep this configuration on localhost.

### Development environment

The launcher defaults to `pipesight\.venv-gpu\Scripts\python.exe`, the existing `runs\sewer-demo\weights\best.pt`, and CUDA device `0`. Both processes bind to localhost. Backend dependencies are in the fork's E: venv, with a Python 3.11 `.pth` pointing to the pre-existing CUDA and Ultralytics environment on C:. Node dependencies, logs, uploaded copies, SQLite, frames and reports stay under the E: checkout. The local launcher uses synchronous jobs and needs neither Redis nor Docker. Maps and optional address lookup require network access. Tesseract is optional and is needed if you want to exercise overlay OCR.

To recreate the GPU environment on this workspace if needed:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD '.cache\uv'
$env:NPM_CONFIG_CACHE = Join-Path $PWD '.cache\npm'
$legacy = Join-Path $env:TEMP 'coderush-sewer-yolo\Lib\site-packages'
uv venv --python 3.11 pipesight/.venv-gpu
Set-Content -Encoding ascii pipesight/.venv-gpu/Lib/site-packages/existing-cuda.pth $legacy
uv pip install --python pipesight/.venv-gpu/Scripts/python.exe 'fastapi==0.141.1' 'uvicorn[standard]>=0.34,<1.0' 'python-multipart>=0.0.20,<1.0' 'redis>=5.2,<7.0' 'rq>=2.0,<3.0' 'pytesseract>=0.3.10,<1.0' pytest httpx
npm.cmd --prefix pipesight/frontend ci
& .\pipesight\scripts\start-pipesight.ps1
```

With a different compatible Python environment, install the fork's `backend/requirements.txt` and `backend/requirements-ml.txt`, then pass its interpreter with `-Python`. Pass `-Device cpu` to run without CUDA or `-Checkpoint` to use an alternate trusted checkpoint. The English frontend explicitly selects `pipesight-yolo11n`. Its registry uses 416 px and the six names from our checkpoint. The scanner targets 2 FPS and caps the sample count at 240. For longer videos it spreads the samples across the run. The fork's OpenCV sampler estimates video offsets from the reported FPS, so use constant-frame-rate footage for precise demo timestamps.

### Implemented in the fork

- Added the trained YOLO11n model to the upstream detector registry and kept its checkpoint outside the source tree. Matching uses class, time, and box overlap with one hit per track per sampled frame.
- Translated the reviewer-facing screens and added a location-free scan path. The original map, saved reviews, and JSON report are still available.
- Added a per-inspection CSV download to the review board. It reads saved events and includes the original filename, numeric start/end and evidence times in seconds, evidence frame, confidence, detection count, decision and note. The player opens around the finding with a short context window.
- The **Visibility timeline** shows dark and blurry ranges separately from defect candidates. Select a colored range to play the source around it and inspect the representative frame and score. **Flag for reinspection** saves that range in SQLite. **Download reinspection CSV** exports only reviewer-flagged ranges. Removing a flag removes its row from the next export. Scanning again with identical ranges preserves their flags.
- **Import camera log** adds metres along the pipe to the selected range, evidence frame, and reinspection CSV. Upload a UTF-8 CSV containing `timestamp_sec,distance_m` in chronological order. Timestamps count from the uploaded clip's start. Pipe ID is optional. Flag simulated data explicitly. We interpolate inside recorded readings, up to five seconds apart, and omit a range if it crosses a reversal or unsupported interval. The value is distance along the camera log's reference, independent of the map. When no map pin exists, the overview presents inspection details and an optional **Add map pin** action.
- **Download offline handoff** builds a ZIP of flagged clips with short context, evidence JPEGs, the reinspection CSV, the normalized camera log when supplied, a source-hash manifest and an offline `index.html`. Extract it before opening the index. Excerpts are silent and times in the CSV refer to the uploaded original. The manifest includes the relative paths and start/end of each packaged clip.
- Keep real operator footage and model artifacts out of git. Credit the upstream code, preserve its license and notices, and report the open-source base and your changes in the submission.

### Rehearse and verify

The Chrome test used a 12-second excerpt from the [Marblehead public sewer inspections page](https://resump.org/public-sewer-inspections/). On the RTX 5060 and at the fixed 25% box threshold, six detections produced three candidate findings. The test played the video, confirmed one candidate, rejected another, wrote review notes, and checked the downloaded CSV against the saved review. An additional browser walkthrough verified that decisions survived a page reload. See [the exported CSV](runs/sewer-demo/example-fork-review.csv). These checks establish the review workflow. The public sample provides no defect ground truth for the checkpoint.

The visibility test uses an [edited copy of the same clip](.cache/video-tests/visibility-edited-demo.mp4). Darkness was applied from 2 to 5 seconds and blur from 6 to 9 seconds. PipeSight surfaced 1.752–4.755 s and 5.756–8.759 s from sampled frames, mapped to 15.50–21.51 m and 23.51–29.52 m on the [simulated demo log](.cache/video-tests/simulated-camera-distance.csv). The same clip without edits produced no sustained visibility flags. The browser test played the dark clip, imported the log, flagged both ranges, verified the CSV and ZIP downloads, reloaded the page, and removed and restored a flag. Both packaged clips played in Chrome with networking turned off. [Reinspection CSV](runs/sewer-demo/example-reinspection.csv) · [Offline demo ZIP](runs/sewer-demo/example-offline-handoff.zip)

For the real-log walkthrough, open **sheffield-pipe1-field-excerpt** under **Inspections**. We used seconds 34–46 of Pipe1 from Edwards et al., University of Sheffield, and rebased the authors’ numbered tether readings to the start of that excerpt. PipeSight suggested a blurry range at 1.680–9.840 seconds, corresponding to 13.80–16.90 m in the recorded log. The range was flagged and the API returned a handoff. The blur flag still needs inspector verification. The dataset is CC BY-NC-SA 4.0. [Video excerpt](data/sheffield-pipe-odometry/sheffield-pipe1-field-excerpt.mp4) · [Matched distance CSV](data/sheffield-pipe-odometry/sheffield-pipe1-field-distance.csv) · [Dataset record](https://api.figshare.com/v2/articles/21198070)

The detector measures brightness and sharpness in the center of each sampled frame. It requires at least two adjacent affected samples for a gap. It checks a short window around each sample, with longer unsampled spans shown as such. Sharpness is based on Laplacian variance on a fixed grayscale raster. These are heuristic flags for a reviewer. A sampled stretch can still contain unusable footage or missed defects.

To rerun all three browser tests against the local services, point them at local copies of both clips. The test can scan without sending footage or its address to an external service.

```powershell
$env:PIPESIGHT_TEST_VIDEO = Join-Path $PWD '.cache\video-tests\marblehead-cctv.mp4'
$env:PIPESIGHT_VISIBILITY_TEST_VIDEO = Join-Path $PWD '.cache\video-tests\visibility-edited-demo.mp4'
$env:PIPESIGHT_TEST_BROWSER = 'chrome'
$env:PIPESIGHT_HANDOFF_ZIP = Join-Path $PWD 'runs\sewer-demo\example-offline-handoff.zip'
npm.cmd --prefix pipesight/frontend run e2e -- --workers=1
```

To regenerate the labeled edited fixture from a local copy of the public excerpt:

```powershell
ffmpeg -i .cache/video-tests/marblehead-cctv.mp4 -vf "eq=brightness=-0.75:enable='gte(t,2)*lt(t,5)',gblur=sigma=14:enable='gte(t,6)*lt(t,9)'" -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart .cache/video-tests/visibility-edited-demo.mp4
```

From `pipesight`, run `& .\.venv-gpu\Scripts\python.exe -m pytest -q`. From `pipesight/frontend`, run `npm run typecheck`, `npm run test`, and `npm run lint`.

The sections below document the original prototype and the data/training procedure. Use the fork instructions above for the current demo.

## Original prototype and model training

## Start here

**Build a local inspection review app that takes sewer images or camera footage, runs a fine-tuned YOLO detector, and lets an inspector review and export the findings.** The development handoff starts at the workspace root. The source data is already here and the feasibility run established that training works. App implementation and demo checkpoint training start here.

The user is a sanitation inspector reviewing imagery already captured by a pipe camera. The model locates suspected defects and the inspector checks the evidence before a maintenance crew acts. Demo this interaction on real, labeled sewer images. A deployable utility system and claims about reduced overflows would require a field evaluation.

The [Code Rush rules](https://code-rush-20.vercel.app/#faq) require the original demo to be developed at the event. The dataset and feasibility checks are preparation. See [the event notes](read.md) for the published schedule. Use the actual event briefing to set the implementation deadline.

### Implementation order

1. **Preflight and prepare data.** Reuse the verified environment if it still exists. Run the split preparation, check the class counts, and start a short YOLO run immediately. Confirm that it writes a checkpoint that can make a prediction.
2. **Get one image all the way through.** Run the model on a local sewer image and display the original, the overlay, and a finding row with its class and confidence. If training is still running, wire the interface against a clearly labeled fixture and switch it to real predictions before acceptance.
3. **Finish the still-image demo.** Add the local sample batch, review decisions, and CSV download. Run the whole flow through the interface and keep this path runnable as you work on video.
4. **Add local video input.** Upload a short clip, sample it, and link each finding to its timestamp. Use this path in the presentation once it works with a clip you can show.
5. **Freeze the demo.** Select the checkpoint and confidence threshold on validation, run the held-out test, and rehearse the reviewer flow. Keep the final preparation manifest, checkpoint, and an example CSV together with the run instructions.

**Minimum handoff to the judges:** A runnable local app with one held-out image batch, actual predictions from a freshly trained checkpoint, a reviewer decision, and a CSV that preserves the source evidence. Video is the next deliverable. Optional grouping of repeated findings comes after the core flow. The project scope is the original defect detector and review workflow.

## Inputs available

The source dataset is [SRuibo/Sewer-pipe-defects](https://huggingface.co/datasets/SRuibo/Sewer-pipe-defects/tree/7fafcbe676aad60f38d8fe39cde93cf599f8362e), pinned at `7fafcbe676aad60f38d8fe39cde93cf599f8362e`. It was selected and augmented from Sewer-ML for a published study. All 1,952 image/label pairs, roughly 2.37 GB, were downloaded to this workspace. The source layout is:

```text
data/sewer-pipe-defects/Sewer pipe defects/
  classes.txt
  images/train/       1,561 images
  images/val/           193 images
  images/test/          198 images
  labels/train/
  labels/val/
  labels/test/
```

On a different machine, restore the same revision with the Hugging Face CLI. Run this from the project root and allow at least 2.4 GB of free space for the source files. Keep a local copy for the event so the demo can run without downloading its data.

```powershell
hf download SRuibo/Sewer-pipe-defects --repo-type dataset --revision 7fafcbe676aad60f38d8fe39cde93cf599f8362e --local-dir data/sewer-pipe-defects --max-workers 8
```

Label files use YOLO's normalized `class_id center_x center_y width height` format. Keep the source class order. The source has 2,467 annotated boxes across the six classes. Leakage and detachment have fewer examples than misalignment, so check class counts when forming a smaller split.

| ID | Dataset code | Display name |
|---|---|---|
| 0 | CK | Misalignment |
| 1 | PL | Crack |
| 2 | SG | Tree roots |
| 3 | SL | Leakage |
| 4 | TL | Detachment |
| 5 | ZW | Obstacle |

The set contains still images, including augmented variants. Use still-image batches for the default demo. Support video uploaded by the user and use actual video for the live presentation only if usable footage is available and you have permission to show it. If you make a reel from the dataset frames, label it **Reel made from still images**. It can exercise video ingestion and seeking. It cannot validate tracking across a real inspection. Show a timestamp for video findings, and show distance along the pipe only when the input supplies measurements.

Keep the source files unchanged and credit the dataset authors. The Hugging Face card says CC BY 4.0, and the paper identifies Sewer-ML as the source. The upstream Sewer-ML dataset is listed as CC BY-NC-SA 4.0 in the model authors’ documentation. Preserve both notices and check the applicable terms before redistributing the dataset or checkpoints. [Dataset paper and class definitions](https://doi.org/10.1371/journal.pone.0330677) · [Upstream licensing notes](https://github.com/JoakimHaurum/MSHViT#contributing)

## Development preflight

Run the PowerShell commands below from the workspace root and keep the same terminal for the commands that use these variables. On the machine used for the feasibility check, the CUDA environment already contains the correct build of PyTorch. Install Streamlit into the app environment when needed.

```powershell
$source = (Resolve-Path -LiteralPath '.\data\sewer-pipe-defects\Sewer pipe defects').Path
$python = Join-Path $env:TEMP 'coderush-sewer-yolo\Scripts\python.exe'
$weights = Join-Path $env:TEMP 'coderush-sewer-smoke\yolo11n.pt'
Test-Path -LiteralPath $python
Test-Path -LiteralPath $weights
if (Test-Path -LiteralPath $python) {
    & $python -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
}
```

To reuse that environment for the app, install the UI dependency:

```powershell
uv pip install --python $python streamlit
```

If the temporary environment is gone, create one in the project. This CUDA example targets the RTX 5060. Use the [PyTorch selector](https://pytorch.org/get-started/locally/) if the machine differs.

```powershell
uv venv .venv --python 3.11
$python = (Resolve-Path -LiteralPath '.\.venv\Scripts\python.exe').Path
uv pip install --python $python --index-url https://download.pytorch.org/whl/cu128 "torch==2.8.0" "torchvision==0.23.0"
uv pip install --python $python "ultralytics==8.3.220" streamlit
& $python -c "import torch; print(torch.cuda.is_available())"
```

For a CPU-only fallback, reuse the verified environment at `%TEMP%\coderush-sewer-yolo-cpu\Scripts\python.exe` or install `torch==2.9.1`, `torchvision==0.24.1`, `ultralytics==8.3.220`, and Streamlit from PyPI into a fresh environment. Use the local official starting weights if available. Otherwise download the official [YOLO11n weights](https://huggingface.co/Ultralytics/YOLO11/blob/main/yolo11n.pt) or pass `yolo11n.pt` to Ultralytics so it can fetch them. Budget time for setup if building on a different computer. The CUDA package download took about 10 minutes in the feasibility check.

## Prepare the dataset and train

### 1. Implement `prepare_data.py`

1. Match images to labels by stem and decode the images. Validate five finite values per nonempty label row, integer class IDs from 0 to 5, and positive normalized boxes. Check that box corners stay within the image, allowing for rounding. Report missing or invalid labels. Only treat a frame as a negative when the source or a reviewer confirms the absence of target defects.
2. Re-split by source image family before training. A filename check found **234 families appearing in more than one supplied split**. For example, `00000144_000.png` appears in test while its matching family appears in train. Group by stem after stripping a trailing one- or two-underscore suffix followed by exactly three digits, such as `_000` or `__001`. Keep the class prefix and other digits. This identified 1,111 candidate families. Check near-duplicates if time permits. If original inspection IDs can be established, group by inspection ID as well.
3. Keep one representative image per family for the first pass. Prefer the unsuffixed image when it exists and break ties by a stable source path. Pair it with its own labels, because boxes may change with augmentation. Assign the families to fixed, approximately class-balanced 70/15/15 pools with seed 42. Select **500 train, 100 validation, and 100 test** as the first training set. Check that each split represents all six classes. If you expand the model later, add more from the training pool and keep the selected validation and test families fixed.
4. Write `prepared/data.yaml`, YOLO-format `images/{train,val,test}` and `labels/{train,val,test}` directories, and `prepared/manifest.csv`. Give each pair the same destination stem and handle collisions explicitly. Record the source image and label paths, family key, assigned split, chosen classes, and destination paths. Print the number of images and boxes by class and split, plus any excluded files. The app uses the manifest to find its local demo samples.
5. If the dataset is incomplete on another machine, reduce the split sizes and report the actual counts. If validation shows that six classes are too ambitious, narrow the scope to two or three classes and make that clear in the app. For a reduced-class model, use contiguous class IDs and skip files with only out-of-scope annotations unless a reviewer has verified how they should be used.

The paper selected defect-bearing images, so clean-pipe and field false-alarm performance need separate examples. Report control results separately if you obtain reviewed clean-pipe frames. Do not use adjacent frames or offline augmentations as independent test cases.

Implement this command-line interface so the handoff can be repeated from a clean workspace:

```powershell
& $python .\prepare_data.py --source $source --output prepared --seed 42 --train-count 500 --val-count 100 --test-count 100
```

### 2. Train and verify YOLO11n

Use Python 3.11 and Ultralytics YOLO11n. Fine-tune the official general-purpose `yolo11n.pt` weights. App inference uses the resulting checkpoint and the class mapping in its metadata. The RTX 5060 has about 8 GB of VRAM. Start with batch 8 and a 416 px input for the demo run.

Create `prepared/data.yaml` for the regrouped dataset. Use an absolute root path and relative split paths. This example assumes all six classes.

```yaml
path: E:/path/to/prepared
train: images/train
val: images/val
test: images/test
names: [misalignment, crack, tree roots, leakage, detachment, obstacle]
```

Run a one-epoch smoke test first, then train a small demo checkpoint.

```powershell
$yolo = Join-Path (Split-Path -Parent $python) 'yolo.exe'
if (-not (Test-Path -LiteralPath $weights)) { $weights = 'yolo11n.pt' }
$device = '0'
$batch = 8
$demoSize = 416
# CPU fallback: use $device = 'cpu', $batch = 4, and $demoSize = 320.
& $yolo detect train "model=$weights" data=prepared/data.yaml epochs=1 imgsz=320 "batch=$batch" workers=0 "device=$device" project=runs name=smoke plots=False amp=False
& $yolo detect train "model=$weights" data=prepared/data.yaml epochs=15 "imgsz=$demoSize" "batch=$batch" workers=0 "device=$device" project=runs name=sewer-demo seed=42 amp=False
```

Read the run log for the actual checkpoint path. Ultralytics may increment run directory names on repeat runs. Point the app at the chosen run's `weights/best.pt`. Use validation to decide whether to keep this model, train longer, or narrow the classes. If GPU memory is tight, reduce the batch size first. If tiny cracks are missed and time allows, test a larger input on validation.

Run the final evaluation after choosing the model. Use the actual checkpoint path and its input size.

```powershell
$checkpoint = (Resolve-Path -LiteralPath '.\runs\sewer-demo\weights\best.pt').Path
& $yolo detect val "model=$checkpoint" data=prepared/data.yaml split=test "imgsz=$demoSize" "batch=$batch" workers=0 "device=$device"
```

Keep the successful training command, manifest, checkpoint, and metrics. See the [Ultralytics training reference](https://docs.ultralytics.com/modes/train/) and its [dataset format](https://docs.ultralytics.com/datasets/detect/).

## Demo application

Use a single local Streamlit page and a separate Python inference module. Keep review state for the browser session and use a CSV as the handoff to the maintenance team.

| File | Responsibility |
|---|---|
| `prepare_data.py` | Validate source pairs, keep image families together, and write the YOLO dataset and manifest. |
| `detector.py` | Load the configured checkpoint once and run predictions on decoded images. Return finding records independently of the UI. |
| `app.py` | Choose inputs, run inspection, display evidence, save review decisions for the session, and generate the CSV. Add a small video module if the decoder logic needs its own file. |
| `requirements.txt` and `README.md` | Recreate the tested Python environment and run the exact demo on the intended machine. Document the separate CUDA install when needed. |

### Screen and main interaction

1. **Choose an input.** Give the user an **Open sample batch** button and allow local image uploads. Pick a small batch from the manifest with the model and threshold already frozen. Display the source name and use a clear **Run inspection** action.
2. **Review the result.** Put the current image or video frame next to a findings list. A finding shows the predicted class, confidence, and timestamp for video. Clicking the finding selects its frame. Show the overlay with a toggle for the original, and include **Confirm** and **Dismiss** actions. A successful run with zero candidates should show **No candidates at this threshold**. Use separate states for missing checkpoint, invalid input, processing, and completed inspection.
3. **Export the decisions.** Let the reviewer download a CSV of findings. Use these decisions consistently across the list and export: `pending`, `confirmed`, `dismissed`. A shot of the overlay is a preview; keep the original source file available for inspection.

### Records and state

- Keep one finding record per model box. Store a stable `finding_id` within the inspection run, the source name, frame index where applicable, `timestamp_sec` where applicable, class ID and name, model confidence in 0–1, box coordinates `x1,y1,x2,y2` in original-image pixels, and review decision. Include distance along the pipe when a real measurement accompanies the footage. Otherwise leave it blank.
- Keep results and decisions in session state. Give each explicit analysis run its own ID. Changing the display threshold, selecting a different finding, and exporting should reuse the run's results and preserve decisions. Replacing the input or explicitly re-running creates a new run. Cache the loaded model by checkpoint path so clicking a review button does not reload it.
- CSV column order for the demo: `finding_id,source_name,frame_index,timestamp_sec,class_id,class_name,confidence,x1,y1,x2,y2,decision`. Leave frame and time blank for still images. Escape filenames safely for spreadsheets and write a proper CSV with headers even when a run has zero results.

### Video path

Once the image path works, accept a short local MP4 and sample about two frames per second with FFmpeg or OpenCV. Keep the decoder timestamps in seconds relative to the start of playback. For variable-frame-rate clips, use decoded timestamps or plainly label a fixed-interval approximation. Show progress and report the portion analyzed if you process only part of a clip. Each result must open the actual sampled frame or an offset in the playable source video. Test unreadable footage and a clean result separately.

Grouping is optional. If attempted, group only detections with support for the same appearance and nearby timestamps, and keep the underlying findings available to the reviewer. Report the output as **candidate findings** throughout the UI. Physical defect counts would require tracking validation on real videos.

### Run locally

Use a configurable checkpoint location so the app can be restarted with the final run without editing code. The example uses an environment variable. Set it in the terminal running Streamlit.

```powershell
$env:SEWER_MODEL_PATH = $checkpoint
& $python -m streamlit run .\app.py --server.address 127.0.0.1
```

## Acceptance and presentation

| Check | Evidence to capture |
|---|---|
| Data split | Print counts and per-class support. Verify that no normalized filename family is shared across train, validation, and test. Check one image against the boxes from its label file. |
| Checkpoint | Reload the actual trained weights in the app. Confirm the class names and show a result from a sample image once network access is disabled. |
| Reviewer flow | Open a source image, confirm one finding, dismiss another, change the threshold, and download the CSV. Verify the decisions and coordinates survive the UI changes and the export rows refer to the right source. |
| Recovery | Try a missing checkpoint, unreadable input, or a successful scan with no candidates. Give the operator a clear next action or status. If video ships, verify a finding’s timestamp against source playback. |
| Held-out evaluation | With model and cutoff frozen, record split sizes, per-class support, mAP50–95, and recall or missed boxes at the selected operating threshold and stated IoU. If you report counts manually, match predicted and labeled boxes one-to-one by class. The still-image trial measures performance on this split. |

For the pitch, show **source → candidate → reviewer decision → export**. Use one clear example and one questionable finding. If you have a labeled video subset, report how many frames the shortlist asked the reviewer to inspect and count the missed labeled findings in that subset. Otherwise present the held-out image results and describe the video review as a functional walkthrough. End by naming the inspector's decision the tool helps with and the evidence a utility pilot would need.

## Feasibility check on this machine

- The local download matched the source manifest's file sizes. All 1,952 images passed integrity verification and matched their label files. All six classes are present, with no empty labels, invalid rows, or boxes outside the image beyond rounding tolerance.
- Both the RTX 5060 and the Intel i5-12400F completed a two-epoch YOLO11n smoke test with 72 training and 24 validation images drawn from different filename families. Both runs saved and reloaded `best.pt` and ran inference on a validation image. Each small check took about 25–26 seconds after imports. Input was 320 px, with batches of 8 on CUDA and 4 on CPU, and mosaic disabled.
- Validation mAP50 was 0.0033 on CUDA and 0.0066 on CPU after those two epochs. These tiny checks confirm the training path. Train a fresh demo checkpoint on the larger, regrouped subset and measure its held-out performance before presenting detection results.
- The working feasibility environments on this machine are under `%TEMP%\coderush-sewer-yolo` for CUDA and `%TEMP%\coderush-sewer-yolo-cpu` for CPU, with Python at each environment's `Scripts\python.exe`. The official starting weights are at `%TEMP%\coderush-sewer-smoke\yolo11n.pt`. These temporary paths are optional conveniences on this machine. Use the install instructions above when using a different computer or when the temporary files are gone.
