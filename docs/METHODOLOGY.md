# How the numbers are calculated

## Formulas

| Metric | Formula |
|---|---|
| Unique students reached | Distinct valid 10-digit Indian mobiles in the broadcast list |
| Matching students | Reached students who appear in the sales file |
| Purchasing students | Matching students with at least one counted purchase above ₹0 |
| Conversion rate | Purchasing students ÷ unique students reached |
| Gross revenue | Amount paid on counted transactions, less refund entries |
| Campaign cost | Messages charged × cost per message (default ₹1.18) |
| Platform deductions | Sum of the selected deduction columns on counted transactions |
| Net revenue | Gross revenue − campaign cost − platform deductions |
| ROI | Net revenue ÷ campaign cost |
| ROI before deductions | (Gross revenue − campaign cost) ÷ campaign cost |

## Changes from the earlier version

- **ROI now includes platform deductions.** The old figure is still shown as "ROI before deductions".
- **Decimal phone numbers match.** Excel turns a phone column into decimals when any cell is blank. The old code read `919876543210.0` as `8765432100`, so every number in that file was wrong and nothing matched.
- **Repeated records and refunds are excluded.** The old version counted them.
- **Broadcast cost** still uses unique valid numbers. Charging every valid row is available in Campaign Settings.

## Rules

**Mobile numbers.** `+91`, `91`, `0`, spaces, punctuation and decimals are removed. The result must be 10 digits starting with 6 to 9. Everything else is listed as invalid with a reason. Values such as `9.19877E+11` have lost digits and are never guessed. Foreign numbers are reported as invalid and are not in the cost.

**Duplicates.** A record repeats when payment ID (or transaction ID), student and course are all the same. The ID alone is not enough, because backend additions share one transaction ID across many students. Rows without an ID must be identical in every column.

**Refunds.** Rows whose status says refunded, cancelled, failed, pending or similar are excluded. Negative amounts are deducted. Partial refunds are counted in full with a warning, because the refund amount is not in the file.

**Deductions.** `cpshare`, `IHC`, `tutorShare`, `razorpayShare` and `platformFee` are deducted when present. `HandlingFee` is optional because it equals `IHC` in Classplus exports, and counting both would deduct it twice.

**Backend additions** (`Backend Trans?` = Yes) are counted, as before. The dashboard shows their value, and Campaign Settings can exclude them.

**Attribution.** A match means the buyer was in the broadcast list. It does not prove the message caused the purchase. Turn on "Count only purchases on or after the campaign date" to leave out earlier purchases.
