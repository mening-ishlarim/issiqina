from datetime import timedelta
import hmac
import secrets
from django.utils import timezone
from rest_framework import serializers

from .models import EmailVerificationCode
from .tasks import send_verification_email_task

CODE_TTL_MINUTES = 10
MAX_ATTEMPTS = 5

PURPOSE_EMAIL_COPY = {
    EmailVerificationCode.Purpose.REGISTER: (
        "Issiqina — Ro'yxatdan o'tishni tasdiqlash kodi",
        "Assalomu alaykum! Ro'yxatdan o'tishni yakunlash uchun tasdiqlash kodingiz: {code}\n"
        "Kod {ttl} daqiqa davomida amal qiladi.",
    ),
    EmailVerificationCode.Purpose.PASSWORD_RESET_REQUEST: (
        "Issiqina — Parolni tiklash kodi",
        "Parolingizni tiklash uchun tasdiqlash kodingiz: {code}\n"
        "Ushbu kodni tasdiqlab yangi parol yaratish sahifasiga o'ting. Kod {ttl} daqiqa amal qiladi.",
    ),
    EmailVerificationCode.Purpose.PASSWORD_RESET_CONFIRM: (
        "Issiqina — Yangi parolni tasdiqlash kodi",
        "Yangi parolingizni kuchga kiritish uchun tasdiqlash kodingiz: {code}\n"
        "Kod {ttl} daqiqa davomida amal qiladi.",
    ),
    EmailVerificationCode.Purpose.DELETE_ACCOUNT: (
        "Issiqina — Akkountni o'chirishni tasdiqlash kodi",
        "Akkountingizni butunlay o'chirishni tasdiqlash uchun kodingiz: {code}\n"
        "Agar buni siz so'ramagan bo'lsangiz, ushbu xabarga e'tibor bermang.",
    ),
    EmailVerificationCode.Purpose.EMAIL_CHANGE_OLD: (
        "Issiqina — Emailni o'zgartirish (eski emailni tasdiqlash)",
        "Email manzilingizni o'zgartirish uchun joriy emailingizga yuborilgan kod: {code}\n"
        "Kod {ttl} daqiqa davomida amal qiladi.",
    ),
    EmailVerificationCode.Purpose.EMAIL_CHANGE_NEW: (
        "Issiqina — Yangi emailni tasdiqlash kodi",
        "Yangi email manzilingizni tasdiqlash uchun kodingiz: {code}\n"
        "Kod {ttl} daqiqa davomida amal qiladi.",
    ),
}


def issue_verification_code(*, email, purpose, user=None, payload=None):
    """Invalidate prior unused codes for (email, purpose), create a new 6-digit OTP, and send it."""
    EmailVerificationCode.objects.filter(
        email__iexact=email,
        purpose=purpose,
        is_used=False,
    ).update(is_used=True)

    code = f"{secrets.randbelow(1_000_000):06d}"
    record = EmailVerificationCode.objects.create(
        user=user,
        email=email,
        purpose=purpose,
        code=code,
        payload=payload or {},
        expires_at=timezone.now() + timedelta(minutes=CODE_TTL_MINUTES),
    )

    subject, body_template = PURPOSE_EMAIL_COPY[purpose]
    body = body_template.format(code=code, ttl=CODE_TTL_MINUTES)
    send_verification_email_task.delay(subject, body, email)
    return record


def verify_code(*, email, purpose, code, user=None, mark_used=True):
    """Validate an active 6-digit OTP code with expiry and max-attempt enforcement."""
    queryset = EmailVerificationCode.objects.filter(
        email__iexact=email,
        purpose=purpose,
        is_used=False,
    )
    if user is not None:
        queryset = queryset.filter(user=user)

    record = queryset.order_by('-created_at').first()
    if not record:
        raise serializers.ValidationError(
            {'code': "Tasdiqlash kodi topilmadi yoki allaqachon ishlatilgan."}
        )

    if record.is_expired:
        record.is_used = True
        record.save(update_fields=['is_used'])
        raise serializers.ValidationError(
            {'code': "Tasdiqlash kodining amal qilish muddati tugagan."}
        )

    if not hmac.compare_digest(record.code, code):
        record.attempts += 1
        update_fields = ['attempts']
        if record.attempts >= MAX_ATTEMPTS:
            record.is_used = True
            update_fields.append('is_used')
        record.save(update_fields=update_fields)
        raise serializers.ValidationError({'code': "Tasdiqlash kodi noto'g'ri."})

    record.is_verified = True
    update_fields = ['is_verified']
    if mark_used:
        record.is_used = True
        update_fields.append('is_used')
    record.save(update_fields=update_fields)
    return record


def get_verified_record(*, email, purpose, token, user=None):
    """Retrieve a verified, unused, unexpired verification record by UUID token."""
    queryset = EmailVerificationCode.objects.filter(
        token=token,
        email__iexact=email,
        purpose=purpose,
        is_verified=True,
        is_used=False,
    )
    if user is not None:
        queryset = queryset.filter(user=user)

    record = queryset.order_by('-created_at').first()
    if not record:
        raise serializers.ValidationError(
            {'reset_token': "Tasdiqlash tokeni yaroqsiz yoki ishlatilgan."}
        )
    if record.is_expired:
        record.is_used = True
        record.save(update_fields=['is_used'])
        raise serializers.ValidationError(
            {'reset_token': "Tasdiqlash tokenining muddati tugagan."}
        )
    return record
