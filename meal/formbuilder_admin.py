from django.contrib import admin
from nested_admin import NestedModelAdmin, NestedStackedInline, NestedTabularInline
from .feedback_models import *
from .assessment_models import *
from .admin_site import aether_site


class FeedbackQuestionInline(NestedStackedInline):
    model = FeedbackQuestion
    extra = 0
    sortable_field_name = "order"
    # This layout mimics the Google Form question block
    fieldsets = [
        (None, {
            'fields': [('text', 'question_category'), ('is_likert', 'order')]
        }),
        ('Likert Settings', {
            'classes': ('collapse',),
            'fields': [('min_range', 'max_range'), ('min_label', 'max_label')],
        }),
        ('Calculation Logic', {
            'classes': ('collapse',),
            'fields': [('calc_logic', 'calc_threshold')],
        }),
    ]
    classes = ['collapse']

class FeedbackSectionInline(NestedStackedInline):
    model = FeedbackSection
    extra = 1
    sortable_field_name = "order"
    inlines = [FeedbackQuestionInline]

@admin.register(FeedbackForm, site=aether_site)
class FeedbackFormBuilderAdmin(NestedModelAdmin):
    # Added 'training_space' to list_display so you see the connection immediately
    list_display = ('title', 'training_space', 'is_active', 'copy_link')
    inlines = [FeedbackSectionInline]

    # This makes it easier to select the training space while building
    autocomplete_fields = ['training_space']

    class Media:
        css = {
            'all': ('https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css',)
        }
        # Custom CSS to make sections look like Google Form cards
        js = ('admin/js/vendor/jquery/jquery.js',) # Ensure jQuery is loaded

    def copy_link(self, obj):
    # This matches the 'submit_form_public' URL we created earlier
        url = reverse('submit_form_public', kwargs={
            'form_type': 'feedback' if hasattr(obj, 'sections') else 'assessment',
            'form_id': obj.id
        })
        full_url = f"https://mehditd.pythonanywhere.com{url}"
        return format_html(
            '<input type="text" readonly value="{}" style="width:150px; font-size:10px;"> '
            '<button type="button" onclick="navigator.clipboard.writeText(\'{}\'); alert(\'Copied!\')">Copy</button>',
            full_url, full_url
        )
    copy_link.short_description = "Public URL"

# ----------------------------------------------------------------
# ASSESSMENT BUILDER
# ----------------------------------------------------------------

class AssessmentQuestionInline(NestedStackedInline):
    model = Question
    extra = 0
    sortable_field_name = "order"
    fieldsets = [
        (None, {
            'fields': [('text', 'question_type'), ('total_marks', 'order'), 'linked_outcome']
        }),
        ('Structure & Answers (JSON)', {
            'fields': ['structure', 'answer_config'],
            'description': "Mimics Google Form logic: Define options, rows/cols, and correct keys here."
        }),
    ]

@admin.register(Assessment, site=aether_site)
class AssessmentBuilderAdmin(NestedModelAdmin):
    # Highlight the Training Space link
    list_display = ('title', 'training_space', 'copy_link')
    inlines = [AssessmentQuestionInline]
    autocomplete_fields = ['training_space']

    class Media:
        css = {
            'all': ('https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css',)
        }
        # Custom CSS to make sections look like Google Form cards
        js = ('admin/js/vendor/jquery/jquery.js',) # Ensure jQuery is loaded

    def copy_link(self, obj):
    # This matches the 'submit_form_public' URL we created earlier
        url = reverse('submit_form_public', kwargs={
            'form_type': 'feedback' if hasattr(obj, 'sections') else 'assessment',
            'form_id': obj.id
        })
        full_url = f"https://mehditd.pythonanywhere.com{url}"
        return format_html(
            '<input type="text" readonly value="{}" style="width:150px; font-size:10px;"> '
            '<button type="button" onclick="navigator.clipboard.writeText(\'{}\'); alert(\'Copied!\')">Copy</button>',
            full_url, full_url
        )
    copy_link.short_description = "Public URL"