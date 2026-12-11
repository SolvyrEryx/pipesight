# Sewer inspection demo

Run a local YOLO11n model on sewer camera images or short videos. Review a candidate's evidence, confirm or dismiss it, and export findings for follow-up. See [direction.md](direction.md) for the hackathon pitch, prior work and development plan.

## Start the app

From this workspace in PowerShell, reuse the existing CUDA Python environment. The app defaults to CPU inference to leave the GPU available for training. Use `SEWER_DEVICE=0` if you prefer GPU inference.

```powershell
$python = Join-Path $env:TEMP 'coderush-sewer-yolo\Scripts\python.exe'
$env:SEWER_DEVICE = '0'  # RTX 5060. Omit on a fresh shell to use CPU.
& $python -m streamlit run .\app.py --server.address 127.0.0.1
```

Open [the local app](http://127.0.0.1:8501). Choose **Open sample batch** for six held-out sewer images or **Upload images** for your own pictures. Select a finding to inspect it, use **Show original image** to view the unmarked source, then confirm or dismiss it. **Download findings CSV** exports all candidates recorded for the current run, including decisions for candidates below the display threshold. A new inspection starts a fresh review. Decisions live in the browser session until exported.

## Review an uploaded video

Video needs FFmpeg and ffprobe on PATH (FFmpeg with the `libx264` encoder) and the PyAV dependency from `requirements.txt`. Choose **Upload video** and select one clip up to 15 MB and 120 seconds. MP4 is the simplest choice. The app also accepts MOV, M4V, AVI, MKV, WebM and MPG. Click **Scan video**, select a clip, and play its excerpt or open **Full source playback**. **Detection frame** jumps to an actual sampled frame. Toggle its box, confirm or dismiss the whole clip, then select **Download clips CSV**.

The scan samples about two frames per second. Nearby same-class detections are matched one-to-one using box overlap and may bridge a single missed sample. Each clip includes up to 0.75 seconds of context at each end. The CSV has one row per group and keeps all groups found above the model's 5% inference floor. The sidebar confidence slider filters by the strongest box in each clip. A camera pan, short appearance, missed prediction or changing view can split or miss a real defect.

Times in the CSV are seconds since the start of the uploaded video, based on decoded presentation timestamps. With a pre-cut excerpt they are relative to that excerpt. `start_sec` and `end_sec` bound the review playback, `first_detection_sec` and `last_detection_sec` bound the matched boxes, and `timestamp_sec` and `frame_index` identify the strongest decoded evidence frame. Box coordinates refer to the displayed video raster, fitted within 1280 × 720. The playable copy preserves timing and uses the video track. Scratch files are created in `.cache/video-review` and the app removes them after each scan or excerpt render.

By default, the app reads `runs/sewer-demo/weights/best.pt` and `prepared/manifest.csv`. Set `$env:SEWER_MODEL_PATH` to use another checkpoint. See [build.md](build.md) for installing dependencies, preparing the data, and training. The original downloaded data stays in `data/sewer-pipe-defects`, the selected subset stays in `prepared`, and model outputs stay in `runs`.

## Data and scope

The manifest selects 500 training, 100 validation, and 100 test images from distinct filename families, with exact duplicate representative files removed. The dataset provides still frames with YOLO annotations. We measured model accuracy on the held-out stills.

In the Chrome walkthrough on the RTX 5060, a 12-second public CCTV excerpt produced 60 detections across 24 frames, grouped into 31 clips. The default 25% display cutoff showed three clips. We checked playback of two clips, exported a confirmation and a dismissal, and exercised corrupt video, a scan with no candidates, and image CSV export. These are workflow checks. [Marblehead public sewer inspections](https://resump.org/public-sewer-inspections/) · [Example video CSV](runs/sewer-demo/example-video-review.csv)

The checkpoint was trained on the RTX 5060 for 15 epochs at 416 px. The training process took 4 minutes 25 seconds. On the 100 held-out images it reached 0.344 mAP50 and 0.150 mAP50–95. At the default 25% confidence cutoff, chosen on validation, it matched 39 of 123 labeled boxes and missed 84 at IoU 0.50. None of the 10 labeled leakage boxes matched at that cutoff. See `runs/sewer-demo/evaluation.json` for the full counts.

Dataset attribution and sources are documented in [build.md](build.md).
