from django.urls import path

from .views import HealthCheckView, LanguageListView

app_name = 'base'

urlpatterns = [
    path('languages/', LanguageListView.as_view(), name='languages'),
    path('health/', HealthCheckView.as_view(), name='health'),
]
