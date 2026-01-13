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

# VISION
class Vision(models.Model):
    """Model for vision statements."""
    name = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)
    is_public = models.BooleanField(default=False, help_text="Show on landing page?")

    def __str__(self):
        return self.name

class VisionCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        # This fixes the display in the Admin sidebar and headers
        verbose_name = "Vision Category"
        verbose_name_plural = "Vision Categories"

    def __str__(self): return self.name

class VisionStatement(models.Model):
    category = models.ForeignKey(VisionCategory, on_delete=models.CASCADE)
    code = models.CharField(max_length=20, unique=True, null=True, blank=True) # e.g., Y1.S1
    description = models.TextField()
    parent_statements = models.ManyToManyField('self', blank=True, symmetrical=False)

    def __str__(self): return f"{self.code}: {self.description[:50]}"


class Proficiency(models.TextChoices):
    BEGINNER = 'Beginner', 'Beginner'
    PROFICIENT = 'Proficient', 'Proficient'
    ADVANCED = 'Advanced', 'Advanced'

class VisionOutcome(models.Model):
    """
    Specific outcomes linked to Vision Statements.
    Imported separately and linked via code.
    """
    # 1. The ID (e.g., V-GM-01) - Key for updating
    outcome_id = models.CharField(max_length=50, unique=True, help_text="Unique ID like V-GM-01")

    # 2. The Content
    outcome_text = models.TextField(null=True, blank=True)

    # 3. THE LINK: Many-to-Many to Vision Statements
    # We use M2M so one outcome can support multiple vision statements if needed
    vision_statements = models.ManyToManyField(
        'VisionStatement',
        related_name='outcomes',
        blank=True
    )

    def __str__(self):
        return f"[{self.outcome_id}] {self.outcome_text[:50]}"