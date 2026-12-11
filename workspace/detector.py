"""Local inference and evidence export for the sewer inspection demo."""

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


@dataclass(frozen=True)
class SourceImage:
    name: str
    image: Image.Image


@dataclass(frozen=True)
class Finding:
    finding_id: str
    source_index: int
    class_id: int
    class_name: str
    confidence: float
    box: tuple[int, int, int, int]


CSV_FIELDS = (
    "finding_id", "source_name", "frame_index", "timestamp_sec",
    "class_id", "class_name", "confidence", "x1", "y1", "x2", "y2", "decision",
)


def read_image(name, data):
    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > 12_000_000:
            raise ValueError("Image exceeds 12 megapixels")
        image = ImageOps.exif_transpose(image).convert("RGB")
    return SourceImage(name, image)


def sample_batch(prepared):
    """Select the first distinct test image for each class from the fixed manifest."""
    rows = []
    with (prepared / "manifest.csv").open(encoding="utf-8", newline="") as manifest:
        rows = [row for row in csv.DictReader(manifest) if row["split"] == "test"]

    selected = []
    seen = set()
    for class_id in range(6):
        row = next(
            (row for row in rows if row["image"] not in seen
             and str(class_id) in row["classes"].split()),
            None,
        )
        if row is not None:
            seen.add(row["image"])
            path = prepared / row["image"]
            selected.append(read_image(Path(row["source_image"]).name, path.read_bytes()))
    if not selected:
        raise ValueError("The manifest does not list any held-out sample images")
    return selected


def predict(model, sources, run_id, device="cpu", image_size=416):
    results = model.predict(
        [source.image for source in sources], imgsz=image_size, device=device,
        conf=0.05, max_det=50, verbose=False,
    )
    if len(results) != len(sources):
        raise RuntimeError("The model returned an incomplete batch")
    findings = []
    for index, result in enumerate(results):
        for box in result.boxes.data.cpu().tolist():
            x1, y1, x2, y2, confidence, category = box
            findings.append(Finding(
                f"{run_id}-{len(findings) + 1:03d}", index, int(category),
                result.names[int(category)], confidence,
                (round(x1), round(y1), round(x2), round(y2)),
            ))
    return sorted(findings, key=lambda finding: (-finding.confidence, finding.finding_id))


def draw_finding(source, finding, decision):
    image = source.image.copy()
    draw = ImageDraw.Draw(image)
    color = {"confirmed": "#6ee7b7", "dismissed": "#fca5a5"}.get(decision, "#facc6b")
    draw.rectangle(finding.box, outline=color, width=max(2, round(image.width / 200)))
    return image


def safe_cell(value):
    clean = value.lstrip(" \t\r\n")
    if clean.startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def export_csv(sources, findings, decisions):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(CSV_FIELDS)
    for finding in findings:
        writer.writerow((
            finding.finding_id, safe_cell(sources[finding.source_index].name), "", "",
            finding.class_id, safe_cell(finding.class_name), f"{finding.confidence:.6f}",
            *finding.box, decisions.get(finding.finding_id, "pending"),
        ))
    return output.getvalue().encode("utf-8")
