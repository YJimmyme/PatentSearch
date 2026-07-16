"""檢索完成通知：Email（SMTP）與泛用 Webhook（Slack/Teams…）。"""

from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Sequence

import requests


def build_summary_text(results: Sequence[dict]) -> str:
    """把各主題的執行結果組成通知文字。

    results 元素：{"topic", "total", "new_count", "report_path", "errors": [str]}
    """
    lines: List[str] = ["patentsearch 定期檢索結果", ""]
    for r in results:
        lines.append(
            f"◆ {r['topic']}：累計 {r['total']} 件，新增 {r['new_count']} 件"
        )
        if r.get("report_path"):
            lines.append(f"   報告：{r['report_path']}")
        for err in r.get("errors") or []:
            lines.append(f"   ⚠ {err}")
    return "\n".join(lines)


def send_email(email_cfg: dict, subject: str, body: str) -> None:
    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = email_cfg["from_addr"]
    msg["To"] = ", ".join(email_cfg["to_addrs"])
    msg.attach(MIMEText(body, "plain", "utf-8"))

    host = email_cfg["smtp_host"]
    port = int(email_cfg.get("smtp_port", 587))
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        if email_cfg.get("starttls", True):
            smtp.starttls()
        if email_cfg.get("username"):
            smtp.login(email_cfg["username"], email_cfg["password"])
        smtp.sendmail(email_cfg["from_addr"], email_cfg["to_addrs"],
                      msg.as_string())


def send_webhook(webhook_cfg: dict, text: str) -> None:
    """對泛用 incoming webhook POST {"text": ...}（Slack/Teams 相容）。"""
    requests.post(webhook_cfg["url"], json={"text": text}, timeout=30)


def notify_all(notify_cfg: dict, results: Sequence[dict],
               log=print) -> None:
    """依設定送出所有已啟用的通知；失敗只記錄、不中斷主流程。"""
    if not results:
        return
    text = build_summary_text(results)
    new_total = sum(r["new_count"] for r in results)
    subject = f"[patentsearch] 定期檢索完成：新增 {new_total} 件"

    email_cfg = (notify_cfg or {}).get("email") or {}
    if email_cfg.get("enabled"):
        try:
            send_email(email_cfg, subject, text)
            log("已寄出 Email 通知。")
        except Exception as e:  # noqa: BLE001
            log(f"Email 通知失敗：{e}")

    webhook_cfg = (notify_cfg or {}).get("webhook") or {}
    if webhook_cfg.get("enabled") and webhook_cfg.get("url"):
        try:
            send_webhook(webhook_cfg, f"{subject}\n{text}")
            log("已送出 Webhook 通知。")
        except Exception as e:  # noqa: BLE001
            log(f"Webhook 通知失敗：{e}")
