import pytest

from roi.phones import BLANK, NOT_INDIAN_MOBILE, PRECISION_LOST, WRONG_LENGTH, mask_mobile, normalise_mobile

GOOD = "9876543210"


@pytest.mark.parametrize("value", [
    GOOD, 9876543210, 9876543210.0, "9876543210.0", "919876543210", 919876543210, 919876543210.0,
    "919876543210.0", "+91 98765 43210", "+91-98765-43210", "(+91) 9876543210", "09876543210", "0919876543210",
    "00919876543210", "+91 09876543210", " 9876543210 ", "'9876543210", "9.19876543210E+11", "9.87654321E+9",
    "9.87654321E9", "\u200b9876543210", "९८७६५४३२१०", "9876543210 / 9123456780", "12345 / 9876543210",
])
def test_valid_formats(value):
    assert normalise_mobile(value) == (GOOD, "")


@pytest.mark.parametrize("value,reason", [
    ("", BLANK), (None, BLANK), (float("nan"), BLANK), ("nan", BLANK), ("N/A", BLANK),
    ("9.19877E+11", PRECISION_LOST), ("9.2E+11", PRECISION_LOST), ("9.88E+9", PRECISION_LOST),
    ("12345", WRONG_LENGTH), ("98765432101234", WRONG_LENGTH), ("abc", WRONG_LENGTH), ("98765432.5", WRONG_LENGTH),
    ("1234567890", NOT_INDIAN_MOBILE), ("911234567890", NOT_INDIAN_MOBILE),
    ("+1 987 654 3210", NOT_INDIAN_MOBILE), ("+9779876543210", NOT_INDIAN_MOBILE),
])
def test_invalid_values_are_never_guessed(value, reason):
    assert normalise_mobile(value) == ("", reason)


def test_original_bug_decimal_suffix_no_longer_shifts_digits():
    """The old code read 919876543210.0 as 8765432100, so whole files failed to match."""
    assert normalise_mobile("919876543210.0")[0] == GOOD


def test_mask():
    assert mask_mobile(GOOD) == "98••••••10"
