from django.urls import path

from .views import (
    ChangePasswordView,
    DeleteAccountConfirmView,
    DeleteAccountRequestView,
    EmailChangeConfirmView,
    EmailChangeNewEmailView,
    EmailChangeRequestView,
    LoginView,
    LogoutView,
    PasswordResetConfirmView,
    PasswordResetNewPasswordView,
    PasswordResetRequestView,
    PasswordResetVerifyView,
    ProfileView,
    RegisterVerifyView,
    RegisterView,
    ThrottledTokenBlacklistView,
    ThrottledTokenObtainPairView,
    ThrottledTokenRefreshView,
    ThrottledTokenVerifyView,
)

app_name = 'accunts'

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('register/verify/', RegisterVerifyView.as_view(), name='register-verify'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('me/', ProfileView.as_view(), name='profile'),
    path('change-password/', ChangePasswordView.as_view(), name='change-password'),
    path(
        'password-reset/request/',
        PasswordResetRequestView.as_view(),
        name='password-reset-request',
    ),
    path(
        'password-reset/verify/',
        PasswordResetVerifyView.as_view(),
        name='password-reset-verify',
    ),
    path(
        'password-reset/new-password/',
        PasswordResetNewPasswordView.as_view(),
        name='password-reset-new-password',
    ),
    path(
        'password-reset/confirm/',
        PasswordResetConfirmView.as_view(),
        name='password-reset-confirm',
    ),
    path('delete/request/', DeleteAccountRequestView.as_view(), name='delete-request'),
    path('delete/confirm/', DeleteAccountConfirmView.as_view(), name='delete-confirm'),
    path(
        'email-change/request/',
        EmailChangeRequestView.as_view(),
        name='email-change-request',
    ),
    path(
        'email-change/new-email/',
        EmailChangeNewEmailView.as_view(),
        name='email-change-new-email',
    ),
    path(
        'email-change/confirm/',
        EmailChangeConfirmView.as_view(),
        name='email-change-confirm',
    ),
    path('token/', ThrottledTokenObtainPairView.as_view(), name='token-obtain-pair'),
    path('token/refresh/', ThrottledTokenRefreshView.as_view(), name='token-refresh'),
    path('token/verify/', ThrottledTokenVerifyView.as_view(), name='token-verify'),
    path('token/blacklist/', ThrottledTokenBlacklistView.as_view(), name='token-blacklist'),
]
