# Test results (30 December 2026)

Environment: Python 3.12, Streamlit 1.69.0. Run `python -m pytest` to repeat the automated tests.

| Area | Result |
|---|---|
| Automated tests | 119 passed |
| Reported failure, rebuilt with made-up data (7,246 broadcast rows, 98 sales, one blank number) | Old logic: 0 matches. New: 60 of the 60 expected |
| ROI on that file | ₹60,000 − ₹8,549.10 − ₹4,440 = ₹47,010.90, ROI 550%. Matches a hand calculation |
| Real export of 87,041 broadcast rows and 340 sales | Same matches and gross revenue as a separate calculation. Cost differs by ₹11.80 because 10 foreign numbers are excluded |
| Largest list tried (240,376 rows) | Read and analysed in 1.3 seconds on a laptop |
| Downloads in a browser | All report, transaction and email files download |
| Layout | Checked at 1360 px and 375 px wide, with no sideways scrolling |

## Not tested

- The original 7,246 and 98 row files were not available, so the failure was rebuilt.
- Email sending was tested against a simulated mail server, not a real one.
