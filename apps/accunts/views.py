from django.contrib.auth import login, logout, update_session_auth_hash
from django.db import transaction
from django.urls import reverse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import (
    TokenBlacklistView,
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)

from .models import EmailVerificationCode
from .serializers import (
    ChangePasswordSerializer,
    DeleteAccountConfirmSerializer,
    EmailChangeConfirmSerializer,
    EmailChangeNewEmailSerializer,
    LoginSerializer,
    LogoutSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetNewPasswordSerializer,
    PasswordResetRequestSerializer,
    PasswordResetVerifySerializer,
    RegisterSerializer,
    RegisterVerifySerializer,
    UserSerializer,
)
from .services import blacklist_all_user_tokens, issue_verification_code


def _get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }


def _run_serializer(request, serializer_class):
    serializer = serializer_class(data=request.data, context={'request': request})
    serializer.is_valid(raise_exception=True)
    return serializer.save()


class ThrottledTokenObtainPairView(TokenObtainPairView):
    """JWT token obtain endpoint with login brute-force throttling."""

    throttle_scope = 'auth_login'


class ThrottledTokenRefreshView(TokenRefreshView):
    """JWT token refresh endpoint with token-endpoint throttling."""

    throttle_scope = 'auth_token'


class ThrottledTokenVerifyView(TokenVerifyView):
    """JWT token verify endpoint with token-endpoint throttling."""

    throttle_scope = 'auth_token'


class ThrottledTokenBlacklistView(TokenBlacklistView):
    """JWT token blacklist endpoint with token-endpoint throttling."""

    throttle_scope = 'auth_token'


