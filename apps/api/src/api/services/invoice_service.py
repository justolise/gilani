"""Branded PDF invoice and payment receipt generator for GilaniAI."""

from __future__ import annotations

import html
import uuid
from datetime import UTC, datetime

import pymupdf


def format_invoice_number(payment_id: uuid.UUID, created_at: datetime | None = None) -> str:
    """Return a deterministic, human-readable GilaniAI invoice number."""
    dt = created_at or datetime.now(UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return f"GIL-{dt.astimezone(UTC).strftime('%Y%m%d')}-{str(payment_id)[:8].upper()}"


def mask_phone_number(phone: str | None) -> str:
    """Mask middle digits of an M-Pesa phone number for invoice display."""
    raw = (phone or "").strip()
    if len(raw) <= 6:
        return raw or "N/A"
    return f"{raw[:5]}****{raw[-3:]}"


def generate_payment_invoice_pdf(
    *,
    invoice_number: str,
    payment_id: uuid.UUID,
    user_name: str,
    user_email: str,
    phone: str | None,
    plan_key: str,
    amount_kes: int,
    currency: str,
    mpesa_receipt: str,
    paid_at: datetime | None = None,
    topup_credits: int = 0,
    expires_at: datetime | None = None,
) -> bytes:
    """Render a single-page A4 GilaniAI-branded PDF invoice/receipt."""
    issued_dt = paid_at or datetime.now(UTC)
    if issued_dt.tzinfo is None:
        issued_dt = issued_dt.replace(tzinfo=UTC)
    issued_str = issued_dt.astimezone(UTC).strftime("%b %d, %Y · %H:%M UTC")

    if plan_key == "pro":
        item_title = "GilaniAI Pro Subscription (30 Days)"
        if expires_at is not None:
            exp_dt = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=UTC)
            item_sub = f"Valid until {exp_dt.astimezone(UTC).strftime('%b %d, %Y')}"
        else:
            item_sub = "Monthly Pro access & included AI credits"
    else:
        item_title = "GilaniAI AI Credit Top-up"
        item_sub = (
            f"+{topup_credits:,} purchased AI credits added to wallet"
            if topup_credits > 0
            else "Wallet AI credit top-up"
        )

    esc = html.escape
    display_name = esc(user_name or "GilaniAI Learner")
    masked_phone = esc(mask_phone_number(phone))
    hdr_box = "background-color: #0f1117; color: #f9fafb; padding: 20px 24px; border-radius: 8px;"
    card_box = (
        "margin-top: 18px; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px 18px;"
    )
    markup = f"""
    <div style="font-family: Helvetica, Arial, sans-serif; color: #111827; font-size: 11pt;">
      <div style="{hdr_box}">
        <table style="width: 100%; border-collapse: collapse;">
          <tr>
            <td style="vertical-align: top;">
              <div style="font-size: 20pt; font-weight: bold; color: #C96A3D;">GilaniAI</div>
              <div style="font-size: 8.5pt; color: #9ca3af; letter-spacing: 1.5px;">
                ETHICAL AI TUTORING &middot; NAIROBI, KENYA
              </div>
            </td>
            <td style="text-align: right; vertical-align: top;">
              <div style="font-size: 13pt; font-weight: bold; color: #f9fafb;">
                PAYMENT INVOICE
              </div>
              <div style="font-size: 9pt; color: #10b981; font-weight: bold; margin-top: 4px;">
                STATUS: PAID
              </div>
            </td>
          </tr>
        </table>
      </div>

      <div style="{card_box}">
        <table style="width: 100%; border-collapse: collapse; font-size: 9.5pt;">
          <tr>
            <td style="width: 50%; vertical-align: top; padding-right: 12px;">
              <div style="color: #6b7280; font-size: 8pt; font-weight: bold;">BILLED TO</div>
              <div style="font-weight: bold; margin-top: 4px;">{display_name}</div>
              <div style="color: #374151; margin-top: 2px;">{esc(user_email)}</div>
              <div style="color: #6b7280; margin-top: 2px;">M-Pesa: {masked_phone}</div>
            </td>
            <td style="width: 50%; vertical-align: top; text-align: right;">
              <div style="color: #6b7280; font-size: 8pt; font-weight: bold;">INVOICE DETAILS</div>
              <div style="margin-top: 4px;">
                <strong>Invoice No:</strong> {esc(invoice_number)}
              </div>
              <div style="margin-top: 2px;">
                <strong>M-Pesa Receipt:</strong> {esc(mpesa_receipt)}
              </div>
              <div style="margin-top: 2px;"><strong>Date:</strong> {esc(issued_str)}</div>
              <div style="margin-top: 2px; color: #6b7280; font-size: 8pt;">
                Ref: {esc(str(payment_id))}
              </div>
            </td>
          </tr>
        </table>
      </div>

      <table style="width: 100%; border-collapse: collapse; margin-top: 18px; font-size: 10pt;">
        <thead>
          <tr style="background-color: #f3f4f6; border-bottom: 2px solid #d1d5db;">
            <th style="text-align: left; padding: 10px 12px; color: #374151;">Description</th>
            <th style="text-align: left; padding: 10px 12px; color: #374151;">Method</th>
            <th style="text-align: right; padding: 10px 12px; color: #374151;">Amount</th>
          </tr>
        </thead>
        <tbody>
          <tr style="border-bottom: 1px solid #e5e7eb;">
            <td style="padding: 12px;">
              <div style="font-weight: bold;">{esc(item_title)}</div>
              <div style="font-size: 8.5pt; color: #6b7280; margin-top: 3px;">{esc(item_sub)}</div>
            </td>
            <td style="padding: 12px; color: #374151;">M-Pesa STK</td>
            <td style="padding: 12px; text-align: right; font-weight: bold;">
              {esc(currency)} {amount_kes:,}
            </td>
          </tr>
        </tbody>
      </table>

      <div style="margin-top: 16px; text-align: right;">
        <div style="display: inline-block; background-color: #fff7ed; border: 1px solid #C96A3D;
                    border-radius: 6px; padding: 10px 18px;">
          <span style="font-size: 9.5pt; color: #6b7280;">Total Paid: </span>
          <span style="font-size: 13pt; font-weight: bold; color: #C96A3D;">
            {esc(currency)} {amount_kes:,}
          </span>
        </div>
      </div>

      <div style="margin-top: 28px; padding-top: 12px; border-top: 1px solid #e5e7eb;
                  font-size: 8.5pt; color: #6b7280; text-align: center;">
        Official payment receipt &amp; invoice issued by GilaniAI (https://gilaniai.site).<br/>
        Retain this document for your records.
      </div>
    </div>
    """

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)  # A4
    page.insert_htmlbox(pymupdf.Rect(36, 36, 559, 806), markup)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes
