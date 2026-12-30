# Deployment

The app runs on Streamlit Community Cloud from the `main` branch of this repository, with `app.py` as the main file. Merging to `main` updates the live app within a few minutes.

## Release

1. Open a pull request into `main` and run `python -m pytest`.
2. Merge it.
3. Open the live app, choose **Try it with sample data** and check each page.

If the app does not update, open share.streamlit.io, select the app and choose **Reboot**. Use Python 3.12 or later.

## Roll back

Revert the merge commit on GitHub (open the merged pull request and choose **Revert**), then merge the revert. The last version before the redesign is commit `ac2b65e`.

## Secrets

In Streamlit Cloud, open the app, then **Settings > Secrets**, and use the names in `.streamlit/secrets.toml.example`.

- `EMAIL_SENDER` and `EMAIL_PASSWORD` turn on sending. For Gmail, use an app password. Existing values keep working.
- `APP_ACCESS_CODE` asks for a code before the app opens. Email sending stays off until it is set, because anyone with the link could otherwise send from the connected account.

Emails always show the real sender. To send from a classplus.co address, ask IT for that domain's SMTP details.
