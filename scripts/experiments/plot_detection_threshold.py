"""Generate single-column B&W-legible detection-threshold figure (SVG + PNG).

Reads `comparison_results.json` produced by `scripts.experiments.compare_verification`
(or runs `compare_verification` if `--input` is omitted) and writes:
  - `docs/figures/detection_threshold.svg`
  - `docs/figures/detection_threshold.png` (when PySide6 QtSvg is available)

Usage:
    .venv/bin/python -m scripts.experiments.plot_detection_threshold --input path/to/comparison_results.json
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import sys
import tempfile
from pathlib import Path

from scripts.experiments.compare_verification import run_comparison

PARTIAL_CASES = (
    "partial_wipe_0_05pct",
    "partial_wipe_0_1pct",
    "partial_wipe_1pct",
    "partial_wipe_10pct",
    "partial_wipe_50pct",
)
X_TICKS = (0.0005, 0.001, 0.01, 0.10, 0.50)
X_TICK_LABELS = ("0.05%", "0.1%", "1%", "10%", "50%")


def _analytical_prob(total_blocks: int, dirty_fraction: float, sample_count: int) -> float:
    dirty_blocks = max(1, round(total_blocks * dirty_fraction))
    if sample_count <= 0:
        return 0.0
    if sample_count > total_blocks - dirty_blocks:
        return 1.0
    p_zero = math.comb(total_blocks - dirty_blocks, sample_count) / math.comb(total_blocks, sample_count)
    return 1.0 - p_zero


def _extract_series(payload: dict) -> dict:
    by_size = {run["size_label"]: run for run in payload["sizes"]}
    if "16 MiB" not in by_size or "512 MiB" not in by_size:
        raise ValueError("comparison_results.json must include both '16 MiB' and '512 MiB' runs")

    def points_for_curve(curve_list: list[dict], res_list: list[dict]) -> list[dict]:
        curve_map = {c["case"]: c for c in curve_list}
        res_map = {r["case"]: r for r in res_list}
        pts = []
        for case in PARTIAL_CASES:
            c = curve_map[case]
            r = res_map[case]
            pts.append(
                {
                    "case": case,
                    "x": c["surviving_fraction"],
                    "m1": c["m1_entropy_detection_rate"] * 100.0,
                    "m2_sampled": c["m2_exact_sampled_detection_rate"] * 100.0,
                    "m2_full": 100.0 if r["method2_exact_full"]["verdict"] == "DIRTY" else 0.0,
                    "m3_photorec": (
                        100.0
                        if r["method3_recovery_scan"]["per_engine"].get("photorec", {}).get("candidates_found", 0) > 0
                        else 0.0
                    ),
                    "k": c["sample_count"],
                    "sampled_fraction": c.get("sampled_fraction"),
                    "trials": c["trials"],
                    "total_blocks": c["total_blocks"],
                }
            )
        return pts

    out = {
        "16 MiB": points_for_curve(by_size["16 MiB"]["detection_threshold_curve"], by_size["16 MiB"]["results"]),
        "512 MiB": points_for_curve(by_size["512 MiB"]["detection_threshold_curve"], by_size["512 MiB"]["results"]),
    }
    if "2 GiB" in by_size:
        run_2g = by_size["2 GiB"]
        out["2 GiB"] = points_for_curve(run_2g["detection_threshold_curve"], run_2g["results"])
        if run_2g.get("legacy_detection_threshold_curve"):
            out["2 GiB legacy"] = points_for_curve(run_2g["legacy_detection_threshold_curve"], run_2g["results"])
    return out


def render_svg(payload: dict) -> str:
    series = _extract_series(payload)
    pts_16m = series["16 MiB"]
    pts_512m = series["512 MiB"]
    pts_2g = series.get("2 GiB")
    pts_2g_leg = series.get("2 GiB legacy")
    trials = pts_512m[0]["trials"]

    # Single-column publication geometry with dedicated legend panel below axis
    width, height = 560, 492
    margin_l, margin_r, margin_t, margin_b = 58, 22, 34, 176
    plot_w = width - margin_l - margin_r
    plot_h = height - margin_t - margin_b

    x_min_log = math.log10(0.00030)
    x_max_log = math.log10(0.78)

    def sx(frac: float) -> float:
        lx = math.log10(max(1e-6, frac))
        return margin_l + ((lx - x_min_log) / (x_max_log - x_min_log)) * plot_w

    def sy(pct: float) -> float:
        inner_top = margin_t + 10
        inner_h = plot_h - 20
        return inner_top + (1.0 - pct / 100.0) * inner_h

    def polyline(points: list[tuple[float, float]]) -> str:
        return " ".join(f"{x:.2f},{y:.2f}" for x, y in points)

    el: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Helvetica">',
        f'  <rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
        f'  <text x="{margin_l + plot_w / 2:.1f}" y="20" text-anchor="middle" '
        f'font-size="12.5" font-weight="bold" fill="#111111">'
        f'Detection Probability vs. Surviving Unwiped Fraction (4 KiB blocks, {trials} trials/pt)</text>',
    ]

    # Subtle grayscale gridlines
    for y_val in (0, 20, 40, 60, 80, 100):
        yy = sy(y_val)
        el.append(
            f'  <line x1="{margin_l}" y1="{yy:.2f}" x2="{margin_l + plot_w}" y2="{yy:.2f}" '
            f'stroke="#dddddd" stroke-width="0.8" stroke-dasharray="2,2"/>'
        )
        el.append(
            f'  <text x="{margin_l - 8}" y="{yy + 3.5:.2f}" text-anchor="end" '
            f'font-size="10" fill="#222222">{y_val}%</text>'
        )

    for xv, xlabel in zip(X_TICKS, X_TICK_LABELS):
        xx = sx(xv)
        el.append(
            f'  <line x1="{xx:.2f}" y1="{margin_t}" x2="{xx:.2f}" y2="{margin_t + plot_h}" '
            f'stroke="#dddddd" stroke-width="0.8" stroke-dasharray="2,2"/>'
        )
        el.append(
            f'  <line x1="{xx:.2f}" y1="{margin_t + plot_h}" x2="{xx:.2f}" y2="{margin_t + plot_h + 4}" '
            f'stroke="#111111" stroke-width="1"/>'
        )
        el.append(
            f'  <text x="{xx:.2f}" y="{margin_t + plot_h + 16}" text-anchor="middle" '
            f'font-size="10" fill="#222222">{xlabel}</text>'
        )

    # Analytical hypergeometric curves
    log_xs = [
        10 ** (math.log10(0.00042) + i * (math.log10(0.55) - math.log10(0.00042)) / 60.0)
        for i in range(61)
    ]
    anal_series = [pts_16m, pts_512m]
    if pts_2g is not None:
        anal_series.append(pts_2g)
    if pts_2g_leg is not None:
        anal_series.append(pts_2g_leg)
    for pts in anal_series:
        anal_pts = [
            (sx(x), sy(_analytical_prob(pts[0]["total_blocks"], x, pts[0]["k"]) * 100.0))
            for x in log_xs
        ]
        el.append(
            f'  <polyline fill="none" stroke="#999999" stroke-width="1.0" stroke-dasharray="1.5,2.5" '
            f'points="{polyline(anal_pts)}"/>'
        )

    # M2 Full (100%) line
    m2f_pts = [(sx(p["x"]), sy(p["m2_full"])) for p in pts_512m]
    el.append(
        f'  <polyline fill="none" stroke="#000000" stroke-width="2.0" points="{polyline(m2f_pts)}"/>'
    )

    # M3 Recovery (PhotoRec, PDF target) line
    m3_pts = [(sx(p["x"]), sy(p["m3_photorec"])) for p in pts_512m]
    el.append(
        f'  <polyline fill="none" stroke="#333333" stroke-width="1.6" stroke-dasharray="7,3.5" '
        f'points="{polyline(m3_pts)}"/>'
    )

    # 16 MiB capacity_aware (k=58)
    s16_pts = [(sx(p["x"]), sy(p["m2_sampled"])) for p in pts_16m]
    el.append(
        f'  <polyline fill="none" stroke="#555555" stroke-width="1.5" stroke-dasharray="2.5,2.5" '
        f'points="{polyline(s16_pts)}"/>'
    )

    # 2 GiB legacy_capped (k=512), if present
    if pts_2g_leg is not None:
        leg_pts = [(sx(p["x"]), sy(p["m2_sampled"])) for p in pts_2g_leg]
        el.append(
            f'  <polyline fill="none" stroke="#666666" stroke-width="1.6" stroke-dasharray="6,2.5,1.5,2.5" '
            f'points="{polyline(leg_pts)}"/>'
        )

    # 512 MiB capacity_aware (k=1311)
    s512_pts = [(sx(p["x"]), sy(p["m2_sampled"])) for p in pts_512m]
    el.append(
        f'  <polyline fill="none" stroke="#333333" stroke-width="1.8" stroke-dasharray="5,3" '
        f'points="{polyline(s512_pts)}"/>'
    )

    # 2 GiB capacity_aware (k=2622)
    if pts_2g is not None:
        s2g_pts = [(sx(p["x"]), sy(p["m2_sampled"])) for p in pts_2g]
        el.append(
            f'  <polyline fill="none" stroke="#000000" stroke-width="2.2" points="{polyline(s2g_pts)}"/>'
        )

    # Markers at 100% (M3 open diamond surrounding M2 Full filled square)
    for p in pts_512m:
        px, py = sx(p["x"]), sy(p["m2_full"])
        el.append(
            f'  <polygon points="{px:.2f},{py - 5.8:.2f} {px + 5.8:.2f},{py:.2f} '
            f'{px:.2f},{py + 5.8:.2f} {px - 5.8:.2f},{py:.2f}" '
            f'fill="#ffffff" stroke="#111111" stroke-width="1.4"/>'
        )
        el.append(
            f'  <rect x="{px - 2.5:.2f}" y="{py - 2.5:.2f}" width="5.0" height="5.0" fill="#000000"/>'
        )

    # Markers + selective labels for 16 MiB (k=58)
    offsets_16 = {
        "partial_wipe_0_05pct": (7, 10, "start"),
        "partial_wipe_0_1pct": (7, 11, "start"),
        "partial_wipe_1pct": (8, 5, "start"),
        "partial_wipe_10pct": None,
        "partial_wipe_50pct": None,
    }
    for p in pts_16m:
        px, py = sx(p["x"]), sy(p["m2_sampled"])
        el.append(
            f'  <polygon points="{px:.2f},{py - 4.2:.2f} {px + 3.8:.2f},{py + 3.2:.2f} '
            f'{px - 3.8:.2f},{py + 3.2:.2f}" fill="#444444" stroke="#111111" stroke-width="0.7"/>'
        )
        spec = offsets_16[p["case"]]
        if spec is not None:
            dx, dy, anchor = spec
            lbl = f"{p['m2_sampled']:.1f}% (k={p['k']})"
            el.append(
                f'  <text x="{px + dx:.2f}" y="{py + dy:.2f}" text-anchor="{anchor}" '
                f'font-size="8.3" fill="#333333">{html.escape(lbl)}</text>'
            )

    # Markers + selective labels for 2 GiB legacy_capped (k=512)
    if pts_2g_leg is not None:
        offsets_leg = {
            "partial_wipe_0_05pct": (7, 10, "start"),
            "partial_wipe_0_1pct": (7, 10, "start"),
            "partial_wipe_1pct": None,
            "partial_wipe_10pct": None,
            "partial_wipe_50pct": None,
        }
        for p in pts_2g_leg:
            px, py = sx(p["x"]), sy(p["m2_sampled"])
            el.append(
                f'  <rect x="{px - 3.3:.2f}" y="{py - 3.3:.2f}" width="6.6" height="6.6" '
                f'fill="#ffffff" stroke="#444444" stroke-width="1.3"/>'
            )
            spec = offsets_leg[p["case"]]
            if spec is not None:
                dx, dy, anchor = spec
                lbl = f"{p['m2_sampled']:.1f}% (old k={p['k']})"
                el.append(
                    f'  <text x="{px + dx:.2f}" y="{py + dy:.2f}" text-anchor="{anchor}" '
                    f'font-size="8.3" fill="#555555">{html.escape(lbl)}</text>'
                )

    # Markers + selective labels for 512 MiB capacity_aware (k=1311)
    offsets_512 = {
        "partial_wipe_0_05pct": (7, -6, "start"),
        "partial_wipe_0_1pct": (8, 9, "start"),
        "partial_wipe_1pct": None,
        "partial_wipe_10pct": None,
        "partial_wipe_50pct": None,
    }
    for p in pts_512m:
        px, py = sx(p["x"]), sy(p["m2_sampled"])
        el.append(
            f'  <circle cx="{px:.2f}" cy="{py:.2f}" r="4.0" fill="#ffffff" stroke="#222222" stroke-width="1.4"/>'
        )
        spec = offsets_512[p["case"]]
        if spec is not None:
            dx, dy, anchor = spec
            lbl = f"{p['m2_sampled']:.1f}% (k={p['k']})"
            el.append(
                f'  <text x="{px + dx:.2f}" y="{py + dy:.2f}" text-anchor="{anchor}" '
                f'font-size="8.3" fill="#222222">{html.escape(lbl)}</text>'
            )

    # Markers + selective labels for 2 GiB capacity_aware (k=2622)
    if pts_2g is not None:
        offsets_2g = {
            "partial_wipe_0_05pct": (-14, -10, "start"),
            "partial_wipe_0_1pct": (8, 10, "start"),
            "partial_wipe_1pct": (6, 14, "start"),
            "partial_wipe_10pct": None,
            "partial_wipe_50pct": None,
        }
        for p in pts_2g:
            px, py = sx(p["x"]), sy(p["m2_sampled"])
            el.append(
                f'  <circle cx="{px:.2f}" cy="{py:.2f}" r="3.4" fill="#000000"/>'
            )
            spec = offsets_2g[p["case"]]
            if spec is not None:
                dx, dy, anchor = spec
                lbl = f"{p['m2_sampled']:.1f}% (k={p['k']})"
                el.append(
                    f'  <text x="{px + dx:.2f}" y="{py + dy:.2f}" text-anchor="{anchor}" '
                    f'font-size="8.5" font-weight="bold" fill="#111111">{html.escape(lbl)}</text>'
                )

    # 100% ceiling annotation placed cleanly in upper-right open band
    el.append(
        f'  <text x="{sx(0.45):.2f}" y="{sy(93):.2f}" text-anchor="end" '
        f'font-size="8.3" fill="#111111">100% ceiling (M2 Full: k=all; M3 PhotoRec)</text>'
    )

    # Axes frame
    el.append(
        f'  <rect x="{margin_l}" y="{margin_t}" width="{plot_w}" height="{plot_h}" '
        f'fill="none" stroke="#111111" stroke-width="1.2"/>'
    )

    # Axis titles with units
    el.append(
        f'  <text x="{margin_l + plot_w / 2:.1f}" y="{margin_t + plot_h + 33}" text-anchor="middle" '
        f'font-size="11" font-weight="bold" fill="#111111">'
        f'Surviving Unwiped Data Fraction (% of image blocks, log scale)</text>'
    )
    y_mid = margin_t + plot_h / 2
    el.append(
        f'  <text x="16" y="{y_mid:.1f}" text-anchor="middle" font-size="11" font-weight="bold" '
        f'fill="#111111" transform="rotate(-90 16 {y_mid:.1f})">Detection Probability (%)</text>'
    )

    # Clean 2-column B&W legend box below the X-axis (zero curve overlap)
    lx, ly, lw, lh = margin_l, margin_t + plot_h + 44, plot_w, 120
    el.append(
        f'  <rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" fill="#ffffff" '
        f'stroke="#222222" stroke-width="0.9"/>'
    )

    k_16 = pts_16m[0]["k"]
    k_512 = pts_512m[0]["k"]
    k_2g = pts_2g[0]["k"] if pts_2g is not None else k_512
    k_leg = pts_2g_leg[0]["k"] if pts_2g_leg is not None else 512

    legend_rows = [
        ("m2f", "M2 Exact Full (100% read-back, k=all)"),
        ("m3", "M3 Recovery (PhotoRec, planted PDF)*"),
        ("m2_2g", f"M2 Exact (2 GiB capacity_aware, k={k_2g}, 0.50%)"),
        ("m2_512", f"M2 Exact (512 MiB capacity_aware, k={k_512}, 1.00%)"),
        ("m2_leg", f"M2 Exact (2 GiB legacy_capped, k={k_leg}, 0.10%)"),
        ("s16", f"M2 Exact (16 MiB capacity_aware, k={k_16}, 1.42%)"),
        ("anal", "Analytical hypergeometric 1 - P(0 hits)"),
    ]
    col_w = lw / 2.0
    for i, (kind, label) in enumerate(legend_rows):
        col = i % 2
        row = i // 2
        cx = lx + 10 + col * col_w
        ry = ly + 18 + row * 20
        x0, x1 = cx, cx + 24
        xm = (x0 + x1) / 2
        if kind == "m2f":
            el.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="#000000" stroke-width="2.0"/>')
            el.append(f'  <rect x="{xm - 2.5}" y="{ry - 2.5}" width="5.0" height="5.0" fill="#000000"/>')
        elif kind == "m3":
            el.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="#333333" stroke-width="1.6" stroke-dasharray="6,3"/>')
            el.append(f'  <polygon points="{xm},{ry - 4.6} {xm + 4.6},{ry} {xm},{ry + 4.6} {xm - 4.6},{ry}" fill="#ffffff" stroke="#111111" stroke-width="1.2"/>')
        elif kind == "m2_2g":
            el.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="#000000" stroke-width="2.2"/>')
            el.append(f'  <circle cx="{xm}" cy="{ry}" r="3.2" fill="#000000"/>')
        elif kind == "m2_512":
            el.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="#333333" stroke-width="1.8" stroke-dasharray="5,3"/>')
            el.append(f'  <circle cx="{xm}" cy="{ry}" r="3.6" fill="#ffffff" stroke="#222222" stroke-width="1.3"/>')
        elif kind == "m2_leg":
            el.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="#666666" stroke-width="1.6" stroke-dasharray="6,2.5,1.5,2.5"/>')
            el.append(f'  <rect x="{xm - 3.0}" y="{ry - 3.0}" width="6.0" height="6.0" fill="#ffffff" stroke="#444444" stroke-width="1.2"/>')
        elif kind == "s16":
            el.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="#555555" stroke-width="1.5" stroke-dasharray="2.5,2.5"/>')
            el.append(f'  <polygon points="{xm},{ry - 4} {xm + 3.5},{ry + 3} {xm - 3.5},{ry + 3}" fill="#444444"/>')
        else:
            el.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="#999999" stroke-width="1.0" stroke-dasharray="1.5,2.5"/>')
        el.append(
            f'  <text x="{x1 + 6}" y="{ry + 3.2}" font-size="8.1" fill="#111111">{html.escape(label)}</text>'
        )

    el.append(
        f'  <text x="{lx + 10}" y="{ly + lh - 19}" font-size="7.6" fill="#444444">'
        f'*M1 Entropy matches M2 detection rates on zero-padded partial wipes, but reports 0% on encrypted_residue (foreign ciphertext).</text>'
    )
    el.append(
        f'  <text x="{lx + 10}" y="{ly + lh - 7}" font-size="7.6" fill="#444444">'
        f'M3 pytsk3 reports 0% on wiped headers; M3 PhotoRec does not carve plain text and is unmeasured on densely populated images.</text>'
    )

    el.append("</svg>")
    return "\n".join(el) + "\n"


def _render_png_from_svg(svg_path: Path, png_path: Path, scale: int = 2) -> bool:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QGuiApplication, QImage, QPainter
        from PySide6.QtSvg import QSvgRenderer
    except ImportError:
        return False

    app = QGuiApplication.instance() or QGuiApplication([])
    _ = app
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        return False
    size: QSize = renderer.defaultSize()
    img = QImage(size.width() * scale, size.height() * scale, QImage.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    painter = QPainter(img)
    renderer.render(painter)
    painter.end()
    return img.save(str(png_path))


def generate_figures(
    *,
    input_json: Path | None = None,
    svg_out: Path = Path("docs/figures/detection_threshold.svg"),
    png_out: Path | None = Path("docs/figures/detection_threshold.png"),
) -> tuple[Path, Path | None]:
    if input_json is not None:
        payload = json.loads(input_json.read_text(encoding="utf-8"))
    else:
        with tempfile.TemporaryDirectory(prefix="vera_plot_") as tmp:
            payload = run_comparison(Path(tmp), trials=200)

    svg_text = render_svg(payload)
    svg_out.parent.mkdir(parents=True, exist_ok=True)
    svg_out.write_text(svg_text, encoding="utf-8")

    written_png: Path | None = None
    if png_out is not None and _render_png_from_svg(svg_out, png_out):
        written_png = png_out
    return svg_out, written_png


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate detection-threshold SVG/PNG figure.")
    parser.add_argument("--input", type=Path, default=None, help="Path to comparison_results.json.")
    parser.add_argument(
        "--out-svg",
        type=Path,
        default=Path("docs/figures/detection_threshold.svg"),
        help="Output SVG path.",
    )
    parser.add_argument(
        "--out-png",
        type=Path,
        default=Path("docs/figures/detection_threshold.png"),
        help="Output PNG path.",
    )
    args = parser.parse_args(argv)
    svg_path, png_path = generate_figures(
        input_json=args.input,
        svg_out=args.out_svg,
        png_out=args.out_png,
    )
    print(f"SVG written to: {svg_path}")
    if png_path is not None:
        print(f"PNG written to: {png_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
