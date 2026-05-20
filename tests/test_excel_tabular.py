"""
Regression tests for Excel tabular (row KV) ingestion.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from openpyxl import Workbook

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
if str(_ROOT / "ingestor") not in sys.path:
    sys.path.insert(0, str(_ROOT / "ingestor"))

import parse_files  # noqa: E402


def _row_only_chunks(chunks: list[tuple[str, dict]]) -> list[str]:
    return [t for t, m in chunks if m.get("chunk_kind") == "row"]


class ExcelTabularIngestTestCase(unittest.TestCase):
    def test_tabular_row_chunks_use_key_value_pairs(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            path = tmp.name
        try:
            pd.DataFrame({"ColA": ["a1"], "ColB": ["b1"]}).to_excel(
                path, sheet_name="S1", index=False,
            )
            with patch.object(parse_files.config, "INGEST_EXCEL_MARKDOWN_MODE", "tabular"):
                chunks = list(parse_files.parse_file(path))
            self.assertGreaterEqual(len(chunks), 2)
            row_chunks = [t for t in _row_only_chunks(chunks) if "[Anchor: a1]" in t]
            self.assertEqual(len(row_chunks), 1)
            self.assertIn("ColB: b1", row_chunks[0])
            self.assertNotRegex(row_chunks[0], r"\|\s*ColA\s*\|")
            summary_chunks = [t for t, m in chunks if m.get("chunk_kind") == "summary"]
            self.assertEqual(len(summary_chunks), 1)
        finally:
            os.unlink(path)

    def test_row_chunk_includes_one_line_sheet_context(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            path = tmp.name
        try:
            pd.DataFrame({"Vendor": ["Firefly"], "Cost": ["200k"]}).to_excel(
                path, sheet_name="Pricing", index=False,
            )
            with patch.object(parse_files.config, "INGEST_EXCEL_MARKDOWN_MODE", "tabular"):
                chunks = list(parse_files.parse_file(path))
            row_text = next(t for t in _row_only_chunks(chunks) if "Firefly" in t)
            self.assertIn("Context:", row_text)
            self.assertIn("Sheet: Pricing", row_text)
            self.assertIn("[Anchor: Firefly]", row_text)
            self.assertIn("Cost: 200k", row_text)
        finally:
            os.unlink(path)

    def test_rerank_text_shorter_than_index_chunk(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            path = tmp.name
        try:
            df = pd.DataFrame({
                "Item": ["1.15"],
                "Attachment C - RFP - Security.1": [
                    "Have you obtained any industry security certificates?",
                ],
                "Attachment C - RFP - Security.2": [
                    "Yes, ISO 27001:2013 and CMMI V2.0 certification.",
                ],
            })
            df.to_excel(path, sheet_name="D. Security", index=False)
            with patch.object(parse_files.config, "INGEST_EXCEL_MARKDOWN_MODE", "tabular"):
                chunks = list(parse_files.parse_file(path))
            row_pairs = [(t, m) for t, m in chunks if m.get("chunk_kind") == "row"]
            self.assertGreaterEqual(len(row_pairs), 1)
            text, meta = row_pairs[0]
            rerank = meta.get("rerank_text", "")
            self.assertLess(len(rerank), len(text))
            self.assertIn("Question:", rerank)
            self.assertIn("Answer:", rerank)
            self.assertIn("ISO 27001", rerank)
        finally:
            os.unlink(path)

    def test_anchor_column_prepended_when_configured(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            path = tmp.name
        try:
            pd.DataFrame({
                "Req ID": ["REQ-001"],
                "Cost": ["200k"],
            }).to_excel(path, sheet_name="S1", index=False)
            with patch.object(parse_files.config, "INGEST_EXCEL_MARKDOWN_MODE", "tabular"), patch.object(
                parse_files.config, "INGEST_ANCHOR_COLUMN", "Req ID",
            ):
                chunks = list(parse_files.parse_file(path))
            row_text = next(t for t in _row_only_chunks(chunks) if "Cost: 200k" in t)
            row_line = row_text.strip().split("\n")[-1]
            self.assertIn("[Anchor: REQ-001]", row_line)
            self.assertNotIn("Req ID:", row_line)
        finally:
            os.unlink(path)

    def test_vertical_merge_flatten_replicates_label_into_rows(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            path = tmp.name
        wb = Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "MS"
        ws["A1"] = "H1"
        ws["B1"] = "H2"
        ws["A2"] = "Cat"
        ws.merge_cells("A2:A3")
        ws["B2"] = "v1"
        ws["B3"] = "v2"
        wb.save(path)
        try:
            with patch.object(parse_files.config, "INGEST_EXCEL_MARKDOWN_MODE", "tabular"), patch.object(
                parse_files.config, "INGEST_EXCEL_FLATTEN_MERGES", True,
            ):
                chunks = list(parse_files.parse_file(path))
            row_bodies = [t for t in _row_only_chunks(chunks) if "H2:" in t]
            cat_rows = [t for t in row_bodies if "Cat" in t or "[Anchor: Cat]" in t]
            self.assertEqual(len(cat_rows), 2)
        finally:
            os.unlink(path)

    def test_pandas_gfm_legacy_emits_markdown_table(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            path = tmp.name
        try:
            pd.DataFrame({"ColA": ["a1"], "ColB": ["b1"]}).to_excel(
                path, sheet_name="S1", index=False,
            )
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                with patch.object(parse_files.config, "INGEST_EXCEL_MARKDOWN_MODE", "pandas_gfm"):
                    chunks = list(parse_files.parse_file(path))
            self.assertTrue(any(isinstance(w.message, DeprecationWarning) for w in caught))
            text, meta = chunks[0]
            self.assertIn("## S1", text)
            self.assertRegex(text, r"\|\s*ColA\s*\|")
            self.assertEqual(meta["type"], "xlsx")
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
