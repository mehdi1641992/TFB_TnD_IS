from django.contrib import admin
from django.apps import apps
from django.template.response import TemplateResponse
from django.utils import timezone
from django.db.models import Count, Q
from .models import *

class AetherAdminSite(admin.AdminSite):
    site_header = "TFB Training & Design"
    index_title = "Operational Impact Dashboard"
    site_title = "Teach For Bangladesh"

    # 1. ORGANIZE SIDEBAR
    def get_app_list(self, request, app_label=None):
        app_list = super().get_app_list(request)

        # Define categories with specific model order
        ordering = {
            "People": ["Fellow", "Staff", "Facilitator"],
            "Training Spaces": ["TrainingSpace", "Attendance", "Cohort", "TrainingSpaceType", "BRACCourse", "BRACCourseOutcome"],
            "Evaluation & Forms": ["FeedbackForm", "Assessment", "FeedbackSubmission", "FormSession", "Violation"],
            "Curriculum & Vision": ["Vision", "Outcome", "VisionOutcome", "KnowledgeSkillMindset", "BehavioralOutcome"],
            "Geography": ["Region", "Thana", "Grades", "School", "SchoolType"],
            "Security & Access": ["User", "Group"],
        }

        new_app_list = []
        used_models = []

        for category_name, model_names in ordering.items():
            category_models = []

            # Find models for this category
            found_models = []
            for app in app_list:
                for model in app['models']:
                    if model['object_name'] in model_names:
                        found_models.append(model)
                        used_models.append(model['object_name'])

            # Sort the found models to match the order in our 'ordering' list
            found_models.sort(key=lambda x: model_names.index(x['object_name']))

            if found_models:
                new_app_list.append({
                    "name": category_name,
                    "app_label": "meal", # Grouping them under your main app label
                    "models": found_models,
                })

        other_models = []
        for app in app_list:
            for model in app['models']:
                if model['object_name'] not in used_models:
                    other_models.append(model)

        if other_models:
            new_app_list.append({
                "name": "System & Misc",
                "models": other_models,
            })

        return new_app_list

        return new_app_list

    def each_context(self, request):
        """
        This ensures the Sidebar variables (app_list) are sent
        to EVERY page (Add, Edit, List), not just the Dashboard.
        """
        context = super().each_context(request)
        # Force the app_list to load everywhere
        context['app_list'] = self.get_app_list(request)
        return context

    # 2. CALCULATE DASHBOARD STATS
    def index(self, request, extra_context=None):
        now = timezone.now()

        # 1. Actionable Stats
        stats = {
            "total_fellows": Fellow.objects.filter(status='Active').count(),
            "recent_violations": Violation.objects.filter(
                timestamp__gte=now - timezone.timedelta(days=7)
            ).count(),
            "total_staffs": Staff.objects.filter().count(),
            "total_facilitators": Facilitator.objects.filter().count(),

            # Updated logic: Count Assessments where current time is within window
            # OR manual_open is checked
            "active_forms": (
                apps.get_model('meal', 'Assessment').objects.filter(
                    models.Q(manual_open=True) |
                    models.Q(start_time__lte=now, end_time__gte=now)
                ).distinct().count() +

                apps.get_model('meal', 'FeedbackForm').objects.filter(
                    is_active=True # Assuming FeedbackForm has is_active, check choices below
                ).count()
            ),

            "pending_attendance": TrainingSpace.objects.filter(
                date__lte=now.date()
            ).annotate(
                att_count=Count('attendance')
            ).filter(att_count=0).count(),
        }

        context = {
            **self.each_context(request),
            "stats": stats,
            "title": self.index_title,
            "app_list": self.get_app_list(request),
        }
        return TemplateResponse(request, "admin/index.html", context)

# Initialize the site
aether_site = AetherAdminSite(name='aether_admin')