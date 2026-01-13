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

class FeedbackForm(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    training_space = models.OneToOneField('meal.TrainingSpace', on_delete=models.SET_NULL, null=True, blank=True, related_name='feedback_form')
    is_active = models.BooleanField(default=True)
    is_anonymous = models.BooleanField(default=True, help_text="If checked, Fellow names/emails are NOT stored.")
    created_at = models.DateTimeField(auto_now_add=True)
    start_time = models.DateTimeField(null=True, blank=True)
    end_time = models.DateTimeField(null=True, blank=True)
    manual_open = models.BooleanField(default=False)

    def __str__(self):
        return self.title

class FeedbackSection(models.Model):
    SECTION_TYPES = [
        ('OPENING', 'Opening (Facilitator Rating)'),
        ('SESSION', 'Session Specific'),
        ('CLOSING', 'Closing / Overall'),
    ]
    form = models.ForeignKey(FeedbackForm, related_name='sections', on_delete=models.CASCADE)
    title = models.CharField(max_length=255, help_text="e.g., 'Session 1: Classroom Mgmt'")
    section_type = models.CharField(max_length=20, choices=SECTION_TYPES, default='SESSION')
    facilitator_name = models.CharField(max_length=100, blank=True, help_text="For Opening sections")
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order']

class FeedbackQuestion(models.Model):
    LOGIC_CHOICES = [
        ('GT', 'Greater Than (>)'),
        ('GTE', 'Greater/Equal (>=)'),
        ('LT', 'Less Than (<)'),
        ('LTE', 'Less/Equal (<=)'),
        ('BOOL', 'True/False (Boolean)'),
    ]

    section = models.ForeignKey(FeedbackSection, related_name='questions', on_delete=models.CASCADE)
    text = models.TextField()
    question_category = models.CharField(max_length=50, choices=[
        ('OUTCOME', 'Outcome Achievement'),
        ('EFFECTIVITY', 'Training Effectivity'),
        ('QUALITATIVE', 'Qualitative/Text'),
        ('SATISFACTION', 'Satisfaction (Opening)'),
        ('OTHER', 'Other')
    ], default='OTHER')

    # Likert Configuration
    is_likert = models.BooleanField(default=True)
    min_range = models.IntegerField(default=1)
    max_range = models.IntegerField(default=4)
    min_label = models.CharField(max_length=50, default="Strongly Disagree")
    max_label = models.CharField(max_length=50, default="Strongly Agree")

    # Calculation Logic (e.g., Count if > 2)
    calc_logic = models.CharField(max_length=10, choices=LOGIC_CHOICES, default='GT')
    calc_threshold = models.FloatField(default=2.0, help_text="Threshold for percentage calculation")

    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order']

class FeedbackSubmission(models.Model):
    form = models.ForeignKey(FeedbackForm, on_delete=models.CASCADE)
    # Demographic Snapshot (Stored even if anonymous)
    region_snapshot = models.CharField(max_length=100, blank=True)
    coach_snapshot = models.CharField(max_length=100, blank=True)
    grade_snapshot = models.CharField(max_length=50, blank=True)

    # Tracking (If NOT anonymous, we link fellow. If anonymous, this is NULL)
    fellow = models.ForeignKey('Fellow', on_delete=models.SET_NULL, null=True, blank=True)

    device_fingerprint = models.CharField(max_length=64)
    submitted_at = models.DateTimeField(auto_now_add=True)

class FeedbackResponse(models.Model):
    submission = models.ForeignKey(FeedbackSubmission, related_name='responses', on_delete=models.CASCADE)
    question = models.ForeignKey(FeedbackQuestion, on_delete=models.CASCADE)
    score_value = models.FloatField(null=True, blank=True) # For Likert
    text_value = models.TextField(blank=True) # For Qualitative

# --- TRACKING LOG (Separates Identity from Data) ---
class FeedbackCompletionLog(models.Model):
    """
    Purely checks 'Did Fellow X do Form Y?'.
    Does NOT link to the actual answers to preserve anonymity.
    """
    fellow = models.ForeignKey('Fellow', on_delete=models.CASCADE)
    form = models.ForeignKey(FeedbackForm, on_delete=models.CASCADE)
    completed_at = models.DateTimeField(auto_now_add=True)


