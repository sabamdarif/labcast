# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Encrypt authenticator secrets and recognize only supported MFA methods."""

from allauth.mfa.adapter import DefaultMFAAdapter
from cryptography.fernet import Fernet
from django.conf import settings


class MFAAdapter(DefaultMFAAdapter):
    def is_mfa_enabled(self, user, types=None) -> bool:
        supported = set(settings.MFA_SUPPORTED_TYPES)
        if types is not None:
            supported.intersection_update(types)
        return super().is_mfa_enabled(user, types=list(supported))

    def encrypt(self, text: str) -> str:
        return Fernet(settings.MFA_ENCRYPTION_KEY.encode()).encrypt(text.encode()).decode()

    def decrypt(self, encrypted_text: str) -> str:
        cipher = Fernet(settings.MFA_ENCRYPTION_KEY.encode())
        return cipher.decrypt(encrypted_text.encode()).decode()
