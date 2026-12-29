import os
import httpx
from dotenv import load_dotenv

load_dotenv()

BREVO_URL = "https://api.brevo.com/v3/smtp/email"

def send_otp_email(to_email: str, otp_code: str) -> None:
    api_key = os.getenv("BREVO_API_KEY")
    sender_email = os.getenv("EMAIL_FROM")
    if not api_key or not sender_email:
        raise RuntimeError("BREVO_API_KEY and EMAIL_FROM must be set in .env")

    payload = {
        "sender": {"name": "Expense Tracker", "email": sender_email},
        "to": [{"email": to_email}],
        "subject": f"{otp_code} is your Expense Tracker verification code",
        "htmlContent": f"""
            <div style="font-family: Arial, sans-serif; max-width: 480px; margin: auto; padding: 20px;">
                <h2 style="color: #111827;">Verify your email</h2>
                <p style="color: #4B5563;">Use the 6-digit code below to finish creating your Expense Tracker account. It expires in 10 minutes.</p>
                <div style="font-size: 32px; font-weight: bold; letter-spacing: 6px; color: #2563EB; padding: 14px 0;">
                    {otp_code}
                </div>
                <p style="color: #9CA3AF; font-size: 12px;">If you didn't request this, you can safely ignore this email.</p>
            </div>
        """,
    }

    resp = httpx.post(
        BREVO_URL,
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "accept": "application/json",
        },
        json=payload,
        timeout=20.0,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Brevo API error ({resp.status_code}): {resp.text}")