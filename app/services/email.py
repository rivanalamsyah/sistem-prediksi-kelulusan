from flask import current_app, url_for
from flask_mail import Message
from app import mail


def send_password_reset_email(user):
    token = user.get_reset_password_token()
    reset_url = url_for('auth.reset_password', token=token, _external=True)
    send_email(
        '[Prediksi Kelulusan] Reset Your Password',
        sender=current_app.config.get('MAIL_USERNAME'),
        recipients=[user.email],
        text_body=(
            f"Untuk mereset password Anda, buka tautan berikut: {reset_url}\n\n"
            "Jika Anda tidak meminta reset password, abaikan pesan ini."
        ),
        html_body=(
            f"<p>Untuk mereset password Anda, klik: <a href=\"{reset_url}\">Reset Password</a></p>"
            "<p>Jika Anda tidak meminta reset password, abaikan pesan ini.</p>"
        ),
    )


def send_email(subject, sender, recipients, text_body, html_body):
    msg = Message(subject, sender=sender, recipients=recipients)
    msg.body = text_body
    msg.html = html_body
    mail.send(msg)