class RegisterView(APIView):
    """Step 1 of registration: send verification code to email before creating user."""

    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterSerializer
    throttle_scope = 'auth_email'

    def get(self, request):
        return Response(
            {
                'detail': "Ro'yxatdan o'tish uchun POST so'rov yuboring.",
                'required_fields': [
                    'email',
                    'first_name',
                    'last_name',
                    'password',
                    'password_confirm',
                ],
                'optional_fields': ['bio', 'bothday'],
                'verify_url': reverse('accunts:register-verify'),
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        record = _run_serializer(request, self.serializer_class)
        return Response(
            {
                'detail': "Tasdiqlash kodi emailingizga yuborildi. Akkount yaratilishi uchun kodni tasdiqlang.",
                'email': record.email,
                'verify_url': reverse('accunts:register-verify'),
            },
            status=status.HTTP_200_OK,
        )


class RegisterVerifyView(APIView):
    """Step 2 of registration: verify email code and create the user account."""

    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterVerifySerializer
    throttle_scope = 'auth_verify'

    def post(self, request):
        user = _run_serializer(request, self.serializer_class)
        return Response(
            {
                'detail': "Email tasdiqlandi va akkount muvaffaqiyatli yaratildi.",
                'user': UserSerializer(user).data,
                'tokens': _get_tokens_for_user(user),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticate a user with email and password and return JWT tokens."""

    permission_classes = [permissions.AllowAny]
    serializer_class = LoginSerializer
    throttle_scope = 'auth_login'

    def post(self, request):
        serializer = self.serializer_class(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        login(request, user)
        return Response(
            {
                'detail': "Tizimga muvaffaqiyatli kirdingiz.",
                'user': UserSerializer(user).data,
                'tokens': _get_tokens_for_user(user),
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """Log out the currently authenticated user and blacklist the refresh token if provided."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request):
        _run_serializer(request, self.serializer_class)
        logout(request)
        return Response(
            {'detail': "Tizimdan chiqdingiz."},
            status=status.HTTP_200_OK,
        )


class ProfileView(generics.RetrieveUpdateAPIView):
    """Retrieve or update the authenticated user's profile."""

    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class ChangePasswordView(APIView):
    """Change the authenticated user's password and invalidate prior refresh tokens."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ChangePasswordSerializer

    @transaction.atomic
    def post(self, request):
        serializer = self.serializer_class(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        blacklist_all_user_tokens(user)
        update_session_auth_hash(request, user)
        return Response(
            {
                'detail': "Parol muvaffaqiyatli yangilandi.",
                'tokens': _get_tokens_for_user(user),
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetRequestView(APIView):
    """Forgot-password step 1: send reset verification code without leaking account existence."""

    permission_classes = [permissions.AllowAny]
    serializer_class = PasswordResetRequestSerializer
    throttle_scope = 'auth_email'

    def post(self, request):
        serializer = self.serializer_class(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {
                'detail': "Agar ushbu email tizimda mavjud bo'lsa, parolni tiklash kodi yuborildi.",
                'email': serializer.validated_data['email'],
                'next_step_url': reverse('accunts:password-reset-verify'),
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetVerifyView(APIView):
    """Forgot-password step 2: verify reset code and direct to new-password creation path."""

    permission_classes = [permissions.AllowAny]
    serializer_class = PasswordResetVerifySerializer
    throttle_scope = 'auth_verify'

    def post(self, request):
        record = _run_serializer(request, self.serializer_class)
        return Response(
            {
                'detail': "Kod tasdiqlandi. Endi yangi parol yaratish sahifasiga o'ting.",
                'email': record.email,
                'reset_token': str(record.token),
                'next_step_url': reverse('accunts:password-reset-new-password'),
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetNewPasswordView(APIView):
    """Forgot-password step 3: submit new password and send confirmation code to email."""

    permission_classes = [permissions.AllowAny]
    serializer_class = PasswordResetNewPasswordSerializer
    throttle_scope = 'auth_verify'

    def post(self, request):
        record = _run_serializer(request, self.serializer_class)
        return Response(
            {
                'detail': "Yangi parolni tasdiqlash uchun emailingizga kod yuborildi.",
                'email': record.email,
                'next_step_url': reverse('accunts:password-reset-confirm'),
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    """Forgot-password step 4: verify confirmation code and activate the new password."""

    permission_classes = [permissions.AllowAny]
    serializer_class = PasswordResetConfirmSerializer
    throttle_scope = 'auth_verify'

    def post(self, request):
        _run_serializer(request, self.serializer_class)
        return Response(
            {'detail': "Yangi parolingiz tasdiqlandi va muvaffaqiyatli saqlandi."},
            status=status.HTTP_200_OK,
        )


class DeleteAccountRequestView(APIView):
    """Account deletion step 1: send verification code to current email."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = 'auth_email'

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        issue_verification_code(
            email=request.user.email,
            purpose=EmailVerificationCode.Purpose.DELETE_ACCOUNT,
            user=request.user,
        )
        return Response(
            {
                'detail': "Akkountni o'chirishni tasdiqlash kodi emailingizga yuborildi.",
                'next_step_url': reverse('accunts:delete-confirm'),
            },
            status=status.HTTP_200_OK,
        )


class DeleteAccountConfirmView(APIView):
    """Account deletion step 2: verify email code and permanently delete the account."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DeleteAccountConfirmSerializer
    throttle_scope = 'auth_verify'

    def post(self, request):
        _run_serializer(request, self.serializer_class)
        logout(request)
        return Response(
            {'detail': "Akkountingiz muvaffaqiyatli o'chirildi."},
            status=status.HTTP_200_OK,
        )


class EmailChangeRequestView(APIView):
    """Email change step 1: send verification code to the user's current (old) email."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = 'auth_email'

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        issue_verification_code(
            email=request.user.email,
            purpose=EmailVerificationCode.Purpose.EMAIL_CHANGE_OLD,
            user=request.user,
        )
        return Response(
            {
                'detail': "Eski emailingizga tasdiqlash kodi yuborildi.",
                'email': request.user.email,
                'next_step_url': reverse('accunts:email-change-new-email'),
            },
            status=status.HTTP_200_OK,
        )


class EmailChangeNewEmailView(APIView):
    """Email change step 2: verify old email code, accept new email, send code to new email."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = EmailChangeNewEmailSerializer
    throttle_scope = 'auth_email'

    def post(self, request):
        record = _run_serializer(request, self.serializer_class)
        return Response(
            {
                'detail': "Yangi emailingizni tasdiqlash uchun kod yuborildi.",
                'new_email': record.email,
                'next_step_url': reverse('accunts:email-change-confirm'),
            },
            status=status.HTTP_200_OK,
        )


class EmailChangeConfirmView(APIView):
    """Email change step 3: verify code sent to new email and update user's email."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = EmailChangeConfirmSerializer
    throttle_scope = 'auth_verify'

    def post(self, request):
        user = _run_serializer(request, self.serializer_class)
        return Response(
            {
                'detail': "Email manzilingiz muvaffaqiyatli yangilandi.",
                'user': UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )
