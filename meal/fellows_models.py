from django.db import models
from django.db.models import JSONField
from django.contrib.auth.models import User
from django.utils import timezone
from PIL import Image
from io import BytesIO
from django.core.files.base import ContentFile
from django.utils.functional import cached_property
from django.utils.html import format_html
from django.urls import reverse
from django.db.models import Sum
from django.core.validators import MinValueValidator, MaxValueValidator
from django.apps import apps
import uuid

# -------------------------
# IMAGE UTILITY
# -------------------------
def compress_image(image, size=(200, 200)):
    """Compresses the given image to JPEG format with thumbnail resizing."""
    if not image:
        return None
    im = Image.open(image)
    if im.mode in ('RGBA', 'P'):
        im = im.convert('RGB')
    im.thumbnail(size)
    buffer = BytesIO()
    im.save(buffer, format='JPEG', quality=85)
    return ContentFile(buffer.getvalue())

# --------------------------
# GEOGRAPHY
# --------------------------
class Region(models.Model):
    """Model for geographic regions."""
    name = models.CharField(max_length=100)
    call_sign = models.CharField(max_length=50, unique=True, null=True, blank=True)

    def __str__(self):
        return self.call_sign or self.name  # Displays call_sign if available, else name

class Thana(models.Model):
    """Model for sub-regions (thanas) within regions."""
    name = models.CharField(max_length=100)
    region = models.ForeignKey(Region, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.name}, {self.region}"


class Designation(models.Model):
    """Model for staff designations."""
    title = models.CharField(max_length=100, unique=True)
    is_coach_role = models.BooleanField(default=False)

    def __str__(self):
        return self.title

class Grade(models.Model):
    """Model for school grades."""
    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name

class SchoolType(models.Model):
    """Model for types of schools."""
    name = models.CharField(max_length=100)
    call_sign = models.CharField(max_length=50, unique=True, null=True, blank=True)

    def __str__(self):
        return self.call_sign if self.call_sign else self.name


