"""Email sending utilities for authentication (verification, password reset, etc.)."""

import secrets
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional
import aiosmtplib
from jinja2 import Template
from loguru import logger

from macro_mechanics.config import EmailSettings


def generate_verification_token() -> str:
    """Generate a secure random token for email verification."""
    return secrets.token_urlsafe(32)


async def send_email(
    settings: EmailSettings,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: Optional[str] = None,
) -> bool:
    """
    Send an email using SMTP.
    
    Args:
        settings: Email configuration settings
        to_email: Recipient email address
        subject: Email subject
        html_body: HTML email body
        text_body: Plain text email body (optional, auto-generated from HTML if not provided)
    
    Returns:
        True if email sent successfully, False otherwise
    """
    try:
        # Create message
        message = MIMEMultipart("alternative")
        message["From"] = f"{settings.from_name} <{settings.from_email}>"
        message["To"] = to_email
        message["Subject"] = subject

        # Add plain text version
        if text_body:
            text_part = MIMEText(text_body, "plain")
            message.attach(text_part)
        else:
            # Simple HTML to text conversion (remove tags)
            import re
            text_body = re.sub(r"<[^>]+>", "", html_body)
            text_body = text_body.replace("&nbsp;", " ").strip()
            text_part = MIMEText(text_body, "plain")
            message.attach(text_part)

        # Add HTML version
        html_part = MIMEText(html_body, "html")
        message.attach(html_part)

        # Validate email settings
        if not settings.smtp_password:
            logger.error("SMTP password is not configured. Set EMAIL_SMTP_PASSWORD in .env file.")
            return False
        
        # Send email
        if settings.smtp_use_ssl:
            # SSL connection (port 465) - use SSL from the start
            await aiosmtplib.send(
                message,
                hostname=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_username,
                password=settings.smtp_password,
                use_tls=True,  # SSL uses TLS internally
                start_tls=False,  # Don't start TLS, already using SSL
            )
        else:
            # TLS connection (port 587) - start with plain, then upgrade to TLS
            await aiosmtplib.send(
                message,
                hostname=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_username,
                password=settings.smtp_password,
                use_tls=False,  # Don't use TLS from start
                start_tls=True,  # Start TLS after connection (STARTTLS)
            )

        logger.info(f"Email sent successfully to {to_email}")
        return True

    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {e}", exc_info=True)
        return False


def render_verification_email_template(
    username: str,
    verification_url: str,
    frontend_url: str,
) -> tuple[str, str]:
    """
    Render email verification email template.
    
    Returns:
        Tuple of (html_body, text_body)
    """
    html_template = Template("""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Verify Your Email - dabuntu</title>
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <div style="background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); padding: 30px; text-align: center; border-radius: 10px 10px 0 0;">
        <h1 style="color: #ffffff; margin: 0; font-size: 28px;">dabuntu</h1>
        <p style="color: #94a3b8; margin: 10px 0 0 0;">Verify Your Email Address</p>
    </div>
    
    <div style="background: #ffffff; padding: 40px; border: 1px solid #e2e8f0; border-top: none; border-radius: 0 0 10px 10px;">
        <p style="font-size: 16px; margin-bottom: 20px;">Hi {{ username }},</p>
        
        <p style="font-size: 16px; margin-bottom: 20px;">
            Thank you for signing up for dabuntu! Please verify your email address by clicking the button below:
        </p>
        
        <div style="text-align: center; margin: 30px 0;">
            <a href="{{ verification_url }}" 
               style="display: inline-block; background: #06b6d4; color: #ffffff; padding: 14px 28px; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 16px;">
                Verify Email Address
            </a>
        </div>
        
        <p style="font-size: 14px; color: #64748b; margin-top: 30px;">
            Or copy and paste this link into your browser:
        </p>
        <p style="font-size: 12px; color: #94a3b8; word-break: break-all; background: #f1f5f9; padding: 10px; border-radius: 4px;">
            {{ verification_url }}
        </p>
        
        <p style="font-size: 14px; color: #64748b; margin-top: 30px;">
            This verification link will expire in 24 hours. If you didn't create an account, you can safely ignore this email.
        </p>
    </div>
    
    <div style="text-align: center; margin-top: 30px; padding-top: 20px; border-top: 1px solid #e2e8f0;">
        <p style="font-size: 12px; color: #94a3b8;">
            © {{ year }} dabuntu. All rights reserved.
        </p>
    </div>
</body>
</html>
    """)
    
    text_template = Template("""
dabuntu - Verify Your Email Address

Hi {{ username }},

Thank you for signing up for dabuntu! Please verify your email address by visiting the link below:

{{ verification_url }}

This verification link will expire in 24 hours. If you didn't create an account, you can safely ignore this email.

© {{ year }} dabuntu. All rights reserved.
    """)
    
    current_year = datetime.now().year
    html_body = html_template.render(
        username=username,
        verification_url=verification_url,
        year=current_year,
    )
    text_body = text_template.render(
        username=username,
        verification_url=verification_url,
        year=current_year,
    )
    
    return html_body, text_body


