"""
LabCast URL Configuration
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""

from django.contrib import admin
from django.urls import path
from django.http import JsonResponse

def health_check(request):
    """Health-check endpoint for orchestration."""
    return JsonResponse({
        'status': 'ok',
        'service': 'labcast-django'
    })

urlpatterns = [
    path('health/', health_check, name='health'),
    path('admin/', admin.site.urls),
]
