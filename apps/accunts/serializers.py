from datetime import date
import uuid
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import EmailVerificationCode
from .services import (
    blacklist_all_user_tokens,
    consume_verified_record,
    get_verified_record,
    issue_verification_code,
    verify_code,
)

User = get_user_model()


def _blacklist_refresh_token(refresh_token):
    if not refresh_token:
        return
    try:
        RefreshToken(refresh_token).blacklist()
    except TokenError as exc:
        raise serializers.ValidationError(
            {'refresh': "Token yaroqsiz yoki allaqachon bekor qilingan."}
        ) from exc


class UserSerializer(serializers.ModelSerializer):
    """Serializer for reading and updating the authenticated user's profile."""

    class Meta:
        model = User
        fields = (
            'id',
            'email',
            'first_name',
            'last_name',
            'bio',
            'bothday',
            'is_restaurant_owner',
            'date_joined',
        )
        read_only_fields = ('id', 'email', 'is_restaurant_owner', 'date_joined')


class RegisterSerializer(serializers.Serializer):
    """Step 1 of registration: validate user data and send email verification code."""

    email = serializers.EmailField(required=True)
    first_name = serializers.CharField(max_length=150, required=True)
    last_name = serializers.CharField(max_length=150, required=True)
    bio = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    bothday = serializers.DateField(required=False, allow_null=True)
    password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
        style={'input_type': 'password'},
    )
    password_confirm = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )

    def validate_email(self, value):
        normalized = User.objects.normalize_email(value)
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError(
                "Ushbu email bilan foydalanuvchi allaqachon mavjud."
            )
        return normalized

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError(
                {'password_confirm': "Parollar mos kelmadi."}
            )
        return attrs

    def save(self, **kwargs):
        data = self.validated_data
        bothday = data.get('bothday')
        payload = {
            'first_name': data['first_name'],
            'last_name': data['last_name'],
            'bio': data.get('bio'),
            'bothday': bothday.isoformat() if bothday else None,
            'password_hash': make_password(data['password']),
        }
        return issue_verification_code(
            email=data['email'],
            purpose=EmailVerificationCode.Purpose.REGISTER,
            payload=payload,
        )


class RegisterVerifySerializer(serializers.Serializer):
    """Step 2 of registration: verify email code and create the User account."""

    email = serializers.EmailField(required=True)
    code = serializers.CharField(min_length=6, max_length=6, required=True)

    def save(self, **kwargs):
        email = User.objects.normalize_email(self.validated_data['email'])
        code = self.validated_data['code']

        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                {'email': "Ushbu email bilan foydalanuvchi allaqachon mavjud."}
            )

        record = verify_code(
            email=email,
            purpose=EmailVerificationCode.Purpose.REGISTER,
            code=code,
            mark_used=True,
        )
        with transaction.atomic():
            if User.objects.filter(email__iexact=email).exists():
                raise serializers.ValidationError(
                    {'email': "Ushbu email bilan foydalanuvchi allaqachon mavjud."}
                )
            payload = record.payload
            bothday_raw = payload.get('bothday')
            user = User(
                email=email,
                first_name=payload['first_name'],
                last_name=payload['last_name'],
                bio=payload.get('bio'),
                bothday=date.fromisoformat(bothday_raw) if bothday_raw else None,
                password=payload['password_hash'],
            )
            user.save()
            return user


class LoginSerializer(serializers.Serializer):
    """Serializer for authenticating a user with email and password."""

    email = serializers.EmailField(required=True)
    password = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )

    def validate(self, attrs):
        request = self.context.get('request')
        email = attrs.get('email')
        password = attrs.get('password')

        user = authenticate(request=request, email=email, password=password)
        if not user:
            raise serializers.ValidationError(
                "Email yoki parol noto'g'ri.",
                code='authorization',
            )
        if not user.is_active:
            raise serializers.ValidationError(
                "Ushbu hisob faol emas.",
                code='authorization',
            )
        attrs['user'] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    """Serializer for changing the authenticated user's password."""

    old_password = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )
    new_password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
        style={'input_type': 'password'},
    )
    new_password_confirm = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )

    def validate_old_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError("Joriy parol noto'g'ri.")
        return value

    def validate(self, attrs):
        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError(
                {'new_password_confirm': "Yangi parollar mos kelmadi."}
            )
        return attrs


