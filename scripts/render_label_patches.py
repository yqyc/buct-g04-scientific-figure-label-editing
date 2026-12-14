#!/usr/bin/env python3
"""Render exact supplied labels into bounded patches of an existing image.

The script never interprets scientific content. A JSON specification supplies
all text, rectangles, fonts, colors, and layout decisions. Only lossless PNG or
TIFF outputs are accepted so pixels outside declared rectangles can be checked.
A fallback font may cover characters such as subscripts absent from a CJK font.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont


def resolve_path(value: str, spec_dir: Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (spec_dir / path).resolve()


def load_cmap(font_path: str, font_index: int):
    """Return a character map, or None when fontTools is unavailable."""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return None
    font = TTFont(font_path, fontNumber=font_index, lazy=True)
    try:
        return font.getBestCmap() or {}
    finally:
        font.close()


def rgba(value, name: str):
    if not isinstance(value, list) or len(value) not in (3, 4):
        raise ValueError(f"{name} must contain three or four channels")
    if any(not isinstance(v, int) or v < 0 or v > 255 for v in value):
        raise ValueError(f"{name} channels must be integers in [0, 255]")
    return tuple(value if len(value) == 4 else value + [255])


def parse_rect(value, size, background_mode: str):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("rect must be [left, top, right, bottom]")
    if any(not isinstance(v, int) for v in value):
        raise ValueError("rect coordinates must be integers")
    x0, y0, x1, y1 = value
    width, height = size
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError(f"rect is outside the image: {value}")
    if background_mode in ("edge", "vertical") and not (x0 > 0 and y0 > 0 and x1 < width and y1 < height):
        raise ValueError("edge or vertical background requires a one-pixel boundary around rect")
    return value


def fill_background(image: Image.Image, rect, spec, source: Image.Image) -> None:
    x0, y0, x1, y1 = rect
    mode = spec.get("mode")
    if mode == "none":
        return
    if mode == "solid":
        color = rgba(spec.get("color"), "background.color")
        ImageDraw.Draw(image).rectangle((x0, y0, x1 - 1, y1 - 1), fill=color)
        return
    if mode == "vertical":
        pixels = image.load()
        source_pixels = source.load()
        height = y1 - y0
        for y in range(y0, y1):
            v = (y - y0 + 1) / (height + 1)
            for x in range(x0, x1):
                top = source_pixels[x, y0 - 1]
                bottom = source_pixels[x, y1]
                pixels[x, y] = tuple(round((1 - v) * top[c] + v * bottom[c]) for c in range(4))
        return
    if mode != "edge":
        raise ValueError("background.mode must be explicitly 'none', 'solid', 'vertical', or 'edge'")

    # Coons interpolation from four clean outer boundaries. Use only on plain
    # or smoothly varying backgrounds; never cross a curve, arrow, or old text.
    pixels = image.load()
    source_pixels = source.load()
    top_left = source_pixels[x0 - 1, y0 - 1]
    top_right = source_pixels[x1, y0 - 1]
    bottom_left = source_pixels[x0 - 1, y1]
    bottom_right = source_pixels[x1, y1]
    width = x1 - x0
    height = y1 - y0
    for y in range(y0, y1):
        v = (y - y0 + 1) / (height + 1)
        left = source_pixels[x0 - 1, y]
        right = source_pixels[x1, y]
        for x in range(x0, x1):
            u = (x - x0 + 1) / (width + 1)
            top = source_pixels[x, y0 - 1]
            bottom = source_pixels[x, y1]
            channels = []
            for channel in range(4):
                vertical = (1 - v) * top[channel] + v * bottom[channel]
                horizontal = (1 - u) * left[channel] + u * right[channel]
                corners = (
                    (1 - u) * (1 - v) * top_left[channel]
                    + u * (1 - v) * top_right[channel]
                    + (1 - u) * v * bottom_left[channel]
                    + u * v * bottom_right[channel]
                )
                channels.append(max(0, min(255, round(vertical + horizontal - corners))))
            pixels[x, y] = tuple(channels)


def build_layout(patch, rect):
    text = patch.get("text")
    if not isinstance(text, str) or not text:
        raise ValueError("text must be a non-empty string supplied by the case")
    primary_path = patch.get("font_path")
    if not primary_path:
        raise ValueError("font_path is required; choose a runtime font with glyph coverage")
    fallback_path = patch.get("fallback_font_path")
    primary_index = patch.get("font_index", 0)
    fallback_index = patch.get("fallback_font_index", 0)
    primary_cmap = load_cmap(str(primary_path), primary_index)
    fallback_cmap = load_cmap(str(fallback_path), fallback_index) if fallback_path else None
    coverage = "passed" if primary_cmap is not None and (not fallback_path or fallback_cmap is not None) else "not_performed_fonttools_unavailable"
    explicit_fallback = set(patch.get("fallback_characters", ""))

    def key_for(char):
        if primary_cmap is not None:
            if char.isspace() or ord(char) in primary_cmap:
                return "primary"
            if fallback_path and fallback_cmap is not None and ord(char) in fallback_cmap:
                return "fallback"
            raise ValueError(f"no supplied font covers {char}(U+{ord(char):04X})")
        return "fallback" if char in explicit_fallback else "primary"

    start_size = patch.get("font_size", 32)
    min_size = patch.get("min_font_size", start_size)
    if not isinstance(start_size, int) or not isinstance(min_size, int) or not (1 <= min_size <= start_size):
        raise ValueError("font_size and min_font_size must be positive integers")
    padding = patch.get("padding", 2)
    spacing = patch.get("line_spacing", 4)
    if not isinstance(padding, int) or not isinstance(spacing, int) or padding < 0 or spacing < 0:
        raise ValueError("padding and line_spacing must be non-negative integers")
    rotation = patch.get("rotation", 0)
    if rotation not in (0, 90, 180, 270):
        raise ValueError("rotation must be 0, 90, 180, or 270 degrees")
    x0, y0, x1, y1 = rect
    rect_width = x1 - x0
    rect_height = y1 - y0
    layout_width, layout_height = (rect_height, rect_width) if rotation in (90, 270) else (rect_width, rect_height)
    available_width = layout_width - 2 * padding
    available_height = layout_height - 2 * padding
    if available_width <= 0 or available_height <= 0:
        raise ValueError("padding leaves no room for text")

    selected = None
    for size in range(start_size, min_size - 1, -1):
        fonts = {"primary": ImageFont.truetype(str(primary_path), size=size, index=primary_index)}
        if fallback_path:
            fonts["fallback"] = ImageFont.truetype(str(fallback_path), size=size, index=fallback_index)
        lines = []
        used_fallback = set()
        for line_text in text.split("\n"):
            grouped = []
            for char in line_text:
                key = key_for(char)
                if key == "fallback":
                    used_fallback.add(char)
                if grouped and grouped[-1][0] == key:
                    grouped[-1][1] += char
                else:
                    grouped.append([key, char])
            runs = []
            width = 0.0
            for key, run_text in grouped:
                run_width = fonts[key].getlength(run_text)
                runs.append({"font_key": key, "text": run_text, "width": run_width})
                width += run_width
            metric_fonts = [fonts[run["font_key"]] for run in runs] or [fonts["primary"]]
            metrics = [font.getmetrics() for font in metric_fonts]
            ascent = max(metric[0] for metric in metrics)
            descent = max(metric[1] for metric in metrics)
            lines.append({"runs": runs, "width": width, "ascent": ascent, "height": ascent + descent})
        total_height = sum(line["height"] for line in lines) + spacing * (len(lines) - 1)
        max_width = max(line["width"] for line in lines)
        if max_width <= available_width and total_height <= available_height:
            selected = {"text": text, "fonts": fonts, "lines": lines, "size": size,
                        "spacing": spacing, "width": max_width, "height": total_height,
                        "rotation": rotation, "used_fallback": sorted(used_fallback)}
            break
    if selected is None:
        raise ValueError("exact text does not fit; enlarge the approved patch or adjust line breaks")
    return selected, coverage


def draw_layout(draw: ImageDraw.Draw, layout, rect, patch, color) -> None:
    align = patch.get("align", "center")
    valign = patch.get("valign", "center")
    if align not in ("left", "center", "right") or valign not in ("top", "center", "bottom"):
        raise ValueError("unsupported text alignment")
    x0, y0, x1, y1 = rect
    padding = patch.get("padding", 2)
    if valign == "top":
        y = y0 + padding
    elif valign == "bottom":
        y = y1 - padding - layout["height"]
    else:
        y = y0 + (y1 - y0 - layout["height"]) / 2
    for line in layout["lines"]:
        if align == "left":
            x = x0 + padding
        elif align == "right":
            x = x1 - padding - line["width"]
        else:
            x = x0 + (x1 - x0 - line["width"]) / 2
        baseline = y + line["ascent"]
        for run in line["runs"]:
            draw.text((x, baseline), run["text"], font=layout["fonts"][run["font_key"]], fill=color, anchor="ls")
            x += run["width"]
        y += line["height"] + layout["spacing"]


def render_layout(image: Image.Image, layout, rect, patch, color) -> None:
    rotation = layout["rotation"]
    x0, y0, x1, y1 = rect
    rect_width = x1 - x0
    rect_height = y1 - y0
    layout_width, layout_height = (rect_height, rect_width) if rotation in (90, 270) else (rect_width, rect_height)

    # Render with a sacrificial margin first so negative bearings, italic
    # overhang, and accents cannot be clipped before the real ink is measured.
    margin = max(4, layout["size"] * 2)
    layer = Image.new("RGBA", (layout_width + 2 * margin, layout_height + 2 * margin), (0, 0, 0, 0))
    target = [margin, margin, margin + layout_width, margin + layout_height]
    draw_layout(ImageDraw.Draw(layer), layout, target, patch, color)
    ink = layer.getchannel("A").getbbox()
    if ink is None:
        raise ValueError("text produced no visible ink")
    local_ink = [ink[0] - margin, ink[1] - margin, ink[2] - margin, ink[3] - margin]
    if local_ink[0] < 0 or local_ink[1] < 0 or local_ink[2] > layout_width or local_ink[3] > layout_height:
        raise ValueError(f"actual text ink exceeds the declared patch: {local_ink}")
    if rotation and (local_ink[0] <= 0 or local_ink[1] <= 0 or local_ink[2] >= layout_width or local_ink[3] >= layout_height):
        raise ValueError("rotated text needs a one-pixel ink clearance inside the patch")

    target_layer = layer.crop((margin, margin, margin + layout_width, margin + layout_height))
    rendered = target_layer.rotate(rotation, resample=Image.Resampling.BICUBIC, expand=True) if rotation else target_layer
    if rendered.size != (rect_width, rect_height):
        raise RuntimeError("rotated label dimensions do not match the declared patch")
    if rotation:
        rotated_ink = rendered.getchannel("A").getbbox()
        if rotated_ink is None or rotated_ink[0] <= 0 or rotated_ink[1] <= 0 or rotated_ink[2] >= rect_width or rotated_ink[3] >= rect_height:
            raise ValueError("rotated text ink touches the patch boundary; enlarge the patch")
    image.alpha_composite(rendered, (x0, y0))


def outside_difference(original: Image.Image, result: Image.Image, rects) -> bool:
    allowed = Image.new("L", original.size, 0)
    draw = ImageDraw.Draw(allowed)
    for rect in rects:
        x0, y0, x1, y1 = rect
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=255)
    outside = ImageChops.invert(allowed)
    difference = ImageChops.difference(original, result)
    return any(ImageChops.multiply(channel, outside).getbbox() is not None for channel in difference.split())


def run(spec_path: Path) -> dict:
    spec_path = spec_path.resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    source_path = resolve_path(spec["input_image"], spec_path.parent)
    output_path = resolve_path(spec["output_image"], spec_path.parent)
    audit_value = spec.get("audit_json")
    audit_path = resolve_path(audit_value, spec_path.parent) if audit_value else spec_path.with_name(output_path.stem + ".audit.json")
    named_paths = [("input_image", source_path), ("output_image", output_path), ("audit_json", audit_path), ("spec", spec_path)]
    for index, (left_name, left_path) in enumerate(named_paths):
        for right_name, right_path in named_paths[index + 1:]:
            if left_path == right_path:
                raise ValueError(f"path collision is not allowed: {left_name} and {right_name}")
    if output_path.suffix.lower() not in (".png", ".tif", ".tiff"):
        raise ValueError("only lossless PNG or TIFF output is supported")
    patches = spec.get("patches")
    if not isinstance(patches, list) or not patches:
        raise ValueError("patches must be a non-empty list")

    source = Image.open(source_path)
    source.load()
    original = source.convert("RGBA")
    result = original.copy()
    rects = []
    records = []
    for original_patch in patches:
        patch = dict(original_patch)
        for key in ("font_path", "fallback_font_path"):
            if patch.get(key):
                patch[key] = str(resolve_path(patch[key], spec_path.parent))
        if "background" not in patch or not isinstance(patch["background"], dict):
            raise ValueError("background must be an explicit object; no implicit erasure mode is allowed")
        background = patch["background"]
        rect = parse_rect(patch.get("rect"), original.size, background.get("mode"))
        for previous in rects:
            if not (rect[2] <= previous[0] or previous[2] <= rect[0] or rect[3] <= previous[1] or previous[3] <= rect[1]):
                raise ValueError(f"overlapping patches are not allowed: {rect} and {previous}")
        try:
            layout, coverage = build_layout(patch, rect)
        except ValueError as exc:
            raise ValueError(f"{patch.get('label_id', 'unnamed patch')}: {exc}") from exc
        fill_background(result, rect, background, original)
        color = rgba(patch.get("color", [0, 0, 0, 255]), "color")
        render_layout(result, layout, rect, patch, color)
        rects.append(rect)
        records.append({
            "label_id": patch.get("label_id"),
            "rect": rect,
            "rendered_text": layout["text"],
            "font_path": patch["font_path"],
            "fallback_font_path": patch.get("fallback_font_path"),
            "fallback_characters_rendered": layout["used_fallback"],
            "requested_font_size": patch.get("font_size", 32),
            "actual_font_size": layout["size"],
            "rotation_degrees": layout["rotation"],
            "background_mode": background["mode"],
            "glyph_coverage_check": coverage,
        })

    if outside_difference(original, result, rects):
        raise RuntimeError("unexpected pixel change outside declared rectangles")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.save(output_path)
    with Image.open(output_path) as reopened:
        reopened.load()
        if reopened.size != original.size:
            raise RuntimeError("saved output dimensions differ from input")

    audit = {
        "schema_version": "label-patch-audit/v1",
        "input_image": str(source_path),
        "output_image": str(output_path),
        "canvas_size": list(original.size),
        "output_format": output_path.suffix.lower().lstrip("."),
        "patches": records,
        "computed_checks": {
            "outside_patch_pixels_unchanged": True,
            "output_reopened": True,
            "canvas_size_preserved": True,
            "actual_ink_within_each_patch": True,
        },
        "visual_readback_performed": False,
        "note": "Rendered text is programmatic input, not OCR or visual proof. Inspect the saved image before marking labels as passed.",
    }
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with Image.open(output_path) as final_check:
        final_check.load()
        if final_check.size != original.size:
            raise RuntimeError("final output failed the post-audit reopen check")
    return audit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="UTF-8 JSON patch specification")
    args = parser.parse_args()
    try:
        audit = run(args.spec)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "output_image": audit["output_image"], "patches": len(audit["patches"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
