"""B5: the single way the app sends email.

Backends (EMAIL_BACKEND):
  disabled  default. Nothing is sent; callers see `available == False` and say so plainly.
  smtp      any provider that offers SMTP (Resend, Postmark, SendGrid, Amazon SES, Gmail Workspace, your own server). TLS is required in production.
  console   development only: writes the message to the log so a developer can copy a link. Refused in production (the log would hold reset links).

Safety rules kept here, in one place:
- Header values come from `email.message.EmailMessage`, which refuses line breaks, so a recipient or subject can never inject headers.
- A failure is reported as a short code and never logs the address, the subject or the body.
- Sending has a hard timeout so a slow provider cannot hang a request worker.
"""
import logging
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from typing import List, Optional

from app.config import Settings

logger = logging.getLogger(__name__)


class EmailError(Exception):
    """Delivery failed. The message is a short code, never the address or content."""


@dataclass(frozen=True)
class OutboundEmail:
    to: str
    subject: str
    text: str
    html: Optional[str] = None


# C11: failures that retrying cannot fix (wrong credentials, a refused address, a malformed message). Everything else is treated as temporary.
PERMANENT_CODES = frozenset({"SMTPAuthenticationError", "SMTPRecipientsRefused", "SMTPSenderRefused", "SMTPDataError", "SMTPNotSupportedError",
                             "SMTPHeloError", "ValueError", "email_unavailable"})


class EmailSender:
    available = False
    retry_attempts = 1                  # C11: total tries per message; build_sender sets this from settings
    retry_delay = 0.0                   # seconds before the 2nd try, doubling after that

    def send(self, msg: OutboundEmail) -> None:             # pragma: no cover - interface
        raise EmailError("email_unavailable")


class DisabledSender(EmailSender):
    available = False


class ConsoleSender(EmailSender):
    available = True

    def send(self, msg: OutboundEmail) -> None:
        logger.info("email (console backend)\nTo: %s\nSubject: %s\n\n%s", msg.to, msg.subject, msg.text)


class MemorySender(EmailSender):
    """For tests: keeps what would have been sent."""
    available = True

    def __init__(self, fail: bool = False, fail_times: int = 0, code: str = "send_failed", attempts: int = 1) -> None:
        self.sent: List[OutboundEmail] = []
        self.fail, self.fail_times, self.code = fail, fail_times, code
        self.calls = 0
        self.retry_attempts = attempts

    def send(self, msg: OutboundEmail) -> None:
        self.calls += 1
        if self.fail or self.calls <= self.fail_times:
            raise EmailError(self.code)
        self.sent.append(msg)


class SmtpSender(EmailSender):
    available = True

    def __init__(self, settings: Settings) -> None:
        self.host, self.port = settings.smtp_host, settings.smtp_port
        self.username = settings.smtp_username
        self.password = settings.smtp_password.get_secret_value() if settings.smtp_password else None
        self.security, self.timeout = settings.smtp_security, settings.email_timeout_seconds
        self.from_addr, self.from_name = settings.email_from, settings.email_from_name

    def _build(self, msg: OutboundEmail) -> EmailMessage:
        m = EmailMessage()
        m["From"] = formataddr((self.from_name, self.from_addr))
        m["To"] = msg.to
        m["Subject"] = msg.subject
        m.set_content(msg.text)
        if msg.html:
            m.add_alternative(msg.html, subtype="html")
        return m

    def send(self, msg: OutboundEmail) -> None:
        try:
            message = self._build(msg)                      # raises on a line break in any header
            ctx = ssl.create_default_context()
            if self.security == "ssl":
                server = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout, context=ctx)
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            with server:
                if self.security == "starttls":
                    server.starttls(context=ctx)
                if self.username and self.password:
                    server.login(self.username, self.password)
                server.send_message(message)
        except Exception as exc:                            # smtplib, socket, ssl, header errors: all become one safe code
            raise EmailError(type(exc).__name__) from None


def build_sender(settings: Settings) -> EmailSender:
    if settings.email_backend == "smtp":
        sender: EmailSender = SmtpSender(settings)
    elif settings.email_backend == "console":
        sender = ConsoleSender()
    else:
        return DisabledSender()
    sender.retry_attempts, sender.retry_delay = settings.email_send_attempts, settings.email_retry_delay_seconds
    return sender


def send_safely(sender: EmailSender, msg: OutboundEmail) -> bool:
    """Sends and never raises. Logs a code only (no address, subject or body). Returns whether it was handed to the provider.

    C11: a temporary failure is tried again up to `sender.retry_attempts` times in total, waiting `retry_delay` seconds and doubling each time
    (the default settings wait 1 s then 2 s, so a failing message costs at most about 3 s). A permanent failure (see PERMANENT_CODES) is not
    repeated. Nothing is stored between tries, so a long outage still loses the email, and a provider that accepted a message but timed out
    before saying so can cause a duplicate."""
    if not sender.available:
        return False
    attempts = max(1, int(getattr(sender, "retry_attempts", 1)))
    delay = max(0.0, float(getattr(sender, "retry_delay", 0.0)))
    for n in range(1, attempts + 1):
        try:
            sender.send(msg)
            return True
        except EmailError as exc:
            code = str(exc)[:60]
        except Exception:                                   # a custom sender must not be able to break a request
            code = "unexpected"
        if n >= attempts or code in PERMANENT_CODES:
            logger.warning("email send failed", extra={"code": code, "attempts": n})
            return False
        logger.info("email send failed, trying again", extra={"code": code, "attempt": n})
        if delay:
            time.sleep(delay * (2 ** (n - 1)))
    return False