class LogoutSerializer(serializers.Serializer):
    """Serializer for logging out and optionally blacklisting a refresh token."""

    refresh = serializers.CharField(required=False, allow_blank=False)

    def save(self, **kwargs):
        _blacklist_refresh_token(self.validated_data.get('refresh'))


class PasswordResetRequestSerializer(serializers.Serializer):
    """Forgot-password step 1: send verification code if email belongs to an active user."""

    email = serializers.EmailField(required=True)

    def validate_email(self, value):
        normalized = User.objects.normalize_email(value)
        self.user = User.objects.filter(email__iexact=normalized, is_active=True).first()
        return normalized

    def save(self, **kwargs):
        if not self.user:
            return None
        return issue_verification_code(
            email=self.user.email,
            purpose=EmailVerificationCode.Purpose.PASSWORD_RESET_REQUEST,
            user=self.user,
        )


class PasswordResetVerifySerializer(serializers.Serializer):
    """Forgot-password step 2: verify email code and unlock the new-password path."""

    email = serializers.EmailField(required=True)
    code = serializers.CharField(min_length=6, max_length=6, required=True)

    def save(self, **kwargs):
        email = User.objects.normalize_email(self.validated_data['email'])
        return verify_code(
            email=email,
            purpose=EmailVerificationCode.Purpose.PASSWORD_RESET_REQUEST,
            code=self.validated_data['code'],
            mark_used=False,
        )


