"""
Sending the confirmation email.

Two free ways to send, picked by which env vars are set:
  1. Brevo API  (BREVO_API_KEY + EMAIL_FROM)  - plain HTTPS, so it also works on
     hosts that block SMTP ports. Free plan: 300 emails/day, no domain needed.
  2. SMTP       (SMTP_HOST, SMTP_USER, SMTP_PASSWORD + EMAIL_FROM) - e.g. Gmail
     with an app password.
With neither set and ENVIRONMENT=development, the link is printed in the server
console so you can test locally. In production, no provider = sending fails
(the signup is refused instead of creating an account nobody can confirm).
"""
from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

import httpx
from email_validator import EmailNotValidError, validate_email

from app.db.config import settings


class EmailSendError(Exception):
    """The confirmation email could not be sent."""


def check_email_address(email: str) -> str:
    """
    Returns the cleaned, lowercase address, or raises ValueError with a
    message that is safe to show the user. Besides the format, this checks
    that the domain really exists and accepts mail (DNS lookup).
    """
    try:
        result = validate_email(email, check_deliverability=settings.check_email_dns)
    except EmailNotValidError as exc:
        raise ValueError(f"That email address isn't valid: {exc}") from exc
    return result.normalized.lower()


def build_verification_link(token: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}/verify?token={quote(token)}"


def build_verification_email(link: str) -> tuple[str, str, str]:
    """Returns (subject, plain_text, html)."""
    hours = settings.verification_token_hours
    subject = "Confirm your email - Quran Study Companion"
    text = (
        "Assalamu alaikum,\n\n"
        "Thanks for signing up to Quran Study Companion. Please confirm your email "
        "address to activate your account:\n\n"
        f"{link}\n\n"
        f"This link works for {hours} hours. If you didn't create an account, you can "
        "ignore this email and nothing will happen.\n"
    )
    safe_link = html.escape(link, quote=True)
    body = f"""\
<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;color:#1b2b2f">
  <h2 style="margin-bottom:8px">Confirm your email</h2>
  <p>Assalamu alaikum,</p>
  <p>Thanks for signing up to <strong>Quran Study Companion</strong>.
     Please confirm your email address to activate your account.</p>
  <p style="margin:24px 0">
    <a href="{safe_link}"
       style="background:#c9a24b;color:#0e2429;padding:12px 22px;border-radius:8px;
              text-decoration:none;font-weight:bold">Confirm my email</a>
  </p>
  <p style="font-size:13px;color:#55666a">Or paste this link into your browser:<br>{safe_link}</p>
  <p style="font-size:13px;color:#55666a">This link works for {hours} hours. If you didn't
     create an account, ignore this email.</p>
</div>"""
    return subject, text, body


def _send_brevo(to: str, subject: str, text: str, body_html: str) -> None:
    payload = {
        "sender": {"name": settings.email_from_name, "email": settings.email_from},
        "to": [{"email": to}],
        "subject": subject,
        "htmlContent": body_html,
        "textContent": text,
    }
    try:
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            json=payload,
            headers={"api-key": settings.brevo_api_key, "accept": "application/json"},
            timeout=20.0,
        )
    except httpx.HTTPError as exc:
        raise EmailSendError(f"Brevo request failed: {exc}") from exc
    if resp.status_code >= 300:
        raise EmailSendError(f"Brevo rejected the email ({resp.status_code}): {resp.text[:200]}")


def _send_smtp(to: str, subject: str, text: str, body_html: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.email_from_name} <{settings.email_from or settings.smtp_user}>"
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(body_html, subtype="html")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailSendError(f"SMTP send failed: {exc}") from exc


def send_verification_email(to: str, token: str) -> None:
    link = build_verification_link(token)
    subject, text, body_html = build_verification_email(link)

    if settings.brevo_api_key and settings.email_from:
        _send_brevo(to, subject, text, body_html)
    elif settings.smtp_host and settings.smtp_user:
        _send_smtp(to, subject, text, body_html)
    elif settings.environment == "development":
        print(f"\n[DEV ONLY - no email provider configured] Confirmation link for {to}:\n{link}\n")
    else:
        raise EmailSendError("No email provider is configured (set BREVO_API_KEY + EMAIL_FROM).")
