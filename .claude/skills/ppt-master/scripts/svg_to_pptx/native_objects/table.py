"""Native PowerPoint table conversion."""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path
from dataclasses import dataclass, replace
from typing import Any
from xml.etree import ElementTree as ET

from ..drawingml.context import ConvertContext, ShapeResult
from ..drawingml.theme_colors import ThemeColorSpec, color_node_xml
from ..drawingml.utils import _xml_escape, detect_text_lang, font_px_to_hpt, snap_inset_emu, UNIFORM_INSET_EMU
from .chart_style import _font_face_xml
from .marker_common import (
    TABLE_URI,
    _bool_attr,
    _bounds,
    _clean_hex,
    _compact_key,
    _first_present,
    _font_size_hpt,
    _hex_or_none,
    _normalized_fallback_text,
    _number,
    _powerpoint_emu,
    _powerpoint_line_width_emu,
    _visible_fallback_texts,
)


def _table_text_run(
    text: str,
    *,
    color: str | None,
    bold: bool | None,
    font_size: int | None,
    font_face: str | None,
    language: str | None,
    theme_color_spec: ThemeColorSpec | None,
    italic: bool | None = None,
    underline: bool | None = None,
    strike: bool | None = None,
    alt_language: str | None = None,
    exact_font_face: bool = False,
) -> str:
    size_attr = f' sz="{font_size}"' if font_size is not None else ""
    bold_attr = f' b="{_bool_attr(bold)}"' if bold is not None else ""
    italic_attr = f' i="{_bool_attr(italic)}"' if italic is not None else ""
    underline_attr = (
        f' u="{"sng" if underline else "none"}"'
        if underline is not None else ""
    )
    strike_attr = (
        f' strike="{"sngStrike" if strike else "noStrike"}"'
        if strike is not None else ""
    )
    resolved_language = language or detect_text_lang(text)
    language_attr = f' lang="{_xml_escape(resolved_language)}"'
    alt_language_attr = (
        f' altLang="{_xml_escape(alt_language)}"' if alt_language else ""
    )
    color_xml = (
        f'<a:solidFill>{color_node_xml(color, theme_color_spec, "text")}</a:solidFill>'
        if color else ""
    )
    if exact_font_face and font_face:
        escaped_face = _xml_escape(font_face)
        font_xml = (
            f'<a:latin typeface="{escaped_face}"/>'
            f'<a:ea typeface="{escaped_face}"/>'
        )
    else:
        font_xml = _font_face_xml(font_face)
    space_attr = ' xml:space="preserve"' if text != text.strip() else ""
    return (
        f'<a:r><a:rPr{language_attr}{alt_language_attr}{size_attr}{bold_attr}'
        f'{italic_attr}{underline_attr}{strike_attr}>'
        f'{color_xml}'
        f'{font_xml}'
        "</a:rPr>"
        f"<a:t{space_attr}>{_xml_escape(text)}</a:t></a:r>"
    )