async def send_verification_email(
    settings: EmailSettings,
    to_email: str,
    username: str,
    verification_token: str,
) -> bool:
    """
    Send email verification email.
    
    Args:
        settings: Email configuration settings
        to_email: Recipient email address
        username: Username for personalization
        verification_token: Verification token to include in link
    
    Returns:
        True if email sent successfully, False otherwise
    """
    verification_url = f"{settings.frontend_url}/verify-email?token={verification_token}"
    
    html_body, text_body = render_verification_email_template(
        username=username,
        verification_url=verification_url,
        frontend_url=settings.frontend_url,
    )
    
    subject = "Verify Your Email Address - dabuntu"
    
    return await send_email(
        settings=settings,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )


def get_verification_expiry() -> datetime:
    """Get the expiry datetime for email verification (24 hours from now)."""
    return datetime.now(timezone.utc) + timedelta(hours=24)


def get_password_reset_expiry() -> datetime:
    """Get the expiry datetime for password reset (1 hour from now)."""
    return datetime.now(timezone.utc) + timedelta(hours=1)


def render_password_reset_email_template(
    username: str,
    reset_url: str,
    frontend_url: str,
) -> tuple[str, str]:
    """
    Render password reset email template.
    
    Returns:
        Tuple of (html_body, text_body)
    """
    html_template = Template("""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Reset Your Password - dabuntu</title>
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <div style="background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); padding: 30px; text-align: center; border-radius: 10px 10px 0 0;">
        <h1 style="color: #ffffff; margin: 0; font-size: 28px;">dabuntu</h1>
        <p style="color: #94a3b8; margin: 10px 0 0 0;">Reset Your Password</p>
    </div>
    
    <div style="background: #ffffff; padding: 40px; border: 1px solid #e2e8f0; border-top: none; border-radius: 0 0 10px 10px;">
        <p style="font-size: 16px; margin-bottom: 20px;">Hi {{ username }},</p>
        
        <p style="font-size: 16px; margin-bottom: 20px;">
            We received a request to reset your password. Click the button below to create a new password:
        </p>
        
        <div style="text-align: center; margin: 30px 0;">
            <a href="{{ reset_url }}" 
               style="display: inline-block; background: #06b6d4; color: #ffffff; padding: 14px 28px; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 16px;">
                Reset Password
            </a>
        </div>
        
        <p style="font-size: 14px; color: #64748b; margin-top: 30px;">
            Or copy and paste this link into your browser:
        </p>
        <p style="font-size: 12px; color: #94a3b8; word-break: break-all; background: #f1f5f9; padding: 10px; border-radius: 4px;">
            {{ reset_url }}
        </p>
        
        <p style="font-size: 14px; color: #64748b; margin-top: 30px;">
            This password reset link will expire in 1 hour. If you didn't request a password reset, you can safely ignore this email.
        </p>
    </div>
    
    <div style="text-align: center; margin-top: 30px; padding-top: 20px; border-top: 1px solid #e2e8f0;">
        <p style="font-size: 12px; color: #94a3b8;">
            © {{ year }} dabuntu. All rights reserved.
        </p>
    </div>
</body>
</html>
    """)
    
    text_template = Template("""
dabuntu - Reset Your Password

Hi {{ username }},

We received a request to reset your password. Visit the link below to create a new password:

{{ reset_url }}

This password reset link will expire in 1 hour. If you didn't request a password reset, you can safely ignore this email.

© {{ year }} dabuntu. All rights reserved.
    """)
    
    current_year = datetime.now().year
    html_body = html_template.render(
        username=username,
        reset_url=reset_url,
        year=current_year,
    )
    text_body = text_template.render(
        username=username,
        reset_url=reset_url,
        year=current_year,
    )
    
    return html_body, text_body


async def send_password_reset_email(
    settings: EmailSettings,
    to_email: str,
    username: str,
    reset_token: str,
) -> bool:
    """
    Send password reset email.
    
    Args:
        settings: Email configuration settings
        to_email: Recipient email address
        username: Username for personalization
        reset_token: Reset token to include in link
    
    Returns:
        True if email sent successfully, False otherwise
    """
    reset_url = f"{settings.frontend_url}/reset-password?token={reset_token}"
    
    html_body, text_body = render_password_reset_email_template(
        username=username,
        reset_url=reset_url,
        frontend_url=settings.frontend_url,
    )
    
    subject = "Reset Your Password - dabuntu"
    
    return await send_email(
        settings=settings,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )

