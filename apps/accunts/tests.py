import re
from concurrent.futures import ThreadPoolExecutor
import threading
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.db import connections
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from .models import EmailVerificationCode

User = get_user_model()


def _extract_code(email_message):
    match = re.search(r'\b(\d{6})\b', email_message.body)
    assert match, f"6-digit code not found in email body: {email_message.body}"
    return match.group(1)


class AccountsAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.register_url = reverse('accunts:register')
        self.register_verify_url = reverse('accunts:register-verify')
        self.login_url = reverse('accunts:login')
        self.logout_url = reverse('accunts:logout')
        self.profile_url = reverse('accunts:profile')
        self.change_password_url = reverse('accunts:change-password')
        self.token_url = reverse('accunts:token-obtain-pair')
        self.token_refresh_url = reverse('accunts:token-refresh')
        self.token_verify_url = reverse('accunts:token-verify')
        self.token_blacklist_url = reverse('accunts:token-blacklist')
        self.pwd_reset_request_url = reverse('accunts:password-reset-request')
        self.pwd_reset_verify_url = reverse('accunts:password-reset-verify')
        self.pwd_reset_new_url = reverse('accunts:password-reset-new-password')
        self.pwd_reset_confirm_url = reverse('accunts:password-reset-confirm')
        self.delete_request_url = reverse('accunts:delete-request')
        self.delete_confirm_url = reverse('accunts:delete-confirm')
        self.email_change_request_url = reverse('accunts:email-change-request')
        self.email_change_new_url = reverse('accunts:email-change-new-email')
        self.email_change_confirm_url = reverse('accunts:email-change-confirm')

        self.user_data = {
            'email': 'test@example.com',
            'first_name': 'Ali',
            'last_name': 'Valiyev',
            'password': 'StrongPassword123!',
            'password_confirm': 'StrongPassword123!',
        }

    def _post_commit(self, url, data=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(url, data, format='json')

    def test_register_requires_email_verification_before_creating_user(self):
        # Step 1: submit registration form -> sends code, user NOT created yet
        res = self._post_commit(self.register_url, self.user_data)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['test@example.com'])
        code = _extract_code(mail.outbox[0])

        # Code is stored hashed in DB, not plaintext
        record = EmailVerificationCode.objects.get(email='test@example.com')
        self.assertNotEqual(record.code, code)

        # Wrong code does not create user; 5 failed attempts invalidate code
        for _ in range(5):
            bad_verify = self.client.post(
                self.register_verify_url,
                {'email': 'test@example.com', 'code': '000000'},
                format='json',
            )
            self.assertEqual(bad_verify.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(User.objects.count(), 0)
        record.refresh_from_db()
        self.assertTrue(record.is_used)

        # Re-issue a fresh code and verify
        self._post_commit(self.register_url, self.user_data)
        code = _extract_code(mail.outbox[-1])

        # Step 2: verify code -> creates user & returns JWT tokens
        verify_res = self.client.post(
            self.register_verify_url,
            {'email': 'test@example.com', 'code': code},
            format='json',
        )
        self.assertEqual(verify_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(verify_res.data['user']['email'], 'test@example.com')
        self.assertIn('access', verify_res.data['tokens'])
        self.assertIn('refresh', verify_res.data['tokens'])

        # Newly created user can log in with their password
        login_res = self.client.post(
            self.login_url,
            {'email': 'test@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)

    def test_register_password_mismatch(self):
        data = {**self.user_data, 'password_confirm': 'Different123!'}
        response = self.client.post(self.register_url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password_confirm', response.data)
        self.assertEqual(len(mail.outbox), 0)

    def test_forgot_password_two_code_flow(self):
        user = User.objects.create_user(
            email='forgot@example.com',
            first_name='Ali',
            last_name='Valiyev',
            password='OldPassword123!',
        )

        # Non-existent email returns generic 200 OK without leaking or sending email
        unknown_res = self.client.post(
            self.pwd_reset_request_url,
            {'email': 'nobody@example.com'},
            format='json',
        )
        self.assertEqual(unknown_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

        # Obtain JWT pair before reset so we can verify reset invalidates prior tokens
        old_tokens = self.client.post(
            self.token_url,
            {'email': 'forgot@example.com', 'password': 'OldPassword123!'},
            format='json',
        ).data

        # Step 1: request password reset -> sends Code 1
        req_res = self._post_commit(
            self.pwd_reset_request_url,
            {'email': 'forgot@example.com'},
        )
        self.assertEqual(req_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        code_1 = _extract_code(mail.outbox[0])

        # Step 2: verify Code 1 -> get reset_token & next_step_url
        ver_res = self.client.post(
            self.pwd_reset_verify_url,
            {'email': 'forgot@example.com', 'code': code_1},
            format='json',
        )
        self.assertEqual(ver_res.status_code, status.HTTP_200_OK)
        reset_token = ver_res.data['reset_token']
        self.assertEqual(ver_res.data['next_step_url'], self.pwd_reset_new_url)

        # Step 3: submit new password -> password not active yet, sends Code 2
        new_res = self._post_commit(
            self.pwd_reset_new_url,
            {
                'email': 'forgot@example.com',
                'reset_token': reset_token,
                'new_password': 'BrandNewPassword456!',
                'new_password_confirm': 'BrandNewPassword456!',
            },
        )
        self.assertEqual(new_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 2)
        code_2 = _extract_code(mail.outbox[1])

        user.refresh_from_db()
        self.assertTrue(user.check_password('OldPassword123!'))

        # Step 4: confirm Code 2 -> new password becomes active & prior refresh blacklisted
        conf_res = self.client.post(
            self.pwd_reset_confirm_url,
            {'email': 'forgot@example.com', 'code': code_2},
            format='json',
        )
        self.assertEqual(conf_res.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.check_password('BrandNewPassword456!'))

        self.assertEqual(
            self.client.post(
                self.token_refresh_url,
                {'refresh': old_tokens['refresh']},
                format='json',
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_email_change_old_and_new_email_codes(self):
        user = User.objects.create_user(
            email='old@example.com',
            first_name='Ali',
            last_name='Valiyev',
            password='StrongPassword123!',
        )
        token_res = self.client.post(
            self.token_url,
            {'email': 'old@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )

        # Step 1: request email change -> code sent to OLD email
        req_res = self._post_commit(self.email_change_request_url)
        self.assertEqual(req_res.status_code, status.HTTP_200_OK)
        self.assertEqual(mail.outbox[-1].to, ['old@example.com'])
        old_code = _extract_code(mail.outbox[-1])

        # Step 2: verify old code + enter new email -> code sent to NEW email
        new_res = self._post_commit(
            self.email_change_new_url,
            {'code': old_code, 'new_email': 'new@example.com'},
        )
        self.assertEqual(new_res.status_code, status.HTTP_200_OK)
        self.assertEqual(mail.outbox[-1].to, ['new@example.com'])
        new_code = _extract_code(mail.outbox[-1])

        user.refresh_from_db()
        self.assertEqual(user.email, 'old@example.com')

        # Step 3: confirm new email code -> email updated
        conf_res = self.client.post(
            self.email_change_confirm_url,
            {'new_email': 'new@example.com', 'code': new_code},
            format='json',
        )
        self.assertEqual(conf_res.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertEqual(user.email, 'new@example.com')

    def test_delete_account_with_email_code(self):
        user = User.objects.create_user(
            email='delete@example.com',
            first_name='Del',
            last_name='User',
            password='StrongPassword123!',
        )
        token_res = self.client.post(
            self.token_url,
            {'email': 'delete@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )

        # Step 1: request delete code
        req_res = self._post_commit(self.delete_request_url)
        self.assertEqual(req_res.status_code, status.HTTP_200_OK)
        self.assertEqual(mail.outbox[-1].to, ['delete@example.com'])
        code = _extract_code(mail.outbox[-1])

        # Step 2: confirm delete -> account deleted & refresh blacklisted
        conf_res = self.client.post(
            self.delete_confirm_url,
            {'code': code, 'refresh': token_res.data['refresh']},
            format='json',
        )
        self.assertEqual(conf_res.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(pk=user.pk).exists())

    def test_delete_account_blocked_while_active_order_exists(self):
        from apps.delivery.models import Order
        from apps.restaurants.models import Restaurant

        user = User.objects.create_user(
            email='activeorder@example.com',
            first_name='Active',
            last_name='Order',
            password='StrongPassword123!',
        )
        rest = Restaurant.objects.create(
            name='Test Rest',
            address='Toshkent',
            phone_number='+998901234567',
        )
        Order.objects.create(
            user=user,
            restaurant=rest,
            address='Toshkent',
            phone_number='+998901112233',
            status=Order.Status.PENDING,
        )
        token_res = self.client.post(
            self.token_url,
            {'email': 'activeorder@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )
        self._post_commit(self.delete_request_url)
        code = _extract_code(mail.outbox[-1])
        conf_res = self.client.post(
            self.delete_confirm_url,
            {'code': code},
            format='json',
        )
        self.assertEqual(conf_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_delete_account_anonymizes_user_when_order_history_exists(self):
        from apps.delivery.models import Order, Payment
        from apps.restaurants.models import Restaurant

        user = User.objects.create_user(
            email='historyuser@example.com',
            first_name='History',
            last_name='User',
            password='StrongPassword123!',
        )
        rest = Restaurant.objects.create(
            name='History Rest',
            address='Toshkent',
            phone_number='+998901234567',
        )
        order = Order.objects.create(
            user=user,
            restaurant=rest,
            address='Toshkent',
            phone_number='+998901112233',
            status=Order.Status.DELIVERED,
            payment_status=Order.PaymentStatus.PAID,
            total_price='50000.00',
        )
        payment = Payment.objects.create(
            order=order,
            amount='50000.00',
            status=Payment.Status.PAID,
        )

        token_res = self.client.post(
            self.token_url,
            {'email': 'historyuser@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )
        self._post_commit(self.delete_request_url)
        code = _extract_code(mail.outbox[-1])
        conf_res = self.client.post(
            self.delete_confirm_url,
            {'code': code, 'refresh': token_res.data['refresh']},
            format='json',
        )
        self.assertEqual(conf_res.status_code, status.HTTP_200_OK)

        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertNotEqual(user.email, 'historyuser@example.com')
        self.assertTrue(user.email.startswith(f'deleted_{user.pk}_'))
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        self.assertTrue(Payment.objects.filter(pk=payment.pk).exists())

    def test_jwt_token_obtain_refresh_verify_and_profile(self):
        User.objects.create_user(
            email='test@example.com',
            first_name='Ali',
            last_name='Valiyev',
            password='StrongPassword123!',
        )

        self.assertEqual(
            self.client.get(self.profile_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        token_res = self.client.post(
            self.token_url,
            {'email': 'test@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.assertEqual(token_res.status_code, status.HTTP_200_OK)
        access = token_res.data['access']
        refresh = token_res.data['refresh']

        verify_res = self.client.post(
            self.token_verify_url,
            {'token': access},
            format='json',
        )
        self.assertEqual(verify_res.status_code, status.HTTP_200_OK)

        refresh_res = self.client.post(
            self.token_refresh_url,
            {'refresh': refresh},
            format='json',
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        self.assertIn('access', refresh_res.data)

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        me_res = self.client.get(self.profile_url)
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['email'], 'test@example.com')

        patch_res = self.client.patch(
            self.profile_url,
            {'bio': 'Backend developer', 'bothday': '2000-01-15'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['bio'], 'Backend developer')

    def test_login_change_password_and_logout_blacklist(self):
        User.objects.create_user(
            email='blacklist@example.com',
            first_name='Black',
            last_name='List',
            password='StrongPassword123!',
        )
        login_res = self.client.post(
            self.login_url,
            {'email': 'blacklist@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        old_refresh = login_res.data['tokens']['refresh']

        pwd_res = self.client.post(
            self.change_password_url,
            {
                'old_password': 'StrongPassword123!',
                'new_password': 'NewStrongPassword456!',
                'new_password_confirm': 'NewStrongPassword456!',
            },
            format='json',
        )
        self.assertEqual(pwd_res.status_code, status.HTTP_200_OK)

        # Prior refresh token is blacklisted upon password change
        self.assertEqual(
            self.client.post(
                self.token_refresh_url,
                {'refresh': old_refresh},
                format='json',
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Fresh refresh token returned after password change rotates and blacklists on logout
        current_refresh = pwd_res.data['tokens']['refresh']
        refresh_res = self.client.post(
            self.token_refresh_url,
            {'refresh': current_refresh},
            format='json',
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        new_refresh = refresh_res.data['refresh']
        self.assertNotEqual(new_refresh, current_refresh)

        reused_res = self.client.post(
            self.token_refresh_url,
            {'refresh': current_refresh},
            format='json',
        )
        self.assertEqual(reused_res.status_code, status.HTTP_401_UNAUTHORIZED)

        logout_res = self.client.post(
            self.logout_url,
            {'refresh': new_refresh},
            format='json',
        )
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        after_logout_res = self.client.post(
            self.token_refresh_url,
            {'refresh': new_refresh},
            format='json',
        )
        self.assertEqual(after_logout_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_token_blacklist_endpoint(self):
        User.objects.create_user(
            email='bl2@example.com',
            first_name='Token',
            last_name='User',
            password='StrongPassword123!',
        )
        token_res = self.client.post(
            self.token_url,
            {'email': 'bl2@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        refresh = token_res.data['refresh']

        bl_res = self.client.post(
            self.token_blacklist_url,
            {'refresh': refresh},
            format='json',
        )
        self.assertEqual(bl_res.status_code, status.HTTP_200_OK)

        refresh_res = self.client.post(
            self.token_refresh_url,
            {'refresh': refresh},
            format='json',
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_401_UNAUTHORIZED)


class OTPConcurrencyTestCase(APITransactionTestCase):
    def setUp(self):
        cache.clear()
        self.register_url = reverse('accunts:register')
        self.register_verify_url = reverse('accunts:register-verify')
        self.pwd_reset_request_url = reverse('accunts:password-reset-request')
        self.pwd_reset_verify_url = reverse('accunts:password-reset-verify')
        self.pwd_reset_new_url = reverse('accunts:password-reset-new-password')

    def test_concurrent_register_verify_allows_only_one_success(self):
        res = self.client.post(
            self.register_url,
            {
                'email': 'race@example.com',
                'first_name': 'Race',
                'last_name': 'User',
                'password': 'StrongPassword123!',
                'password_confirm': 'StrongPassword123!',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        code = _extract_code(mail.outbox[-1])

        barrier = threading.Barrier(2)

        def _verify():
            connections.close_all()
            client = APIClient()
            barrier.wait(timeout=5)
            try:
                resp = client.post(
                    self.register_verify_url,
                    {'email': 'race@example.com', 'code': code},
                    format='json',
                )
                return resp.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(lambda _: _verify(), range(2)))

        self.assertEqual(statuses, [status.HTTP_201_CREATED, status.HTTP_400_BAD_REQUEST])
        self.assertEqual(User.objects.filter(email='race@example.com').count(), 1)

    def test_concurrent_reset_token_consume_allows_only_one_success(self):
        User.objects.create_user(
            email='race_reset@example.com',
            first_name='Race',
            last_name='Reset',
            password='OldPassword123!',
        )
        self.client.post(
            self.pwd_reset_request_url,
            {'email': 'race_reset@example.com'},
            format='json',
        )
        code = _extract_code(mail.outbox[-1])
        ver_res = self.client.post(
            self.pwd_reset_verify_url,
            {'email': 'race_reset@example.com', 'code': code},
            format='json',
        )
        reset_token = ver_res.data['reset_token']

        barrier = threading.Barrier(2)

        def _submit_new_password():
            connections.close_all()
            client = APIClient()
            barrier.wait(timeout=5)
            try:
                resp = client.post(
                    self.pwd_reset_new_url,
                    {
                        'email': 'race_reset@example.com',
                        'reset_token': reset_token,
                        'new_password': 'NewStrongPassword456!',
                        'new_password_confirm': 'NewStrongPassword456!',
                    },
                    format='json',
                )
                return resp.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(lambda _: _submit_new_password(), range(2)))

        self.assertEqual(statuses, [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST])


class ThrottlingSecurityTestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email='throttle@example.com',
            first_name='Throttle',
            last_name='Tester',
            password='StrongPassword123!',
        )
        self.token_url = reverse('accunts:token-obtain-pair')
        self.token_refresh_url = reverse('accunts:token-refresh')
        self.register_verify_url = reverse('accunts:register-verify')

    def tearDown(self):
        cache.clear()
        super().tearDown()

    def test_tests_are_independent_of_throttle_cache_by_default(self):
        # Default test runner uses DummyCache, so repeated requests never trigger 429
        for _ in range(12):
            res = self.client.post(
                self.token_url,
                {'email': 'throttle@example.com', 'password': 'WrongPassword!'},
                format='json',
            )
            self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_token_and_verify_endpoints_strictly_throttled_with_num_proxies(self):
        from django.conf import settings as django_settings
        from django.test import override_settings

        self.assertEqual(django_settings.REST_FRAMEWORK['NUM_PROXIES'], 0)

        token_pair = self.client.post(
            self.token_url,
            {'email': 'throttle@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data

        with override_settings(
            CACHES={
                'default': {
                    'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
                    'LOCATION': 'throttle-security-tests',
                }
            }
        ):
            cache.clear()

            # With NUM_PROXIES=0 default, X-Forwarded-For is ignored; REMOTE_ADDR limits apply
            for i in range(5):
                res = self.client.post(
                    self.token_url,
                    {'email': 'throttle@example.com', 'password': 'WrongPassword!'},
                    format='json',
                    REMOTE_ADDR='10.0.0.40',
                    HTTP_X_FORWARDED_FOR=f'203.0.113.{i + 1}',
                )
                self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
            blocked_direct = self.client.post(
                self.token_url,
                {'email': 'throttle@example.com', 'password': 'WrongPassword!'},
                format='json',
                REMOTE_ADDR='10.0.0.40',
                HTTP_X_FORWARDED_FOR='203.0.113.99',
            )
            self.assertEqual(blocked_direct.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        with override_settings(
            CACHES={
                'default': {
                    'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
                    'LOCATION': 'throttle-security-tests',
                }
            },
            REST_FRAMEWORK={
                **django_settings.REST_FRAMEWORK,
                'NUM_PROXIES': 1,
            },
        ):
            cache.clear()

            # With NUM_PROXIES=1 behind a proxy, spoofed leftmost X-Forwarded-For IP cannot bypass limit
            for i in range(5):
                res = self.client.post(
                    self.token_url,
                    {'email': 'throttle@example.com', 'password': 'WrongPassword!'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=f'198.51.100.{i + 1}, 10.0.0.50',
                )
                self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
            throttled_login = self.client.post(
                self.token_url,
                {'email': 'throttle@example.com', 'password': 'WrongPassword!'},
                format='json',
                HTTP_X_FORWARDED_FOR='198.51.100.99, 10.0.0.50',
            )
            self.assertEqual(throttled_login.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # auth_verify (5/min)
            for _ in range(5):
                res = self.client.post(
                    self.register_verify_url,
                    {'email': 'throttle@example.com', 'code': '000000'},
                    format='json',
                    REMOTE_ADDR='10.0.0.51',
                )
                self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            throttled_verify = self.client.post(
                self.register_verify_url,
                {'email': 'throttle@example.com', 'code': '000000'},
                format='json',
                REMOTE_ADDR='10.0.0.51',
            )
            self.assertEqual(throttled_verify.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # auth_token (10/min) on token/refresh/
            for _ in range(10):
                res = self.client.post(
                    self.token_refresh_url,
                    {'refresh': 'invalid-refresh-token'},
                    format='json',
                    REMOTE_ADDR='10.0.0.52',
                )
                self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
            throttled_token = self.client.post(
                self.token_refresh_url,
                {'refresh': token_pair['refresh']},
                format='json',
                REMOTE_ADDR='10.0.0.52',
            )
            self.assertEqual(throttled_token.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
