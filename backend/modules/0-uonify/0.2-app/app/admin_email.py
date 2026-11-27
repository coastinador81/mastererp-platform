"""Entrega de códigos del Admin sin exponerlos en logs ni respuestas."""
import smtplib
from pathlib import Path
from email.message import EmailMessage


class EmailDeliveryError(RuntimeError):
    pass


def send_admin_code(settings, to_email, code, *, ses_client=None):
    message = _message(settings.admin_email_from, to_email, code)
    if settings.admin_email_transport == 'mailpit':
        try:
            with smtplib.SMTP('mailpit', 1025, timeout=10) as smtp:
                smtp.send_message(message)
        except OSError as error:
            raise EmailDeliveryError('email delivery unavailable') from error
        return
    if settings.admin_email_transport != 'ses':
        raise EmailDeliveryError('email transport is not configured')
    try:
        access_key = Path(settings.admin_email_access_key_file).read_text().strip()
        secret_key = Path(settings.admin_email_secret_key_file).read_text().strip()
        if not access_key or not secret_key:
            raise ValueError('empty SES credential')
        if ses_client is None:
            import boto3
            ses_client = boto3.client('sesv2', region_name=settings.admin_email_region,
                                      aws_access_key_id=access_key,
                                      aws_secret_access_key=secret_key)
        ses_client.send_email(
            FromEmailAddress=settings.admin_email_from,
            Destination={'ToAddresses': [to_email]},
            Content={'Simple': {
                'Subject': {'Data': message['Subject'], 'Charset': 'UTF-8'},
                'Body': {'Text': {'Data': message.get_content(), 'Charset': 'UTF-8'}},
            }},
        )
    except Exception as error:
        # El endpoint traduce el fallo sin registrar destinatario, código ni respuesta SES.
        raise EmailDeliveryError('email delivery unavailable') from error


def _message(sender, recipient, code):
    message = EmailMessage()
    message['From'] = sender
    message['To'] = recipient
    message['Subject'] = 'Tu código de acceso a la consola de Uonify'
    message.set_content('Tu código de acceso a la consola es ' + code + '.\n'
                        'Caduca en 10 minutos. Si no has sido tú, ignora este mensaje.\n')
    return message
