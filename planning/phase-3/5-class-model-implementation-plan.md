# Class Model — Implementation Plan
Phase: 3, Task: 5
Depends on: Task 1 (accounts.User exists)
Blocks: Phase 7 (class management UI built on top of this model),
        Phase 8 (LiveKit room uses room_id from this model)

---

## Context

A "class" in LabCast is a teaching session — a teacher starts it, students join,
the teacher shares their screen via LiveKit, then ends it. ARCHITECTURE.md §15
describes the full class session flow.

`class` is a Python keyword, so the Django app is named `classes` and the model
is named `LabClass`. This is the only naming exception in the project.

The `room_id` field becomes the LiveKit room name in Phase 8. Generating it here
(as a UUID slug) keeps Phase 8 implementation straightforward.

---

## App: `classes`

Created as a stub in Task 1. Add models now.

File: `backend/classes/models.py`

---

## Model

```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class ClassStatus(models.TextChoices):
    PENDING = 'PENDING', 'Not started'
    ACTIVE  = 'ACTIVE',  'In progress'
    ENDED   = 'ENDED',   'Ended'


class LabClass(models.Model):
    """
    A teaching session. teacher starts/stops it; students join while ACTIVE.
    room_id becomes the LiveKit room name (Phase 8).
    """
    name       = models.CharField(max_length=200)
    teacher    = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='classes',
        limit_choices_to={'is_teacher': True},
    )
    room_id    = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        help_text='Stable identifier used as the LiveKit room name.',
    )
    status     = models.CharField(
        max_length=10,
        choices=ClassStatus.choices,
        default=ClassStatus.PENDING,
        db_index=True,
    )
    created_at  = models.DateTimeField(auto_now_add=True)
    started_at  = models.DateTimeField(null=True, blank=True)
    ended_at    = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering  = ['-created_at']
        verbose_name_plural = 'classes'

    def __str__(self):
        return f"{self.name} [{self.status}]"

    def start(self):
        """Mark class as active. Idempotent if already ACTIVE."""
        if self.status == ClassStatus.PENDING:
            self.status     = ClassStatus.ACTIVE
            self.started_at = timezone.now()
            self.save(update_fields=['status', 'started_at'])

    def end(self):
        """Mark class as ended. Idempotent if already ENDED."""
        if self.status == ClassStatus.ACTIVE:
            self.status   = ClassStatus.ENDED
            self.ended_at = timezone.now()
            self.save(update_fields=['status', 'ended_at'])
```

### Field rationale

| Field | Notes |
|---|---|
| `name` | Human label ("CS101 — Monday") |
| `teacher` | FK with PROTECT — can't delete a teacher who has classes |
| `room_id` | UUID, auto-generated, never editable — stable LiveKit room name |
| `status` | PENDING → ACTIVE → ENDED (one-way, enforced by start()/end()) |
| `started_at / ended_at` | Nullable timestamps — filled when status transitions |

`limit_choices_to={'is_teacher': True}` restricts the admin dropdown to
teachers only; it does NOT enforce at DB level (that's fine for an internal
admin panel). Phase 7 views enforce teacher ownership in code.

`on_delete=PROTECT` is intentional: if a teacher is deleted, their class
history must be handled explicitly, not silently cascade-deleted.

---

## Migration

```bash
python manage.py makemigrations classes   # produces classes/0001_initial
python manage.py migrate
```

The migration references `settings.AUTH_USER_MODEL` via `swappable_dependency`.
Verify this appears in the generated migration's `dependencies` list.

---

## Admin registration

In `classes/admin.py`:
```python
"""SPDX-FileCopyrightText: LabCast Contributors"""
from django.contrib import admin
from .models import LabClass, ClassStatus


@admin.register(LabClass)
class LabClassAdmin(admin.ModelAdmin):
    list_display   = ('name', 'teacher', 'status', 'room_id', 'created_at')
    list_filter    = ('status',)
    search_fields  = ('name', 'teacher__username')
    readonly_fields = ('room_id', 'created_at', 'started_at', 'ended_at')
    actions        = ['start_classes', 'end_classes']

    @admin.action(description='Start selected classes')
    def start_classes(self, request, queryset):
        for cls in queryset.filter(status=ClassStatus.PENDING):
            cls.start()

    @admin.action(description='End selected classes')
    def end_classes(self, request, queryset):
        for cls in queryset.filter(status=ClassStatus.ACTIVE):
            cls.end()
```

---

## Verification

```bash
python manage.py shell -c "
from accounts.models import User
from classes.models import LabClass, ClassStatus
teacher = User.objects.create_user('tteacher2', password='x', is_teacher=True)
cls = LabClass.objects.create(name='Test Class', teacher=teacher)
assert cls.status == ClassStatus.PENDING
assert cls.started_at is None
cls.start()
assert cls.status == ClassStatus.ACTIVE
assert cls.started_at is not None
cls.end()
assert cls.status == ClassStatus.ENDED
assert cls.ended_at is not None
cls.delete(); teacher.delete()
print('LabClass model: OK')
"
```

---

## Postconditions

- `classes.LabClass` model exists with correct schema
- `room_id` is auto-generated UUID, unique, never NULL
- `start()` and `end()` transitions work correctly
- Migration applied cleanly with `swappable_dependency` on User
- Admin shows classes with start/end bulk actions
