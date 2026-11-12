#!/usr/bin/env python3
"""Send site/email.html (with site/email.txt as the plain-text part). Stdlib only.

Settings come from GitHub Actions secrets:
  SMTP_HOST (default smtp.gmail.com), SMTP_PORT (default 587), SMTP_USER, SMTP_PASS (Gmail app password)
  NOTIFY_TO: recipient(s), comma-separated
Alternative: RESEND_API_KEY [+ EMAIL_FROM] with NOTIFY_TO.
"""
import json, os, smtplib, ssl, sys, urllib.request
from email.message import EmailMessage

ROOT = os.environ.get("AGENT_BRIEF_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = lambda k, d="": (os.environ.get(k) or d).strip()


def deliver(subject, text_body, html_body=None):
    """Send one email to NOTIFY_TO via Gmail SMTP (SMTP_PASS) or Resend (RESEND_API_KEY).
    AGENT_BRIEF_DRY_SEND=1 prints what would be sent instead (tests)."""
    to = [a.strip() for a in env("NOTIFY_TO").split(",") if a.strip()]
    if not to:
        sys.exit("NOTIFY_TO is not set")
    provider = "smtp" if env("SMTP_PASS") else "resend" if env("RESEND_API_KEY") else None
    if not provider:
        sys.exit("No sender configured: set SMTP_USER + SMTP_PASS (Gmail app password), or RESEND_API_KEY")
    if env("AGENT_BRIEF_DRY_SEND"):
        print(f"dry-send via {provider}: {subject}\n{text_body}")
        return
    if provider == "smtp":
        _smtp(subject, text_body, html_body, to)
    else:
        payload = {"from": env("EMAIL_FROM", "Agent Brief <onboarding@resend.dev>"), "to": to, "subject": subject,
                   "text": text_body, **({"html": html_body} if html_body else {})}
        req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(payload).encode(),
                                     headers={"Authorization": f"Bearer {env('RESEND_API_KEY')}",
                                              "Content-Type": "application/json", "User-Agent": "agent-brief"})
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"sent via Resend: {subject} -> {r.read().decode()}")


def _smtp(subject, text_body, html_body, to):
    host, port, user = env("SMTP_HOST", "smtp.gmail.com"), int(env("SMTP_PORT", "587")), env("SMTP_USER")
    # Gmail app passwords are shown as "xxxx xxxx xxxx xxxx"; the spaces are cosmetic.
    password = "".join(env("SMTP_PASS").strip("'\"").split())
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, f"Agent Brief <{user}>", ", ".join(to)
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    ctx = ssl.create_default_context()
    print(f"connecting to {host}:{port} as user of length {len(user)}, password length {len(password)}")

    def connect():
        if port == 465:
            c = smtplib.SMTP_SSL(host, port, context=ctx, timeout=30)
        else:
            c = smtplib.SMTP(host, port, timeout=30)
            c.ehlo()
            c.starttls(context=ctx)
        c.ehlo()
        return c

    last = None
    for mech in ("PLAIN", "LOGIN"):
        c = connect()
        print(f"server auth methods: {c.esmtp_features.get('auth', '?')}; trying {mech}")
        try:
            c.user, c.password = user, password
            c.auth(mech, getattr(c, "auth_" + mech.lower()), initial_response_ok=(mech == "PLAIN"))
            c.send_message(msg)
            c.quit()
            last = None
            break
        except smtplib.SMTPAuthenticationError as e:
            sys.exit(f"Gmail rejected the login ({e.smtp_code}): {e.smtp_error.decode(errors='replace')[:200]}")
        except smtplib.SMTPServerDisconnected as e:
            print(f"{mech}: server closed the connection")
            last = e
    if last:
        sys.exit("Gmail closed the connection during login with both methods. The app password is most likely revoked or "
                 "wrong, or Google blocked the sign-in from GitHub's servers (check for a security alert email).")
    print(f"sent via {host} to {len(to)} recipient(s): {subject}")


def main():
    site = os.path.join(ROOT, "site")
    if not os.path.exists(os.path.join(site, "email.html")):
        print("no site/email.html yet, nothing to send")  # e.g. the first push of a fresh copy
        return
    subject = json.load(open(os.path.join(site, "email.json")))["subject"]
    deliver(subject, open(os.path.join(site, "email.txt")).read(), open(os.path.join(site, "email.html")).read())


if __name__ == "__main__":
    main()
