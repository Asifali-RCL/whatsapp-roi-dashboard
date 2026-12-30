"""Tutor-facing ROI email: rendering and SMTP delivery."""
from __future__ import annotations

import re
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from html import escape

from .engine import Analysis
from .formatting import group_indian, inr, pct

_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
XLSX = ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@dataclass(frozen=True)
class SmtpSettings:
    sender: str
    password: str
    host: str = "smtp.gmail.com"
    port: int = 587
    username: str = ""
    from_name: str = "Classplus Campaign Reports"
    reply_to: str = ""

    @classmethod
    def from_lookup(cls, get) -> "SmtpSettings | None":
        """`get(name)` returns a secret or ''. EMAIL_SENDER / EMAIL_PASSWORD are the original names."""
        sender, password = get("EMAIL_SENDER"), get("EMAIL_PASSWORD")
        if not sender or not password:
            return None
        return cls(sender=sender, password=password, host=get("SMTP_HOST") or cls.host,
                   port=int(get("SMTP_PORT") or cls.port), username=get("SMTP_USERNAME"),
                   from_name=get("EMAIL_FROM_NAME") or cls.from_name, reply_to=get("EMAIL_REPLY_TO"))


def valid_email(address: str) -> bool:
    return bool(_EMAIL.fullmatch(address.strip())) and ".." not in address


def default_subject(campaign: dict) -> str:
    name = campaign.get("name") or "WhatsApp campaign"
    return f"{name}: campaign performance report"


def default_message(campaign: dict) -> str:
    name = campaign.get("name")
    about = f"your WhatsApp campaign “{name}”" if name else "your recent WhatsApp campaign"
    when = f", sent on {campaign['date']}" if campaign.get("date") else ""
    return (f"Here are the results of {about}{when}.\n\n"
            "The report below shows how many students we reached, how many purchased and the revenue generated.")


def _rows(a: Analysis, show_net: bool) -> list[tuple[str, str, bool]]:
    rows = [("Gross revenue", inr(a.gross_revenue), False), ("Campaign cost", inr(-a.campaign_cost), False)]
    if show_net:
        rows += [(f"Platform deductions ({', '.join(a.deductions)})" if a.deductions else "Platform deductions",
                  inr(-a.total_deductions), False), ("Net revenue", inr(a.net_revenue), True)]
    return rows


def _paragraphs(text: str, style: str) -> str:
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    return "".join(f'<p style="{style}">{escape(b.strip()).replace(chr(10), "<br>")}</p>' for b in blocks)


def render_html(a: Analysis, campaign: dict, greeting: str, message: str, closing: str,
                show_net: bool = True) -> str:
    """Tables and inline styles only: Gmail and Outlook drop flexbox and embedded data images."""
    font = "font-family:Inter,'Segoe UI',Arial,sans-serif;"
    para = f"{font}margin:0 0 14px;font-size:15px;line-height:1.6;color:#334155;"
    h2 = f"{font}margin:28px 0 12px;font-size:16px;font-weight:700;color:#0F2147;"
    roi = a.roi if show_net else a.gross_roi

    def kpi(label: str, value: str, side: str) -> str:
        return (f'<td width="50%" style="padding:0 0 12px;padding-{side}:6px;"><table role="presentation" width="100%" cellpadding="0" '
                f'cellspacing="0" style="background:#F5F8FF;border-radius:10px;"><tr><td style="padding:16px;">'
                f'<div style="{font}font-size:13px;color:#475569;">{label}</div>'
                f'<div style="{font}font-size:22px;font-weight:700;color:#0F2147;padding-top:4px;">{value}</div>'
                f'</td></tr></table></td>')

    kpis = [("Students reached", group_indian(a.broadcast_unique)),
            ("Students who purchased", group_indian(a.purchasing_students)),
            ("Conversion rate", pct(a.conversion_rate)),
            ("Return on investment" if show_net else "ROI before platform deductions", pct(roi, 0))]
    kpi_html = "".join(f"<tr>{kpi(*kpis[i], "right")}{kpi(*kpis[i + 1], "left")}</tr>" for i in (0, 2))

    details = [(k, campaign.get(f)) for k, f in [("Campaign", "name"), ("Educator", "tutor"), ("Date", "date"),
                                                 ("About", "description")] if campaign.get(f)]
    cell = f"{font}padding:9px 0;font-size:14px;border-bottom:1px solid #E2E8F0;"
    detail_html = "".join(f'<tr><td style="{cell}color:#475569;width:110px;">{k}</td>'
                          f'<td style="{cell}color:#0F2147;">{escape(str(v))}</td></tr>' for k, v in details)
    money_html = "".join(
        f'<tr><td style="{cell}color:{"#0F2147" if bold else "#475569"};font-weight:{700 if bold else 400};">{escape(k)}</td>'
        f'<td align="right" style="{cell}color:#0F2147;font-weight:{700 if bold else 600};white-space:nowrap;">{v}</td></tr>'
        for k, v, bold in _rows(a, show_net))

    top = a.courses.head(10)
    peak = max(top["Revenue"].max(), 1) if len(top) else 1
    course_html = "".join(
        f'<tr><td style="{cell}color:#0F2147;">{escape(str(r.Course))}'
        f'<div style="background:#E8EEFC;border-radius:3px;margin-top:6px;height:6px;font-size:0;line-height:0;">'
        f'<div style="background:#1F5EFF;border-radius:3px;height:6px;width:{max(r.Revenue, 0) / peak * 100:.0f}%;"></div>'
        f'</div></td><td align="right" style="{cell}color:#475569;padding-left:16px;">{r.Students}</td>'
        f'<td align="right" style="{cell}color:#0F2147;font-weight:600;padding-left:16px;white-space:nowrap;">'
        f'{inr(r.Revenue)}</td></tr>' for r in top.itertuples())
    if len(a.courses) > 10:
        rest = a.courses.iloc[10:]
        course_html += (f'<tr><td style="{cell}color:#475569;" colspan="2">{len(rest)} more courses</td>'
                        f'<td align="right" style="{cell}color:#0F2147;font-weight:600;">{inr(rest["Revenue"].sum())}</td></tr>')
    th = f"{font}padding:0 0 6px;font-size:12px;color:#475569;font-weight:600;"
    courses = (f'<h2 style="{h2}">Revenue by course</h2><table role="presentation" width="100%" cellpadding="0" '
               f'cellspacing="0"><tr><td style="{th}">Course</td><td align="right" style="{th}">Students</td>'
               f'<td align="right" style="{th}">Revenue</td></tr>{course_html}</table>') if len(top) else ""

    return f"""<div style="background:#F1F4F9;padding:24px 12px;">
<table role="presentation" align="center" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px;margin:0 auto;background:#FFFFFF;border-radius:14px;">
<tr><td style="background:#0F2147;border-radius:14px 14px 0 0;padding:22px 32px;">
<div style="{font}font-size:20px;font-weight:700;color:#FFFFFF;">classplus</div>
<div style="{font}font-size:14px;color:#C7D5F5;padding-top:2px;">WhatsApp campaign report</div></td></tr>
<tr><td style="padding:28px 32px 32px;">
{_paragraphs(greeting, para + "font-weight:600;color:#0F2147;")}{_paragraphs(message, para)}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:8px 0 0;">{kpi_html}</table>
<h2 style="{h2}">Campaign details</h2><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{detail_html}</table>
<h2 style="{h2}">Revenue details</h2><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{money_html}</table>
{courses}
<div style="padding-top:26px;">{_paragraphs(closing, para)}</div>
</td></tr></table></div>"""


