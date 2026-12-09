from django.conf import settings
from django.test.runner import DiscoverRunner


class IssiqinaTestRunner(DiscoverRunner):
    """Run tests with DummyCache by default so throttle cache never leaks across tests."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        settings.CACHES = {
            'default': {
                'BACKEND': 'django.core.cache.backends.dummy.DummyCache',
            }
        }
