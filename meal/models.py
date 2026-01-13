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
from .feedback_models import *
from .formprocessor_models import *
from .vision_models import *
from .assessment_models import *
from .attendance_models import *
from .fellows_models import *
from .trainingspace_models import *
import uuid

# =====================================================
# SYSTEM CONFIG
# =====================================================
class CockpitConfig(models.Model):
    """Model for system-wide configuration settings."""
    site_title = models.CharField(max_length=100, default="Training & Design Cockpit")
    logo = models.ImageField(upload_to='system/', blank=True, null=True)
    primary_color = models.CharField(max_length=7, default="#005B3F")
    secondary_color = models.CharField(max_length=7, default="#D65641")
    sidebar_bg_color = models.CharField(max_length=7, default="#003223")
    sidebar_text_color = models.CharField(max_length=7, default="#FFFFFF")
    bg_color = models.CharField(max_length=7, default="#F3F4F6")

    def save(self, *args, **kwargs):
        if self.logo:
            self.logo.file = compress_image(self.logo, size=(400, 400))
        super().save(*args, **kwargs)

    class Meta:
        verbose_name_plural = "Cockpit Settings"

# =====================================================
# LOOKUP TABLES
# =====================================================


class RegionalAllocation(models.Model):
    """
    Links a TrainingSpace to a specific Region and assigns Facilitators
    specifically for that region within that session.
    """
    training_space = models.ForeignKey('meal.TrainingSpace', on_delete=models.CASCADE, related_name='allocations')
    region = models.ForeignKey('meal.Region', on_delete=models.CASCADE)

    # You can assign multiple facilitators to this specific region for this session
    facilitators = models.ManyToManyField('meal.Staff', blank=True, related_name="regional_sessions")

    # If you also use external facilitators
    external_facilitators = models.ManyToManyField('meal.Facilitator', blank=True, related_name="regional_sessions")

    class Meta:
        unique_together = ('training_space', 'region')

    def __str__(self):
        return f"{self.training_space.title} - {self.region.name}"


# =====================================================
# EXTERNAL GUESTS / FACILITATORS
# =====================================================
class Facilitator(models.Model):
    """Model for external facilitators or guests."""
    photo = models.ImageField(upload_to='facilitators/', blank=True, null=True)
    name = models.CharField(max_length=100)
    organization = models.CharField(max_length=200, blank=True, help_text="e.g., UNICEF, Govt, Independent")
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    bio = models.TextField(blank=True, help_text="Short background of the external facilitator")

    def save(self, *args, **kwargs):
        if self.photo:
            self.photo.file = compress_image(self.photo)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.organization if self.organization else 'External'})"


# =====================================================
# COMPETENCIES (KSMs & BEHAVIORS)
# =====================================================

class KnowledgeSkillMindset(models.Model):
    """Model for knowledge, skills, and mindsets."""
    TYPES = [('Knowledge', 'Knowledge'), ('Skill', 'Skill'), ('Mindset', 'Mindset')]
    training_space = models.ForeignKey('TrainingSpace', on_delete=models.CASCADE, related_name='ksm_items', null=True, blank=True)
    ksm_type = models.CharField(max_length=20, choices=TYPES)
    description = models.CharField(max_length=500)

    def __str__(self):
        return f"[{self.ksm_type}] {self.description[:50]}"

class BehavioralOutcome(models.Model):
    training_space = models.ForeignKey('TrainingSpace', on_delete=models.CASCADE, related_name='behaviors', null=True, blank=True)
    statement = models.TextField(null=True, blank=True)

    def __str__(self):
        # Shows the first 50 characters of the statement in the admin dropdowns
        return self.statement[:50] if self.statement else "Untitled Behavior"


class FellowBehavioralTracking(models.Model):
    """Tracks Yes/No for each behavior for a Fellow"""
    fellow = models.ForeignKey('Fellow', on_delete=models.CASCADE, related_name='behavioral_records')
    behavior = models.ForeignKey(BehavioralOutcome, on_delete=models.CASCADE)

    # Who evaluated this? (Links to Django User or Staff)
    evaluator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)

    achieved = models.BooleanField(default=False, verbose_name="Yes/No")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('fellow', 'behavior')

