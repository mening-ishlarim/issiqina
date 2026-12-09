import uuid
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email kiritilishi shart")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError("Superuser is_staff=True bo'lishi kerak.")
        if extra_fields.get('is_superuser') is not True:
            raise ValueError("Superuser is_superuser=True bo'lishi kerak.")

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    bio = models.TextField(blank=True, null=True)
    bothday = models.DateField(blank=True, null=True)
    is_restaurant_owner = models.BooleanField(
        default=False,
        verbose_name="Restoran egasi",
        help_text="Faqat admin panel orqali ruxsat beriladi. Ruxsat berilgach foydalanuvchiga Restoranim bo'limi ochiladi.",
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    objects = CustomUserManager()

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.email})"

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"


class EmailVerificationCode(models.Model):
    """Temporary 6-digit OTP verification codes for email-confirmed account actions."""

    class Purpose(models.TextChoices):
        REGISTER = 'register', "Ro'yxatdan o'tish"
        PASSWORD_RESET_REQUEST = 'password_reset_request', "Parolni tiklash so'rovi"
        PASSWORD_RESET_CONFIRM = 'password_reset_confirm', "Yangi parolni tasdiqlash"
        DELETE_ACCOUNT = 'delete_account', "Akkountni o'chirish"
        EMAIL_CHANGE_OLD = 'email_change_old', "Eski emailni tasdiqlash"
        EMAIL_CHANGE_NEW = 'email_change_new', "Yangi emailni tasdiqlash"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='verification_codes',
    )
    email = models.EmailField(db_index=True)
    purpose = models.CharField(max_length=32, choices=Purpose.choices)
    code = models.CharField(max_length=128)
    token = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    is_verified = models.BooleanField(default=False)
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    def __str__(self):
        return f"{self.email} - {self.purpose} ({'used' if self.is_used else 'active'})"

    class Meta:
        verbose_name = "Email Verification Code"
        verbose_name_plural = "Email Verification Codes"
        ordering = ('-created_at',)
        indexes = [
            models.Index(
                fields=['email', 'purpose', 'is_used'],
                name='acc_evc_email_purp_used_idx',
            ),
        ]