# =====================================================
# SCHOOLS & PEOPLE
# =====================================================
class School(models.Model):
    """Model for schools with location and contact details."""
    name = models.CharField(max_length=200)
    htname = models.CharField(max_length=100, null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    phone = models.CharField(max_length=20, unique=True, null=True, blank=True)
    thana = models.ForeignKey(Thana, on_delete=models.SET_NULL, null=True, blank=True)
    school_type = models.ForeignKey(SchoolType, on_delete=models.SET_NULL, null=True, blank=True)
    eiin_number = models.CharField(max_length=20, blank=True, null=True)
    location_link = models.URLField(max_length=500, blank=True, null=True, help_text="Paste Google Maps Link here")

    def __str__(self):
        return self.name

class Staff(models.Model):
    """Model for internal staff members."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True)
    # Add this field:
    role = models.CharField(max_length=50, choices=[('Admin', 'Admin'), ('Manager', 'Manager')], default='Admin')
    photo = models.ImageField(upload_to='staff/', blank=True, null=True)
    name = models.CharField(max_length=100, blank=True, null=True, help_text="e.g., John Doe")
    alias = models.CharField(max_length=100, blank=True, null=True, help_text="e.g., John")
    call_sign = models.CharField(max_length=100, blank=True, null=True, help_text="e.g., JD")
    email = models.EmailField(unique=True, blank=True, null=True, help_text="e.g., demo@teachforbangladesh.org")
    phone = models.CharField(max_length=20, blank=True, null=True)
    region = models.ForeignKey(Region, on_delete=models.SET_NULL, null=True, blank=True)
    designation = models.ForeignKey(Designation, on_delete=models.SET_NULL, null=True, blank=True)
    can_view_national_summary = models.BooleanField(default=False)
    reports_to = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name="team_members")

    def save(self, *args, **kwargs):
        if self.photo:
            self.photo.file = compress_image(self.photo)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.call_sign or self.name

# =====================================================
# GRADE
# =====================================================

class FellowGrade(models.Model):
    """Stores specific grade data for each Fellow."""
    SUBJECT_CHOICES = [('STEM', 'STEM'), ('LIT', 'Literature'), ('NA', 'N/A')]

    fellow = models.ForeignKey('Fellow', on_delete=models.CASCADE, related_name='grades')
    grade_name = models.CharField(max_length=50, help_text="e.g., Grade 3, Grade 9")
    section = models.CharField(max_length=50, blank=True, null=True, help_text="e.g., Section A, Jamuna")
    student_count = models.PositiveIntegerField(default=0)
    dashboard_url = models.URLField(max_length=500, blank=True, null=True)
    subject = models.CharField(max_length=10, choices=SUBJECT_CHOICES, default='NA')

    def __str__(self):
        section_str = f" ({self.section})" if self.section else ""
        return f"{self.fellow.name} - {self.grade_name}{section_str}"

# -------------------------------------------
# CLASSROOM (Replaces 'grades' M2M)
# -------------------------------------------
class Classroom(models.Model):
    """Model for classrooms assigned to fellows."""
    fellow = models.ForeignKey('Fellow', on_delete=models.CASCADE, related_name='classrooms')
    grade = models.ForeignKey(Grade, on_delete=models.CASCADE)
    student_count = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('fellow', 'grade')  # Prevents duplicate grades per fellow

    def __str__(self):
        return f"{self.grade}: {self.student_count}"

# -------------------------------------------
# PROJECTS
# -------------------------------------------
class Project(models.Model):
    """Model for projects with point of contact."""
    name = models.CharField(max_length=200)
    call_sign = models.CharField(max_length=50, unique=True, null=True, blank=True)
    point_of_contact = models.ForeignKey('Staff', on_delete=models.SET_NULL, null=True, related_name='managed_projects')
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} ({self.call_sign})"

# -------------------------------------------
# COHORT
# -------------------------------------------
class Cohort(models.Model):
    """Model representing a TFB Fellowship Cohort (e.g., 2024, 2025)."""
    name = models.CharField(max_length=100, unique=True)
    start_year = models.PositiveIntegerField()

    def __str__(self):
        return self.name

    @property
    def current_status(self):
        """Calculates if they are Y1, Y2, or Alumni based on current date."""
        from django.utils import timezone
        current_year = timezone.now().year
        diff = current_year - self.start_year
        if diff == 0: return "Year 1"
        elif diff == 1: return "Year 2"
        else: return "Alumni"

# --------------------------
# FELLOW
# --------------------------
class Fellow(models.Model):
    """Model for fellows (participants/teachers)."""
    GENDER_CHOICES = [('M', 'Male'), ('F', 'Female'), ('O', 'Other')]
    LEVEL_CHOICES = [('PRIMARY', 'Primary'), ('SECONDARY', 'Secondary')]
    STATUS_CHOICES = [('Active', 'Active'), ('Dropout', 'Dropout'), ('Alumni', 'Alumni')]

    # -- Identity --
    user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True)
    photo = models.ImageField(upload_to='staff/', blank=True, null=True)
    fellow_id = models.CharField(max_length=20, unique=True, null=True, blank=True)
    name = models.CharField(max_length=100)
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, default='M')
    cohort = models.ForeignKey('Cohort', on_delete=models.CASCADE, related_name='fellows')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active')

    # -- Location & Teaching --
    # Note: 'region' is derived from School -> Thana -> Region
    school = models.ForeignKey(School, on_delete=models.SET_NULL, null=True, blank=True)
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default='SECONDARY')

    # -- Projects --
    projects = models.ManyToManyField(Project, blank=True, related_name='fellows')

    # -- Fellow Dashboard --
    dashboard_url = models.URLField(max_length=500, blank=True, null=True, help_text="Paste the link to the Fellow dashboard here.")

    # -- Contact --
    email = models.EmailField(unique=True, null=True, blank=True, help_text="e.g., demo@teachforbangladesh.org")
    phone = models.CharField(max_length=20, unique=True, null=True, blank=True)

    # -- Coaching --
    coach = models.ForeignKey('Staff', on_delete=models.SET_NULL, null=True, blank=True, related_name="fellows", verbose_name="Current Coach")
    previous_coach = models.ForeignKey('Staff', on_delete=models.SET_NULL, null=True, blank=True, related_name='prev_fellows')
    boy_coach = models.ForeignKey('Staff', on_delete=models.SET_NULL, null=True, blank=True, related_name='boy_fellows', verbose_name="BoY Coach")
    moy_coach = models.ForeignKey('Staff', on_delete=models.SET_NULL, null=True, blank=True, related_name='moy_fellows', verbose_name="MoY Coach")
    eoy_coach = models.ForeignKey('Staff', on_delete=models.SET_NULL, null=True, blank=True, related_name='eoy_fellows', verbose_name="EoY Coach")

    @property
    def current_year_status(self):
        """Returns 'Y1' or 'Y2' based on the Cohort's status for training filters."""
        status = self.cohort.current_status # Calls your Cohort.current_status method
        if status == "Year 1": return "Y1"
        if status == "Year 2": return "Y2"
        return "ALUM"

    def save(self, *args, **kwargs):
        if self.photo:
            self.photo.file = compress_image(self.photo)  # Compress photo if present
        super().save(*args, **kwargs)

    def __str__(self):
        fid = self.fellow_id if self.fellow_id else "No ID"
        return f"{self.name} ({fid})"

    # -- Helpers for Admin View --
    def get_total_students(self):
        """Calculates total students across all grades assigned to this fellow."""
        total = self.grades.aggregate(Sum('student_count'))['student_count__sum']
        return total if total else 0
    get_total_students.short_description = "Total Students"

    @cached_property
    def attendance_pct(self):
        """Calculates attendance percentage for the fellow."""
        Attendance = apps.get_model('meal', 'Attendance')
        total = Attendance.objects.filter(fellow=self).count()
        present = Attendance.objects.filter(fellow=self, present=True).count()
        return (present / total * 100) if total else 0