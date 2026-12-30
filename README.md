# WhatsApp Campaign ROI Dashboard

Internal Classplus tool. KAMs upload a WhatsApp broadcast list and a sales export, see campaign ROI, download reports and email results to the tutor.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Tests: `pip install pytest`, then `python -m pytest`.

| Path | Purpose |
|---|---|
| `app.py` | Entry point, navigation, optional access code |
| `roi/phones.py` | Mobile number normalisation |
| `roi/loader.py` | CSV and Excel reading, column detection |
| `roi/engine.py` | Matching, duplicates, refunds, ROI |
| `roi/reports.py` | Excel reports |
| `roi/emailer.py` | Tutor email and SMTP |
| `ui/` | Pages, components, charts, theme |
| `tests/` | Automated tests |

See [how the numbers are calculated](docs/METHODOLOGY.md), [test results](docs/TESTING.md) and [deployment](DEPLOY_ONLINE.md).

Never commit student data. `.gitignore` blocks CSV, Excel and secrets files.
