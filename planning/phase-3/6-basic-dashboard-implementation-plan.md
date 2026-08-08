# Basic Dashboard — Implementation Plan
Phase: 3, Task: 6
Depends on: Tasks 1–5 (User, Student, Device, LabClass all exist)
Blocks: nothing in Phase 3; Phase 4+ builds richer UI on top of this scaffold

---

## Context

The deliverable for Phase 3 is "a working Django control panel". The dashboard
is the teacher's main interface — a server-rendered HTML page behind the
teacher login wall. In Phase 3 it shows real counts from the DB and lists
the teacher's own classes. Enrollment approval, PAT management, and class
start/stop controls are added in later phases; this phase builds the shell.

No JavaScript framework, no CDN. The UI runs on the LAN where internet access
is not guaranteed. All CSS is in a single static file (`labcast.css`). Server-
rendered Django templates only.

---

## File tree

```
backend/
├── templates/                      ← project-wide templates (DIRS entry)
│   ├── base.html
│   └── dashboard/
│       └── home.html
├── accounts/
│   └── templates/
│       └── accounts/
│           └── login.html
├── static/
│   └── css/
│       └── labcast.css
```

All paths are inside `backend/` (Docker WORKDIR `/app`), so they are visible
to the running container without any extra volume mounts.

---

## Settings changes needed

In `config/settings.py`:

```python
# Project-wide templates directory (inside backend/)
TEMPLATES[0]['DIRS'] = [BASE_DIR / 'templates']

# Static files — source directory and collected output
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT      = BASE_DIR / 'staticfiles'  # collected output, not STATICFILES_DIRS
STATIC_URL       = '/static/'
```

The previous settings pointed to `BASE_DIR / 'frontend' / 'templates'` and
`BASE_DIR / 'frontend' / 'static'`. Since `frontend/` is at repo root and only
`backend/` is mounted in Docker, those paths were unreachable. This fix moves
templates and static into `backend/`.

---

## `backend/templates/base.html`

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}LabCast{% endblock %}</title>
  {% load static %}
  <link rel="stylesheet" href="{% static 'css/labcast.css' %}">
</head>
<body>
  <header class="site-header">
    <span class="logo">LabCast</span>
    {% if user.is_authenticated %}
      <nav>
        <span>{{ user.username }}</span>
        <a href="{% url 'accounts:logout' %}">Log out</a>
      </nav>
    {% endif %}
  </header>
  <main class="content">
    {% block content %}{% endblock %}
  </main>
</body>
</html>
```

---

## `backend/accounts/templates/accounts/login.html`

```html
{% extends "base.html" %}
{% block title %}Sign in — LabCast{% endblock %}
{% block content %}
<div class="login-box">
  <h1>LabCast</h1>
  <form method="post">
    {% csrf_token %}
    {{ form.as_p }}
    {% if form.errors %}
      <p class="error">Invalid username or password.</p>
    {% endif %}
    <button type="submit">Sign in</button>
  </form>
</div>
{% endblock %}
```

---

## `backend/templates/dashboard/home.html`

```html
{% extends "base.html" %}
{% block title %}Dashboard — LabCast{% endblock %}
{% block content %}
<h1>Teacher Dashboard</h1>
<section class="stats">
  <div class="stat-card">
    <span class="stat-value">{{ student_count }}</span>
    <span class="stat-label">Students</span>
  </div>
  <div class="stat-card">
    <span class="stat-value">{{ pending_device_count }}</span>
    <span class="stat-label">Pending devices</span>
  </div>
  <div class="stat-card">
    <span class="stat-value">{{ active_class_count }}</span>
    <span class="stat-label">Active classes</span>
  </div>
</section>

<section>
  <h2>Your Classes</h2>
  {% if classes %}
  <table>
    <thead><tr><th>Name</th><th>Status</th><th>Created</th></tr></thead>
    <tbody>
    {% for cls in classes %}
      <tr>
        <td>{{ cls.name }}</td>
        <td>{{ cls.get_status_display }}</td>
        <td>{{ cls.created_at|date:"Y-m-d H:i" }}</td>
      </tr>
    {% endfor %}
    </tbody>
  </table>
  {% else %}
    <p>No classes yet.</p>
  {% endif %}
