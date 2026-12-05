"""Sends email (sign-in codes, password reset links).

Without SMTP settings: in development the message is written to the server log
so you can test; in production nothing is logged and sending fails, because a
sign-in code in a log file is a password lying around."""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr

from app.core.config import AppSettings

logger = logging.getLogger("basics.mail")

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class MailError(RuntimeError):
    pass


def _safe(value, limit: int = 200) -> str:
    """One log line's worth: no line breaks that could forge log entries."""
    return str(value or "").replace("\r", " ").replace("\n", " ")[:limit]


def _sender(settings: AppSettings) -> dict:
    name, address = parseaddr(settings.smtp_from)
    return {"name": name or "Basics", "email": address}


def _send_brevo_api(settings: AppSettings, to: str, subject: str, body: str) -> None:
    """Brevo's HTTPS API. Use it where the host blocks email ports (Render's free tier)."""
    import httpx

    try:
        response = httpx.post(
            BREVO_URL,
            headers={"api-key": settings.brevo_api_key, "accept": "application/json"},
            json={"sender": _sender(settings), "to": [{"email": to}], "subject": subject, "textContent": body},
            timeout=15,
        )
    except Exception as exc:
        logger.error("email to %s failed: %s", _safe(to), type(exc).__name__)
        raise MailError("Could not send email.") from exc
    if response.status_code >= 400:
        logger.error("email to %s refused by Brevo: HTTP %s %s", _safe(to), response.status_code, _safe(response.text))
        raise MailError("Could not send email.")


def send_email(settings: AppSettings, to: str, subject: str, body: str, *, secret: str | None = None) -> None:
    if settings.brevo_api_key:
        _send_brevo_api(settings, to, subject, body)
        return

    if not settings.smtp_host:
        if settings.production:
            raise MailError("Email is not configured (BASICS_SMTP_HOST).")
        # Development only: show the email in the log so it can be tested without a mail server.
        # An email that carries a secret (sign-in code, temporary password) is never logged.
        if secret:
            logger.warning("EMAIL (not sent, SMTP not configured) to=%s subject=%s (body not logged: it holds a secret)",
                           _safe(to), _safe(subject))
        else:
            logger.warning("EMAIL (not sent, SMTP not configured) to=%s subject=%s body=%s",
                           _safe(to), _safe(subject), _safe(body, 2000))
        return

    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message["Message-ID"] = make_msgid(domain=settings.smtp_from.rsplit("@", 1)[-1].strip("> ") or None)
    message.set_content(body)

    context = ssl.create_default_context()
    try:
        if settings.smtp_ssl:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=context)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        with server as smtp:
            if settings.smtp_starttls and not settings.smtp_ssl:
                smtp.starttls(context=context)
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except Exception as exc:
        # Never include the message body (it may hold a code) in the error.
        logger.error("email to %s failed: %s", _safe(to), type(exc).__name__)
        raise MailError("Could not send email.") from exc
