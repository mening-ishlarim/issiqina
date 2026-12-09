from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage


@shared_task(bind=True, max_retries=3, default_retry_delay=10)
def send_verification_email_task(self, subject, body, recipient_email):
    """Send verification OTP email asynchronously via Celery."""
    try:
        EmailMessage(
            subject=subject,
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient_email],
        ).send()
    except Exception as exc:
        if settings.CELERY_TASK_ALWAYS_EAGER:
            raise
        raise self.retry(exc=exc) from exc
