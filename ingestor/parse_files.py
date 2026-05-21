"""
parse_files.py
--------------
Document parsing for the RFP Knowledge Base ingestor.

Parsing paths:

  TABULAR  (.csv, .xlsx, .xls — default for Excel)
    Per sheet: P1 summary chunk + P0 key-value row chunks (self-contained for BGE).
    Optional legacy Excel modes via INGEST_EXCEL_MARKDOWN_MODE=pandas_gfm|markitdown.

  PROSE  (.pdf, .docx, .pptx, .txt, .md, .html, .xml)
    Uses MarkItDown. Yields one chunk per page/slide/section break.

Supported formats: PDF, DOCX, XLSX, XLS, PPTX, TXT, CSV, HTML, MD, XML
"""

import os
import re
import warnings
from io import BytesIO
from pathlib import Path
from typing import Generator

import pandas as pd
from markitdown import MarkItDown

from core import config
from core.logger import log

_md_converter = MarkItDown()

_RERANK_TEXT_MAX_CHARS = 1500
_EMPTY_CELL_VALUES = frozenset({"", "nan", "None", "NaN"})

_EXT_XLSX = ".xlsx"
SUPPORTED_EXTENSIONS = {
    ".pdf", ".docx", ".doc", _EXT_XLSX, ".xls",
    ".pptx", ".ppt", ".txt", ".csv", ".md",
    ".html", ".htm", ".xml",
}

_TABULAR_EXTENSIONS = {".csv", _EXT_XLSX, ".xls"}
_EXCEL_EXTENSIONS = {_EXT_XLSX, ".xls"}


# ── Tabular helpers ────────────────────────────────────────────────────────────

def _clean_headers(raw_columns) -> list[str]:
    """Sanitize pandas column names (unnamed / NaN → Column_N)."""
    cleaned = []
    for i, col in enumerate(raw_columns):
        s = str(col).strip()
        if s.lower().startswith("unnamed:") or s in ("nan", "None", ""):
            cleaned.append(f"Column_{i + 1}")
        else:
            cleaned.append(s)
    return cleaned


def _friendly_column_names(headers: list[str]) -> list[str]:
    """Map pandas .1 / .2 suffix columns to Question / Answer when unambiguous."""
    out = list(headers)
    q_idxs = [i for i, h in enumerate(headers) if re.search(r"\.1$", h)]
    a_idxs = [i for i, h in enumerate(headers) if re.search(r"\.2$", h)]
    if len(q_idxs) == 1:
        out[q_idxs[0]] = "Question"
    if len(a_idxs) == 1:
        out[a_idxs[0]] = "Answer"
    return out


def _promote_header_row_if_generic(df: pd.DataFrame) -> pd.DataFrame:
    """When pandas produced Column_1..N, use first row as headers if it looks like labels."""
    cols = [str(c) for c in df.columns]
    if not cols or not all(c.startswith("Column_") for c in cols):
        return df
    if df.empty:
        return df
    first = df.iloc[0]
    new_headers: list[str] = []
    for i, v in enumerate(first):
        label = str(v).strip()
        if label in _EMPTY_CELL_VALUES:
            new_headers.append(f"Column_{i + 1}")
        else:
            new_headers.append(label)
    if sum(1 for h in new_headers if not h.startswith("Column_")) < 2:
        return df
    df = df.copy()
    df.columns = _friendly_column_names(_clean_headers(new_headers))
    return df.iloc[1:].reset_index(drop=True)