def _cell_payload(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return {"text": "" if value is None else str(value)}


_TABLE_CANONICAL_SPAN_KEYS = {
    "col_span",
    "row_span",
}
_TABLE_UNSUPPORTED_SPAN_KEYS = {
    "colSpan",
    "grid_span",
    "gridSpan",
    "hMerge",
    "merge",
    "merged",
    "rowSpan",
    "vMerge",
}
_TABLE_TOP_LEVEL_SPAN_KEYS = {
    "merge_cells",
    "merged_cells",
    "merges",
    "spans",
}
_TABLE_MAX_ROWS = 1000
_TABLE_MAX_COLUMNS = 1000


@dataclass(frozen=True)
class _TableMergeRegion:
    row: int
    col: int
    row_span: int
    col_span: int


@dataclass(frozen=True)
class _TableBorderSpec:
    style: str
    color: str | None = None
    width: float | None = None


@dataclass(frozen=True)
class _TableRun:
    text: str
    bold: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    strike: bool | None = None
    color: str | None = None
    font_size: int | None = None
    font_family: str | None = None
    lang: str | None = None
    alt_lang: str | None = None


@dataclass(frozen=True)
class _TableParagraph:
    text: str
    align: str | None = None
    runs: tuple[_TableRun, ...] | None = None
    bullet: bool = False


def _table_rows(payload: dict[str, Any]) -> list[list[Any]]:
    columns = payload.get("columns") or []
    rows = payload.get("rows") or []
    if not isinstance(columns, list) or not isinstance(rows, list):
        raise RuntimeError("Native PPTX table requires columns/rows lists")
    for idx, row in enumerate(rows, start=1):
        if not isinstance(row, list):
            raise RuntimeError(f"Native PPTX table row {idx} must be a list")

    table_rows = [list(columns)] if columns else []
    table_rows.extend(list(row) for row in rows)
    return table_rows


def _table_cell_paragraphs(
    cell_data: dict[str, Any],
) -> tuple[_TableParagraph, ...] | None:
    if "paragraphs" not in cell_data:
        return None
    if "text" in cell_data:
        raise RuntimeError(
            "Native PPTX table cell text and paragraphs are mutually exclusive"
        )
    raw_paragraphs = cell_data.get("paragraphs")
    if not isinstance(raw_paragraphs, list) or not raw_paragraphs:
        raise RuntimeError(
            "Native PPTX table cell paragraphs must be a non-empty list"
        )

    paragraphs: list[_TableParagraph] = []
    for idx, value in enumerate(raw_paragraphs, start=1):
        if isinstance(value, str):
            paragraphs.append(_TableParagraph(value))
            continue
        if not isinstance(value, dict):
            raise RuntimeError(
                f"Native PPTX table paragraph {idx} must be a string or object"
            )
        if set(value) - {"text", "runs", "align", "bullet"}:
            raise RuntimeError(
                f"Native PPTX table paragraph {idx} accepts text/runs/align/bullet only"
            )
        bullet = value.get("bullet") is True
        has_text = "text" in value
        has_runs = "runs" in value
        if has_text == has_runs:
            raise RuntimeError(
                f"Native PPTX table paragraph {idx} requires exactly one of text/runs"
            )
        align = value.get("align")
        if align is not None and align not in {"l", "ctr", "r"}:
            raise RuntimeError(
                f"Native PPTX table paragraph {idx} align must be l, ctr, or r"
            )
        if has_text:
            text = value.get("text")
            if not isinstance(text, str):
                raise RuntimeError(
                    f"Native PPTX table paragraph {idx} text must be a string"
                )
            paragraphs.append(_TableParagraph(text, align, None, bullet))
            continue

        raw_runs = value.get("runs")
        if not isinstance(raw_runs, list) or not raw_runs:
            raise RuntimeError(
                f"Native PPTX table paragraph {idx} runs must be a non-empty list"
            )
        runs = tuple(
            _table_run(run, paragraph_idx=idx, run_idx=run_idx)
            for run_idx, run in enumerate(raw_runs, start=1)
        )
        paragraphs.append(
            _TableParagraph("".join(run.text for run in runs), align, runs, bullet)
        )
    return tuple(paragraphs)


def _table_run(
    value: Any,
    *,
    paragraph_idx: int,
    run_idx: int,
) -> _TableRun:
    label = f"paragraph {paragraph_idx} run {run_idx}"
    if not isinstance(value, dict) or "text" not in value:
        raise RuntimeError(f"Native PPTX table {label} must be a text object")
    allowed = {
        "text", "bold", "italic", "underline", "strike", "color",
        "font_size", "font_family", "lang", "alt_lang",
    }
    unknown = set(value) - allowed
    if unknown:
        fields = ", ".join(sorted(unknown))
        raise RuntimeError(
            f"Native PPTX table {label} contains unsupported field(s): {fields}"
        )
    text = value.get("text")
    if not isinstance(text, str):
        raise RuntimeError(f"Native PPTX table {label} text must be a string")

    booleans: dict[str, bool | None] = {}
    for field in ("bold", "italic", "underline", "strike"):
        raw = value.get(field)
        if raw is not None and not isinstance(raw, bool):
            raise RuntimeError(
                f"Native PPTX table {label} {field} must be a JSON boolean"
            )
        booleans[field] = raw

    color: str | None = None
    if value.get("color") is not None:
        if not isinstance(value["color"], str):
            raise RuntimeError(f"Native PPTX table {label} color must be a string")
        color = _hex_or_none(value["color"])
        if color is None:
            raise RuntimeError(f"Native PPTX table {label} color is unsupported")

    font_size: int | None = None
    if value.get("font_size") is not None:
        font_size_px = _number(value["font_size"], f"table {label} font_size")
        if not 100 / 75 <= font_size_px <= 400000 / 75:
            raise RuntimeError(
                f"Native PPTX table {label} font_size is outside DrawingML range"
            )
        font_size = font_px_to_hpt(font_size_px)
        if not 100 <= font_size <= 400000:
            raise RuntimeError(
                f"Native PPTX table {label} font_size is outside DrawingML range"
            )

    font_family: str | None = None
    if value.get("font_family") is not None:
        if not isinstance(value["font_family"], str):
            raise RuntimeError(
                f"Native PPTX table {label} font_family must be a string"
            )
        font_family = value["font_family"].strip()
        if not font_family or "," in font_family:
            raise RuntimeError(
                f"Native PPTX table {label} font_family must be one typeface"
            )

    languages: dict[str, str | None] = {}
    for field in ("lang", "alt_lang"):
        raw = value.get(field)
        if raw is None:
            languages[field] = None
            continue
        if not isinstance(raw, str) or not raw.strip():
            raise RuntimeError(
                f"Native PPTX table {label} {field} must be a non-empty string"
            )
        languages[field] = raw.strip()

    return _TableRun(
        text=text,
        bold=booleans["bold"],
        italic=booleans["italic"],
        underline=booleans["underline"],
        strike=booleans["strike"],
        color=color,
        font_size=font_size,
        font_family=font_family,
        lang=languages["lang"],
        alt_lang=languages["alt_lang"],
    )


def _table_span_value(
    cell_data: dict[str, Any],
    key: str,
    *,
    row_idx: int,
    col_idx: int,
) -> int:
    value = cell_data.get(key, 1)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise RuntimeError(
            f"Native PPTX table cell R{row_idx}C{col_idx} {key} must be a "
            "positive JSON integer"
        )
    return value


def _merge_covered_cell_is_blank(value: Any) -> bool:
    if value is None or value == "":
        return True
    if not isinstance(value, dict):
        return False
    if any(key != "text" for key in value):
        return False
    text = value.get("text")
    return text is None or text == ""


def _resolve_table_merge_layout(
    payload: dict[str, Any],
    table_rows: list[list[Any]],
    col_count: int,
) -> dict[tuple[int, int], _TableMergeRegion]:
    for key in _TABLE_TOP_LEVEL_SPAN_KEYS:
        if key in payload:
            raise RuntimeError(
                f"Native PPTX table uses unsupported top-level merged-cell field: {key}"
            )

    owners: dict[tuple[int, int], _TableMergeRegion] = {}
    for row_idx, row in enumerate(table_rows, start=1):
        for col_idx, cell in enumerate(row, start=1):
            if isinstance(cell, dict):
                used_keys = sorted(
                    key for key in _TABLE_UNSUPPORTED_SPAN_KEYS if key in cell
                )
                if used_keys:
                    keys = ", ".join(used_keys)
                    raise RuntimeError(
                        f"Native PPTX table cell R{row_idx}C{col_idx} uses "
                        f"unsupported merged-cell field(s): {keys}; use row_span/col_span "
                        "on the merge anchor"
                    )

            position = (row_idx - 1, col_idx - 1)
            owner = owners.get(position)
            if owner is not None:
                if isinstance(cell, dict) and any(
                    key in cell for key in _TABLE_CANONICAL_SPAN_KEYS
                ):
                    raise RuntimeError(
                        f"Native PPTX table merge anchor R{row_idx}C{col_idx} overlaps "
                        f"merge rooted at R{owner.row + 1}C{owner.col + 1}"
                    )
                if not _merge_covered_cell_is_blank(cell):
                    raise RuntimeError(
                        f"Native PPTX table merge-covered cell R{row_idx}C{col_idx} "
                        "must be blank"
                    )
                continue

            cell_data = _cell_payload(cell)
            row_span = _table_span_value(
                cell_data, "row_span", row_idx=row_idx, col_idx=col_idx,
            )
            col_span = _table_span_value(
                cell_data, "col_span", row_idx=row_idx, col_idx=col_idx,
            )
            if row_span == 1 and col_span == 1:
                continue
            if (
                row_idx - 1 + row_span > len(table_rows)
                or col_idx - 1 + col_span > col_count
            ):
                raise RuntimeError(
                    f"Native PPTX table merge rooted at R{row_idx}C{col_idx} exceeds "
                    f"the resolved {len(table_rows)}x{col_count} grid"
                )

            region = _TableMergeRegion(
                row=row_idx - 1,
                col=col_idx - 1,
                row_span=row_span,
                col_span=col_span,
            )
            for covered_row in range(region.row, region.row + region.row_span):
                for covered_col in range(region.col, region.col + region.col_span):
                    covered_position = (covered_row, covered_col)
                    prior = owners.get(covered_position)
                    if prior is not None:
                        raise RuntimeError(
                            f"Native PPTX table merge rooted at R{row_idx}C{col_idx} "
                            f"overlaps merge rooted at R{prior.row + 1}C{prior.col + 1}"
                        )
                    owners[covered_position] = region
    return owners


def _grid_is_strict(payload: dict[str, Any]) -> bool:
    value = payload.get("strict_grid", payload.get("strictGrid"))
    return _table_bool(value, "strict_grid", default=False)


def _table_bool(value: Any, field_name: str, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    key = _compact_key(value)
    if key in {"1", "on", "true", "yes"}:
        return True
    if key in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"Native PPTX table {field_name} must be a boolean")


def _table_header_rows(payload: dict[str, Any], row_count: int) -> int:
    default = 1 if payload.get("columns") else 0
    value = _number(payload.get("header_rows", default), "table header_rows")
    if not value.is_integer():
        raise RuntimeError("Native PPTX table header_rows must be an integer")
    header_rows = int(value)
    if not 0 <= header_rows <= row_count:
        raise RuntimeError(
            "Native PPTX table header_rows must be between zero and the resolved row count"
        )
    return header_rows


def _validate_table_lengths(payload: dict[str, Any], table_rows: list[list[Any]]) -> int:
    if not table_rows:
        raise RuntimeError("Native PPTX table requires at least one row")
    col_count = max(len(row) for row in table_rows)
    if col_count <= 0:
        raise RuntimeError("Native PPTX table requires at least one column")
    if len(table_rows) > _TABLE_MAX_ROWS or col_count > _TABLE_MAX_COLUMNS:
        raise RuntimeError("Native PPTX table supports at most 1000 rows and columns")
    if _grid_is_strict(payload) and any(len(row) != col_count for row in table_rows):
        raise RuntimeError("Native PPTX table strict_grid requires every row to have the same length")

    column_widths = payload.get("column_widths")
    if column_widths is not None:
        if not isinstance(column_widths, list) or len(column_widths) != col_count:
            raise RuntimeError("Native PPTX table column_widths must match the resolved column count")
        _table_weights(column_widths, "column_widths")

    row_heights = payload.get("row_heights")
    if row_heights is not None:
        if not isinstance(row_heights, list) or len(row_heights) != len(table_rows):
            raise RuntimeError("Native PPTX table row_heights must match the resolved row count")
        _table_weights(row_heights, "row_heights")

    return col_count


def _validate_table_cell_formatting(payload: dict[str, Any], table_rows: list[list[Any]]) -> None:
    style = payload.get("style") if isinstance(payload.get("style"), dict) else {}
    _table_bool(style.get("band_row"), "style.band_row", default=True)
    if "borders" in style:
        raise RuntimeError(
            "Native PPTX table per-side borders are supported on cells only"
        )
    for row in table_rows:
        for cell in row:
            cell_data = _cell_payload(cell)
            _table_cell_paragraphs(cell_data)
            if "bold" in cell_data:
                _table_bool(cell_data["bold"], "cell bold", default=False)
            for side in ("left", "right", "top", "bottom"):
                _table_padding_value(cell_data, style, side)
            for border in _table_border_specs(cell_data, style).values():
                if border is None or border.style == "none":
                    continue
                assert border.width is not None
                _powerpoint_line_width_emu(
                    border.width,
                    "table border_width",
                )
            _table_anchor(cell_data, style)


def _validate_table_payload(
    payload: dict[str, Any],
) -> tuple[list[list[Any]], int, dict[tuple[int, int], _TableMergeRegion]]:
    table_rows = _table_rows(payload)
    col_count = _validate_table_lengths(payload, table_rows)
    for row in table_rows:
        row.extend([""] * (col_count - len(row)))
    merge_layout = _resolve_table_merge_layout(payload, table_rows, col_count)
    _table_header_rows(payload, len(table_rows))
    _validate_table_cell_formatting(payload, table_rows)
    return table_rows, col_count, merge_layout


def _native_table_metadata_texts(table_rows: list[list[Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in table_rows:
        for cell in row:
            cell_data = _cell_payload(cell)
            paragraphs = _table_cell_paragraphs(cell_data)
            texts = (
                [paragraph.text for paragraph in paragraphs]
                if paragraphs is not None
                else [cell_data.get("text")]
            )
            for value in texts:
                text = _normalized_fallback_text(value)
                if text:
                    counts[text] = counts.get(text, 0) + 1
    return counts


def _native_table_warnings(elem: ET.Element, table_rows: list[list[Any]]) -> list[str]:
    fallback_texts = _visible_fallback_texts(elem)
    if not fallback_texts:
        return []
    metadata_counts = _native_table_metadata_texts(table_rows)
    missing: list[str] = []
    seen_counts: dict[str, int] = {}
    for text in fallback_texts:
        seen_counts[text] = seen_counts.get(text, 0) + 1
        if seen_counts[text] > metadata_counts.get(text, 0):
            missing.append(text)
    if not missing:
        return []

    sample = ", ".join(repr(text) for text in missing[:5])
    suffix = "" if len(missing) <= 5 else f", and {len(missing) - 5} more"
    return [
        "Native PPTX table fallback text is missing from metadata columns/rows "
        f"and will disappear with --native-objects: {sample}{suffix}"
    ]


def _weighted_lengths(
    total: int,
    count: int,
    weights: list[Any] | None,
    *,
    field_name: str,
) -> list[int]:
    if total < count:
        raise RuntimeError(
            f"Native PPTX table {field_name} cannot fit {count} positive grid lengths"
        )
    if weights is None:
        base, remainder = divmod(total, count)
        return [base + (1 if idx < remainder else 0) for idx in range(count)]

    numeric = _table_weights(weights, field_name)
    largest = max(numeric)
    normalized = [weight / largest for weight in numeric]
    normalized_total = sum(normalized)
    distributable = total - count
    quotas = [distributable * weight / normalized_total for weight in normalized]
    extras = [int(quota) for quota in quotas]
    remainder = distributable - sum(extras)
    if remainder < 0 or remainder > count:
        raise RuntimeError(f"Native PPTX table {field_name} allocation overflowed")
    order = sorted(
        range(count),
        key=lambda idx: (quotas[idx] - extras[idx], normalized[idx], -idx),
        reverse=True,
    )
    for idx in order[:remainder]:
        extras[idx] += 1
    return [extra + 1 for extra in extras]


def _table_weights(weights: list[Any], field_name: str) -> list[float]:
    numeric = [
        _number(weight, f"{field_name}[{idx}]")
        for idx, weight in enumerate(weights, start=1)
    ]
    if any(weight < 0 for weight in numeric):
        raise RuntimeError(f"Native PPTX table {field_name} values must be non-negative")
    if max(numeric, default=0.0) <= 0:
        raise RuntimeError(
            f"Native PPTX table {field_name} values must sum to a positive number"
        )
    return numeric


def _table_padding_value(
    cell_data: dict[str, Any],
    style: dict[str, Any],
    side: str,
) -> int:
    """One margin for all four sides of a cell: the smallest authored side, else 0.1cm.

    2026-12-10 user: "상하좌우 여백이 일치하면서 여백이 별로 없는 것이 좋음" — a cell with
    0.2cm sides and 0.1cm top/bottom (or left ≠ right) reads as machine-made.
    """
    del side
    values = [v for v in (_authored_padding(cell_data, style, s) for s in ("left", "right", "top", "bottom"))
              if v is not None]
    return min(values) if values else UNIFORM_INSET_EMU


def _authored_padding(
    cell_data: dict[str, Any],
    style: dict[str, Any],
    side: str,
) -> int | None:
    side_keys = {
        "left": ("left", "l", "padding_left", "paddingLeft"),
        "right": ("right", "r", "padding_right", "paddingRight"),
        "top": ("top", "t", "padding_top", "paddingTop"),
        "bottom": ("bottom", "b", "padding_bottom", "paddingBottom"),
    }

    def from_source(source: dict[str, Any]) -> Any:
        for key in side_keys[side]:
            if key in source:
                return source[key]
        padding = source.get("padding", source.get("cell_padding"))
        if isinstance(padding, dict):
            for key in side_keys[side]:
                if key in padding:
                    return padding[key]
        elif padding is not None:
            return padding
        return None

    value = from_source(cell_data)
    if value is None:
        value = from_source(style)
    if value is None:
        return None
    pixels = max(_number(value, f"table {side} padding"), 0.0)
    # 0.05cm steps: PowerPoint shows cell margins in cm, and 0.16cm / 0.03cm read as machine-made.
    return snap_inset_emu(_powerpoint_emu(pixels, f"table {side} padding"))


def _table_padding_attrs(cell_data: dict[str, Any], style: dict[str, Any]) -> str:
    attrs = []
    for attr, side in (
        ("marL", "left"),
        ("marR", "right"),
        ("marT", "top"),
        ("marB", "bottom"),
    ):
        value = _table_padding_value(cell_data, style, side)
        if value is not None:
            attrs.append(f'{attr}="{value}"')
    return (" " + " ".join(attrs)) if attrs else ""


def _table_anchor(cell_data: dict[str, Any], style: dict[str, Any]) -> str:
    raw = _first_present(
        cell_data.get("valign"),
        cell_data.get("vertical_align"),
        style.get("valign"),
        style.get("vertical_align"),
        "middle",
    )
    aliases = {
        "bottom": "b",
        "b": "b",
        "center": "ctr",
        "ctr": "ctr",
        "middle": "ctr",
        "top": "t",
        "t": "t",
    }
    anchor = aliases.get(_compact_key(raw))
    if not anchor:
        raise RuntimeError("Native PPTX table valign must be one of: top, middle, bottom")
    return anchor


def _table_border_width(cell_data: dict[str, Any], style: dict[str, Any]) -> float:
    width_raw = cell_data.get("border_width", cell_data.get("borderWidth", style.get("border_width")))
    color_raw = cell_data.get("border_color", cell_data.get("borderColor", style.get("border_color")))
    if width_raw is None and color_raw is None:
        return 0.0
    return _number(1 if width_raw is None else width_raw, "table border_width")


_TABLE_BORDER_SIDES = ("left", "right", "top", "bottom")
_TABLE_BORDER_TAGS = {
    "left": "lnL",
    "right": "lnR",
    "top": "lnT",
    "bottom": "lnB",
}


def _strict_table_border_color(value: Any, side: str) -> str:
    raw = value if isinstance(value, str) else ""
    if len(raw) != 7 or not raw.startswith("#"):
        raise RuntimeError(
            f"Native PPTX table {side} border color must be #RRGGBB"
        )
    try:
        int(raw[1:], 16)
    except ValueError as exc:
        raise RuntimeError(
            f"Native PPTX table {side} border color must be #RRGGBB"
        ) from exc
    return raw[1:].upper()


def _table_border_override(value: Any, side: str) -> _TableBorderSpec:
    if not isinstance(value, dict):
        raise RuntimeError(
            f"Native PPTX table {side} border must be an object"
        )
    border_style = value.get("style")
    if border_style == "none":
        if set(value) != {"style"}:
            raise RuntimeError(
                f"Native PPTX table {side} border style none accepts no other fields"
            )
        return _TableBorderSpec("none")
    if border_style != "solid":
        raise RuntimeError(
            f"Native PPTX table {side} border style must be solid or none"
        )
    if set(value) != {"style", "color", "width"}:
        raise RuntimeError(
            f"Native PPTX table {side} solid border requires style/color/width only"
        )
    width = _number(value.get("width"), f"table {side} border width")
    if width <= 0:
        raise RuntimeError(
            f"Native PPTX table {side} solid border width must be positive"
        )
    _powerpoint_line_width_emu(width, f"table {side} border width")
    return _TableBorderSpec(
        "solid",
        color=_strict_table_border_color(value.get("color"), side),
        width=width,
    )


def _table_border_specs(
    cell_data: dict[str, Any],
    style: dict[str, Any],
) -> dict[str, _TableBorderSpec | None]:
    raw_borders = cell_data.get("borders")
    if raw_borders is None:
        border_overrides: dict[str, Any] = {}
    elif not isinstance(raw_borders, dict):
        raise RuntimeError("Native PPTX table cell borders must be an object")
    else:
        unknown = sorted(set(raw_borders) - set(_TABLE_BORDER_SIDES))
        if unknown:
            raise RuntimeError(
                "Native PPTX table cell borders use unsupported side(s): "
                + ", ".join(unknown)
            )
        border_overrides = raw_borders

    legacy_width = _table_border_width(cell_data, style)
    legacy_spec = (
        _TableBorderSpec(
            "solid",
            color=_clean_hex(
                cell_data.get(
                    "border_color",
                    cell_data.get("borderColor", style.get("border_color")),
                ),
                "#D9DEE7",
            ),
            width=legacy_width,
        )
        if legacy_width > 0
        else None
    )
    return {
        side: (
            _table_border_override(border_overrides[side], side)
            if side in border_overrides
            else legacy_spec
        )
        for side in _TABLE_BORDER_SIDES
    }


def _table_border_xml(
    cell_data: dict[str, Any],
    style: dict[str, Any],
    theme_color_spec: ThemeColorSpec | None,
) -> str:
    border_xml: list[str] = []
    for side, border in _table_border_specs(cell_data, style).items():
        if border is None:
            continue
        tag = _TABLE_BORDER_TAGS[side]
        if border.style == "none":
            border_xml.append(f'<a:{tag}><a:noFill/></a:{tag}>')
            continue
        assert border.color is not None and border.width is not None
        line_width = _powerpoint_line_width_emu(
            border.width, f"table {side} border width",
        )
        border_xml.append(
            f'<a:{tag} w="{line_width}">'
            f'<a:solidFill>{color_node_xml(border.color, theme_color_spec, "stroke")}'
            '</a:solidFill>'
            '<a:prstDash val="solid"/>'
            f'</a:{tag}>'
        )
    return "".join(border_xml)


def _table_merge_attrs(
    region: _TableMergeRegion | None,
    row_idx: int,
    col_idx: int,
) -> str:
    if region is None:
        return ""
    attrs: list[str] = []
    if row_idx == region.row and region.row_span > 1:
        attrs.append(f'rowSpan="{region.row_span}"')
    if col_idx == region.col and region.col_span > 1:
        attrs.append(f'gridSpan="{region.col_span}"')
    if col_idx > region.col:
        attrs.append('hMerge="1"')
    if row_idx > region.row:
        attrs.append('vMerge="1"')
    return (" " + " ".join(attrs)) if attrs else ""


_TOC_TABLE_RX = re.compile(r"toc|목차", re.I)

# Auto line spacing (2026-12-07 user rule, same recipe as content_balance_check CB09):
# a multi-line body row whose text fills < 50% of its height gets more line spacing,
# one value for the whole table body, at most 150%, never past 92% of any row.
_ROW_FILL_MIN = 0.50
_ROW_FILL_GOAL = 0.75
_ROW_FILL_MAX = 0.92
_LINE_SPACING_MAX = 150
_SINGLE_LINE = 1.2          # PowerPoint single line = 1.2 × font size
_PT_EMU = 12700


# 2026-12-10 user: cells broke a word early although room was left. The fixed estimate below
# (Hangul 0.93 em, "·" 0.55 em) is wider than the real glyphs (IBM Plex Sans KR: 0.89 / 0.33 em),
# so explicit breaks came a line too soon. When the table's font file is found, widths are measured.
_FONT_DIRS = (
    Path(__file__).resolve().parents[3] / "assets" / "fonts",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
    Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
    Path.home() / "Library" / "Fonts",
    Path.home() / ".local" / "share" / "fonts",
    Path("/usr/share/fonts"),
)
_MEASURE_FONT: list[Any] = [None]          # PIL font for the table being built, or None
_FONT_CACHE: dict[str, Any] = {}
_EM_CACHE: dict[tuple[int, str], float] = {}


def _measure_font(family: str | None) -> Any:
    """PIL font (1000 px) for a typeface's regular file, or None when PIL or the file is missing."""
    key = re.sub(r"[\s_-]", "", (family or "").lower())
    if not key:
        return None
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = None
        try:
            from PIL import ImageFont
        except Exception:  # noqa: BLE001 - estimate without PIL
            return None
        found = []
        for d in _FONT_DIRS:
            try:
                if d.is_dir():
                    found += [f for f in d.rglob("*") if f.suffix.lower() in (".ttf", ".otf")
                              and re.sub(r"[\s_-]", "", f.stem.lower()) in (key, key + "regular")]
            except OSError:
                continue
        for f in sorted(found, key=lambda f: "regular" not in f.stem.lower()):
            try:
                _FONT_CACHE[key] = ImageFont.truetype(str(f), 1000)
                break
            except Exception:  # noqa: BLE001
                continue
    return _FONT_CACHE[key]


def _char_em(ch: str) -> float:
    font = _MEASURE_FONT[0]
    if font is not None:
        k = (id(font), ch)
        if k not in _EM_CACHE:
            try:
                _EM_CACHE[k] = font.getlength(ch) / 1000 or _estimate_em(ch)
            except Exception:  # noqa: BLE001
                _EM_CACHE[k] = _estimate_em(ch)
        return _EM_CACHE[k]
    return _estimate_em(ch)


def _estimate_em(ch: str) -> float:
    if ch == " ":
        return 0.28
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 0.93
    return 0.62 if ch.isupper() else 0.55


def _estimated_lines(text: str, size_pt: float, width_pt: float) -> int:
    """Greedy word wrap with conservative glyph widths (Hangul 0.93 em, Latin 0.55 em)."""
    lines = 0
    for para in (text or "").split("\n"):
        width, n = 0.0, 1
        for word in para.split(" "):
            w = sum(_char_em(c) for c in word) * size_pt
            add = w if width == 0 else w + _char_em(" ") * size_pt
            if width and width + add > width_pt:
                n += 1
                width = w
            else:
                width += add
        lines += n
    return lines


def _auto_line_spacing(
    table_rows: list[list[Any]],
    header_rows: int,
    grid_widths: list[int],
    row_heights: list[int],
    body_font_hpt: int,
    style: dict[str, Any],
) -> int | None:
    """One body line spacing (percent) for the table, or None to keep single spacing."""
    setting = style.get("line_spacing", "auto")
    if setting in (False, 0, "off", "none"):
        return None
    if isinstance(setting, (int, float)) and not isinstance(setting, bool):
        return int(setting) if 80 <= setting <= 300 else None
    rows: list[tuple[int, float]] = []          # (max lines, single-spaced fill) per multi-line body row
    for row_idx in range(header_rows, len(table_rows)):
        inner_h = row_heights[row_idx] / _PT_EMU
        best_n, best_fill = 0, 0.0
        for col_idx, cell in enumerate(table_rows[row_idx]):
            if col_idx >= len(grid_widths):
                break
            data = _cell_payload(cell)
            if int(data.get("row_span") or 1) > 1 or int(data.get("col_span") or 1) > 1:
                continue                       # merged cells span other rows/columns: not judged
            paragraphs = _table_cell_paragraphs(data)
            text = "\n".join(p.text for p in paragraphs) if paragraphs else str(data.get("text") or "")
            if not text.strip():
                continue
            size = (_font_size_hpt(data.get("font_size"), 18) if "font_size" in data else body_font_hpt) / 100
            pad = {s: (_table_padding_value(data, style, s) or default) / _PT_EMU
                   for s, default in (("left", 91440), ("right", 91440), ("top", 45720), ("bottom", 45720))}
            n = _estimated_lines(text, size, max(1.0, grid_widths[col_idx] / _PT_EMU - pad["left"] - pad["right"]))
            fill = n * _SINGLE_LINE * size / max(1.0, inner_h - pad["top"] - pad["bottom"])
            if fill > best_fill:
                best_n, best_fill = n, fill
        if best_n >= 2:
            rows.append((best_n, best_fill))
    if not rows or min(f for _, f in rows) >= _ROW_FILL_MIN:
        return None
    want = max(_ROW_FILL_GOAL / f for _, f in rows if f < _ROW_FILL_MIN)
    cap = min(_ROW_FILL_MAX / f for _, f in rows)
    pct = int(min(_LINE_SPACING_MAX / 100, want, cap) * 100) // 5 * 5
    return pct if pct >= 110 else None


_CELL_ORPHAN_RATIO = 0.35       # a last line under 35% of the cell width is a dangling word
# PowerPoint's real glyphs are narrower than the estimate, so it pulls more onto the first
# line and can strand a word the estimate did not: an estimated last line under half the
# cell is re-broken too.
_CELL_RISK_RATIO = 0.50
_CELL_FITS_ONE_LINE = 1.08      # estimate within 8% of the cell width: treat as one line (measured fonts: 1.0)
_SEPARATORS = frozenset(("·", "ㆍ", "→", "←", "+", "/", "|", "-", "–", "—", "=", "×"))
_CELL_WRAP_MARGIN = 0.95


def _balanced_cell_lines(text: str, size_pt: float, width_pt: float, max_lines: int = 99) -> list[str] | None:
    """Even line breaks for a plain-text cell paragraph whose last wrapped line would dangle.

    PowerPoint wraps table cells greedily, so "…· 시나리오 / · 시점" leaves one word alone.
    When the conservative estimate says the paragraph wraps and the last line is short, the
    same number of lines is laid out at the smallest width that holds them (2026-12-07 user rule).
    """
    words: list[str] = []
    for w in (text or "").split(" "):
        if not w:
            continue
        if words and w in _SEPARATORS:
            words[-1] += " " + w          # never start a line with a lone "·" or "→"
        else:
            words.append(w)
    if len(words) < 3 or "\n" in text or width_pt <= 0:
        return None
    widths = [sum(_char_em(c) for c in w) * size_pt for w in words]
    space = _char_em(" ") * size_pt
    limit = width_pt * (0.98 if _MEASURE_FONT[0] else _CELL_WRAP_MARGIN)   # measured glyphs need little slack

    def breaks(cap: float) -> list[list[str]]:
        lines, cur, cur_w = [], [], 0.0
        for w, ww in zip(words, widths):
            add = ww if not cur else cur_w + space + ww
            if cur and add > cap:
                lines.append(cur)
                cur, cur_w = [w], ww
            else:
                cur, cur_w = cur + [w], add
        lines.append(cur)
        return lines

    if max(widths) > limit:
        return None
    if sum(widths) + space * (len(words) - 1) <= (1.0 if _MEASURE_FONT[0] else _CELL_FITS_ONE_LINE) * width_pt:
        return None                       # near one line: PowerPoint's narrower glyphs keep it on one
    greedy = breaks(limit)
    if len(greedy) < 2 or len(greedy) > max_lines:
        return None                       # one line, or no height for explicit lines

    def last_of(lines: list[list[str]]) -> float:
        return sum(widths[len(words) - len(lines[-1]):]) + space * (len(lines[-1]) - 1)

    orphan = _CELL_ORPHAN_RATIO * width_pt
    if _MEASURE_FONT[0]:
        # PowerPoint fills a line to the full width; the safe limit can hide the word it strands there
        full = breaks(width_pt)           # measured glyph widths match PowerPoint's own
        if len(full) < 2 or len(full[-1]) > 1 or last_of(full) >= orphan:
            return None                   # measured glyphs: only a single stranded word is re-broken
        greedy = full
        orphan = widths[-2] + space + widths[-1]   # least change: the stranded word gets one companion
    elif last_of(greedy) >= _CELL_RISK_RATIO * width_pt:
        return None
    # Same line count; the shortest line as long as it can be (max-min split; with measured glyphs only
    # as long as clears a stranded word), then every line from the top filled as far as that allows. Upper lines stay full (no break while room is left on the
    # line, 2026-12-10 user) and only the stranded last word gets company.
    n, k = len(words), len(greedy)
    pre = [0.0]
    for ww in widths:
        pre.append(pre[-1] + ww)

    def span(i: int, j: int) -> float:
        return pre[j] - pre[i] + space * (j - i - 1)

    memo: dict[tuple[int, int, float], bool] = {}

    def can(i: int, m: int, floor: float) -> bool:
        """Words i.. fit in m lines, each within the limit and at least `floor` wide."""
        if m == 0:
            return i == n
        key = (i, m, floor)
        if key not in memo:
            memo[key] = any(floor <= span(i, j) <= limit and can(j, m - 1, floor)
                            for j in range(i + 1, n - m + 2))
        return memo[key]

    floors = sorted({span(i, j) for i in range(n) for j in range(i + 1, n + 1) if span(i, j) <= limit})
    lo, hi = 0, len(floors) - 1
    while lo < hi:                        # largest floor that still splits into k lines
        mid = (lo + hi + 1) // 2
        if can(0, k, floors[mid]):
            lo = mid
        else:
            hi = mid - 1
    floor = floors[lo]
    if _MEASURE_FONT[0]:                  # least change: last line just clear of a stranded word
        floor = min(floor, next((f for f in floors if f >= orphan - 0.01), floor))
    if not can(0, k, floor):
        return None
    cuts, i = [], 0
    for m in range(k, 0, -1):
        j = max(j for j in range(i + 1, n - m + 2) if floor <= span(i, j) <= limit and can(j, m - 1, floor))
        cuts.append(" ".join(words[i:j]))
        i = j
    return cuts                           # a word still alone: pptx_fill_check widens the column


_CONTINUES = ("·", "ㆍ", ",", "(", "→", "+", "/", "및", "와", "과")
_WRAPPED_LINE = 0.70            # a paragraph this full of the cell width was a wrapped line
# A paragraph that opens with a note mark, an arrow or a short "label:" starts a new item
# ("상승: 2개 기업(…)", "※ 참고로 …", "→ 국내 상위 …", "⑷ 검증된 데이터", "1. …"); never fold it into the line above.
_NEW_ITEM = re.compile(r"^(?:[※→▶•▪■□◦○●\-⇒①-⑳⑴-⒇⒜-⒵㈀-㈛]|\(?\d{1,2}[.)]\s|\(?[가나다라마바사아자차카타파하a-h][.)]\s|[^\s:：]{1,8}\s?[:：]\s)")


def _join_wrapped_paragraphs(paragraphs: list[Any], size_pt: float, width_pt: float) -> list[Any]:
    """Merge plain paragraphs that are one sentence hand-wrapped into lines.

    Authors often type each visual line of a cell as its own paragraph; PowerPoint then keeps
    "…· 시나리오" / "· 시점" apart. A paragraph that nearly fills the cell followed by a short
    fragment, or one ending in a joining mark, is the same sentence: join it so the cell can
    be broken evenly. Paragraphs with run formatting are left alone."""
    if width_pt <= 0 or len(paragraphs) < 2:
        return list(paragraphs)

    def fmt(p: Any) -> Any:
        """'plain' for unformatted text, the shared run format, or None when runs differ."""
        if p.runs is None:
            return "plain"
        forms = {replace(r, text="") for r in p.runs}
        return next(iter(forms)) if len(forms) == 1 else None

    def text_of(p: Any) -> str:
        return p.text if p.runs is None else "".join(r.text for r in p.runs)

    def width(text: str, f: Any) -> float:
        size = (f.font_size / 100) if f not in ("plain", None) and f.font_size else size_pt
        return sum(_char_em(c) for c in text) * size

    out = [paragraphs[0]]
    for p in paragraphs[1:]:
        prev = out[-1]
        if p.bullet or prev.bullet:
            out.append(p)               # list items are never folded into one another
            continue
        f_prev, f_cur = fmt(prev), fmt(p)
        prev_t, cur_t = text_of(prev).rstrip(), text_of(p).strip()
        if (f_prev is None or f_prev != f_cur or not prev_t or not cur_t or prev.align != p.align
                or width(prev_t, f_prev) < _WRAPPED_LINE * width_pt or _NEW_ITEM.match(cur_t)):
            out.append(p)
            continue
        if width(cur_t, f_cur) < _CELL_ORPHAN_RATIO * width_pt or prev_t.endswith(_CONTINUES):
            joined = f"{prev_t} {cur_t}"
            out[-1] = (_TableParagraph(joined, prev.align) if f_prev == "plain"
                       else _TableParagraph(joined, prev.align, (replace(f_prev, text=joined),)))
        else:
            out.append(p)
    return out


_BULLET_INDENT = 0.95           # hanging indent of a bulleted cell paragraph, in em


def _bullet_indent_pt(size_hpt: int) -> float:
    """Hanging indent of a bulleted paragraph on the 0.5pt grid."""
    return round(size_hpt / 100 * _BULLET_INDENT * 2) / 2


def _ppr(align: str | None, line_pct: int | None, bullet_hpt: int | None = None, first: bool = True) -> str:
    """Paragraph properties; ``bullet_hpt`` (font size) makes it a bulleted item with a hanging indent."""
    attr = f' algn="{align}"' if align else ""
    body = ""
    if bullet_hpt:
        indent = int(_bullet_indent_pt(bullet_hpt) * _PT_EMU)
        attr = f' marL="{indent}" indent="-{indent}"' + (attr if align and align != "l" else "")
    if line_pct:
        body += f'<a:lnSpc><a:spcPct val="{line_pct * 1000}"/></a:lnSpc>'
    if bullet_hpt:
        if not first:
            gap = max(50, round(bullet_hpt * 0.3 / 50) * 50)      # 0.5pt grid (CB18)
            body += f'<a:spcBef><a:spcPts val="{gap}"/></a:spcBef>'
        body += '<a:buFont typeface="Arial"/><a:buChar char="&#8226;"/>'
    return f"<a:pPr{attr}>{body}</a:pPr>" if body else f"<a:pPr{attr}/>"


def uniform_table_align(table_id: str, style: dict[str, Any], preserve_source_style: bool) -> str | None:
    """One horizontal alignment for every cell of an authored table, or None to keep per-cell values.

    2026-12-07 user rule: a table whose columns mix left and centred cells reads as unfinished,
    so authored tables use one alignment, centred unless ``style.align`` names another. Source-PPTX
    tables (1:1 routes), TOC tables (chapter/section titles stay left) and tables that set
    ``style.uniform_align: false`` keep their per-cell alignment. After export,
    pptx_fill_check.layout_tables (CB21, 2026-12-10 user) re-aligns body columns: a column whose
    cells hold the same 1–2 lines stays centred, a column of descriptions goes left.
    """
    if preserve_source_style or style.get("uniform_align") is False or _TOC_TABLE_RX.search(table_id or ""):
        return None
    align = str(style.get("align") or "ctr")
    return align if align in {"l", "ctr", "r"} else "ctr"


def _build_native_table(elem: ET.Element, ctx: ConvertContext, payload: dict[str, Any]) -> ShapeResult:
    table_rows, col_count, merge_layout = _validate_table_payload(payload)
    header_rows = _table_header_rows(payload, len(table_rows))
    preserve_source_style = elem.get("data-pptx-native-source") == "pptx"

    style = payload.get("style") if isinstance(payload.get("style"), dict) else {}
    table_align = uniform_table_align(elem.get("id") or "", style, preserve_source_style)
    header_fill = _clean_hex(style.get("header_fill"), "#1F4E79")
    header_text = _clean_hex(style.get("header_text"), "#FFFFFF")
    body_fill = _clean_hex(style.get("body_fill"), "#FFFFFF")
    body_text = _clean_hex(style.get("body_text"), "#1F2937")
    band_fill = _clean_hex(style.get("band_fill"), "#F3F6FA")
    font_face = str(style["font_family"]) if style.get("font_family") else None
    _MEASURE_FONT[0] = _measure_font(font_face)
    body_font_size = _font_size_hpt(style.get("font_size"), 18)
    band_rows_enabled = _table_bool(
        style.get("band_row"),
        "style.band_row",
        default=True,
    )
    header_font_size = _font_size_hpt(
        style.get("header_font_size", style.get("font_size")),
        18,
    )

    off_x, off_y, ext_cx, ext_cy = _bounds(elem, payload, ctx)

    column_widths = payload.get("column_widths")
    grid_widths = _weighted_lengths(
        ext_cx,
        col_count,
        column_widths if isinstance(column_widths, list) else None,
        field_name="column_widths",
    )
    row_heights_raw = payload.get("row_heights")
    row_heights = _weighted_lengths(
        ext_cy,
        len(table_rows),
        row_heights_raw if isinstance(row_heights_raw, list) else None,
        field_name="row_heights",
    )

    grid_xml = "".join(f'<a:gridCol w="{width}"/>' for width in grid_widths)
    body_line_pct = None if preserve_source_style else _auto_line_spacing(
        table_rows, header_rows, grid_widths, row_heights, body_font_size, style,
    )
    rows_xml: list[str] = []
    for row_idx, row in enumerate(table_rows):
        is_header = row_idx < header_rows
        cells_xml: list[str] = []
        for col_idx, cell in enumerate(row):
            merge_region = merge_layout.get((row_idx, col_idx))
            merge_attrs = _table_merge_attrs(merge_region, row_idx, col_idx)
            if merge_region is not None and (
                row_idx != merge_region.row or col_idx != merge_region.col
            ):
                cells_xml.append(
                    f'<a:tc{merge_attrs}>'
                    '<a:txBody><a:bodyPr/><a:lstStyle/><a:p/></a:txBody>'
                    '<a:tcPr/>'
                    '</a:tc>'
                )
                continue

            cell_data = _cell_payload(cell)
            if preserve_source_style:
                fill = (
                    _clean_hex(cell_data.get("fill"), "#FFFFFF")
                    if cell_data.get("fill") is not None else None
                )
                color = (
                    _clean_hex(cell_data.get("color"), "#000000")
                    if cell_data.get("color") is not None else None
                )
                align = str(cell_data.get("align") or "l")
            else:
                fill = _clean_hex(
                    cell_data.get("fill"),
                    header_fill if is_header else (
                        band_fill
                        if band_rows_enabled and row_idx % 2 == 0 and row_idx
                        else body_fill
                    ),
                )
                color = _clean_hex(
                    cell_data.get("color"),
                    header_text if is_header else body_text,
                )
                align = table_align or str(cell_data.get("align") or ("ctr" if is_header else "l"))
            if align not in {"l", "ctr", "r"}:
                align = "l"
            line_pct = None if is_header else body_line_pct
            span = max(1, int(cell_data.get("col_span") or 1))
            free_pt = (sum(grid_widths[col_idx:col_idx + span])
                       - (_table_padding_value(cell_data, style, "left") or 91440)
                       - (_table_padding_value(cell_data, style, "right") or 91440)) / _PT_EMU

            rspan = max(1, int(cell_data.get("row_span") or 1))
            inner_h_pt = (sum(row_heights[row_idx:row_idx + rspan])
                          - (_table_padding_value(cell_data, style, "top") or 45720)
                          - (_table_padding_value(cell_data, style, "bottom") or 45720)) / _PT_EMU

            def cell_runs(text: str, hang_pt: float = 0.0, **kw: Any) -> str:
                """One run, or evenly broken runs joined by <a:br/> when the last line would dangle."""
                size_hpt = kw.get("font_size") or body_font_size
                pitch = _SINGLE_LINE * size_hpt / 100 * (line_pct or 100) / 100
                lines = None if preserve_source_style else _balanced_cell_lines(
                    text, size_hpt / 100, free_pt - hang_pt, max(1, int(inner_h_pt // pitch)))
                if not lines:
                    return _table_text_run(text, **kw)
                return "<a:br/>".join(_table_text_run(line, **kw) for line in lines)

            paragraphs = _table_cell_paragraphs(cell_data)
            if preserve_source_style:
                bold = (
                    _table_bool(cell_data["bold"], "cell bold", default=False)
                    if "bold" in cell_data else None
                )
                cell_font_size = (
                    _font_size_hpt(cell_data.get("font_size"), 18)
                    if "font_size" in cell_data else None
                )
            else:
                bold = _table_bool(cell_data.get("bold"), "cell bold", default=is_header)
                cell_font_size = (
                    _font_size_hpt(cell_data.get("font_size"), 18)
                    if "font_size" in cell_data
                    else body_font_size
                )
                if is_header and "font_size" not in cell_data:
                    cell_font_size = header_font_size
            language = (
                str(cell_data.get("lang") or style.get("lang") or "").strip()
                or None
            )
            if paragraphs is None:
                text = (
                    "" if cell_data.get("text") is None
                    else str(cell_data.get("text"))
                )
                paragraph_props = _ppr(align if align != "l" else None, line_pct)
                text_run_xml = cell_runs(
                    text,
                    color=color,
                    bold=bold,
                    font_size=cell_font_size,
                    font_face=font_face,
                    language=language,
                    theme_color_spec=ctx.theme_color_spec,
                )
                paragraphs_xml = (
                    f"<a:p>{paragraph_props}{text_run_xml}</a:p>"
                )
            else:
                paragraph_parts: list[str] = []
                if not preserve_source_style:
                    paragraphs = _join_wrapped_paragraphs(
                        paragraphs, (cell_font_size or body_font_size) / 100, free_pt,
                    )
                for p_idx, paragraph in enumerate(paragraphs):
                    paragraph_align = table_align or paragraph.align or align
                    bullet_hpt = (cell_font_size or body_font_size) if paragraph.bullet else None
                    hang_pt = _bullet_indent_pt(bullet_hpt) if bullet_hpt else 0.0
                    if bullet_hpt:
                        paragraph_align = "l"       # a list reads from the left whatever the table default
                    paragraph_props = _ppr(
                        paragraph_align
                        if (paragraph.align is not None and not table_align) or paragraph_align != "l"
                        else None,
                        line_pct, bullet_hpt, p_idx == 0,
                    )
                    if paragraph.runs is None:
                        text_run_xml = cell_runs(
                            paragraph.text, hang_pt,
                            color=color,
                            bold=bold,
                            font_size=cell_font_size,
                            font_face=font_face,
                            language=language,
                            theme_color_spec=ctx.theme_color_spec,
                        )
                    else:
                        def run_kw(run: _TableRun) -> dict[str, Any]:
                            return dict(
                                color=run.color or color,
                                bold=run.bold if run.bold is not None else bold,
                                font_size=(
                                    run.font_size
                                    if run.font_size is not None
                                    else cell_font_size
                                ),
                                font_face=run.font_family or font_face,
                                language=run.lang or language,
                                theme_color_spec=ctx.theme_color_spec,
                                italic=run.italic,
                                underline=run.underline,
                                strike=run.strike,
                                alt_language=run.alt_lang,
                                exact_font_face=run.font_family is not None,
                            )

                        if len(paragraph.runs) == 1:
                            # One formatting for the whole paragraph: it may be broken evenly.
                            only = paragraph.runs[0]
                            text_run_xml = cell_runs(only.text, hang_pt, **run_kw(only))
                        else:
                            text_run_xml = "".join(
                                _table_text_run(run.text, **run_kw(run)) for run in paragraph.runs
                            )
                    paragraph_parts.append(
                        f"<a:p>{paragraph_props}{text_run_xml}</a:p>"
                    )
                paragraphs_xml = "".join(paragraph_parts)
            # Every cell names its vertical anchor (middle unless the cell or style says
            # otherwise), source-style tables included: PowerPoint's own default is top,
            # which leaves text stuck to the row's upper border (2026-12-10 user rule).
            anchor_attr = f' anchor="{_table_anchor(cell_data, style)}"'
            tc_pr_attrs = f'{anchor_attr}{_table_padding_attrs(cell_data, style)}'
            border_xml = _table_border_xml(
                cell_data,
                style,
                ctx.theme_color_spec,
            )
            fill_xml = (
                '<a:solidFill>'
                f'{color_node_xml(fill, ctx.theme_color_spec, "fill")}'
                '</a:solidFill>'
                if fill else ""
            )
            cells_xml.append(
                f"<a:tc{merge_attrs}>"
                "<a:txBody><a:bodyPr/><a:lstStyle/>"
                f"{paragraphs_xml}"
                "</a:txBody>"
                f'<a:tcPr{tc_pr_attrs}>{border_xml}{fill_xml}</a:tcPr>'
                "</a:tc>"
            )
        rows_xml.append(f'<a:tr h="{row_heights[row_idx]}">{"".join(cells_xml)}</a:tr>')

    shape_id = ctx.next_id()
    first_row = _bool_attr(header_rows > 0)
    band_row = _bool_attr(band_rows_enabled)
    table_style_id = style.get("table_style_id")
    if table_style_id is None and not preserve_source_style:
        table_style_id = "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"
    table_style_xml = (
        f'<a:tableStyleId>{_xml_escape(str(table_style_id))}</a:tableStyleId>'
        if table_style_id else ""
    )
    name = _xml_escape(str(payload.get("name") or elem.get("id") or f"Native Table {shape_id}"))
    xml = f'''<p:graphicFrame>
<p:nvGraphicFramePr>
<p:cNvPr id="{shape_id}" name="{name}"/>
<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr>
<p:nvPr/>
</p:nvGraphicFramePr>
<p:xfrm><a:off x="{off_x}" y="{off_y}"/><a:ext cx="{ext_cx}" cy="{ext_cy}"/></p:xfrm>
<a:graphic>
<a:graphicData uri="{TABLE_URI}">
<a:tbl>
<a:tblPr firstRow="{first_row}" bandRow="{band_row}">
{table_style_xml}
</a:tblPr>
<a:tblGrid>{grid_xml}</a:tblGrid>
{''.join(rows_xml)}
</a:tbl>
</a:graphicData>
</a:graphic>
</p:graphicFrame>'''
    return ShapeResult(xml=xml, bounds_emu=(off_x, off_y, off_x + ext_cx, off_y + ext_cy))
