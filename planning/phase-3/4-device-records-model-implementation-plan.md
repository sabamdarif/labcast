# Device Records Model — Implementation Plan
Phase: 3, Task: 4
Depends on: Task 1 (accounts app + User exist), Task 3 (Student exists)
Blocks: Phase 4 (enrollment UI built on top of this model),
        Phase 5 (PAT references Device), Phase 6 (Block references Device)

---

## Context

A Device is the primary access-control unit in LabCast. The entire enrollment
flow in ARCHITECTURE.md §9–11 revolves around devices:

```
Device seen → Access Request created → Teacher approves → PAT issued
```

The Device model captures the machine's network identity (IP, optionally MAC)
and its authorization status. Phase 4 populates these fields at enrollment time;
Phase 3 defines the schema so all later phases can reference it.

The Device→Student relationship is nullable: a device exists as soon as it hits
the enrollment page, but it may not yet be linked to a named student.

---

## App: `devices`

Created as a stub in Task 1. Add models now.

File: `backend/devices/models.py`

---

## Model

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.db import models
from django.conf import settings


class DeviceStatus(models.TextChoices):
    PENDING  = 'PENDING',  'Pending approval'
    APPROVED = 'APPROVED', 'Approved'
    REJECTED = 'REJECTED', 'Rejected'
    BLOCKED  = 'BLOCKED',  'Temporarily blocked'
    REVOKED  = 'REVOKED',  'Revoked'


class Device(models.Model):
    """
    A student computer. Identity established by MAC + IP at enrollment.
    Status drives the entire authorization chain (ARCHITECTURE.md §9).
    """
    hostname      = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text='Reported hostname or user-supplied label.',
    )
    mac_address   = models.CharField(
        max_length=17,
        blank=True,
        default='',
        db_index=True,
        help_text='MAC address in XX:XX:XX:XX:XX:XX format. '
                  'Empty until captured at enrollment.',
    )
    last_seen_ip  = models.GenericIPAddressField(
        protocol='both',
        db_index=True,
        help_text='Most recent IP seen by Django. Updated on every request.',
    )
    student       = models.ForeignKey(
        'accounts.Student',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='devices',
    )
    status        = models.CharField(
        max_length=10,
        choices=DeviceStatus.choices,
        default=DeviceStatus.PENDING,
        db_index=True,
    )
    created_at    = models.DateTimeField(auto_now_add=True)
    updated_at    = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        label = self.hostname or self.last_seen_ip
        return f"{label} [{self.status}]"

    @property
    def is_authorized(self):
        return self.status == DeviceStatus.APPROVED
```

### Field rationale

| Field | Notes |
|---|---|
| `hostname` | User-friendly label; blank until Phase 4 captures it |
| `mac_address` | Blank initially; becomes the stable identity in Phase 4 |
| `last_seen_ip` | Always updated; used for quick IP-based checks |
| `student` | Nullable FK — device may not yet be assigned to a student |
| `status` | The single source of truth for authorization |
| `created_at/updated_at` | Audit trail |

No `enrolled_by`, no `notes` yet — YAGNI. Phase 4 can add fields if the
enrollment form needs them.

---

## Migration

```bash
python manage.py makemigrations devices   # produces devices/0001_initial
python manage.py migrate
```

The migration will contain a `swappable_dependency` on `settings.AUTH_USER_MODEL`
for the Student FK (via Student → User chain). Django handles this automatically
when `on_delete=models.SET_NULL` is used with a FK to a swappable model.
Verify the generated migration does not hardcode `'accounts.student'` — it should
reference `'accounts.Student'` via the FK string `'accounts.Student'` (this is
fine; only the User FK needs swappable_dependency).

---

## Admin registration

In `devices/admin.py`:
```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib import admin
from .models import Device, DeviceStatus


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display    = ('hostname', 'last_seen_ip', 'mac_address',
                       'student', 'status', 'created_at')
    list_filter     = ('status',)
    search_fields   = ('hostname', 'last_seen_ip', 'mac_address')
    readonly_fields = ('created_at', 'updated_at')
    actions         = ['approve_devices', 'block_devices']

    @admin.action(description='Approve selected devices')
    def approve_devices(self, request, queryset):
        queryset.update(status=DeviceStatus.APPROVED)

    @admin.action(description='Block selected devices')
    def block_devices(self, request, queryset):
        queryset.update(status=DeviceStatus.BLOCKED)
```

---

## Verification

```bash
python manage.py shell -c "
from devices.models import Device, DeviceStatus
d = Device.objects.create(last_seen_ip='192.168.1.100', hostname='pc-lab-01')
assert d.status == DeviceStatus.PENDING
assert not d.is_authorized
d.status = DeviceStatus.APPROVED
d.save()
assert d.is_authorized
d.delete()
print('Device model: OK')
"
```

---

## Postconditions

- `devices.Device` model exists with correct schema
- `DeviceStatus` choices cover all states in ARCHITECTURE.md §11
- Migration applied cleanly with no circular dependency errors
- Admin shows devices with approve/block bulk actions
- `is_authorized` property works correctly
