"""
Automatic transactional HTML and plaintext email templates for GilaniAI.
Brand colors:
  - Brand Orange: #C96A3D
  - Page Background: #0f1117
  - Card Background: #131722
  - Border: #2a2d3a
  - Text Heading: #f9fafb
  - Text Body: #9ca3af
"""

from __future__ import annotations

import html
from datetime import UTC, datetime

from api.core.config import settings

BRAND_ORANGE = "#C96A3D"
BG_PAGE = "#0f1117"
BG_CARD = "#131722"
BORDER = "#2a2d3a"
TEXT_BODY = "#9ca3af"
TEXT_HEADING = "#f9fafb"


def escape_html(text: str) -> str:
    return html.escape(text, quote=True)


def email_header(app_url: str | None = None) -> str:
    url = app_url or settings.app_url
    brand_style = (
        f"margin:0;font-size:24px;font-weight:800;color:{BRAND_ORANGE};"
        "letter-spacing:-0.5px;font-family:Georgia,serif"
    )
    sub_style = (
        "margin:4px 0 0;font-size:10px;color:#6b7280;"
        "text-transform:uppercase;letter-spacing:0.15em;font-weight:600"
    )
    return f"""
  <tr>
    <td align="center" style="padding-bottom:32px">
      <a href="{url}" style="text-decoration:none;display:inline-block">
        <p style="{brand_style}">GilaniAI</p>
      </a>
      <p style="{sub_style}">Ethical AI Tutoring</p>
    </td>
  </tr>"""


def email_footer(footer_note: str | None = None, app_url: str | None = None) -> str:
    url = app_url or settings.app_url
    year = datetime.now(UTC).year
    note_html = ""
    if footer_note:
        note_html = (
            f'<p style="margin:0 0 6px;font-size:11px;color:#4b5563;text-align:center">'
            f"{escape_html(footer_note)}</p>"
        )
    return f"""
  <tr>
    <td style="padding-top:28px">
      {note_html}
      <p style="margin:0;font-size:11px;color:#4b5563;text-align:center">
        &copy; {year} GilaniAI &middot; Nairobi, Kenya &middot;
        <a href="{url}/privacy" style="color:#6b7280;text-decoration:none">Privacy</a>
        &middot;
        <a href="{url}/contact" style="color:#6b7280;text-decoration:none">Contact</a>
      </p>
    </td>
  </tr>"""


