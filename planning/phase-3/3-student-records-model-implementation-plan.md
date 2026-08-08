# Student Records Model — Implementation Plan
Phase: 3, Task: 3
Depends on: Task 1 (accounts app and custom User exist)
Blocks: Task 4 (Device model references Student), Task 6 (dashboard shows student count)

---

## Context

Students are NOT Django users. They are never issued a username/password.
Their identity inside LabCast is established by a device PAT (Phase 5).
The Student model is a data record: a name and a school-assigned student ID.
It exists so teachers and admins can see who is using which device.

The relationship is:
```
Student (1) ──── (0..n) Device
```
A student can have multiple devices (own laptop + lab PC). A device belongs
to at most one student (nullable until enrollment is complete in Phase 4).

---

## File

`backend/accounts/models.py` — add `Student` below the `User` class.

---

## Model

```python
class Student(models.Model):
    """
    A school student. Not a Django auth user.
    Identity is tied to devices via PAT (Phase 5).
    """
    name       = models.CharField(max_length=200)
    student_id = models.CharField(
        max_length=50,
        unique=True,
        help_text='School-assigned student identifier (e.g. roll number).',
    )
    notes      = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.student_id})"
```

### Field rationale

| Field | Type | Why |
|---|---|---|
| `name` | CharField(200) | Full name for display |
| `student_id` | CharField(50) unique | School roll/ID — the real identifier |
| `notes` | TextField blank | Admin notes (section, batch, etc.) |
| `created_at` | DateTimeField auto | Audit trail |

No `email`, no `phone` — YAGNI. Add when there is a real use case.
No `user` FK — students do not log in.

---

## Migration

No separate `makemigrations` call needed if Student is added to `accounts/models.py`
before `0001_initial` runs (Tasks 1 and 3 can be migrated together). If Task 1
has already migrated, run:
```bash
python manage.py makemigrations accounts   # produces 0002_student
python manage.py migrate
```

---

## Admin registration

In `accounts/admin.py`, add below the User admin:
```python
@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display  = ('name', 'student_id', 'created_at')
    search_fields = ('name', 'student_id')
    readonly_fields = ('created_at',)
```

---

## Verification

```bash
python manage.py shell -c "
from accounts.models import Student
s = Student.objects.create(name='Test Student', student_id='S001')
assert str(s) == 'Test Student (S001)'
assert Student.objects.filter(student_id='S001').count() == 1
s.delete()
print('Student model: OK')
"
```

Also verify uniqueness constraint:
```bash
python manage.py shell -c "
from django.db import IntegrityError
from accounts.models import Student
Student.objects.create(name='A', student_id='DUP01')
try:
    Student.objects.create(name='B', student_id='DUP01')
    print('FAIL — duplicate allowed')
except IntegrityError:
    print('Uniqueness constraint: OK')
finally:
    Student.objects.filter(student_id='DUP01').delete()
"
```

---

## Postconditions

- `accounts.Student` model exists with correct schema
- Migration applied cleanly
- Visible and editable in Django admin
- `student_id` uniqueness is enforced at DB level