</section>
{% endblock %}
```

---

## `DashboardView` — fill in context

In `accounts/views.py`, update `DashboardView`:

```python
from classes.models import LabClass, ClassStatus
from devices.models import Device, DeviceStatus
from accounts.models import Student


class DashboardView(TeacherRequiredMixin, TemplateView):
    template_name = 'dashboard/home.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['student_count']       = Student.objects.count()
        ctx['pending_device_count'] = Device.objects.filter(
            status=DeviceStatus.PENDING).count()
        ctx['active_class_count']  = LabClass.objects.filter(
            status=ClassStatus.ACTIVE).count()
        ctx['classes']             = LabClass.objects.filter(
            teacher=self.request.user
        ).order_by('-created_at')[:10]
        return ctx
```

---

## `backend/static/css/labcast.css`

Minimal functional styles — no framework, no CDN:

```css
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
body   { font-family: system-ui, sans-serif; background: #f5f5f5; color: #222; }

.site-header { display: flex; justify-content: space-between; align-items: center;
               padding: .75rem 1.5rem; background: #1a1a2e; color: #fff; }
.site-header a { color: #adf; text-decoration: none; margin-left: 1rem; }
.logo { font-weight: 700; font-size: 1.1rem; letter-spacing: .05em; }

.content { max-width: 960px; margin: 2rem auto; padding: 0 1rem; }
h1 { margin-bottom: 1.25rem; }
h2 { margin: 1.5rem 0 .75rem; }

.stats { display: flex; gap: 1rem; margin-bottom: 2rem; flex-wrap: wrap; }
.stat-card { background: #fff; border-radius: 6px; padding: 1.25rem 1.75rem;
             box-shadow: 0 1px 3px rgba(0,0,0,.08); text-align: center; min-width: 120px; }
.stat-value { display: block; font-size: 2rem; font-weight: 700; color: #1a1a2e; }
.stat-label { display: block; font-size: .85rem; color: #666; margin-top: .25rem; }

table { width: 100%; border-collapse: collapse; background: #fff;
        border-radius: 6px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,.08); }
th, td { padding: .65rem 1rem; text-align: left; border-bottom: 1px solid #eee; }
th { background: #f0f0f0; font-weight: 600; }

.login-box { max-width: 360px; margin: 4rem auto; background: #fff;
             padding: 2rem; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,.1); }
.login-box h1 { text-align: center; margin-bottom: 1.5rem; color: #1a1a2e; }
.login-box p  { margin-bottom: .75rem; }
.login-box input { width: 100%; padding: .5rem .75rem; border: 1px solid #ccc;
                   border-radius: 4px; font-size: 1rem; }
.login-box button { width: 100%; padding: .6rem; background: #1a1a2e; color: #fff;
                    border: none; border-radius: 4px; font-size: 1rem; cursor: pointer;
                    margin-top: 1rem; }
.error { color: #c00; font-size: .9rem; margin-bottom: .5rem; }
```

---

## `collectstatic` in Dockerfile

The existing `RUN python manage.py collectstatic --noinput` in `Dockerfile`
works once `STATICFILES_DIRS` points to an existing `backend/static/` directory.
No Dockerfile change needed.

---

## Verification

With the stack running:
1. `GET /dashboard/` → 302 to `/accounts/login/?next=/dashboard/`
2. Log in with a teacher account → 302 to `/dashboard/`
3. Dashboard renders with stat cards (all zeros on empty DB is fine)
4. Log out → redirected back to `/accounts/login/`
5. Log in as a superuser (non-teacher) → `/dashboard/` returns 403 (UserPassesTestMixin)

---

## Postconditions

- Login page at `/accounts/login/` works and is styled
- Dashboard at `/dashboard/` accessible only to teachers
- Stat cards show live counts from the DB
- Teacher's own classes listed (empty table on fresh DB is acceptable)
- Non-teacher users get 403 on the dashboard
- All static files served correctly through Caddy