def base_email_template(
    heading: str | None,
    body: str,
    button_text: str | None = None,
    button_url: str | None = None,
    footer_note: str | None = None,
    alert_banner: str | None = None,
    app_url: str | None = None,
) -> str:
    url = app_url or settings.app_url
    banner_html = ""
    if alert_banner:
        b_style = (
            "background:#1e1a0e;border:1px solid #3d2e00;border-radius:8px;"
            "padding:12px 16px;font-size:12px;color:#f59e0b;line-height:1.5"
        )
        banner_html = f"""
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:24px">
          <tr><td style="{b_style}">{escape_html(alert_banner)}</td></tr>
        </table>"""

    heading_html = ""
    if heading:
        h_style = (
            f"margin:0 0 12px;font-size:22px;font-weight:700;color:{TEXT_HEADING};"
            "text-align:center;font-family:Georgia,serif"
        )
        heading_html = f'<p style="{h_style}">{escape_html(heading)}</p>'

    button_html = ""
    if button_text and button_url:
        btn_style = (
            f"display:inline-block;background:{BRAND_ORANGE};color:#ffffff;"
            "text-decoration:none;font-size:14px;font-weight:700;"
            "padding:12px 28px;border-radius:8px"
        )
        button_html = f"""
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0">
          <tr>
            <td align="center">
              <a href="{button_url}" style="{btn_style}">{escape_html(button_text)}</a>
            </td>
          </tr>
        </table>
        <p style="margin:10px 0 0;font-size:11px;color:#6b7280;text-align:center">
          Button not working? Copy this link:<br>
          <a href="{button_url}" style="color:{BRAND_ORANGE};word-break:break-all">{button_url}</a>
        </p>"""

    body_style = (
        f"margin:0;padding:0;background-color:{BG_PAGE};"
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif"
    )
    tbl_style = f"background-color:{BG_PAGE};padding:40px 16px"
    card_style = (
        f"background:{BG_CARD};border:1px solid {BORDER};border-radius:14px;padding:32px 28px"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>{escape_html(heading or "GilaniAI")}</title>
</head>
<body style="{body_style}">
  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="{tbl_style}">
    <tr>
      <td align="center">
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:540px">
          {email_header(url)}
          <tr>
            <td style="{card_style}">
              {banner_html}
              {heading_html}
              <div style="font-size:14px;color:{TEXT_BODY};line-height:1.6">
                {body}
              </div>
              {button_html}
            </td>
          </tr>
          {email_footer(footer_note, url)}
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


# ─── 1. Welcome / Onboarding Email ───────────────────────────────────────────


def welcome_email(
    user_name: str | None = None,
    curriculum: str | None = None,
    grade_level: str | None = None,
    app_url: str | None = None,
) -> tuple[str, str, str]:
    """Returns (subject, html, text)."""
    url = app_url or settings.app_url
    name = user_name or "Student"
    subject = f"Welcome to GilaniAI, {name}!"
    curriculum_info = (
        f" ({curriculum} &middot; {grade_level})" if curriculum and grade_level else ""
    )

    body = f"""
    <p style="margin:0 0 14px">Hello <strong>{escape_html(name)}</strong>,</p>
    <p style="margin:0 0 14px">
      Welcome to <strong>GilaniAI</strong>{curriculum_info} —
      your ethical, curriculum-grounded learning companion.
    </p>
    <p style="margin:0 0 14px">Here is what you can do right away:</p>
    <ul style="padding-left:20px;margin:0 0 18px">
      <li style="margin-bottom:8px"><strong>Interactive Tutoring:</strong> Socratic guidance.</li>
      <li style="margin-bottom:8px"><strong>Knowledge Notes:</strong> Upload revision notes.</li>
      <li style="margin-bottom:8px"><strong>Custom Quizzes:</strong> Auto-scored quizzes.</li>
      <li><strong>7-Day Study Planner:</strong> Schedule tailored to your weak areas.</li>
    </ul>
    <p style="margin:0">Happy learning and reach your full potential!</p>"""

    html_content = base_email_template(
        heading="Welcome to GilaniAI",
        body=body,
        button_text="Start Learning",
        button_url=f"{url}/tutor",
        app_url=url,
    )
    plain_text = f"Welcome to GilaniAI, {name}!\nStart learning now at {url}/tutor"
    return subject, html_content, plain_text


# ─── 2. Contact Admin Notification Email ─────────────────────────────────────


def contact_admin_notification_email(
    name: str,
    email: str,
    subject_text: str | None,
    category: str,
    message: str,
    app_url: str | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    sub = f"[Contact Form: {category.upper()}] {subject_text or 'Inquiry from ' + name}"
    box_style = (
        "background:#0f1117;border:1px solid #2a2d3a;border-radius:8px;"
        "padding:14px;color:#e5e7eb;font-size:13px;white-space:pre-wrap"
    )
    body = f"""
    <p style="margin:0 0 14px"><strong>New contact inquiry received:</strong></p>
    <table width="100%" cellpadding="0" cellspacing="0" border="0"
           style="margin-bottom:16px;font-size:13px">
      <tr>
        <td style="width:90px;color:#6b7280;padding-bottom:6px">From:</td>
        <td style="color:#f9fafb;font-weight:600;padding-bottom:6px">
          {escape_html(name)} &lt;{escape_html(email)}&gt;
        </td>
      </tr>
      <tr>
        <td style="color:#6b7280;padding-bottom:6px">Category:</td>
        <td style="color:#f9fafb;padding-bottom:6px">{escape_html(category)}</td>
      </tr>
      <tr>
        <td style="color:#6b7280;padding-bottom:6px">Subject:</td>
        <td style="color:#f9fafb;padding-bottom:6px">{escape_html(subject_text or "N/A")}</td>
      </tr>
    </table>
    <div style="{box_style}">
{escape_html(message)}
    </div>"""

    html_content = base_email_template(
        heading="New Contact Message",
        body=body,
        button_text="View in Admin Panel",
        button_url=f"{url}/admin/contact",
        app_url=url,
    )
    plain_text = f"New inquiry from {name} ({email}) [{category}]:\n\n{message}"
    return sub, html_content, plain_text


# ─── 3. Contact Auto-Reply Email ─────────────────────────────────────


def contact_auto_reply_email(
    name: str,
    subject_text: str | None = None,
    category: str = "general",
    app_url: str | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    subject = "We received your message — GilaniAI Support"
    inq_topic = escape_html(subject_text or category)
    body = f"""
    <p style="margin:0 0 14px">Hi <strong>{escape_html(name)}</strong>,</p>
    <p style="margin:0 0 14px">
      Thank you for contacting GilaniAI. We have received your inquiry regarding
      <strong>{inq_topic}</strong>.
    </p>
    <p style="margin:0 0 14px">
      Our team typically reviews and responds to messages within 24 to 48 hours.
    </p>
    <p style="margin:0">Best regards,<br>The GilaniAI Team</p>"""

    html_content = base_email_template(
        heading="Message Received",
        body=body,
        button_text="Visit Help Center",
        button_url=f"{url}/help",
        footer_note="Automated acknowledgment. No reply needed.",
        app_url=url,
    )
    plain_text = f"Hi {name},\nWe received your message regarding {subject_text or category}."
    return subject, html_content, plain_text


# ─── 4. Newsletter Welcome Email ─────────────────────────────────────


def newsletter_welcome_email(
    email: str,
    app_url: str | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    subject = "Welcome to the GilaniAI Newsletter!"
    body = """
    <p style="margin:0 0 14px">Hello,</p>
    <p style="margin:0 0 14px">
      You are now subscribed to the <strong>GilaniAI Newsletter</strong>!
    </p>
    <p style="margin:0 0 14px">
      We share weekly insights on CBC & 8-4-4 curriculum revision, study techniques,
      and product updates designed to help Kenyan students excel.
    </p>
    <p style="margin:0">We are thrilled to have you with us.</p>"""

    html_content = base_email_template(
        heading="You are Subscribed!",
        body=body,
        button_text="Explore Learning Tools",
        button_url=f"{url}/tutor",
        footer_note=(
            f"Subscribed with {escape_html(email)}. "
            "Use the unsubscribe link below to stop these emails."
        ),
        app_url=url,
    )
    plain_text = (
        f"You are subscribed to the GilaniAI newsletter with {email}. Welcome!\n"
        "Use the unsubscribe link included below to stop these emails."
    )
    return subject, html_content, plain_text


# ─── 5. M-Pesa Payment Receipt Email ─────────────────────────────────


def mpesa_receipt_email(
    user_name: str,
    plan_label: str,
    amount_kes: int,
    mpesa_receipt: str,
    phone: str,
    expiry_date: str | None = None,
    app_url: str | None = None,
    invoice_number: str | None = None,
    topup_credits: int | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    subject = f"GilaniAI Payment Receipt — {mpesa_receipt} ({plan_label})"
    name = escape_html(user_name or "there")
    now_str = datetime.now(UTC).strftime("%b %d, %Y, %I:%M %p UTC")
    mono_style = (
        "font-size:13px;color:#f9fafb;font-weight:700;padding-bottom:8px;font-family:monospace"
    )

    invoice_row = ""
    if invoice_number:
        invoice_row = f"""
      <tr>
        <td style="font-size:12px;color:#6b7280;padding-bottom:8px;width:120px">Invoice No.</td>
        <td style="{mono_style}">
          {escape_html(invoice_number)}
        </td>
      </tr>"""

    credits_row = ""
    if topup_credits and topup_credits > 0:
        credits_row = f"""
      <tr>
        <td style="font-size:12px;color:#6b7280;padding-bottom:8px">Credits Added</td>
        <td style="font-size:13px;color:#f9fafb;font-weight:600;padding-bottom:8px">
          +{topup_credits:,} credits
        </td>
      </tr>"""

    expiry_row = ""
    if expiry_date:
        expiry_row = f"""
        <tr>
          <td style="font-size:12px;color:#6b7280;padding-bottom:8px">Valid Until</td>
          <td style="font-size:13px;color:#f9fafb;font-weight:600;padding-bottom:8px">
            {escape_html(expiry_date)}
          </td>
        </tr>"""

    tbl_style = (
        "margin-bottom:20px;background:#0f1117;border:1px solid #2a2d3a;"
        "border-radius:10px;padding:16px 20px"
    )

    body = f"""
    <p style="margin:0 0 14px">Hi <strong>{name}</strong>,</p>
    <p style="margin:0 0 18px">
      Your M-Pesa payment of <strong>KES {amount_kes:,}</strong> was successfully received.
      Your official GilaniAI PDF invoice is attached and also available in your Billing page.
    </p>
    <table width="100%" cellpadding="0" cellspacing="0" border="0" style="{tbl_style}">
      {invoice_row}
      <tr>
        <td style="font-size:12px;color:#6b7280;padding-bottom:8px;width:120px">Receipt No.</td>
        <td style="{mono_style}">
          {escape_html(mpesa_receipt)}
        </td>
      </tr>
      <tr>
        <td style="font-size:12px;color:#6b7280;padding-bottom:8px">Plan / Item</td>
        <td style="font-size:13px;color:#f9fafb;font-weight:600;padding-bottom:8px">
          {escape_html(plan_label)}
        </td>
      </tr>
      {credits_row}
      <tr>
        <td style="font-size:12px;color:#6b7280;padding-bottom:8px">Amount</td>
        <td style="font-size:13px;color:#10b981;font-weight:700;padding-bottom:8px">
          KES {amount_kes:,}
        </td>
      </tr>
      <tr>
        <td style="font-size:12px;color:#6b7280;padding-bottom:8px">Phone</td>
        <td style="font-size:13px;color:#9ca3af;padding-bottom:8px">{escape_html(phone)}</td>
      </tr>
      <tr>
        <td style="font-size:12px;color:#6b7280;padding-bottom:8px">Date</td>
        <td style="font-size:13px;color:#9ca3af;padding-bottom:8px">{now_str}</td>
      </tr>
      {expiry_row}
    </table>
    <p style="margin:0">Thank you for learning with GilaniAI!</p>"""

    html_content = base_email_template(
        heading="Payment Confirmed",
        body=body,
        button_text="View & Download Invoice",
        button_url=f"{url.rstrip('/')}/billing",
        footer_note="Retain this invoice & receipt for your records.",
        app_url=url,
    )
    inv_part = f" Invoice: {invoice_number}." if invoice_number else ""
    plain_text = (
        f"Payment Confirmed: KES {amount_kes:,} for {plan_label}. "
        f"Receipt: {mpesa_receipt}.{inv_part} Download your invoice at {url.rstrip('/')}/billing"
    )
    return subject, html_content, plain_text


# ─── 6. Teacher Escalation Resolved Email ────────────────────────────


def escalation_resolved_email(
    user_name: str,
    conversation_title: str,
    teacher_name: str,
    resolution_notes: str | None = None,
    app_url: str | None = None,
    conversation_id: str | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    subject = f"Your Question Has Been Reviewed by {teacher_name}"
    name = escape_html(user_name or "there")
    notes_html = ""
    if resolution_notes:
        n_style = (
            "margin:16px 0;background:#0f1117;border:1px solid #2a2d3a;"
            "border-radius:8px;padding:14px;color:#e5e7eb;font-size:13px"
        )
        tag_style = (
            "margin:0 0 6px;font-size:11px;color:#6b7280;text-transform:uppercase;font-weight:600"
        )
        notes_html = f"""
        <div style="{n_style}">
          <p style="{tag_style}">
            Teacher Notes:
          </p>
          {escape_html(resolution_notes)}
        </div>"""

    body = f"""
    <p style="margin:0 0 14px">Hi <strong>{name}</strong>,</p>
    <p style="margin:0 0 14px">
      Good news! Your escalated question from conversation
      <strong>"{escape_html(conversation_title)}"</strong> has been reviewed
      and resolved by teacher <strong>{escape_html(teacher_name)}</strong>.
    </p>
    {notes_html}
    <p style="margin:0">You can return to your chat anytime to continue your revision.</p>"""

    chat_path = f"/app/chat/{conversation_id}" if conversation_id else "/app/chat"
    html_content = base_email_template(
        heading="Teacher Review Complete",
        body=body,
        button_text="Resume Conversation",
        button_url=f"{url}{chat_path}",
        app_url=url,
    )
    plain_text = f"Your question in '{conversation_title}' was reviewed by {teacher_name}."
    return subject, html_content, plain_text


def escalation_created_email(
    recipient_name: str,
    student_name: str,
    conversation_title: str,
    reason: str | None = None,
    app_url: str | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    subject = f"New Student Escalation from {student_name}"
    name = escape_html(recipient_name or "Teacher")
    student = escape_html(student_name or "A student")
    reason_html = ""
    if reason:
        r_style = (
            "margin:16px 0;background:#0f1117;border:1px solid #2a2d3a;"
            "border-radius:8px;padding:14px;color:#e5e7eb;font-size:13px"
        )
        tag_style = (
            "margin:0 0 6px;font-size:11px;color:#6b7280;text-transform:uppercase;font-weight:600"
        )
        reason_html = f"""
        <div style="{r_style}">
          <p style="{tag_style}">
            Student Note:
          </p>
          {escape_html(reason)}
        </div>"""

    body = f"""
    <p style="margin:0 0 14px">Hi <strong>{name}</strong>,</p>
    <p style="margin:0 0 14px">
      <strong>{student}</strong> has escalated study session
      <strong>"{escape_html(conversation_title)}"</strong> for teacher review.
    </p>
    {reason_html}
    <p style="margin:0">Open the Teacher Escalations queue to review and respond.</p>"""

    html_content = base_email_template(
        heading="New Escalation Request",
        body=body,
        button_text="Review Escalation",
        button_url=f"{url}/teacher/escalations",
        app_url=url,
    )
    plain_text = f"{student_name} escalated '{conversation_title}' for review." + (
        f" Note: {reason}" if reason else ""
    )
    return subject, html_content, plain_text


# ─── 7. Study Plan Reminder Email ────────────────────────────────────


def study_plan_reminder_email(
    user_name: str,
    goal: str,
    upcoming_topics: list[str],
    app_url: str | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    subject = f"Daily Study Reminder: {goal}"
    name = escape_html(user_name or "Student")

    topics_list = "".join(
        f"<li style='margin-bottom:6px'>{escape_html(t)}</li>" for t in upcoming_topics
    )

    body = f"""
    <p style="margin:0 0 14px">Hi <strong>{name}</strong>,</p>
    <p style="margin:0 0 14px">
      Here is your scheduled study focus for today toward your goal:
      <strong>{escape_html(goal)}</strong>.
    </p>
    <ul style="padding-left:20px;margin:0 0 16px">
      {topics_list}
    </ul>
    <p style="margin:0">Dedicate 30-45 minutes today to keep on track for your exams!</p>"""

    html_content = base_email_template(
        heading="Time for Study",
        body=body,
        button_text="View Today's Plan",
        button_url=f"{url}/planner",
        app_url=url,
    )
    plain_text = f"Study Reminder for {goal}: {', '.join(upcoming_topics)}"
    return subject, html_content, plain_text


def weekly_digest_email(
    student_name: str,
    week_of: str,
    messages_count: int,
    topics_count: int,
    quizzes_count: int,
    notes_count: int,
    streak: int = 0,
    app_url: str | None = None,
) -> tuple[str, str, str]:
    url = app_url or settings.app_url
    subject = f"📚 Your weekly study digest — {week_of}"
    name = escape_html(student_name or "Student")

    def stat_row(icon: str, label: str, value: int) -> str:
        return f"""
        <tr>
          <td style="padding:10px 0;border-bottom:1px solid #e2e8f0">
            <table width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td style="font-size:20px;width:32px">{icon}</td>
                <td style="font-size:13px;color:#4a5568">{label}</td>
                <td align="right" style="font-size:15px;font-weight:700;color:#1a202c">{value}</td>
              </tr>
            </table>
          </td>
        </tr>
        """

    streak_style = (
        "margin:16px 0 0;font-size:12px;font-weight:700;color:#f59e0b;"
        "text-align:center;letter-spacing:0.05em"
    )
    streak_badge = (
        f"""<p style="{streak_style}">
           🔥 {streak}-day study streak! Keep it up!
         </p>"""
        if streak >= 5
        else ""
    )

    header_p_style = (
        "margin:0 0 4px;font-size:12px;text-align:center;color:#6b7280;"
        "text-transform:uppercase;letter-spacing:0.1em"
    )
    body = f"""
      <p style="{header_p_style}">
        Week of {escape_html(week_of)}
      </p>
      <p style="margin:0 0 20px;text-align:center">
        Hi <strong>{name}</strong>, here's how your week went!
      </p>

      <table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:8px">
        {stat_row("💬", "Questions asked", messages_count)}
        {stat_row("📖", "Topics explored", topics_count)}
        {stat_row("🧪", "Quizzes completed", quizzes_count)}
        {stat_row("📝", "Notes saved", notes_count)}
      </table>
      {streak_badge}

      <p style="margin:20px 0 4px;font-size:13px;color:#4a5568;text-align:center">
        Ready to make this week even better?
      </p>
    """

    digest_footer = (
        "You are receiving this weekly digest because it is enabled in your "
        "notification preferences."
    )
    html_content = base_email_template(
        heading="Your weekly study digest",
        body=body,
        button_text="Start Studying →",
        button_url=f"{url}/tutor",
        app_url=url,
        footer_note=digest_footer,
    )
    plain_text = (
        f"Weekly study digest for {week_of}: {messages_count} questions asked, "
        f"{topics_count} topics, {notes_count} notes."
    )
    return subject, html_content, plain_text