def _normalize_tabular_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Shared cleaning for CSV and Excel before P0/P1 chunk generation."""
    df = df.copy()
    df = _promote_header_row_if_generic(df)
    df.columns = _friendly_column_names(_clean_headers(df.columns))
    df = df.replace("", pd.NA)
    df = df.dropna(how="all")
    df = df.dropna(axis=1, how="all")
    df = df.fillna("")
    df = df[~df.apply(
        lambda r: len({str(v).strip() for v in r if str(v).strip()}) <= 1,
        axis=1,
    )]
    return df


def _normalize_tabular_dataframe_for_md(df: pd.DataFrame) -> pd.DataFrame:
    """Legacy alias for pandas_gfm Excel path."""
    return _normalize_tabular_dataframe(df)


def _resolve_anchor_header(headers: list[str]) -> str | None:
    """Pick anchor column by configured name or index fallback."""
    anchor_name = (getattr(config, "INGEST_ANCHOR_COLUMN", None) or "").strip()
    if anchor_name and anchor_name in headers:
        return anchor_name
    idx = getattr(config, "INGEST_ANCHOR_COLUMN_INDEX", 0)
    if isinstance(idx, int) and 0 <= idx < len(headers):
        return headers[idx]
    return headers[0] if headers else None


def _cell_is_empty(value: object) -> bool:
    return str(value).strip() in _EMPTY_CELL_VALUES


def _make_sheet_summary(filename: str, sheet_name: str,
                        headers: list[str], df: pd.DataFrame) -> str:
    """P1 — sheet-level summary chunk."""
    col_str = " | ".join(headers)
    row_count = len(df)
    lines = [
        f"[Source: {filename} | Sheet: {sheet_name}]",
        f"Sheet '{sheet_name}' contains {row_count} data rows.",
        f"Columns: {col_str}.",
    ]
    value_hints = []
    for col in headers:
        if col not in df.columns:
            continue
        unique_vals = df[col].replace("", pd.NA).dropna().unique()
        if 2 <= len(unique_vals) <= 12:
            sample = ", ".join(str(v) for v in sorted(unique_vals)[:8])
            value_hints.append(f"{col}: [{sample}]")
    if value_hints:
        lines.append("Value ranges — " + " | ".join(value_hints) + ".")
    for _, row in df.iterrows():
        pairs = [
            f"{h}: {str(v).strip()}"
            for h, v in zip(headers, row)
            if not _cell_is_empty(v)
        ]
        if len(pairs) >= 2:
            lines.append("Example row: " + " | ".join(pairs[:8]))
            break
    return "\n".join(lines)


def _one_line_sheet_context(filename: str, sheet_name: str) -> str:
    return f"Context: {filename} | Sheet: {sheet_name}"


def _append_anchor_line(lines: list[str], headers: list[str], row: pd.Series, anchor_header: str | None) -> None:
    if not anchor_header or anchor_header not in headers:
        return
    anchor_val = str(row[anchor_header]).strip()
    if not _cell_is_empty(anchor_val):
        lines.append(f"ID: {anchor_val}")


def _append_qa_lines(lines: list[str], headers: list[str], row: pd.Series) -> None:
    if "Question" in headers:
        q_val = str(row["Question"]).strip()
        if not _cell_is_empty(q_val):
            lines.append(f"Question: {q_val[:600]}")
    if "Answer" in headers:
        a_val = str(row["Answer"]).strip()
        if not _cell_is_empty(a_val):
            lines.append(f"Answer: {a_val[:800]}")


def _append_generic_row_lines(
    lines: list[str],
    headers: list[str],
    row: pd.Series,
    anchor_header: str | None,
) -> None:
    for h, v in zip(headers, row):
        if anchor_header and h == anchor_header:
            continue
        v_str = str(v).strip()
        if _cell_is_empty(v_str) or not h.strip():
            continue
        if len(v_str) > 300:
            v_str = v_str[:300] + "..."
        lines.append(f"{h}: {v_str}")


def _row_to_rerank_text(
    sheet_name: str,
    headers: list[str],
    row: pd.Series,
    anchor_header: str | None = None,
) -> str:
    """Compact passage for cross-encoder (512-token joint limit with query)."""
    lines: list[str] = [f"Sheet: {sheet_name}"]
    _append_anchor_line(lines, headers, row, anchor_header)
    _append_qa_lines(lines, headers, row)
    if len(lines) <= 2 and "Question" not in headers:
        _append_generic_row_lines(lines, headers, row, anchor_header)
    text = "\n".join(lines)
    if len(text) > _RERANK_TEXT_MAX_CHARS:
        return text[:_RERANK_TEXT_MAX_CHARS] + "..."
    return text


def _row_anchor_value(row: pd.Series, anchor_header: str | None, headers: list[str]) -> str:
    if not anchor_header or anchor_header not in headers:
        return ""
    raw_anchor = str(row[anchor_header]).strip()
    if _cell_is_empty(raw_anchor):
        return ""
    return raw_anchor


def _row_kv_pairs(headers: list[str], row: pd.Series, anchor_header: str | None) -> list[str]:
    pairs: list[str] = []
    for h, v in zip(headers, row):
        if anchor_header and h == anchor_header:
            continue
        v_str = str(v).strip()
        if _cell_is_empty(v_str) or not h.strip():
            continue
        if len(v_str) > 400:
            v_str = v_str[:400] + "..."
        pairs.append(f"{h}: {v_str}")
    return pairs


def _row_to_text(
    filename: str,
    sheet_name: str,
    headers: list[str],
    row: pd.Series,
    anchor_header: str | None = None,
) -> str:
    """P0 — self-contained key-value row chunk with optional anchor prefix."""
    anchor_value = _row_anchor_value(row, anchor_header, headers)
    pairs = _row_kv_pairs(headers, row, anchor_header)
    if not pairs and not anchor_value:
        return ""
    body = " | ".join(pairs)
    if anchor_value:
        body = f"[Anchor: {anchor_value}] | {body}" if body else f"[Anchor: {anchor_value}]"
    return f"[Source: {filename} | Sheet: {sheet_name}]\n{body}"


def _yield_sheet_chunks(
    name: str,
    ext: str,
    sheets: dict[str, pd.DataFrame],
) -> Generator[tuple[str, dict], None, None]:
    """Emit P1 summary + P0 row chunks for all sheets (CSV and Excel tabular)."""
    if not sheets:
        log.warning(f"  [WARN] No readable sheets found in {name}")
        return
    total = len(sheets)
    doc_type = ext.lstrip(".")
    anchor_header: str | None = None
    for sheet_idx, (sheet_name, raw_df) in enumerate(sheets.items(), start=1):
        df = _normalize_tabular_dataframe(raw_df)
        if df.empty:
            log.info(f"    Sheet '{sheet_name}': empty after normalize, skipped.")
            continue
        headers = list(df.columns)
        if anchor_header is None:
            anchor_header = _resolve_anchor_header(headers)
        summary = _make_sheet_summary(name, sheet_name, headers, df)
        inline_ctx = _one_line_sheet_context(name, sheet_name)
        meta_base = {
            "source": name,
            "type": doc_type,
            "page": sheet_idx,
            "total": total,
        }
        summary_rerank = summary if len(summary) <= _RERANK_TEXT_MAX_CHARS else summary[:_RERANK_TEXT_MAX_CHARS] + "..."
        yield summary, {**meta_base, "chunk_kind": "summary", "rerank_text": summary_rerank}
        row_count = 0
        for _, row in df.iterrows():
            row_text = _row_to_text(
                name, sheet_name, headers, row, anchor_header=anchor_header,
            )
            if len(row_text.strip()) < 20:
                continue
            chunk_text = f"{inline_ctx}\n{row_text}"
            rerank_text = _row_to_rerank_text(
                sheet_name, headers, row, anchor_header=anchor_header,
            )
            row_count += 1
            yield chunk_text, {
                **meta_base,
                "chunk_kind": "row",
                "rerank_text": rerank_text,
            }
        log.info(f"    Sheet '{sheet_name}': {row_count} row chunks + 1 summary")


def _read_xlsx_frames_flatten_merges(filepath: str) -> dict[str, pd.DataFrame]:
    from openpyxl import load_workbook
    wb = load_workbook(filepath, data_only=True)
    for ws in wb.worksheets:
        merge_ranges = list(ws.merged_cells.ranges)
        for mr in merge_ranges:
            val = ws.cell(row=mr.min_row, column=mr.min_col).value
            rng = str(mr)
            ws.unmerge_cells(rng)
            for row in range(mr.min_row, mr.max_row + 1):
                for col in range(mr.min_col, mr.max_col + 1):
                    ws.cell(row=row, column=col).value = val
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    xl = pd.ExcelFile(buf)
    out: dict[str, pd.DataFrame] = {}
    for sname in xl.sheet_names:
        out[sname] = pd.read_excel(
            xl, sheet_name=sname, dtype=str, keep_default_na=False,
        )
    return out


def _load_excel_sheet_frames(filepath: str, ext: str) -> dict[str, pd.DataFrame] | None:
    flatten = config.INGEST_EXCEL_FLATTEN_MERGES and ext == _EXT_XLSX
    try:
        if ext == _EXT_XLSX and flatten:
            return _read_xlsx_frames_flatten_merges(filepath)
        xl = pd.ExcelFile(filepath)
        out: dict[str, pd.DataFrame] = {}
        for sname in xl.sheet_names:
            out[sname] = pd.read_excel(
                xl, sheet_name=sname, dtype=str, keep_default_na=False,
            )
        return out
    except Exception as e:
        log.error(f"  [ERROR] Could not read Excel {os.path.basename(filepath)}: {e}")
        return None


def _warn_legacy_excel_mode(mode: str) -> None:
    warnings.warn(
        f"INGEST_EXCEL_MARKDOWN_MODE={mode!r} is deprecated for retrieval; "
        "use tabular (default) for row-level key-value chunks. "
        "Re-ingest after switching.",
        DeprecationWarning,
        stacklevel=3,
    )


def _parse_excel_pandas_gfm(filepath: str) -> Generator[tuple[str, dict], None, None]:
    _warn_legacy_excel_mode("pandas_gfm")
    name = os.path.basename(filepath)
    ext = Path(filepath).suffix.lower()
    sheets = _load_excel_sheet_frames(filepath, ext)
    if sheets is None:
        return
    parts: list[str] = []
    for sheet_name, df in sheets.items():
        df = _normalize_tabular_dataframe_for_md(df)
        if df.empty:
            log.info(f"    Sheet '{sheet_name}': empty after normalize, skipped.")
            continue
        try:
            table_md = df.to_markdown(index=False, tablefmt="github")
        except ImportError as err:
            log.error(f"  [ERROR] Excel GFM tables require tabulate: {err}")
            return
        parts.append(f"## {sheet_name}\n{table_md}")
    if not parts:
        log.warning(f"  [WARN] No sheet content in {name}")
        return
    full_md = "\n\n".join(parts)
    sections = [s.strip() for s in full_md.split("\n---\n") if s.strip()]
    if not sections:
        sections = [full_md]
    total = len(sections)
    for idx, section in enumerate(sections, start=1):
        if len(section) < 40:
            continue
        yield section, {
            "source": name,
            "type": ext.lstrip("."),
            "page": idx,
            "total": total,
        }


def _parse_excel_legacy(filepath: str) -> Generator[tuple[str, dict], None, None]:
    mode = config.INGEST_EXCEL_MARKDOWN_MODE
    if mode == "markitdown":
        _warn_legacy_excel_mode("markitdown")
        yield from _parse_prose(filepath)
        return
    yield from _parse_excel_pandas_gfm(filepath)


def _parse_tabular(filepath: str) -> Generator[tuple[str, dict], None, None]:
    """Tabular path: CSV and Excel (default tabular KV)."""
    name = os.path.basename(filepath)
    ext = Path(filepath).suffix.lower()
    if ext in _EXCEL_EXTENSIONS:
        mode = config.INGEST_EXCEL_MARKDOWN_MODE
        if mode in ("pandas_gfm", "markitdown"):
            yield from _parse_excel_legacy(filepath)
            return
        sheets = _load_excel_sheet_frames(filepath, ext)
        if sheets is None:
            return
        yield from _yield_sheet_chunks(name, ext, sheets)
        return
    try:
        df = pd.read_csv(filepath, dtype=str, keep_default_na=False)
        sheets = {"Sheet1": df}
    except Exception as e:
        log.error(f"  [ERROR] Could not read CSV {name}: {e}")
        return
    yield from _yield_sheet_chunks(name, ext, sheets)


# ── Prose path (MarkItDown) ────────────────────────────────────────────────────

def _parse_prose(filepath: str) -> Generator[tuple[str, dict], None, None]:
    """Prose ingestion for PDF, DOCX, PPTX, TXT, HTML, XML, MD."""
    name = os.path.basename(filepath)
    ext = Path(filepath).suffix.lower()
    try:
        result = _md_converter.convert(filepath)
        text = (result.text_content or "").strip()
    except Exception as e:
        log.error(f"  [ERROR] MarkItDown failed on {name}: {e}")
        return
    if not text:
        log.warning(f"  [WARN] No text extracted from: {name}")
        return
    sections = [s.strip() for s in text.split("\n---\n") if s.strip()]
    if not sections:
        sections = [text]
    for idx, section in enumerate(sections, start=1):
        if len(section) < 40:
            continue
        yield section, {
            "source": name,
            "type": ext.lstrip("."),
            "page": idx,
            "total": len(sections),
        }


# ── Public interface ───────────────────────────────────────────────────────────

def parse_file(filepath: str) -> Generator[tuple[str, dict], None, None]:
    """
    Parse any supported document and yield (text, metadata) tuples.

    Tabular (.csv, .xlsx, .xls) yields P1 summary + P0 row chunks by default.
    Legacy Excel markdown modes: INGEST_EXCEL_MARKDOWN_MODE=pandas_gfm|markitdown.
    """
    ext = Path(filepath).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        log.info(f"  [SKIP] Unsupported format: {os.path.basename(filepath)}")
        return
    if ext in _TABULAR_EXTENSIONS:
        yield from _parse_tabular(filepath)
    else:
        yield from _parse_prose(filepath)


def iter_knowledge_base(kb_dir: str) -> Generator[tuple[str, dict], None, None]:
    """Walk the knowledge_base directory and yield all parsed (text, metadata) pairs."""
    kb_path = Path(kb_dir)
    all_files = [
        f for f in kb_path.rglob("*")
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    log.info(f"Found {len(all_files)} supported file(s) in {kb_dir}")
    for f in all_files:
        log.info(f"  Parsing: {f.name}")
        try:
            yield from parse_file(str(f))
        except Exception as e:
            log.error(f"  [ERROR] Failed on {f.name}: {e}")
