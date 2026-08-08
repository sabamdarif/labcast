# Admin Authentication — Implementation Plan
Phase: 3, Task: 2
Depends on: Task 1 (custom User model, `django.contrib.admin` in INSTALLED_APPS)
Blocks: nothing (admin access is operational once the User model exists)

---

## Context

"Admin authentication" in LabCast means access to the Django admin panel at
`/admin/`. Django ships a full admin UI; there is nothing custom to build here.
This task is about:

1. Confirming `django.contrib.admin` is properly wired (done in Task 1 gap fixes)
2. Registering all Phase 3 models with the admin so the site admin can manage them
3. Customising the admin site header/title
4. Documenting how the first superuser is created (no management command needed —
   `createsuperuser` already exists in Django)

There is no custom admin login view to write. Django admin's own login handles it.
The only requirement is `is_staff=True` or `is_superuser=True` on the User.

---

## Admin site branding

In `config/settings.py` there is no hook for this; it goes in `accounts/apps.py`
`ready()` or, simpler, directly in `config/urls.py` just above `urlpatterns`:

```python
from django.contrib import admin

admin.site.site_header = 'LabCast Administration'
admin.site.site_title  = 'LabCast Admin'
admin.site.index_title = 'Site Management'
```

One logical place — put it in `config/urls.py` where `admin.site.urls` is already
imported. No extra file, no `AppConfig.ready()` override needed.

---

## Model admin registrations

These are spread across each app's `admin.py`.

### `accounts/admin.py` (already covered in Task 1)

`User` is already registered with `LabCastUserAdmin`. Nothing to add here.

### `devices/admin.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib import admin
from .models import Device


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display  = ('hostname', 'last_seen_ip', 'status', 'student', 'created_at')
    list_filter   = ('status',)
    search_fields = ('hostname', 'last_seen_ip', 'mac_address')
    readonly_fields = ('created_at', 'updated_at')
```

### `classes/admin.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib import admin
from .models import LabClass


@admin.register(LabClass)
class LabClassAdmin(admin.ModelAdmin):
    list_display  = ('name', 'teacher', 'status', 'created_at')
    list_filter   = ('status',)
    search_fields = ('name',)
    readonly_fields = ('created_at', 'started_at', 'ended_at')
```

### `attendance/admin.py`, `security/admin.py`, `broadcast/admin.py`

Empty for now — no models yet. Each file:
```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib import admin
# Models registered here as they are implemented in later phases.
```

---

## Creating the first superuser

No custom management command needed. Django provides `createsuperuser`.

In production (Phase 13) this is run once manually:
```bash
docker exec -it labcast-django python manage.py createsuperuser
```

For local dev, use the shell:
```bash
python manage.py shell -c "
from accounts.models import User
User.objects.create_superuser('admin', 'admin@labcast.local', 'changeme')
"
```

Document the credentials in `.env` or a secure vault. Do NOT hardcode them.

---

## Verification

1. Start the stack: `docker compose up`
2. Navigate to `http://localhost/admin/` → redirected to `/admin/login/`
3. Log in with a superuser account
4. Confirm site header reads "LabCast Administration"
5. Confirm User, Device, LabClass models appear in the admin index
6. Create a teacher user via admin: set `is_teacher=True`, `is_staff=False`
7. Confirm the teacher user cannot access `/admin/` (not is_staff)
8. Confirm the teacher user CAN access `/dashboard/` after login

---

## Postconditions

- `/admin/` is fully functional with LabCast branding
- All Phase 3 models are accessible and editable from the admin
- Superuser creation procedure is documented
- Teacher users (is_staff=False) are blocked from `/admin/`
