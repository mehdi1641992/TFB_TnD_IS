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
import uuid


# =====================================================
# TRAINING MODALITY
# =====================================================
class TrainingModality(models.Model):
    """Defines how the training is delivered (e.g., In-Person, Virtual, Hybrid)."""
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name

class TrainingSpaceType(models.Model):
    """Defines the type of session (e.g. TPS, W3, Regroup)."""
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name

# =====================================================
# TRAINING OUTCOMES
# =====================================================
class TrainingSpaceOutcome(models.Model):
    """Specific outcomes (FWBAT) for this Training Space (Sync/Async)."""
    TYPE_CHOICES = [('Sync', 'Sync'), ('Async', 'Async')]

    # Linked to TrainingSpace instead of 'Session'
    training_space = models.ForeignKey('TrainingSpace', on_delete=models.CASCADE, related_name='specific_outcomes')
    outcome_text = models.TextField(null=True, blank=True, help_text="The specific FWBAT statement.")
    outcome_type = models.CharField(max_length=10, null=True, blank=True, choices=TYPE_CHOICES)

    def __str__(self):
        return f"{self.training_space.title} | {self.outcome_type}"

# =====================================================
# BRAC IED Courses
# =====================================================
class BRACCourse(models.Model):
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=50, unique=True, null=True, blank=True) # e.g., LDP101

    def __str__(self):
        return f"{self.code}: {self.name}"

class BRACCourseOutcome(models.Model):
    course = models.ForeignKey(BRACCourse, on_delete=models.CASCADE, related_name='outcomes')
    description = models.TextField()

    def __str__(self):
        return f"{self.course.code} - {self.description[:50]}..."

# =====================================================
# TRAINING SPACES
# =====================================================
class TrainingSpace(models.Model):
    """Model for training spaces or sessions."""
    STATUS = [('Scheduled', 'Scheduled'), ('Completed', 'Completed'), ('Delayed', 'Delayed'), ('Cancelled', 'Cancelled')]

    title = models.CharField(max_length=200)
    session_name = models.CharField(max_length=255, null=True, blank=True)
    date = models.DateField(db_index=True, null=True, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default='Scheduled')
    duration_minutes = models.IntegerField(default=60)
    assigned_year = models.CharField(max_length=2, choices=[('Y1', 'Year 1'), ('Y2', 'Year 2')], null=True, blank=True)
    modality = models.ForeignKey(TrainingModality, on_delete=models.SET_NULL, null=True, blank=True, help_text="e.g., In-Person, Virtual")
    vision_outcomes = models.ManyToManyField('VisionOutcome', related_name='training_spaces', blank=True, help_text="Select the Vision Outcomes covered in this session.")
    # BRAC IED Alignment
    brac_course = models.ForeignKey(BRACCourse, on_delete=models.SET_NULL, null=True, blank=True)
    brac_outcomes = models.ManyToManyField(BRACCourseOutcome, blank=True, related_name='training_spaces')

    # Project Alignment
    aligned_projects = models.ManyToManyField('Project', blank=True, related_name='training_spaces')
    total_marks = models.IntegerField(default=10)

    space_type = models.ForeignKey(TrainingSpaceType, on_delete=models.SET_NULL, null=True)

    # Competency Links

    def get_expected_fellows(self):
        """
        Calculates the cohort start year based on the session date.
        Example (If session date is in 2026):
        - Assigned Y1 -> 2026 - 0 = Cohort 2026
        - Assigned Y2 -> 2026 - 1 = Cohort 2025
        """
        from .models import Fellow
        if not self.date or not self.assigned_year:
            return Fellow.objects.none()

        # We determine the target cohort by looking at the YEAR of the session
        session_year = self.date.year

        # If the space is for Year 1, we want the cohort that started in the session year
        # If the space is for Year 2, we want the cohort that started the year before
        offset = 0 if self.assigned_year == 'Y1' else 1
        target_cohort_start = session_year - offset

        return Fellow.objects.filter(
            cohort__start_year=target_cohort_start,
            status='Active'
        ).order_by('name')

    def __str__(self):
        return f"{self.title} - {self.session_name or ''}"