class PasswordResetNewPasswordSerializer(serializers.Serializer):
    """Forgot-password step 3: set new password and send confirmation code to email."""

    email = serializers.EmailField(required=True)
    reset_token = serializers.UUIDField(required=True)
    new_password = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )
    new_password_confirm = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )

    def validate(self, attrs):
        email = User.objects.normalize_email(attrs['email'])
        record = get_verified_record(
            email=email,
            purpose=EmailVerificationCode.Purpose.PASSWORD_RESET_REQUEST,
            token=attrs['reset_token'],
        )
        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError(
                {'new_password_confirm': "Yangi parollar mos kelmadi."}
            )
        validate_password(attrs['new_password'], user=record.user)
        attrs['email'] = email
        attrs['record'] = record
        return attrs

    @transaction.atomic
    def save(self, **kwargs):
        record = consume_verified_record(
            email=self.validated_data['email'],
            purpose=EmailVerificationCode.Purpose.PASSWORD_RESET_REQUEST,
            token=self.validated_data['reset_token'],
        )
        return issue_verification_code(
            email=record.user.email,
            purpose=EmailVerificationCode.Purpose.PASSWORD_RESET_CONFIRM,
            user=record.user,
            payload={'password_hash': make_password(self.validated_data['new_password'])},
        )


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Forgot-password step 4: verify confirmation code and apply the new password."""

    email = serializers.EmailField(required=True)
    code = serializers.CharField(min_length=6, max_length=6, required=True)

    def save(self, **kwargs):
        email = User.objects.normalize_email(self.validated_data['email'])
        record = verify_code(
            email=email,
            purpose=EmailVerificationCode.Purpose.PASSWORD_RESET_CONFIRM,
            code=self.validated_data['code'],
            mark_used=True,
        )
        with transaction.atomic():
            user = record.user
            user.password = record.payload['password_hash']
            user.save(update_fields=['password'])
            blacklist_all_user_tokens(user)
            return user


class DeleteAccountConfirmSerializer(serializers.Serializer):
    """Account deletion step 2: verify email code and delete the authenticated user."""

    code = serializers.CharField(min_length=6, max_length=6, required=True)
    refresh = serializers.CharField(required=False, allow_blank=False)

    def save(self, **kwargs):
        from apps.couriers.models import DeliveryAssignment
        from apps.couriers.services import ACTIVE_STAGES
        from apps.delivery.models import Order

        user = self.context['request'].user
        if user.orders.filter(
            status__in=(
                Order.Status.AWAITING_PAYMENT,
                Order.Status.PENDING,
                Order.Status.CONFIRMED,
                Order.Status.PREPARING,
                Order.Status.ON_THE_WAY,
            )
        ).exists():
            raise serializers.ValidationError(
                {'detail': "Faol buyurtmangiz yakunlanmaguncha akkountni o'chirib bo'lmaydi."}
            )
        if DeliveryAssignment.objects.filter(
            courier__user=user,
            stage__in=ACTIVE_STAGES,
        ).exists():
            raise serializers.ValidationError(
                {'detail': "Faol kuryer yetkazib berishingiz tugamaguncha akkountni o'chirib bo'lmaydi."}
            )

        verify_code(
            email=user.email,
            purpose=EmailVerificationCode.Purpose.DELETE_ACCOUNT,
            code=self.validated_data['code'],
            user=user,
            mark_used=True,
        )
        with transaction.atomic():
            from apps.couriers.models import Courier

            _blacklist_refresh_token(self.validated_data.get('refresh'))
            blacklist_all_user_tokens(user)

            has_history = (
                user.orders.exists()
                or Courier.objects.filter(user=user).exists()
            )
            if has_history:
                EmailVerificationCode.objects.filter(user=user, is_used=False).update(
                    is_used=True
                )
                Courier.objects.filter(user=user).update(
                    is_approved=False,
                    is_available=False,
                )
                user.is_active = False
                user.first_name = 'Deleted'
                user.last_name = 'User'
                user.bio = None
                user.bothday = None
                user.email = f"deleted_{user.pk}_{uuid.uuid4().hex[:8]}@deleted.local"
                user.set_unusable_password()
                user.save(
                    update_fields=[
                        'is_active',
                        'first_name',
                        'last_name',
                        'bio',
                        'bothday',
                        'email',
                        'password',
                    ]
                )
            else:
                user.delete()


class EmailChangeNewEmailSerializer(serializers.Serializer):
    """Email change step 2: verify old email code and send confirmation code to new email."""

    code = serializers.CharField(min_length=6, max_length=6, required=True)
    new_email = serializers.EmailField(required=True)

    def validate_new_email(self, value):
        user = self.context['request'].user
        normalized = User.objects.normalize_email(value)
        if normalized.lower() == user.email.lower():
            raise serializers.ValidationError(
                "Yangi email joriy email bilan bir xil bo'lmasligi kerak."
            )
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError(
                "Ushbu email boshqa foydalanuvchi tomonidan band qilingan."
            )
        return normalized

    def save(self, **kwargs):
        user = self.context['request'].user
        verify_code(
            email=user.email,
            purpose=EmailVerificationCode.Purpose.EMAIL_CHANGE_OLD,
            code=self.validated_data['code'],
            user=user,
            mark_used=True,
        )
        new_email = self.validated_data['new_email']
        return issue_verification_code(
            email=new_email,
            purpose=EmailVerificationCode.Purpose.EMAIL_CHANGE_NEW,
            user=user,
        )


class EmailChangeConfirmSerializer(serializers.Serializer):
    """Email change step 3: verify code sent to new email and update user.email."""

    new_email = serializers.EmailField(required=True)
    code = serializers.CharField(min_length=6, max_length=6, required=True)

    def save(self, **kwargs):
        user = self.context['request'].user
        new_email = User.objects.normalize_email(self.validated_data['new_email'])
        verify_code(
            email=new_email,
            purpose=EmailVerificationCode.Purpose.EMAIL_CHANGE_NEW,
            code=self.validated_data['code'],
            user=user,
            mark_used=True,
        )
        with transaction.atomic():
            if User.objects.exclude(pk=user.pk).filter(email__iexact=new_email).exists():
                raise serializers.ValidationError(
                    {'new_email': "Ushbu email boshqa foydalanuvchi tomonidan band qilingan."}
                )
            user.email = new_email
            user.save(update_fields=['email'])
            return user
