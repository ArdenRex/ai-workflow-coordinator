"""B5: the wording of each email. Plain text first (always readable); a small HTML copy beside it. No images, no tracking pixels, no
tracked links: the only link is the one the person needs."""
from html import escape
from typing import Optional, Tuple

from app.email.sender import OutboundEmail


def _wrap(app_name: str, body_text: str, body_html: str) -> Tuple[str, str]:
    text = f"{body_text}\n\n-- \n{app_name}\n"
    html = (f"<div style=\"font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.5;color:#1a1a1a\">{body_html}"
            f"<p style=\"color:#666;font-size:13px\">{escape(app_name)}</p></div>")
    return text, html


def password_reset(app_name: str, to: str, link: str, minutes: int) -> OutboundEmail:
    t = (f"We received a request to reset the password for your {app_name} account.\n\n"
         f"Open this link to choose a new password (it works once and expires in {minutes} minutes):\n{link}\n\n"
         "If you did not ask for this, you can ignore this email. Your password stays the same.")
    h = (f"<p>We received a request to reset the password for your {escape(app_name)} account.</p>"
         f"<p><a href=\"{escape(link)}\">Choose a new password</a><br><span style=\"color:#666\">The link works once and expires in {minutes} minutes.</span></p>"
         "<p>If you did not ask for this, you can ignore this email. Your password stays the same.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=f"Reset your {app_name} password", text=text, html=html)


def password_changed(app_name: str, to: str) -> OutboundEmail:
    t = ("The password for your account was just changed, and you were signed out everywhere.\n\n"
         "If this was you, nothing more is needed. If it was not you, reset your password now from the sign-in page and contact support.")
    h = ("<p>The password for your account was just changed, and you were signed out everywhere.</p>"
         "<p>If this was you, nothing more is needed. If it was not you, reset your password now from the sign-in page and contact support.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=f"Your {app_name} password was changed", text=text, html=html)


def email_verification(app_name: str, to: str, link: str, minutes: int) -> OutboundEmail:
    hours = max(1, minutes // 60)
    t = (f"Please confirm this email address for your {app_name} account.\n\n"
         f"Open this link to confirm it (it works once and expires in {hours} hours):\n{link}\n\n"
         "If you did not create this account, you can ignore this email.")
    h = (f"<p>Please confirm this email address for your {escape(app_name)} account.</p>"
         f"<p><a href=\"{escape(link)}\">Confirm my email</a><br><span style=\"color:#666\">The link works once and expires in {hours} hours.</span></p>"
         "<p>If you did not create this account, you can ignore this email.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=f"Confirm your {app_name} email", text=text, html=html)


def workspace_invite(app_name: str, to: str, link: str, workspace_name: str, inviter: str, role: str, days: int) -> OutboundEmail:
    t = (f"{inviter} invited you to join the workspace \"{workspace_name}\" on {app_name} as {role}.\n\n"
         f"Open this link to accept (sign in or create an account with this email address first; it works once and expires in {days} days):\n{link}\n\n"
         "If you were not expecting this, you can ignore this email.")
    h = (f"<p>{escape(inviter)} invited you to join the workspace <b>{escape(workspace_name)}</b> on {escape(app_name)} as {escape(role)}.</p>"
         f"<p><a href=\"{escape(link)}\">Accept the invitation</a><br><span style=\"color:#666\">Use this email address to sign in or create an account. The link works once and expires in {days} days.</span></p>"
         "<p>If you were not expecting this, you can ignore this email.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=f"You were invited to {app_name}", text=text, html=html)


def approval_alert(app_name: str, to: str, workspace_name: str, count: int, link: str) -> OutboundEmail:
    what = "1 AI action is" if count == 1 else f"{count} AI actions are"
    t = (f"{what} waiting for approval in the workspace \"{workspace_name}\" on {app_name}.\n\n"
         f"Nothing runs until an admin approves it. Sign in and open Approvals to review:\n{link}\n\n"
         "This message lists only a count, never the details of the actions.")
    h = (f"<p>{what} waiting for approval in the workspace <b>{escape(workspace_name)}</b> on {escape(app_name)}.</p>"
         f"<p>Nothing runs until an admin approves it. <a href=\"{escape(link)}\">Sign in and open Approvals</a> to review.</p>"
         "<p style=\"color:#666\">This message lists only a count, never the details of the actions.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=f"{count} AI action{'s' if count != 1 else ''} waiting for your approval", text=text, html=html)


def usage_alert(app_name: str, to: str, workspace_name: str, percent: int, blocked: bool, resets_on: str, link: str) -> OutboundEmail:
    if blocked:
        t = (f"The workspace \"{workspace_name}\" on {app_name} has used its monthly AI allowance. AI requests are paused until it resets on {resets_on}, "
             f"or until an admin raises the limit.\n\nSign in to review usage:\n{link}")
        subject = "Your monthly AI allowance is used up"
    else:
        t = (f"The workspace \"{workspace_name}\" on {app_name} has used {percent}% of its monthly AI allowance. It resets on {resets_on}.\n\n"
             f"Sign in to review usage or change the limit:\n{link}")
        subject = f"You have used {percent}% of your monthly AI allowance"
    h = f"<p>{escape(t.split(chr(10))[0])}</p><p><a href=\"{escape(link)}\">Sign in to review usage</a></p>"
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=subject, text=text, html=html)


def payment_failed(app_name: str, to: str, workspace_name: str, link: str) -> OutboundEmail:
    t = (f"The latest payment for the workspace \"{workspace_name}\" on {app_name} did not go through. Your paid plan stays active while the payment is retried.\n\n"
         f"To fix it, sign in, open Billing and choose Manage billing to update your card:\n{link}")
    h = (f"<p>The latest payment for the workspace <b>{escape(workspace_name)}</b> on {escape(app_name)} did not go through. Your paid plan stays active while the payment is retried.</p>"
         f"<p><a href=\"{escape(link)}\">Sign in and open Billing</a> to update your card.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject="A payment did not go through", text=text, html=html)


def plan_renewed(app_name: str, to: str, workspace_name: str, until: str) -> OutboundEmail:
    t = f"The paid plan for the workspace \"{workspace_name}\" on {app_name} was renewed. It now runs until {until}. Your invoice is available from Billing > Manage billing."
    h = f"<p>The paid plan for the workspace <b>{escape(workspace_name)}</b> on {escape(app_name)} was renewed. It now runs until {escape(until)}.</p><p>Your invoice is available from Billing &gt; Manage billing.</p>"
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject="Your plan was renewed", text=text, html=html)


def mfa_changed(app_name: str, to: str, enabled: bool) -> OutboundEmail:
    what = "turned on" if enabled else "turned off"
    t = (f"Two-factor sign-in was just {what} for your account on {app_name}.\n\n"
         "If this was you, nothing more is needed. If it was not you, reset your password now from the sign-in page and contact support.")
    h = (f"<p>Two-factor sign-in was just <b>{what}</b> for your account on {escape(app_name)}.</p>"
         "<p>If this was you, nothing more is needed. If it was not you, reset your password now from the sign-in page and contact support.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=f"Two-factor sign-in was {what}", text=text, html=html)


def plan_renewal_reminder(app_name: str, to: str, workspace_name: str, when: str, link: str) -> OutboundEmail:
    t = (f"The paid plan for the workspace \"{workspace_name}\" on {app_name} renews on {when}. Nothing is needed from you: your saved payment method is charged then "
         f"and the plan continues. To change or cancel it, sign in and open Billing:\n{link}")
    h = (f"<p>The paid plan for the workspace <b>{escape(workspace_name)}</b> on {escape(app_name)} renews on <b>{escape(when)}</b>. Nothing is needed from you: your saved payment method is charged then and the plan continues.</p>"
         f"<p><a href=\"{escape(link)}\">Sign in and open Billing</a> to change or cancel it.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject="Your plan renews soon", text=text, html=html)


def plan_ending_reminder(app_name: str, to: str, workspace_name: str, when: str, link: str) -> OutboundEmail:
    t = (f"The paid plan for the workspace \"{workspace_name}\" on {app_name} was set to end and will stop on {when}. After that the workspace moves to the free plan. Your data is kept. "
         f"To keep the paid plan, sign in and open Billing before then:\n{link}")
    h = (f"<p>The paid plan for the workspace <b>{escape(workspace_name)}</b> on {escape(app_name)} was set to end and will stop on <b>{escape(when)}</b>. After that the workspace moves to the free plan. Your data is kept.</p>"
         f"<p><a href=\"{escape(link)}\">Sign in and open Billing</a> to keep the paid plan.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject="Your paid plan is about to end", text=text, html=html)


def plan_ended(app_name: str, to: str, workspace_name: str, link: str) -> OutboundEmail:
    t = (f"The paid plan for the workspace \"{workspace_name}\" on {app_name} has ended, so the workspace is now on the free plan. Your data is kept.\n\n"
         f"To subscribe again, sign in and open Billing:\n{link}")
    h = (f"<p>The paid plan for the workspace <b>{escape(workspace_name)}</b> on {escape(app_name)} has ended, so the workspace is now on the free plan. Your data is kept.</p>"
         f"<p><a href=\"{escape(link)}\">Sign in and open Billing</a> to subscribe again.</p>")
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject="Your paid plan has ended", text=text, html=html)


def worker_down(app_name: str, to: str, state: str, last_beat: Optional[str]) -> OutboundEmail:
    t = (f"The {app_name} scheduler worker is not running ({'it has never reported' if state == 'never' else 'its heartbeat is stale'}).\n"
         f"Last heartbeat: {last_beat or 'none'}.\n\nRecurring tasks and approval alerts will not run until it is back. "
         "Check the worker service and its logs.")
    h = f"<p>The {escape(app_name)} scheduler worker is not running ({'it has never reported' if state == 'never' else 'its heartbeat is stale'}).</p><p>Last heartbeat: {escape(last_beat or 'none')}.</p><p>Recurring tasks and approval alerts will not run until it is back. Check the worker service and its logs.</p>"
    text, html = _wrap(app_name, t, h)
    return OutboundEmail(to=to, subject=f"{app_name}: scheduler worker is down", text=text, html=html)


def worker_recovered(app_name: str, to: str) -> OutboundEmail:
    t = f"The {app_name} scheduler worker is running again."
    text, html = _wrap(app_name, t, f"<p>{escape(t)}</p>")
    return OutboundEmail(to=to, subject=f"{app_name}: scheduler worker recovered", text=text, html=html)
