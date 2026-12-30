import pytest

from roi.loader import UploadError, detect_columns, find_mobile_column, read_table


@pytest.mark.parametrize("name,data,words", [
    ("a.pdf", b"x", "not supported"), ("a.csv", b"", "empty"), ("a.csv", b"  \n ", "empty"),
    ("a.csv", b"name,mobile\n", "no data rows"), ("a.xlsx", b"PK\x03\x04 broken", "could not be read"),
    ("a.xlsx", b"\xd0\xcf\x11\xe0rest", "old .xls or password-protected"),
    ("a.csv", b"\x89PNG\x00\x00\x00", "not a valid CSV"),
])
def test_bad_files_give_clear_errors(name, data, words):
    with pytest.raises(UploadError, match=words):
        read_table(name, data)


def test_empty_workbook(make_xlsx):
    with pytest.raises(UploadError, match="no data"):
        read_table("a.xlsx", make_xlsx([]))


@pytest.mark.parametrize("header", ["Mobile", "PHONE", "Contact", "Mobile Number", "Phone Number", "mobile_no",
                                    "Contact No.", "Number", "WhatsApp Number", "student_number"])
def test_mobile_headers(make_csv, header):
    df = read_table("a.csv", make_csv([["name", header], ["A", "919876543210"]])).df
    assert find_mobile_column(df) == header


def test_headerless_file_keeps_first_student(make_csv):
    t = read_table("a.csv", make_csv([["Asha", "919876543210"], ["Ravi", "919876543211"]]))
    assert len(t.df) == 2 and find_mobile_column(t.df) == "Column 2"


def test_title_rows_are_skipped(make_xlsx):
    t = read_table("a.xlsx", make_xlsx([["Campaign export"], ["Name", "Mobile"], ["A", 9876543210]]))
    assert list(t.df.columns) == ["Name", "Mobile"] and len(t.df) == 1


def test_numeric_ids_are_not_mistaken_for_mobiles(make_csv):
    df = read_table("a.csv", make_csv([["PaymentID", "Whom"], ["9876543210", "9123456780"]])).df
    assert find_mobile_column(df) == "Whom"


def test_right_sheet_encoding_and_delimiter(make_xlsx):
    t = read_table("a.xlsx", make_xlsx([["Notes"], ["x"], ["y"]], Data=[["Mobile"], [9876543210]]))
    assert list(t.df.columns) == ["Mobile"]
    assert list(read_table("a.csv", "name;mobile\nZoë;9876543210".encode("cp1252")).df.iloc[0]) == ["Zoë", "9876543210"]
    assert len(read_table("a.csv", "name\tmobile\nA\t9876543210\n".encode("utf-16")).df) == 1


def test_uneven_rows_and_repeated_headers(make_csv):
    df = read_table("a.csv", make_csv([["mobile", "mobile"], ["9876543210"], ["9876543211", "", "extra"]])).df
    assert list(df.columns) == ["mobile", "mobile (2)", "Column 3"] and len(df) == 2


def test_classplus_export_columns(make_csv):
    head = ["CourseName", "TransDate", "PaymentID", "Amount_Paid", "Current_CoursePrice", "transactionid",
            "Backend Trans?", "name", "mobile"]
    found = detect_columns(read_table("a.csv", make_csv([head, ["C", "2026-12-01", "1", "10", "20", "t", "No", "A", "919876543210"]])).df)
    assert found == {"name": "name", "course": "CourseName", "amount": "Amount_Paid", "date": "TransDate",
                     "payment_id": "PaymentID", "transaction_id": "transactionid", "status": None,
                     "backend": "Backend Trans?", "mobile": "mobile"}
