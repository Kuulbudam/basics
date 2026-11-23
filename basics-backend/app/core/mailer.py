"""Sends email (sign-in codes, password reset links).

Without SMTP settings: in development the message is written to the server log
so you can test; in production nothing is logged and sending fails, because a
sign-in code in a log file is a password lying around."""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from app.core.config import AppSettings

logger = logging.getLogger("basics.mail")


class MailError(RuntimeError):
    pass


def send_email(settings: AppSettings, to: str, subject: str, body: str, *, secret: str | None = None) -> None:
    if not settings.smtp_host:
        if settings.production:
            raise MailError("Email is not configured (BASICS_SMTP_HOST).")
        logger.warning("EMAIL (not sent, SMTP not configured) to=%s subject=%s\n%s", to, subject, body)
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
        logger.error("email to %s failed: %s", to, type(exc).__name__)
        raise MailError("Could not send email.") from exc
