# PipeSight project handoff

PipeSight helps sewer CCTV reviewers follow a problem from a source frame to a field decision. It groups candidate defects, surfaces stretches with poor visibility, packages a reinspection request, and compares the flagged stretch against a repeat pass.

## Open the demo

[PipeSight on localhost](http://127.0.0.1:13137) · Demo sign-in `MW-001` / `123456`. If the app is stopped, run `& .\pipesight\scripts\start-pipesight.ps1` from this workspace in PowerShell. [Full build and restart instructions](build.md)

1. Open **Inspections** and select **repeat-demo-original-20da6**. Open **Review findings** and click the flagged **Too dark** stretch.
2. In **Repeat-pass verification**, choose **repeat-demo-followup-20da6.mp4**, confirm the shared metre origin, and click **Compare passes**.
3. Show the metre strip and play the source and repeat excerpts. The footprint covered by repeat samples without a visibility flag is candidate coverage. The reviewer checks the footage before selecting **Verify repeat pass**. Any uncovered metres keep the verification open.
4. For a real camera-distance example, open **sheffield-pipe1-field-excerpt**. The repeat-pass pair uses two versions of the same public recording and a simulated log. It demonstrates the workflow under known inputs. [Real CCTV and tether dataset](https://api.figshare.com/v2/articles/21198070)

## What we built

| Stage | Result |
| --- | --- |
| Data and training | Prepared 500 training, 100 validation, and 100 held-out stills, with filename families and identical images separated. Fine-tuned YOLO11n on the RTX 5060 for 4 min 25 s. On held-out stills it reached 0.344 mAP50 and matched 39 of 123 labeled boxes at the demo threshold. |
| First working demo | Built a local Streamlit app for images and videos with evidence playback, review decisions, and CSV export. Kept this app available as a fallback. |
| Full-stack fork | Built on [Christopher Böbel’s AGPL-3.0 repository](https://github.com/ChrBoebel/sewer-inspection-ai). The fork runs Next.js, FastAPI and SQLite locally. It uses our real GPU checkpoint, an English UI, grouped detections, saved decisions, and timestamped CSV export. |
| Visibility | Added darkness and blur signals to a separate timeline lane. Reviewers can play the evidence, flag an interval, and download its timestamps. Sampled and unsampled stretches are shown separately. |
| Field handoff | Added camera log import and pipe IDs. Interpolates within supported readings and omits unsupported or reversing ranges. Flagged excerpts, JPG evidence, CSVs and a source hash are bundled with a local HTML player. Both example excerpts played in Chrome offline. |
| Repeat-pass verification | Matches two scans by pipe ID and measured/simulated log type. The reviewer confirms a shared distance origin. The comparison intersects the flagged metres with sampled footage outside flagged visibility gaps on the second pass. It displays the two sources side by side and saves confirmation against the specific evidence used. |

[Trained checkpoint](runs/sewer-demo/weights/best.pt) · [Still-image evaluation](runs/sewer-demo/evaluation.json) · [Offline evidence packet](runs/sewer-demo/example-offline-handoff.zip)

## Evidence and limitations

- The Chrome repeat-pass test showed 6.01 m of candidate coverage and 0.00 m still open. It played both clips, verified the pass, and checked the saved verification after a reload. A separate unit test covered a repeat with 3 m still open and a log that reversed direction.
- The Marblehead video test used real CCTV footage, with deliberate edits to the darkness and blur fixture. The repeat demo compares the edited and unedited versions. No genuine follow-up survey of that asset was available.
- The unedited Sheffield excerpt has real tether readings. Its example blurry candidate is at 13.80–16.90 m. An inspector has yet to validate that blur label for us.
- Repeat-pass coverage is sampled and inferred from the imported distance log and the current quality checks. Sparse intervals, unsampled stretches and visible gaps can keep metres open. A verification is tied to the evidence and does not carry over if the relevant inputs change.
- The comparison expects a single-direction repeat excerpt and a shared metre reference. Independent alignment across inconsistent origins is future work. Arc-length distance and a map pin are separate concepts.

## What would earn the strongest demo claim

Show a reviewer finding a blind stretch, a second person receiving the playable packet, and a repeat pass closing the same metre range with evidence. For a pilot, obtain independently recorded surveys of the same pipe, align their start-manhole reference and measure how many previously unusable metres a reviewer can verify. Record time to reach the next decision and retain uncertain stretches in the work queue. [Product direction and dataset shortlist](direction.md)
