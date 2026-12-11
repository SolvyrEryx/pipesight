"""Validate the source and build a reproducible, family-disjoint YOLO subset."""

import argparse
import csv
import hashlib
import math
import random
import re
import shutil
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from PIL import Image


CLASSES = ("misalignment", "crack", "tree roots", "leakage", "detachment", "obstacle")
SPLITS = ("train", "val", "test")
AUGMENTATION_SUFFIX = re.compile(r"_{1,2}\d{3}$")


@dataclass(frozen=True)
class Sample:
    image: Path
    label: Path
    family: str
    classes: tuple[int, ...]


def read_boxes(label):
    classes = []
    for line in label.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        category, x, y, width, height = map(float, line.split())
        if (
            not all(math.isfinite(value) for value in (category, x, y, width, height))
            or category not in range(len(CLASSES))
            or not (0 <= x <= 1 and 0 <= y <= 1 and 0 < width <= 1 and 0 < height <= 1)
            or min(x - width / 2, y - height / 2) < -0.001
            or max(x + width / 2, y + height / 2) > 1.001
        ):
            raise ValueError("invalid class or normalized box")
        classes.append(int(category))
    if not classes:
        raise ValueError("empty annotation")
    return tuple(classes)


def collect(source):
    families = defaultdict(list)
    problems = []
    for split in SPLITS:
        images = {
            path.stem: path
            for path in sorted((source / "images" / split).iterdir())
            if path.suffix.lower() in {".png", ".jpg", ".jpeg"}
        }
        labels = {path.stem: path for path in (source / "labels" / split).glob("*.txt")}
        for stem in sorted(images.keys() ^ labels.keys()):
            problems.append(f"{split}/{stem}: missing image or label")
        for stem in sorted(images.keys() & labels.keys()):
            try:
                classes = read_boxes(labels[stem])
                with Image.open(images[stem]) as image:
                    image.verify()
            except (OSError, ValueError) as exc:
                problems.append(f"{split}/{stem}: {exc}")
                continue
            family = AUGMENTATION_SUFFIX.sub("", stem)
            families[family].append(Sample(images[stem], labels[stem], family, classes))

    representatives = [
        min(group, key=lambda s: (s.image.stem != family, s.image.relative_to(source).as_posix()))
        for family, group in sorted(families.items())
    ]
    unique = {}
    for sample in representatives:
        with sample.image.open("rb") as image:
            digest = hashlib.file_digest(image, "sha256").digest()
        unique.setdefault(digest, sample)
    print(f"{len(representatives)} filename families; "
          f"{len(representatives) - len(unique)} exact duplicate representatives excluded.")
    for problem in problems:
        print(f"Excluded: {problem}")
    return list(unique.values())


def proportions(total, weights):
    shares = [total * weight / sum(weights) for weight in weights]
    counts = [math.floor(share) for share in shares]
    order = sorted(range(len(weights)), key=lambda i: shares[i] - counts[i], reverse=True)
    for index in order[: total - sum(counts)]:
        counts[index] += 1
    return counts


def select_samples(samples, counts, seed):
    # A multi-label image is stratified by its least common class.
    frequency = Counter(category for sample in samples for category in set(sample.classes))
    strata = defaultdict(list)
    for sample in samples:
        category = min(set(sample.classes), key=lambda cls: (frequency[cls], cls))
        strata[category].append(sample)

    rng = random.Random(seed)
    pools = {split: defaultdict(list) for split in SPLITS}
    for category, items in sorted(strata.items()):
        rng.shuffle(items)
        start = 0
        for split, count in zip(SPLITS, proportions(len(items), (70, 15, 15))):
            pools[split][category] = items[start : start + count]
            start += count

    result = {}
    for split, count in zip(SPLITS, counts):
        buckets = [pools[split][category] for category in sorted(strata)]
        sizes = [len(bucket) for bucket in buckets]
        if count > sum(sizes):
            raise ValueError(f"{split} requested {count} images but only {sum(sizes)} are available")
        quotas = proportions(count, sizes)
        result[split] = [
            sample for bucket, quota in zip(buckets, quotas) for sample in bucket[:quota]
        ]
        present = {category for sample in result[split] for category in sample.classes}
        if len(present) != len(CLASSES):
            raise ValueError(f"{split} lacks classes {sorted(set(range(len(CLASSES))) - present)}")
    return result


def write_dataset(source, output, samples, destination):
    output.mkdir()
    fields = ("split", "family", "classes", "source_image", "source_label", "image", "label")
    with (output / "manifest.csv").open("w", encoding="utf-8", newline="") as manifest:
        writer = csv.DictWriter(manifest, fields)
        writer.writeheader()
        for split, items in samples.items():
            for directory in ("images", "labels"):
                (output / directory / split).mkdir(parents=True, exist_ok=True)
            for index, sample in enumerate(items, 1):
                stem = f"{index:04d}_{sample.image.stem}"
                image = Path("images") / split / (stem + sample.image.suffix)
                label = Path("labels") / split / (stem + ".txt")
                shutil.copyfile(sample.image, output / image)
                shutil.copyfile(sample.label, output / label)
                writer.writerow({
                    "split": split, "family": sample.family,
                    "classes": " ".join(map(str, sorted(set(sample.classes)))),
                    "source_image": sample.image.relative_to(source).as_posix(),
                    "source_label": sample.label.relative_to(source).as_posix(),
                    "image": image.as_posix(), "label": label.as_posix(),
                })
            counts = Counter(category for sample in items for category in sample.classes)
            print(f"{split}: {len(items)} images, {sum(counts.values())} boxes "
                  f"{dict((name, counts[i]) for i, name in enumerate(CLASSES))}")
    config = {
        "path": destination.as_posix(),
        **{split: f"images/{split}" for split in SPLITS},
        "names": list(CLASSES),
    }
    (output / "data.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("prepared"))
    parser.add_argument("--seed", type=int, default=42)
    for split, default in zip(SPLITS, (500, 100, 100)):
        parser.add_argument(f"--{split}-count", type=int, default=default)
    args = parser.parse_args()
    counts = (args.train_count, args.val_count, args.test_count)
    if min(counts) < 1:
        parser.error("all split sizes must be positive")
    source = args.source.resolve()
    output = args.output.resolve()
    if source == output or source in output.parents:
        parser.error("put the prepared dataset outside the source directory")
    if output.exists():
        parser.error(f"{output} already exists. Choose a fresh output directory.")
    try:
        samples = select_samples(collect(source), counts, args.seed)
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".prepare-", dir=output.parent) as staging:
            staged_dataset = Path(staging) / output.name
            write_dataset(source, staged_dataset, samples, output)
            staged_dataset.rename(output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
