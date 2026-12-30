import csv
import io
import sys
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def make_csv():
    def make(rows):
        buf = io.StringIO()
        csv.writer(buf).writerows(rows)
        return buf.getvalue().encode()
    return make


@pytest.fixture
def make_xlsx():
    def make(rows, **more_sheets):
        wb = openpyxl.Workbook()
        for r in rows:
            wb.active.append(r)
        for title, content in more_sheets.items():
            ws = wb.create_sheet(title)
            for r in content:
                ws.append(r)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    return make
