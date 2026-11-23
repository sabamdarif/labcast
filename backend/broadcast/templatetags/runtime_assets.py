# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Expose the versioned path to browser compilers and the editor."""

from django import template
from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage

from config.staticfiles import ProductionStaticStorage

register = template.Library()


@register.simple_tag
def runtime_assets_url():
    storage = staticfiles_storage
    if isinstance(storage, ProductionStaticStorage) and storage.hashed_files:
        return f"{settings.STATIC_URL}{storage.runtime_prefix()}"
    return settings.STATIC_URL
