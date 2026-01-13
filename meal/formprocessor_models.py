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
# FORM EXECUTION / ANTI-CHEAT
# =====================================================
class FormSession(models.Model):
    """Tracks a Fellow's progress through either an Assessment or a Feedback Form."""
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, null=True)
    fellow = models.ForeignKey('meal.Fellow', on_delete=models.CASCADE)

    # Use 'meal.ModelName' to safely refer to models in other files
    assessment = models.ForeignKey('meal.Assessment', on_delete=models.CASCADE, null=True, blank=True)
    feedback_form = models.ForeignKey('meal.FeedbackForm', on_delete=models.CASCADE, null=True, blank=True)
    training_space = models.ForeignKey('meal.TrainingSpace', on_delete=models.SET_NULL, null=True, blank=True)

    started_at = models.DateTimeField(auto_now_add=True)
    last_saved_at = models.DateTimeField(auto_now=True)
    is_submitted = models.BooleanField(default=False)

    # Anti-cheat data
    device_fingerprint = models.CharField(max_length=255, blank=True)
    violation_count = models.IntegerField(default=0)

    class Meta:
        # NOTE: This prevents a fellow from taking the SAME form twice.
        # If you want them to retake forms (e.g. Daily Feedback), remove this.
        unique_together = [('fellow', 'assessment'), ('fellow', 'feedback_form')]

    def __str__(self):
        target = self.assessment.title if self.assessment else self.feedback_form.title
        return f"Code: {self.get_form_code()} - {target}"

    def get_form_code(self):
        """The 'Form Code' is the ID of the form/assessment."""
        if self.assessment:
            return f"A-{self.assessment.id}"
        if self.feedback_form:
            return f"F-{self.feedback_form.id}"
        return "N/A"

class FormAnswer(models.Model):
    """Stores the actual response data."""
    session = models.ForeignKey(FormSession, on_delete=models.CASCADE, related_name="answers")

    assessment_question = models.ForeignKey('meal.Question', on_delete=models.CASCADE, null=True, blank=True)
    feedback_question = models.ForeignKey('meal.FeedbackQuestion', on_delete=models.CASCADE, null=True, blank=True)

    # The actual text (e.g., "Strongly Agree", "A", or "My reflection is...")
    answer = models.TextField(blank=True)

    # CRITICAL ADDITION: Numeric value for Dashboard Calculations
    # For Feedback: 1-4 Likert Scale
    # For Assessment: Points earned for this specific answer
    score_value = models.FloatField(default=0.0, null=True, blank=True)

    def __str__(self):
        return f"Answer for Session {self.session.id}"

# ANTICHEAT & VIOLATION

class AntiCheatSession(models.Model):
    """Model for anti-cheat monitoring in form sessions."""
    session = models.OneToOneField(FormSession, on_delete=models.CASCADE)
    device_fingerprint = models.CharField(max_length=255)
    violation_count = models.IntegerField(default=0)
    bypass_until = models.DateTimeField(null=True, blank=True)

    def is_bypassed(self):
        return self.bypass_until and self.bypass_until > timezone.now()

class Violation(models.Model):
    """Model for recording violations during form sessions."""
    session = models.ForeignKey(FormSession, on_delete=models.CASCADE)
    violation_type = models.CharField(max_length=100, default="Tab Switch / Window Blur")
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['timestamp']),
        ]
