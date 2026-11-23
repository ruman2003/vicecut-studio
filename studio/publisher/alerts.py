"""Email and System Alert Notification Engine for ViceCut Studio.

Dispatches pipeline failure alerts and daily production success summaries.
Reads SMTP credentials from environment variables:
  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, OWNER_EMAIL
Gracefully falls back to local logging in data/alerts.log when SMTP is not configured.
"""

from __future__ import annotations

import datetime
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def _get_project_root() -> str:
    """Return absolute path to vicecut-studio root directory."""
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def send_alert(
    subject: str,
    body: str,
    level: str = "ERROR",
    details: Optional[Dict[str, Any]] = None,
) -> bool:
    """Send an urgent alert via SMTP or fallback to data/alerts.log.

    Args:
        subject: Alert subject headline
        body: Plain text explanation / error message
        level: Severity level ('ERROR', 'WARNING', 'INFO')
        details: Optional dictionary of debugging context

    Returns:
        True if sent via email or successfully logged to disk.
    """
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    formatted_subject = f"[{level}] ViceCut Studio: {subject}"

    full_text = [
        f"VICECUT STUDIO ALERT NOTIFICATION",
        f"Severity: {level}",
        f"Timestamp: {timestamp}",
        f"Headline: {subject}",
        "-" * 50,
        body,
    ]

    if details:
        full_text.append("-" * 50)
        full_text.append("Context Details:")
        for k, v in details.items():
            full_text.append(f"  • {k}: {v}")

    full_message = "\n".join(full_text)

    # Check SMTP configuration
    smtp_host = os.getenv("SMTP_HOST")
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASSWORD")
    owner_email = os.getenv("OWNER_EMAIL") or os.getenv("ALERT_EMAIL")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))

    if smtp_host and smtp_user and smtp_pass and owner_email:
        try:
            msg = MIMEMultipart()
            msg["From"] = smtp_user
            msg["To"] = owner_email
            msg["Subject"] = formatted_subject
            msg.attach(MIMEText(full_message, "plain"))

            if smtp_port == 465:
                server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15)
            else:
                server = smtplib.SMTP(smtp_host, smtp_port, timeout=15)
                server.starttls()

            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [owner_email], msg.as_string())
            server.quit()
            logger.info(f"Alert email delivered to {owner_email}: {formatted_subject}")
            return True
        except Exception as exc:
            logger.warning(f"Failed sending alert email via SMTP: {exc}. Logging locally.")

    # Fallback: Write to data/alerts.log
    alerts_file = os.path.join(_get_project_root(), "data", "alerts.log")
    os.makedirs(os.path.dirname(alerts_file), exist_ok=True)

    log_entry = (
        f"\n{'=' * 60}\n"
        f"[{timestamp}] [{level}] {subject}\n"
        f"{full_message}\n"
    )

    try:
        with open(alerts_file, "a", encoding="utf-8") as f:
            f.write(log_entry)
        logger.info(f"Alert logged to {alerts_file}")
        return True
    except Exception as exc:
        logger.error(f"Failed writing to alerts log file: {exc}")
        return False


def send_success_summary(
    pipeline: str,
    reel_path: str,
    caption: str,
    metrics: Optional[Dict[str, Any]] = None,
) -> bool:
    """Send a production summary email celebrating a successful reel render.

    Args:
        pipeline: Pipeline name ('movies' or 'travel')
        reel_path: Path to the generated 9:16 reel
        caption: Accompanying social media caption
        metrics: Quality check metrics (duration, resolution, file size)
    """
    subject = f"{pipeline.title()} Reel Produced Successfully ({os.path.basename(reel_path)})"

    lines = [
        f"A new high-quality {pipeline.upper()} reel has been synthesized and prepared for publishing.",
        "",
        f"Reel File: {reel_path}",
        f"Caption Preview:",
        f"{caption}",
        "",
    ]

    if metrics:
        lines.append("Render Quality Metrics:")
        for k, v in metrics.items():
            lines.append(f"  • {k}: {v}")

    lines.append("")
    lines.append("Ready for distribution across Instagram Reels and short-form networks.")

    body = "\n".join(lines)
    return send_alert(subject=subject, body=body, level="INFO", details=metrics)
