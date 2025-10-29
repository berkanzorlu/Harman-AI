"""Excel automation helpers built on top of openpyxl."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable, List

from assistant.self_repair import ensure_package

Workbook = None
load_workbook = None
coordinate_from_string = None
column_index_from_string = None


class ExcelUnavailable(RuntimeError):
    pass


def _load_openpyxl() -> None:
    global Workbook, load_workbook, coordinate_from_string, column_index_from_string
    if Workbook is not None and load_workbook is not None:
        return
    if not ensure_package("openpyxl"):
        raise ExcelUnavailable("openpyxl kütüphanesi yüklenemedi.")
    from openpyxl import Workbook as _Workbook  # type: ignore
    from openpyxl import load_workbook as _load_workbook  # type: ignore
    from openpyxl.utils import (  # type: ignore
        coordinate_from_string as _coordinate_from_string,
        column_index_from_string as _column_index_from_string,
    )

    Workbook = _Workbook
    load_workbook = _load_workbook
    coordinate_from_string = _coordinate_from_string
    column_index_from_string = _column_index_from_string


def _ensure_workbook(path: Path):
    _load_openpyxl()
    assert load_workbook is not None  # for type checkers
    assert Workbook is not None

    if path.exists():
        return load_workbook(path)
    wb = Workbook()
    wb.save(path)
    return wb


def write_cell(path: str, sheet_name: str, cell: str, value: str) -> None:
    """Write a value to a workbook cell."""

    workbook_path = Path(path)
    wb = _ensure_workbook(workbook_path)
    if sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
    else:
        ws = wb.create_sheet(sheet_name)
    ws[cell] = value
    wb.save(workbook_path)


def write_table(path: str, sheet_name: str, origin: str, rows: Iterable[Iterable[str]]) -> None:
    workbook_path = Path(path)
    wb = _ensure_workbook(workbook_path)
    if sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
    else:
        ws = wb.create_sheet(sheet_name)

    if coordinate_from_string is None or column_index_from_string is None:
        raise ExcelUnavailable("openpyxl kütüphanesi eksik. `pip install openpyxl` komutunu çalıştırın.")

    column_letter, row_index = coordinate_from_string(origin)
    column_index = column_index_from_string(column_letter)
    for row_offset, row in enumerate(rows):
        for column_offset, value in enumerate(row):
            ws.cell(row=row_index + row_offset, column=column_index + column_offset, value=value)
    wb.save(workbook_path)


def _split_values(text: str) -> List[str]:
    pieces = [piece.strip() for piece in re.split(r"[;,\t]", text) if piece.strip()]
    return pieces


def _coerce_row(values: object) -> List[str]:
    if isinstance(values, (str, bytes)):
        return _split_values(values.decode() if isinstance(values, bytes) else values)
    if isinstance(values, Iterable):
        result: List[str] = []
        for item in values:
            if item is None:
                result.append("")
            else:
                result.append(str(item).strip())
        return [value for value in result if value]
    return []


def _sanitize_sheet_name(name: str) -> str:
    cleaned = re.sub(r"[\\/:*?\[\]]", " ", name).strip()
    if not cleaned:
        return "Sayfa1"
    return cleaned[:31]


def _interpret_description(description: str) -> tuple[str, List[str], List[List[str]]]:
    sheet_name = "Sayfa1"
    headers: List[str] = []
    rows: List[List[str]] = []

    raw = description.strip()
    if not raw:
        return sheet_name, headers, rows

    parsed: object
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = None

    if isinstance(parsed, dict):
        sheet_candidate = parsed.get("sheet") or parsed.get("sheet_name") or parsed.get("sayfa")
        if isinstance(sheet_candidate, str) and sheet_candidate.strip():
            sheet_name = sheet_candidate.strip()
        header_candidate = parsed.get("headers") or parsed.get("sutunlar") or parsed.get("columns")
        headers = _coerce_row(header_candidate) if header_candidate is not None else []
        row_candidate = parsed.get("rows") or parsed.get("satirlar") or parsed.get("data")
        if isinstance(row_candidate, Iterable) and not isinstance(row_candidate, (str, bytes)):
            for entry in row_candidate:
                row = _coerce_row(entry)
                if row:
                    rows.append(row)
    else:
        sheet_pattern = re.compile(r"(?:sheet|sayfa|sekme)(?: adı| name)?[:=]([^\n]+)", re.IGNORECASE)
        match = sheet_pattern.search(raw)
        if match:
            candidate = match.group(1).strip()
            if candidate:
                sheet_name = candidate

        header_pattern = re.compile(r"(?:başlık(?:lar)?|sütun(?:lar)?|kolon(?:lar)?)[^:=]*[:=]([^\n]+)", re.IGNORECASE)
        header_match = header_pattern.search(raw)
        if header_match:
            headers = _split_values(header_match.group(1))

        row_pattern = re.compile(r"(?:satır|row|veri)[^:=]*[:=]([^\n]+)", re.IGNORECASE)
        for row_match in row_pattern.finditer(raw):
            candidate = _split_values(row_match.group(1))
            if candidate:
                rows.append(candidate)

        if not rows:
            lines = [line.strip() for line in raw.splitlines() if line.strip()]
            if lines:
                if not headers and ("," in lines[0] or ";" in lines[0] or "\t" in lines[0]):
                    headers = _split_values(lines[0])
                    for extra in lines[1:]:
                        candidate = _split_values(extra)
                        if candidate:
                            rows.append(candidate)
                elif len(lines) == 1 and ("," in lines[0] or ";" in lines[0]):
                    headers = _split_values(lines[0])

    return _sanitize_sheet_name(sheet_name), headers, rows


def create_workbook_from_description(path: str, description: str = "") -> Path:
    if Workbook is None:
        raise ExcelUnavailable("openpyxl kütüphanesi eksik. `pip install openpyxl` komutunu çalıştırın.")

    workbook_path = Path(path)
    workbook_path.parent.mkdir(parents=True, exist_ok=True)

    sheet_name, headers, rows = _interpret_description(description)

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name

    current_row = 1
    if headers:
        for column_index, header in enumerate(headers, start=1):
            worksheet.cell(row=current_row, column=column_index, value=header)
        current_row += 1

    for row in rows:
        for column_index, value in enumerate(row, start=1):
            worksheet.cell(row=current_row, column=column_index, value=value)
        current_row += 1

    cleaned_description = description.strip()
    if cleaned_description:
        notes = workbook.create_sheet("Notlar")
        notes["A1"] = "Talimat"
        for index, line in enumerate(cleaned_description.splitlines(), start=2):
            notes.cell(row=index, column=1, value=line.strip())

    workbook.save(workbook_path)
    return workbook_path


__all__ = ["write_cell", "write_table", "create_workbook_from_description", "ExcelUnavailable"]

