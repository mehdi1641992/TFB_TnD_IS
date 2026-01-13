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
# ATTENDANCE
# =====================================================
class Attendance(models.Model):
    """Model for tracking attendance in training spaces."""
    fellow = models.ForeignKey('meal.Fellow', on_delete=models.CASCADE)
    training_space = models.ForeignKey('meal.TrainingSpace', on_delete=models.CASCADE, null=True, blank=True)
    present = models.BooleanField(default=False)
    exit_ticket_score = models.IntegerField(default=0)
    is_override = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('fellow', 'training_space')
        indexes = [
            models.Index(fields=['training_space']),
            models.Index(fields=['fellow']),
        ]

    def __str__(self):
        return f"{self.fellow.name} - {self.training_space.title}"