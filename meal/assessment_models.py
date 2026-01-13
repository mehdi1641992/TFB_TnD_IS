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

# ASSMENT
class Assessment(models.Model):
    training_space = models.ForeignKey('TrainingSpace', on_delete=models.CASCADE, related_name='assessments')
    title = models.CharField(max_length=255, null=True, blank=True)
    time_limit_minutes = models.IntegerField(default=30, help_text="0 for no limit")
    release_grades = models.BooleanField(default=False, help_text="If True, Fellows can see their detailed scores.")
    created_at = models.DateTimeField(auto_now_add=True)
    start_time = models.DateTimeField(null=True, blank=True, help_text="Server Time (UTC). Form opens after this.")
    end_time = models.DateTimeField(null=True, blank=True, help_text="Server Time (UTC). Form closes after this.")
    manual_open = models.BooleanField(default=False, help_text="Override scheduling and force open.")

    def __str__(self):
        return f"{self.title} - {self.training_space}"

class Question(models.Model):
    QUESTION_TYPES = [
        ('MCQ', 'Multiple Choice'),
        ('CHECKBOX', 'Checkbox'),
        ('GRID_RADIO', 'Multiple Choice Grid'),
        ('GRID_CHECK', 'Checkbox Grid'),
        ('SHORT_TEXT', 'Short Paragraph'),
        ('LONG_TEXT', 'Long Paragraph'),
    ]

    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name='questions', null=True, blank=True)
    text = models.TextField(help_text="The question text or grid title.")
    question_type = models.CharField(max_length=20, choices=QUESTION_TYPES)
    linked_outcome = models.ForeignKey('meal.VisionOutcome', on_delete=models.SET_NULL, null=True, blank=True)

    # Store options/rows/cols structure
    # Example MCQ: {"options": ["A", "B", "C"]}
    # Example Grid: {"rows": ["Row1", "Row2"], "cols": ["Col1", "Col2"]}
    structure = models.JSONField(default=dict, blank=True)

    # Store correct answer keys and marks per option
    # Example Checkbox: {"answers": {"Option A": 1, "Option B": 1}} (2 marks total)
    # Example Grid: {"Row1": {"Col1": 1}, "Row2": {"Col2": 1}}
    answer_config = models.JSONField(default=dict, blank=True, help_text="JSON definitions for correct answers and marks.")

    total_marks = models.FloatField(default=1.0)
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"{self.get_question_type_display()}: {self.text[:50]}"

# --- Submission Models ---

class Submission(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE)
    fellow = models.ForeignKey('Fellow', on_delete=models.CASCADE)
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    total_score = models.FloatField(default=0.0)
    max_possible_score = models.FloatField(default=0.0)

    # For filtering in dashboard
    region_snapshot = models.CharField(max_length=100, blank=True) # Capture region at time of submission

    def __str__(self):
        return f"{self.fellow.name} - {self.assessment.title}"

class Response(models.Model):
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name='responses')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)

    # Store what they selected.
    # MCQ: "Option A"
    # Checkbox: ["Option A", "Option B"]
    # Grid: {"Row1": "Col1", "Row2": "Col2"}
    answer_data = models.JSONField()

    marks_obtained = models.FloatField(default=0.0)
    is_correct = models.BooleanField(default=False) # For quick reporting (Behavioral: Yes/No)

    def __str__(self):
        return f"Response to {self.question.id}"