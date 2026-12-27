"""Stage additional ABO products from backend/ without changing existing listings."""
import argparse
from collections import Counter
from pathlib import Path

from PIL import Image

from .curate_abo_subset import ALLOWED_CATEGORIES, DEFAULT_PER_CATEGORY, iter_records, to_row
from .map_images import build_metadata_index, copy_public_image, read_catalogue, write_catalogue
from .validate_catalogue import validate


def expand(candidates, target: int, stage: Path):
    if target < 1 or (stage.exists() and any(stage.iterdir())):
        raise ValueError("Use a positive target and an empty staging directory.")
    base = Path("data/curated/abo_mvp_catalogue_with_images.csv")
    existing = read_catalogue(base)
    ids = {row["item_id"] for row in existing}
    images = {row["image_id"] for row in existing}
    counts = Counter(row["normalized_category"] for row in existing)
    root = Path("data/external/abo/images")
    index = build_metadata_index(root / "metadata/images.csv.gz", {r["image_id"] for r in candidates})
    added = []
    for row in candidates:
        category = row["normalized_category"]
        image = row["image_id"]
        if counts[category] >= target or not row["item_id"] or row["item_id"] in ids or image in images:
            continue
        if image not in index:
            continue
        source = root / "small" / index[image]["path"]
        try:
            with Image.open(source) as photo:
                photo.load()
        except OSError:
            continue
        path = copy_public_image(source, row, stage / "images")
        row.update(image_available="true", image_path="/product-images/" + path.name,
                   image_source_path=source.as_posix())
        added.append(row)
        ids.add(row["item_id"])
        images.add(image)
        counts[category] += 1
    if added:
        write_catalogue(stage / "additions.csv", added)
    output = stage / base.name
    write_catalogue(output, existing + added)
    report = validate(output)
    if not report["passed"]:
        raise ValueError({key: str(value)[:250] for key, value in report.items() if value})
    print(f"Validated {len(existing)} existing and {len(added)} new products.")
    print({c: counts[c] for c in ALLOWED_CATEGORIES})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-category", type=int, default=DEFAULT_PER_CATEGORY)
    parser.add_argument("--stage", type=Path, default=Path("data/external/abo-stage"))
    args = parser.parse_args()
    records = iter_records(Path("data/external/abo/listings"))
    expand([row for r in records if r.get("item_dimensions") and (row := to_row(r))],
           args.per_category, args.stage)
