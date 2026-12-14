#!/usr/bin/env python3
"""Export the figures of the DL4CV Lecture 4 web note from the slide sources.

Figures that exist as files in the slides' figures/ folder are converted
directly. Figures drawn in TikZ on the slides are cropped from the compiled
deck: each names a slide page and a rough crop box in page fractions
(x0, y0, x1, y1), the logo corner and footer bar are painted white first, and
the crop is trimmed to its non-white content.

    python3 scripts/figures/dl4cv_lecture_04_figures.py PATH/TO/SLIDES_FOLDER
    python3 scripts/figures/dl4cv_lecture_04_figures.py PATH/TO/SLIDES_FOLDER --only pointnet-classification

The slides folder must contain main.pdf and figures/. Requires pdftoppm
(poppler) and Pillow with WebP support.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "figures" / "dl4cv"
PREFIX = "l04-"
DPI = 300
PAD = 10  # pixels of white margin kept around the trimmed content

# Regions blanked on every slide before cropping: the logo corner and the footer bar.
MASKS: list[tuple[float, float, float, float]] = [(0.925, 0.80, 1.0, 1.0), (0.0, 0.945, 1.0, 1.0)]

MAX_WIDTH = 1800  # converted figures wider than this (after trimming) are downscaled

# TikZ figures cropped from the compiled slides. name: (page, (x0, y0, x1, y1))
SLIDE_FIGURES: dict[str, tuple[int, tuple[float, float, float, float]]] = {
    "regular-grid": (8, (0.10, 0.42, 0.95, 0.87)),
    "stereo-depth": (21, (0.05, 0.42, 0.96, 0.80)),
    "point-transformer": (101, (0.03, 0.12, 0.99, 0.84)),
    "attention-graph": (102, (0.705, 0.10, 0.99, 0.75)),
}

# Figures converted from the slides' figures/ folder. name: relative path
FILE_FIGURES: dict[str, str] = {
    # Introduction and 3D representations
    "context": "intro/context.pdf",
    "representations": "intro/representations_4.pdf",
    "multi-view": "representations/multi_view.png",
    "voxels": "representations/voxel_bunny.pdf",
    "large-scale": "representations/point_cloud_village.png",
    # Acquisition
    "lidar": "acquisition/lidar_introduction.pdf",
    "structured-light": "acquisition/structured-light-scanner.jpeg",
    "stereo": "acquisition/stereo.png",
    "event-camera": "acquisition/events.jpeg",
    "event-output": "acquisition/event-camera-and-its-output.pdf",
    # Preprocessing
    "preprocessing": "preprocessing/preprocessing.pdf",
    "sampling": "preprocessing/sampling.png",
    "denoising": "preprocessing/denoising.pdf",
    "compression": "preprocessing/compression.pdf",
    # Approaches
    "traditional": "approaches/traditional_approaches.png",
    "snapnet": "approaches/image_approaches.png",
    "octnet": "approaches/voxel_approaches.png",
    "graph-based": "approaches/bunny_graph.pdf",
    "foundation-models": "approaches/foundation_models.png",
    # PointNet
    "pointnet-classification": "pointnet/Classification_PointNet.pdf",
    "pointnet-segmentation": "pointnet/Segmentation_PointNet.pdf",
    "pointnet-transforms": "pointnet/input_feature_transform.pdf",
    "pointnet-results": "pointnet/Semantic_Segmentation_results_PointNet.png",
    # Graph neural networks
    "beyond-isolated-points": "gnns/Beyond_Isolated_Points_2.pdf",
    "whats-a-graph": "gnns/whats_a_graph.pdf",
    "adjacency-example": "gnns/adjacency_matrix_example.pdf",
    "graph-convolution": "gnns/sensor_graph_three_step.pdf",
    "gnn-composite": "gnns/GNN_composite.pdf",
    "gcn-composite": "gnns/GCN_composite.pdf",
    "message-passing": "gnns/message_passing_5.pdf",
    "gnn-outputs": "gnns/what_todo_GNN_5.pdf",
    # DeepGCNs
    "residual-block": "deepgcns/residual_connection.png",
    "resgcn": "deepgcns/ResGCN.png",
    "dilated-knn": "deepgcns/dilated_agregation.png",
    # Tools
    "open3d-example": "tools_wrapup/example_PointCloud.png",
}


def trim(image: Image.Image) -> Image.Image:
    rgb = image.convert("RGB")
    background = Image.new("RGB", rgb.size, (255, 255, 255))
    difference = ImageChops.difference(rgb, background).convert("L").point(lambda v: 255 if v > 24 else 0)
    box = difference.getbbox()
    if box is None:
        return rgb
    x0, y0, x1, y1 = box
    return rgb.crop((max(x0 - PAD, 0), max(y0 - PAD, 0), min(x1 + PAD, rgb.width), min(y1 + PAD, rgb.height)))


def render_page(pdf: Path, page: int, directory: Path) -> Image.Image:
    stem = directory / f"page-{page:03d}"
    subprocess.run(
        ["pdftoppm", "-r", str(DPI), "-png", "-f", str(page), "-l", str(page), "-singlefile", str(pdf), str(stem)],
        check=True,
    )
    image = Image.open(f"{stem}.png").convert("RGB")
    width, height = image.size
    draw = ImageDraw.Draw(image)
    for x0, y0, x1, y1 in MASKS:
        draw.rectangle((round(x0 * width), round(y0 * height), round(x1 * width), round(y1 * height)), fill="white")
    return image


def render_pdf(pdf: Path, page: int, directory: Path) -> Image.Image:
    stem = directory / f"{pdf.stem}-{page:03d}"
    subprocess.run(
        ["pdftoppm", "-r", str(DPI), "-png", "-f", str(page), "-l", str(page), "-singlefile", str(pdf), str(stem)],
        check=True,
    )
    return Image.open(f"{stem}.png").convert("RGB")


def load_file(path: Path, directory: Path) -> Image.Image:
    if path.suffix.lower() == ".pdf":
        return render_pdf(path, 1, directory)
    image = Image.open(path)
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGBA", image.size, (255, 255, 255, 255))
        image = Image.alpha_composite(background, image)
    return image.convert("RGB")


def shrink(image: Image.Image) -> Image.Image:
    if image.width <= MAX_WIDTH:
        return image
    return image.resize((MAX_WIDTH, round(image.height * MAX_WIDTH / image.width)), Image.LANCZOS)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("slides", type=Path, help="Lecture 4 slides folder (with main.pdf and figures/)")
    parser.add_argument("--only", nargs="*", help="export only these figure names")
    args = parser.parse_args()
    deck = args.slides / "main.pdf"
    if not deck.exists():
        print(f"error: {deck} does not exist", file=sys.stderr)
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    wanted = lambda name: not args.only or name in args.only
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        cache: dict[int, Image.Image] = {}
        for name, (page, (x0, y0, x1, y1)) in SLIDE_FIGURES.items():
            if not wanted(name):
                continue
            if page not in cache:
                cache[page] = render_page(deck, page, directory)
            image = cache[page]
            width, height = image.size
            crop = image.crop((round(x0 * width), round(y0 * height), round(x1 * width), round(y1 * height)))
            save(trim(crop), name, f"slide {page}")
        for name, relative in FILE_FIGURES.items():
            if wanted(name):
                save(shrink(trim(load_file(args.slides / "figures" / relative, directory))), name, relative)
    return 0


def save(image: Image.Image, name: str, origin: str) -> None:
    destination = OUT / f"{PREFIX}{name}.webp"
    image.save(destination, "WEBP", quality=86, method=6)
    print(f"{destination.relative_to(ROOT)}  ({origin})")


if __name__ == "__main__":
    raise SystemExit(main())