def render_text(a: Analysis, campaign: dict, greeting: str, message: str, closing: str,
                show_net: bool = True) -> str:
    roi = a.roi if show_net else a.gross_roi
    lines = [greeting, "", message, "",
             f"Students reached: {group_indian(a.broadcast_unique)}",
             f"Students who purchased: {group_indian(a.purchasing_students)}",
             f"Conversion rate: {pct(a.conversion_rate)}",
             f"{'ROI' if show_net else 'ROI before platform deductions'}: {pct(roi, 0)}", ""]
    lines += [f"{k}: {v}" for k, v, _ in _rows(a, show_net)] + ["", "Revenue by course"]
    lines += [f"- {r.Course}: {inr(r.Revenue)} ({r.Students} students)" for r in a.courses.head(10).itertuples()]
    return "\n".join(lines + ["", closing])


def build_message(settings: SmtpSettings | None, to: str, subject: str, html: str, text: str,
                  attachments: list[tuple[str, bytes]] = ()) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = " ".join(subject.split())  # no line breaks, so no header injection
    msg["To"] = to.strip()
    if settings:
        # The original app claimed noreply@classplus.co while sending from Gmail, which mail
        # servers rewrite or mark as spoofed. The real sender is always used.
        msg["From"] = formataddr((settings.from_name, settings.sender))
        if settings.reply_to:
            msg["Reply-To"] = settings.reply_to
    msg.set_content(text)
    msg.add_alternative(f"<!DOCTYPE html><html><body style='margin:0;'>{html}</body></html>", subtype="html")
    for name, data in attachments:
        msg.add_attachment(data, maintype=XLSX[0], subtype=XLSX[1], filename=name)
    return msg


def send(settings: SmtpSettings, msg: EmailMessage) -> tuple[bool, str]:
    """Returns success only after the mail server accepts the message."""
    context = ssl.create_default_context()
    try:
        if settings.port == 465:
            server = smtplib.SMTP_SSL(settings.host, settings.port, timeout=30, context=context)
        else:
            server = smtplib.SMTP(settings.host, settings.port, timeout=30)
        with server:
            if settings.port != 465:
                server.starttls(context=context)
            server.login(settings.username or settings.sender, settings.password)
            server.send_message(msg)
        return True, "The mail server accepted the report for delivery."
    except smtplib.SMTPAuthenticationError:
        return False, "The mail server rejected the login. Check EMAIL_SENDER and EMAIL_PASSWORD in the app secrets."
    except smtplib.SMTPRecipientsRefused:
        return False, "The mail server refused this recipient. Check the tutor’s email address."
    except (smtplib.SMTPException, OSError):
        return False, "The email was not sent because the mail server could not be reached. Try again in a minute."
