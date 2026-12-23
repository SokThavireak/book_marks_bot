"""Server-side verified-sender email delivery for 6-digit verification codes."""

import logging
import os
import smtplib
from email.message import EmailMessage

import requests

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Raised when the email provider fails or is not configured."""


def send_verification_code(to_email: str, code: str, *, purpose: str = "signup") -> None:
    """Send a 6-digit verification code via Resend API or SMTP. Never logs codes or secrets."""
    sender = (os.getenv("EMAIL_FROM") or "").strip()
    resend_key = (os.getenv("RESEND_API_KEY") or "").strip()
    smtp_host = (os.getenv("SMTP_HOST") or "").strip()

    action = "finish creating your Smart Bookmark account" if purpose == "signup" else "link this email to your Smart Bookmark account"
    subject = "Your Smart Bookmark verification code"
    text_body = (
        f"Your Smart Bookmark verification code is: {code}\n\n"
        f"Enter this 6-digit code to {action}.\n"
        f"This code expires in 30 minutes and can be used once.\n\n"
        f"If you did not request this code, you can ignore this email."
    )
    html_body = (
        f"<p>Your Smart Bookmark verification code is:</p>"
        f"<p style='font-size:28px;font-weight:700;letter-spacing:4px;margin:16px 0'>{code}</p>"
        f"<p>Enter this 6-digit code to {action}. This code expires in 30 minutes and works once.</p>"
        f"<p style='color:#666;font-size:13px'>If you did not request this code, you can ignore this email.</p>"
    )

    if resend_key and sender:
        try:
            response = requests.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": sender,
                    "to": [to_email],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
                timeout=10,
            )
            if response.status_code >= 400:
                logger.warning("Email provider rejected verification delivery (status=%s)", response.status_code)
                raise EmailDeliveryError("Could not deliver verification email. Please try again.")
            return
        except requests.RequestException as exc:
            logger.warning("Email provider request failed (%s)", type(exc).__name__)
            raise EmailDeliveryError("Could not deliver verification email. Please try again.") from None

    if smtp_host and sender:
        port = int(os.getenv("SMTP_PORT") or "587")
        username = (os.getenv("SMTP_USERNAME") or "").strip()
        password = os.getenv("SMTP_PASSWORD") or ""
        use_tls = (os.getenv("SMTP_USE_TLS") or "true").lower() in {"true", "1", "yes"}
        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        try:
            with smtplib.SMTP(smtp_host, port, timeout=10) as client:
                if use_tls:
                    client.starttls()
                if username:
                    client.login(username, password)
                client.send_message(msg)
            return
        except (OSError, smtplib.SMTPException) as exc:
            logger.warning("SMTP verification delivery failed (%s)", type(exc).__name__)
            raise EmailDeliveryError("Could not deliver verification email. Please try again.") from None

    logger.warning("Email verification attempted without configured EMAIL_FROM and provider credentials")
    raise EmailDeliveryError("Email delivery is not configured on this server. Please try again later.")
