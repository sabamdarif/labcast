# Teacher Authentication — Implementation Plan
Phase: 3, Task: 1
Blocks: ALL other Phase 3 tasks (custom User model must exist before any migration runs)
Depends on: Phase 2 (Django, Docker running)

---

## Why this is task 1

Django's documentation is unambiguous: if you ever want a custom user model,
you must set `AUTH_USER_MODEL` before the first `migrate`. Changing it
mid-project requires manual schema surgery. This task creates the custom User,
fixes several Phase 2 scaffold gaps, and creates stub Django apps for every
app listed in ARCHITECTURE.md §21 — so future migrations have no circular
import surprises.

---

## Phase 2 Gap Fixes (required before writing any new code)

### Gap 1 — `BASE_DIR` is wrong inside Docker

`config/settings.py` line 9:
```python
# CURRENT — resolves to / inside Docker (3 parents up from /app/config/settings.py)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# FIX — resolves to /app
BASE_DIR = Path(__file__).resolve().parent.parent
```

The DB path must also be updated. docker-compose mounts the named volume at
`/data`, not `/app/data`. Use an env var to decouple:
```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': Path(os.environ.get('DB_PATH', str(BASE_DIR / 'data' / 'labcast.db'))),
        'CONN_MAX_AGE': 0,
        'OPTIONS': {
            'timeout': 20,
            'init_command': 'PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;',
        },
    }
}
```
Add to docker-compose `django` service environment: `DB_PATH=/data/labcast.db`

### Gap 2 — Missing `config/__init__.py`

Empty file. Without it `from config.settings import ...` works only by accident
(manage.py sys.path hack). Make it explicit.

### Gap 3 — Missing `config/wsgi.py`

Gunicorn in the Dockerfile calls `config.wsgi:application` but the file doesn't
exist. Create:
```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
import os
from django.core.wsgi import get_wsgi_application
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
application = get_wsgi_application()
```

### Gap 4 — `INSTALLED_APPS` is broken

`'labcast'` references a non-existent app; `django.contrib.admin` is missing
(it's wired in urls.py but not declared). Replace the entire list:
```python
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # LabCast apps
    'accounts',
    'devices',
    'classes',
    'attendance',
    'security',
    'broadcast',   # LiveKit integration — NOT named 'livekit' (clashes with pip package)
]
```

### Gap 5 — Auth settings missing

Add to `config/settings.py`:
```python
AUTH_USER_MODEL = 'accounts.User'
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/accounts/login/'
```

---

## Pre-flight: check migration state

```bash
python manage.py showmigrations auth
```
If `[X] 0001_initial` appears, the default User table already exists.
Drop the DB before proceeding: `rm /data/labcast.db` (recreated by migrate).

---

## Create the `accounts` app

```bash
cd backend && python manage.py startapp accounts
```

### `accounts/models.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """LabCast user. Teachers and admins only — students are NOT Django users."""
    is_teacher = models.BooleanField(default=False)

    class Meta:
        db_table = 'accounts_user'

    def __str__(self):
        role = 'teacher' if self.is_teacher else 'admin'
        return f"{self.username} ({role})"
```

No extra fields. `is_staff=True` + `is_superuser=True` → admin.
`is_teacher=True` → teacher dashboard access.

### `accounts/views.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import TemplateView


class TeacherRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict a view to authenticated teachers only."""
    def test_func(self):
        return self.request.user.is_teacher


class DashboardView(TeacherRequiredMixin, TemplateView):
    template_name = 'dashboard/home.html'
    # Context data filled in by Plan 6 (Basic Dashboard)
```

### `accounts/urls.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', LoginView.as_view(template_name='accounts/login.html'), name='login'),
    path('logout/', LogoutView.as_view(next_page='accounts:login'), name='logout'),
]
```

### `accounts/dashboard_urls.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.urls import path
from . import views

urlpatterns = [
    path('', views.DashboardView.as_view(), name='dashboard'),
]
```

### `accounts/admin.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class LabCastUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'is_teacher', 'is_staff', 'is_active')
    list_filter = ('is_teacher', 'is_staff', 'is_active')
    fieldsets = UserAdmin.fieldsets + (
        ('LabCast', {'fields': ('is_teacher',)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('LabCast', {'fields': ('is_teacher',)}),
    )
```

---

## Update `config/urls.py`

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health_check(request):
    return JsonResponse({'status': 'ok', 'service': 'labcast-django'})


urlpatterns = [
    path('health/', health_check, name='health'),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('dashboard/', include('accounts.dashboard_urls')),
]
```

---

## Create stub apps (empty structure, no models yet)

For each of `devices`, `classes`, `attendance`, `security`, `broadcast`:
```bash
python manage.py startapp <name>
```
Each stub needs only: `apps.py` (auto-generated), empty `models.py`, empty
`admin.py`, no URLs yet. This prevents migration ordering errors when other
apps later add ForeignKey references to `accounts.User`.

---

## Migration

Order matters:
1. `python manage.py makemigrations accounts`  → must produce `accounts/0001_initial`
2. `python manage.py makemigrations`           → other apps (all empty, no-op)
3. `python manage.py migrate`

Verify the generated migration references `settings.AUTH_USER_MODEL` for any
User FK, not the hardcoded `accounts.User` string — Django does this automatically
via `swappable_dependency`.

---

## Verification

```bash
python manage.py shell -c "
from accounts.models import User
t = User.objects.create_user('testteacher', password='test123', is_teacher=True)
a = User.objects.create_superuser('testadmin', password='test123')
assert t.is_teacher and not t.is_superuser
assert a.is_superuser and not a.is_teacher
User.objects.filter(username__in=['testteacher','testadmin']).delete()
print('accounts.User: OK')
"
```

HTTP smoke test (with the container running):
- `GET /accounts/login/` → 200 with login form
- `GET /dashboard/` → 302 redirect to `/accounts/login/?next=/dashboard/`
- `GET /health/` → 200 `{"status":"ok"}`

---

## Postconditions

- `config/__init__.py` and `config/wsgi.py` exist
- `BASE_DIR` resolves to `/app` inside Docker
- `AUTH_USER_MODEL = 'accounts.User'` is set
- All six LabCast apps exist as Django packages in `INSTALLED_APPS`
- `accounts/0001_initial` migration exists and has run cleanly
- `/accounts/login/` serves the login form
- `/dashboard/` redirects unauthenticated requests to login

