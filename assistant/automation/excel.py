"""Excel automation helpers built on top of openpyxl."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

try:  # pragma: no cover - optional dependency
    from openpyxl import Workbook, load_workbook
    from openpyxl.utils import coordinate_from_string, column_index_from_string
except ImportError:  # pragma: no cover - optional dependency
    Workbook = None  # type: ignore
    load_workbook = None  # type: ignore
    coordinate_from_string = None  # type: ignore
    column_index_from_string = None  # type: ignore


class ExcelUnavailable(RuntimeError):
    pass


def _ensure_workbook(path: Path) -> Workbook:
    if Workbook is None or load_workbook is None:
        raise ExcelUnavailable("openpyxl kütüphanesi eksik. `pip install openpyxl` komutunu çalıştırın.")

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


__all__ = ["write_cell", "write_table", "ExcelUnavailable"]

