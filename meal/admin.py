from django.contrib import admin
from django.contrib.auth.models import User, Group
from django.contrib.auth.admin import UserAdmin, GroupAdmin
from django.utils.html import format_html
from django.urls import reverse
from django.utils.safestring import mark_safe
from django import forms
from django.db import models
from django.contrib.admin import ModelAdmin, TabularInline, StackedInline
from import_export.admin import ImportExportModelAdmin
from import_export import resources, fields
from import_export.widgets import ForeignKeyWidget, ManyToManyWidget
from adminsortable2.admin import SortableAdminBase, SortableInlineAdminMixin, SortableAdminMixin
from nested_admin import NestedModelAdmin, NestedStackedInline, NestedTabularInline
from .admin_site import aether_site
from .models import *
from .feedback_models import *
from .formprocessor_models import *
from .vision_models import *
from .assessment_models import *
from .attendance_models import *
from .fellows_models import *
from .trainingspace_models import *
from . import formbuilder_admin
import uuid

# =====================================================
# GLOBAL SETTING
# =====================================================
# 1. MAKE SURE THE MIXIN IS DEFINED BEFORE THE ADMIN CLASS
class GlobalActionsMixin:
    @admin.display(description='Actions')
    def row_actions(self, obj):
        edit_url = reverse(f'admin:{obj._meta.app_label}_{obj._meta.model_name}_change', args=[obj.pk])
        delete_url = reverse(f'admin:{obj._meta.app_label}_{obj._meta.model_name}_delete', args=[obj.pk])
        return mark_safe(f'''
            <div class="flex items-center gap-1">
                <a href="{edit_url}" class="w-8 h-8 flex items-center justify-center text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors">
                    <i class="ph-bold ph-pencil-simple"></i>
                </a>
                <a href="{delete_url}" class="w-8 h-8 flex items-center justify-center text-red-600 hover:bg-red-50 rounded-lg transition-colors">
                    <i class="ph-bold ph-trash"></i>
                </a>
            </div>
        ''')

# =====================================================
# STANDARD INLINES
# =====================================================

class AttendanceInline(TabularInline):
    """Inline for displaying attendance records."""
    model = Attendance
    extra = 0
    autocomplete_fields = ['fellow']
    tab = True

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related('fellow', 'training_space')

class ClassroomInline(TabularInline):
    """Inline for assigning grades and student counts to fellows."""
    model = Classroom
    extra = 1
    verbose_name = "Grade Assignment"
    verbose_name_plural = "Grades & Student Counts"

class KSMInline(admin.TabularInline):
    model = KnowledgeSkillMindset
    extra = 3 # Shows 3 empty rows by default for K, S, and M

class BehavioralOutcomeInline(admin.TabularInline):
    model = BehavioralOutcome
    extra = 1

class FellowGradeInline(admin.TabularInline):
    model = FellowGrade
    extra = 1 # Shows one empty row by default
# =====================================================
# IMPORT/EXPORT RESOURCES
# =====================================================

class RegionResource(resources.ModelResource):
    class Meta:
        model = Region
        import_id_fields = ('call_sign',)
        fields = ('id', 'name', 'call_sign')

class ThanaResource(resources.ModelResource):
    """Resource for importing/exporting Thana data using Region Call Sign."""
    region = fields.Field(
        column_name='region',      # Header in your CSV file
        attribute='region',        # Field name in Thana model
        widget=ForeignKeyWidget(Region, 'call_sign') # <--- Looks up Region by 'call_sign'
    )

    class Meta:
        model = Thana
        fields = ('id', 'name', 'region') # Columns to import/export
        import_id_fields = ('id',)

class DesignationResource(resources.ModelResource):
    """Resource for importing/exporting Designation data by Name."""

    class Meta:
        model = Designation
        # We only care about the name during import
        fields = ('title',)
        # This tells Django to use 'title' to check if it already exists
        # instead of looking for a numeric ID
        import_id_fields = ('title',)

class ThanaResource(resources.ModelResource):
    """Resource for importing/exporting Thana data using Region Call Sign."""
    region = fields.Field(
        column_name='region',      # Header in your CSV file
        attribute='region',        # Field name in Thana model
        widget=ForeignKeyWidget(Region, 'call_sign') # <--- Looks up Region by 'call_sign'
    )

    class Meta:
        model = Thana
        fields = ('id', 'name', 'region') # Columns to import/export
        import_id_fields = ('id',)

class SchoolResource(resources.ModelResource):
    """Resource for importing/exporting School data."""
    thana = fields.Field(
        column_name='thana',
        attribute='thana',
        widget=ForeignKeyWidget(Thana, 'name')
    )
    # NEW: Add Region column (Read-only lookup via Thana)
    region = fields.Field(
        column_name='region',
        attribute='thana__region',
        widget=ForeignKeyWidget(Region, 'call_sign'),
        readonly=True
    )

    school_type = fields.Field(
        column_name='school_type', # The header in your CSV
        attribute='school_type',    # The field name in your School model
        widget=ForeignKeyWidget(SchoolType, 'call_sign') # Match against 'name' instead of 'id'
    )

    class Meta:
        model = School
        # Added 'region' to the fields list so it appears in your Excel/CSV
        fields = ('id', 'name', 'school_type', 'region', 'thana', 'location_link', 'eiin_number', 'htname', 'phone', 'email')
        import_id_fields = ('name',)

    def before_import_row(self, row, **kwargs):
        """
        Fixes the Unique Constraint error for empty phone/email fields.
        """
        # 1. Handle Phone
        if 'phone' in row:
            # If the cell is empty or just whitespace, set it to None (Database NULL)
            if not row['phone'] or str(row['phone']).strip() == "":
                row['phone'] = None

        # 2. Handle Email (since it is also unique in your model)
        if 'email' in row:
            if not row['email'] or str(row['email']).strip() == "":
                row['email'] = None

class GradeResource(resources.ModelResource):
    """Resource for importing/exporting Grade data."""
    class Meta:
        model = Grade
        import_id_fields = ('name',)
        fields = ('id', 'name')

@admin.register(VisionCategory, site=aether_site)
class VisionCategoryAdmin(ImportExportModelAdmin):
    """Admin for vision categories."""
    search_fields = ['name']

class TrainingSpaceResource(resources.ModelResource):
    # This widget converts the text "Session" into the correct ID
    space_type = fields.Field(
        column_name='space_type',
        attribute='space_type',
        widget=ForeignKeyWidget(TrainingSpaceType, 'name')
    )

    # This widget converts "Virtual" into the correct ID
    modality = fields.Field(
        column_name='modality',
        attribute='modality',
        widget=ForeignKeyWidget(TrainingModality, 'name')
    )

    class Meta:
        model = TrainingSpace
        import_id_fields = ('session_name',)
        # Make sure these match your CSV headers exactly
        fields = ('id', 'title', 'session_name', 'date', 'facilitator', 'space_type', 'modality')

class RegionalAllocationInline(admin.TabularInline):
    model = RegionalAllocation
    extra = 1
    # This allows you to select Region and Facilitators right inside TrainingSpace
    filter_horizontal = ('facilitators', 'external_facilitators')

    # 1. Ensure the Region dropdown is populated
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "region":
            # This ensures we are hitting the actual Region table
            from .fellows_models import Region
            kwargs["queryset"] = Region.objects.all().order_by('name')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "facilitators":
            from .fellows_models import Staff
            kwargs["queryset"] = Staff.objects.all().order_by('name')
        if db_field.name == "external_facilitators":
            # Note: Ensure Facilitator model name is correct (might be in vision_models or fellows_models)
            from .models import Facilitator
            kwargs["queryset"] = Facilitator.objects.all().order_by('name')
        return super().formfield_for_manytomany(db_field, request, **kwargs)

class ProjectResource(resources.ModelResource):
    """Resource for importing/exporting Project data."""
    point_of_contact = fields.Field(
        column_name='point_of_contact',
        attribute='point_of_contact',
        widget=ForeignKeyWidget(Staff, 'full_name')  # Ensure Staff model has 'full_name'
    )
    class Meta:
        model = Project
        import_id_fields = ('call_sign',)
        fields = ('id', 'name', 'call_sign', 'point_of_contact', 'start_date', 'end_date')

class StaffResource(resources.ModelResource):
    """Resource for importing/exporting Staff data."""
    region = fields.Field(
        column_name='region',
        attribute='region',
        widget=ForeignKeyWidget(Region, field='call_sign')
    )
    reports_to = fields.Field(
        column_name='reports_to',
        attribute='reports_to',
        widget=ForeignKeyWidget(Staff, field='call_sign')
    )
    designation = fields.Field(
        column_name='designation',
        attribute='designation',
        widget=ForeignKeyWidget(Designation, 'title')
    )

    def before_import_row(self, row, **kwargs):
        """
        Cleans data and handles empty cells safely to avoid 'NoneType' errors.
        """
        email = row.get('email')
        if email:
            row['email'] = str(email).strip().lower()
        call_sign = row.get('call_sign')
        if call_sign:
            row['call_sign'] = str(call_sign).strip().upper()

    def get_or_init_instance(self, instance_loader, row):
        """
        Lookup by email to overwrite existing data.
        """
        email = row.get('email', '').strip().lower()
        if email:
            instance = self._meta.model.objects.filter(email=email).first()
            if instance:
                return instance, False
        return super().get_or_init_instance(instance_loader, row)

    def get_instance(self, instance_loader, row):
        email = row.get('email')
        if email:
            try:
                return self._meta.model.objects.get(email=email)
            except self._meta.model.DoesNotExist:
                return None
        return None

    class Meta:
        model = Staff
        fields = ('email', 'name', 'alias', 'call_sign', 'phone', 'region', 'designation', 'can_view_national_summary', 'reports_to')
        import_id_fields = ('email',)
        skip_unchanged = False
        report_skipped = True

class FellowResource(resources.ModelResource):
    """Resource for importing/exporting Fellow data."""
    cohort = fields.Field(
        column_name='cohort',
        attribute='cohort',
        widget=ForeignKeyWidget(Cohort, field='name')
    )
    school = fields.Field(
        column_name='school',
        attribute='school',
        widget=ForeignKeyWidget(School, field='name')
    )
    coach = fields.Field(
        column_name='coach',
        attribute='coach',
        widget=ForeignKeyWidget(Staff, field='call_sign')
    )
    previous_coach = fields.Field(
        column_name='previous_coach',
        attribute='previous_coach',
        widget=ForeignKeyWidget(Staff, field='call_sign')
    )
    boy_coach = fields.Field(
        column_name='boy_coach',
        attribute='boy_coach',
        widget=ForeignKeyWidget(Staff, field='call_sign')
    )
    moy_coach = fields.Field(
        column_name='moy_coach',
        attribute='moy_coach',
        widget=ForeignKeyWidget(Staff, field='call_sign')
    )
    eoy_coach = fields.Field(
        column_name='eoy_coach',
        attribute='eoy_coach',
        widget=ForeignKeyWidget(Staff, field='call_sign')
    )
    projects = fields.Field(
        column_name='projects',
        attribute='projects',
        widget=ManyToManyWidget(Project, field='call_sign', separator=',')
    )


    def before_import_row(self, row, **kwargs):
        """
        Cleans data and handles empty cells safely to avoid 'NoneType' errors.
        """
        email = row.get('email')
        if email:
            row['email'] = str(email).strip().lower()
        gender = row.get('gender')
        if gender:
            row['gender'] = str(gender).strip().upper()

    def get_or_init_instance(self, instance_loader, row):
        """
        Lookup by email to overwrite existing data.
        """
        email = row.get('email', '').strip().lower()
        if email:
            instance = self._meta.model.objects.filter(email=email).first()
            if instance:
                return instance, False
        return super().get_or_init_instance(instance_loader, row)

    class Meta:
        model = Fellow
        fields = (
            'name', 'gender', 'cohort', 'status', 'level',
            'school', 'email', 'phone', 'coach', 'previous_coach',
            'boy_coach', 'moy_coach', 'eoy_coach',
            'projects', 'dashboard_url'
        )
        import_id_fields = ('email',)
        skip_unchanged = False
        report_skipped = True

    def before_import_row(self, row, **kwargs):
        """
        Dynamically clean the cohort data to match the database exactly.
        """
        # 1. Handle case-sensitivity or leading/trailing spaces
        cohort_val = str(row.get('cohort', row.get('Cohort', ''))).strip()

        # 2. Standardization: If DB has 'Cohort 2025' but CSV has '2025', fix it
        if cohort_val == "2025":
            row['cohort'] = "Cohort 2025"
        elif cohort_val == "2024":
            row['cohort'] = "Cohort 2024"
        else:
            row['cohort'] = cohort_val

    def skip_row(self, instance, original, row, import_validation_errors=None):
        """
        If the cohort still couldn't be found after cleaning,
        skip the row instead of crashing the whole import.
        """
        if not instance.cohort_id:
            return True
        return super().skip_row(instance, original, row, import_validation_errors)

class FellowGradeResource(resources.ModelResource):
    fellow = fields.Field(
        column_name='email',
        attribute='fellow',
        widget=ForeignKeyWidget(Fellow, 'email')
    )

    class Meta:
        model = FellowGrade
        fields = ('id', 'fellow', 'grade_name', 'section', 'student_count', 'dashboard_url', 'subject')

        # KEY CHANGE: Include 'section' here
        import_id_fields = ('fellow', 'grade_name', 'section')

    def before_import_row(self, row, **kwargs):
        # Clean data as before
        for field in ['email', 'grade_name', 'section']:
            if row.get(field):
                row[field] = str(row[field]).strip()

# =====================================================
# SYSTEM CONFIG ADMIN
# =====================================================

@admin.register(CockpitConfig, site=aether_site)
class CockpitConfigAdmin(GlobalActionsMixin, ModelAdmin):
    """Admin for system configuration settings."""
    list_display = ('site_title', 'primary_color', 'secondary_color', 'row_actions')
    fieldsets = (
        ("Branding", {
            "fields": ("site_title", "logo")
        }),
        ("Theme Engine", {
            "fields": (
                "primary_color",
                "secondary_color",
                "sidebar_bg_color",
                "sidebar_text_color",
                "bg_color",
            )
        }),
    )

    def has_add_permission(self, request):
        if self.model.objects.exists():
            return False
        return super().has_add_permission(request)

# =====================================================
# GEOGRAPHY & STRUCTURE ADMINS
# =====================================================

@admin.register(Region, site=aether_site)
class RegionAdmin(GlobalActionsMixin, ModelAdmin):
    """Admin for regions."""
    resource_class = RegionResource
    list_display = ('name', 'call_sign', 'row_actions')
    search_fields = ('name', 'call_sign')

@admin.register(Thana,site=aether_site)
class ThanaAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for thanas."""
    resource_class = ThanaResource
    list_display = ('name', 'region', 'row_actions')
    list_filter = ('region',)

@admin.register(SchoolType, site=aether_site)
class SchoolTypeAdmin(GlobalActionsMixin, ModelAdmin):
    """Admin for school types."""
    list_display = ('name', 'row_actions')

@admin.register(School, site=aether_site)
class SchoolAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for schools."""
    resource_class = SchoolResource
    list_display = (
        'name',
        'get_active_fellows',
        'school_type',
        'thana',
        'get_region',
        'view_on_map', # <--- Custom clickable button
        'htname',
        'phone',
        'row_actions'
    )
    list_filter = ('thana__region', 'school_type', 'thana')
    search_fields = ('name', 'thana__name', 'eiin_number')

    fieldsets = (
        ("School Core Info", {
            # Removed 'region' from here because it is not a direct field on School model (it comes from Thana)
            "fields": ("name", "school_type", "thana", "location_link", "eiin_number")
        }),
        ("Head Teacher Contact", {
            "fields": ("htname", "email", "phone"),
            "classes": ["tab"],
        }),
    )

    @admin.display(description='Region', ordering='thana__region')
    def get_region(self, obj):
        return obj.thana.region if obj.thana else "-"

    @admin.display(description='Current Fellows')
    def get_active_fellows(self, obj):
        # This counts fellows linked to this school ONLY if their status is 'active'
        count = obj.fellow_set.filter(status='active').count()

        # Styling: Green badge if > 0, Grey if 0
        if count > 0:
            color_class = "bg-emerald-50 text-emerald-600 border-emerald-200"
        else:
            color_class = "bg-slate-50 text-slate-400 border-slate-200"

        return format_html(
            '<span class="px-3 py-1 text-xs font-bold border rounded-full {}">{} Fellows</span>',
            color_class, count
        )

    @admin.display(description='Location')
    def view_on_map(self, obj):
        """Creates a clickable button for the map link"""
        if obj.location_link:
            return format_html(
                '<a href="{}" target="_blank" class="px-2 py-1 text-xs font-bold text-blue-600 bg-blue-50 border border-blue-200 rounded hover:bg-blue-100">'
                '<i class="ph-bold ph-map-pin"></i> Map</a>',
                obj.location_link
            )
        return "-"

@admin.register(Grade, site=aether_site)
class GradeAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for grades."""
    resource_class = GradeResource
    list_display = ('name', 'row_actions')

# =====================================================
# VISION & CURRICULUM ADMINS
# =====================================================

@admin.register(Vision, site=aether_site)
class VisionAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_public')
    search_fields = ('name', 'description')
    list_filter = ('is_public',)

class VisionStatementResource(resources.ModelResource):
    """Resource for importing Vision Statements via text instead of ID."""

    # 1. Map the CSV column 'description' to the model field 'description'
    description = fields.Field(
        column_name='description',
        attribute='description',
    )

    # 2. (Optional) If you have a 'category' column
    category = fields.Field(
        column_name='category',
        attribute='category',
        widget=ForeignKeyWidget(VisionCategory, 'name')
    )

    class Meta:
        model = VisionStatement
        # CRITICAL: Exclude 'id' so it doesn't try to find a number in your text
        exclude = ('id',)

        # CRITICAL: Tell Django the "Key" to check for duplicates is the text itself
        import_id_fields = ('description',)

        # List the fields exactly as they appear in your CSV headers
        fields = ('description', 'category', 'vision_type', 'code')

@admin.register(VisionStatement, site=aether_site)
class VisionStatementAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for vision statements."""
    resource_class = VisionStatementResource
    list_display = ('code', 'category', 'description', 'row_actions')
    inlines = []

class VisionOutcomeResource(resources.ModelResource):
    """Resource for importing Vision Outcomes and linking them to Statements."""

    # This identifies the Vision Statement by its 'code' (e.g., VS-01)
    # If your Excel has multiple codes, separate them with a comma
    vision_statements = fields.Field(
        column_name='vision_statements',
        attribute='vision_statements',
        widget=ManyToManyWidget(VisionStatement, field='code', separator=',')
    )

    def before_import_row(self, row, **kwargs):
        """
        Pre-process the row to prevent crashes on empty data.
        """
        # CRITICAL FIX: If row is None (empty line), stop immediately.
        if row is None:
            return

        # 1. Sanitize the ID field
        outcome_id = row.get('outcome_id')
        if not outcome_id:
            return # Skip if no ID

        # 2. Sanitize Vision Statements (prevent NoneType error in Widget)
        # If the cell is empty, make it an empty string so the widget doesn't crash
        vs_val = row.get('vision_statements')
        if vs_val is None:
            row['vision_statements'] = ""
        else:
            # Ensure it's a string and trim whitespace
            row['vision_statements'] = str(vs_val).strip()

    def skip_row(self, instance, original, row, import_validation_errors=None):
        """
        Explicitly tell Django to skip the row if it's empty.
        """
        if row is None:
            return True
        # If the required 'outcome_id' is missing, skip the row
        if not row.get('outcome_id'):
            return True
        return super().skip_row(instance, original, row, import_validation_errors)

    class Meta:
        model = VisionOutcome
        # This tells Django to use 'outcome_id' as the unique key to prevent duplicates
        import_id_fields = ('outcome_id',)
        fields = ('outcome_id', 'outcome_text', 'vision_statements')
        skip_unchanged = True
        report_skipped = True

@admin.register(VisionOutcome, site=aether_site)
class VisionOutcomeAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    resource_class = VisionOutcomeResource

    # 1. Cleaned up List Display
    list_display = (
        'outcome_id',
        'outcome_text',
        'get_statements',        # Shows linked Vision Statements
        'get_used_in_sessions',  # Shows linked Training Spaces (Reverse lookup)
        'row_actions'
    )

    search_fields = ('outcome_text', 'outcome_id')
    list_filter = ('vision_statements', 'outcome_text') # Added filter by Statement

    # 2. Existing Logic for Vision Statements
    @admin.display(description='Linked Statements')
    def get_statements(self, obj):
        return ", ".join([s.code for s in obj.vision_statements.all()])

    # 3. NEW LOGIC: Reverse Lookup
    # Since TrainingSpace now holds the link, we ask: "Who is using this outcome?"
    @admin.display(description='Used In Sessions')
    def get_used_in_sessions(self, obj):
        # We access the related_name='training_spaces' we defined in models.py
        sessions = obj.training_spaces.all()

        if not sessions:
            return "-"

        # Returns a list like "S-25-01, S-25-02"
        return ", ".join([s.session_name for s in sessions])

# =====================================================
# PEOPLE ADMINS
# =====================================================

@admin.register(Designation, site=aether_site)
class DesignationAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for designations."""
    resource_class = DesignationResource
    list_display = ('title', 'is_coach_role', 'row_actions')
    search_fields = ('title',)

@admin.register(Staff, site=aether_site)
class StaffAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for staff members."""
    resource_class = StaffResource
    list_display = (
        'display_photo',
        'name',
        'call_sign',
        'designation',
        'region',
        'view_summary_status',
        'row_actions'
    )
    list_filter = ('designation', 'region', 'can_view_national_summary')
    search_fields = ('name', 'call_sign', 'alias', 'region', 'email')
    autocomplete_fields = ['reports_to', 'region', 'designation']
    fieldsets = (
        ("Identity", {
            "fields": (("photo", "name"), ("alias", "call_sign"), "designation")
        }),
        ("Contact & Region", {
            "fields": (("email", "phone"), "region")
        }),
        ("Governance", {
            "fields": ("reports_to", "can_view_national_summary")
        }),
    )

    def display_photo(self, obj):
        if obj.photo:
            return format_html(
                '<img src="{}" style="width: 32px; height: 32px; border-radius: 50%; object-fit: cover;" />',
                obj.photo.url
            )
        return format_html('<div style="width: 32px; height: 32px; border-radius: 50%; background: #E2E8F0;"></div>')

    display_photo.short_description = "Photo"

    def view_summary_status(self, obj):
        if obj.can_view_national_summary:
            return format_html('<span style="color: #059669; font-weight: bold;">Full Access</span>')
        return format_html('<span style="color: #64748B;">Coach Only</span>')

    view_summary_status.short_description = "National Access"

@admin.register(Fellow, site=aether_site)
class FellowAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for fellows."""
    resource_class = FellowResource
    list_display = ('display_photo', 'fellow_id', 'name', 'gender', 'cohort', 'status', 'get_region', 'get_thana', 'school', 'level', 'coach', 'previous_coach', 'get_projects_summary', 'display_grades', 'get_total_students', 'display_dashboards', 'display_attendance', 'view_profile_link', 'row_actions')
    list_filter = ('status', 'cohort', 'school__thana__region', 'school__thana', 'level', 'coach', 'projects')
    search_fields = ('name', 'email', 'phone', 'school__name', 'fellow_id')
    autocomplete_fields = ['school', 'coach', 'user']
    fieldsets = (
        ("Identity", {"fields": ("photo", "name", "fellow_id", "gender", "cohort", "status", "user")}),
        ("Location & Level", {"fields": ("school", "level")}),
        ("Dashboard", {"fields": ("dashboard_url",)}),
        ("Coaching Team", {"fields": ("coach", "previous_coach", "boy_coach", "moy_coach", "eoy_coach")}),
        ("Projects", {"fields": ("projects",)}),
        ("Contact Info", {"fields": ("email", "phone")}),
    )
    inlines = [ClassroomInline]

    def get_region(self, obj):
        if obj.school and obj.school.thana and obj.school.thana.region:
            return obj.school.thana.region.call_sign
        return "-"

    get_region.short_description = "Region"

    def get_thana(self, obj):
        return obj.school.thana.name if (obj.school and obj.school.thana) else "-"

    get_thana.short_description = "Thana"

    @admin.display(description='Grades & Subjects')
    def display_grades(self, obj):
        grades = obj.grades.all()
        html = '<div class="flex flex-col gap-1">'
        for g in grades:
            # Dynamic color mapping
            colors = {
                'STEM': 'text-blue-700 bg-blue-100 border-blue-200',
                'LIT': 'text-amber-700 bg-amber-100 border-amber-200',
                'NA': 'text-slate-600 bg-slate-100 border-slate-200'
            }
            style_class = colors.get(g.subject, colors['NA'])

            html += f'''
                <div class="flex items-center gap-2">
                    <span class="font-bold text-slate-700 dark:text-slate-300">{g.grade_name}</span>
                    <span class="subject-badge border {style_class}">{g.get_subject_display()}</span>
                </div>'''
        html += '</div>'
        return format_html(html)

    @admin.display(description='Dashboards')
    def display_dashboards(self, obj):
        grades = obj.grades.all()
        if not grades: return "-"

        html = '<div class="actions-container">'
        for g in grades:
            if g.dashboard_url:
                # Show "Grade 8 (A)" instead of just "Grade 8"
                display_name = f"{g.grade_name}"
                if g.section:
                    display_name += f" ({g.section})"

                html += f'''
                    <a href="{g.dashboard_url}" target="_blank" class="dashboard-btn px-2 py-1 text-[10px] font-bold text-white bg-indigo-600 rounded-md">
                        <i class="ph-bold ph-layout mr-1"></i> {display_name}
                    </a>'''
        html += '</div>'
        return format_html(html)

    def get_projects_summary(self, obj):
        projs = []
        for p in obj.projects.all():
            poc_name = p.point_of_contact.call_sign if p.point_of_contact else "No POC"
            projs.append(f"{p.call_sign} (POC: {poc_name})")
        return ", ".join(projs)

    get_projects_summary.short_description = "Projects Assigned"


    def display_photo(self, obj):
        if obj.photo:
            return format_html(
                '<img src="{}" style="width: 32px; height: 32px; border-radius: 50%; object-fit: cover; border: 1px solid #E2E8F0;" />',
                obj.photo.url
            )
        return format_html('<div style="width: 32px; height: 32px; border-radius: 50%; background: #F1F5F9; display: flex; align-items: center; justify-content: center; font-size: 10px; color: #94A3B8;">No Image</div>')

    display_photo.short_description = "Photo"

    def display_attendance(self, obj):
        pct = getattr(obj, 'attendance_pct', 0)
        color = "#059669" if pct >= 80 else "#D97706" if pct >= 50 else "#DC2626"
        return format_html(
            '<span style="font-weight: bold; color: {};">{}%</span>',
            color, round(pct, 1)
        )

    display_attendance.short_description = "Attendance"

    @admin.display(description='Evaluation Hub')
    def view_profile_link(self, obj):
        url = reverse('fellow_deep_dive', args=[obj.pk])
        return format_html('<a class="button" href="{}">Deep Dive Profile</a>', url)

@admin.register(Facilitator, site=aether_site)
class FacilitatorAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for external facilitators."""
    list_display = ('name', 'organization', 'email', 'phone', 'row_actions')
    search_fields = ('name', 'organization')

@admin.register(Cohort, site=aether_site)
class CohortAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for cohorts."""
    list_display = ('name', 'start_year', 'current_status', 'row_actions')

    def current_status(self, obj):
        from django.utils import timezone
        current_year = timezone.now().year
        diff = current_year - obj.start_year
        if diff == 0: return "Year 1"
        elif diff == 1: return "Year 2"
        else: return "Alumni"

# =====================================================
# COMPETENCIES ADMINS
# =====================================================

@admin.register(KnowledgeSkillMindset, site=aether_site)
class KSMAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for knowledge, skills, and mindsets."""
    list_display = ('description', 'ksm_type', 'training_space', 'row_actions')
    list_filter = ('ksm_type', 'training_space__assigned_year')

@admin.register(BehavioralOutcome, site=aether_site)
class BehavioralOutcomeAdmin(admin.ModelAdmin):
    # 'statement' must exist in models.py for this to work
    list_display = ('statement', 'training_space')
    list_filter = ('training_space',)
    search_fields = ('statement',)

@admin.register(FellowBehavioralTracking, site=aether_site)
class FellowBehavioralTrackingAdmin(admin.ModelAdmin):
    list_display = ('fellow', 'behavior', 'achieved', 'evaluator', 'updated_at')
    # Make it read-only so they are forced to use the Deep Dive for changes
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_module_permission(self, request):
        return False

# =====================================================
# BRACIED
# =====================================================

class BRACCourseResource(resources.ModelResource):
    class Meta:
        model = BRACCourse
        import_id_fields = ('code',)

class BRACCourseOutcomeResource(resources.ModelResource):
    course = fields.Field(column_name='course', attribute='course', widget=ForeignKeyWidget(BRACCourse, 'code'))
    class Meta:
        model = BRACCourseOutcome
        import_id_fields = ('description',) # Or a specific code if you have one

# Register them
@admin.register(BRACCourse, site=aether_site)
class BRACCourseAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    resource_class = BRACCourseResource

@admin.register(BRACCourseOutcome, site=aether_site)
class BRACCourseOutcomeAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    resource_class = BRACCourseOutcomeResource

# =====================================================
# TRAINING ADMINS
# =====================================================

@admin.register(TrainingModality, site=aether_site)
class TrainingModalityAdmin(GlobalActionsMixin, ModelAdmin):
    list_display = ('name', 'row_actions')
    search_fields = ('name',)

@admin.register(TrainingSpaceType, site=aether_site)
class TrainingSpaceTypeAdmin(ModelAdmin):
    """Admin for training space types."""
    pass

@admin.register(Project, site=aether_site)
class ProjectAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for projects."""
    resource_class = ProjectResource
    list_display = ('name', 'call_sign', 'point_of_contact', 'start_date', 'row_actions')
    search_fields = ('name', 'call_sign')

@admin.register(TrainingSpace, site=aether_site)
class TrainingSpaceAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for training spaces."""
    resource_class = TrainingSpaceResource
    list_display = ('title',
        'session_name', 'space_type',
        'modality', 'date',
        'start_time', 'get_outcome_count',
        'brac_course', 'assigned_year',
        'duration_minutes', 'view_forms_link', 'bulk_attendance_link', 'security_report_link',
        'row_actions'
    )
    inlines = [RegionalAllocationInline]
    fieldsets = (
        ('General Information', {
            'fields': ('title', 'session_name', 'space_type', 'modality', 'date', 'start_time', 'status', 'assigned_year', 'duration_minutes')
        }),
        ('Strategic Alignment', {
            'fields': ('brac_course', 'brac_outcomes', 'aligned_projects'),
            'description': 'Align this session with BRAC courses, and TFB projects.'
        }),
    )
    formfield_overrides = {
        models.TimeField: {'widget': forms.TimeInput(format='%H:%M', attrs={'placeholder': 'HH:MM'})},
    }
    list_filter = ('space_type', 'status', 'date', 'modality')
    search_fields = ('title', 'session_name')
    readonly_fields = ('expected_fellows_list',)
    filter_horizontal = ('vision_outcomes', 'aligned_projects', 'brac_outcomes')

    formfield_overrides = {
        models.TimeField: {'widget': forms.TimeInput(format='%H:%M', attrs={'type': 'time'})},
    }

    @admin.display(description='Outcomes')
    def get_outcome_count(self, obj):
        count = obj.vision_outcomes.count()
        return f"{count} Outcomes"

    def participant_count_display(self, obj):
        count = obj.get_expected_fellows().count()
        return f"{count} Fellows"
    participant_count_display.short_description = "Expected"

    def view_forms_link(self, obj):
        # Look for linked feedback
        feedback = getattr(obj, 'feedback_form', None)
        assessment = Assessment.objects.filter(training_space=obj).first()

        links = []
        if feedback:
            links.append(f'<a href="/admin/meal/feedbackform/{feedback.id}/change/" style="color:#4f46e5; font-weight:bold;">Feedback</a>')
        if assessment:
            links.append(f'<a href="/admin/meal/assessment/{assessment.id}/change/" style="color:#059669; font-weight:bold;">Quiz</a>')

        if not links:
            return format_html('<span style="color:#cbd5e1; font-style:italic;">No Forms Linked</span>')

        return format_html(" | ".join(links))

    view_forms_link.short_description = "Form Links"

    def expected_fellows_list(self, obj):
        if not obj.date or not obj.assigned_year:
            return "Please set Date and Assigned Year first."

        fellows = obj.get_expected_fellows()

        # Calculate which cohort year we are looking for to show in the header
        offset = 0 if obj.assigned_year == 'Y1' else 1
        target_year = obj.date.year - offset

        if not fellows:
            return format_html(f'<b style="color:red;">No Active Fellows found for Cohort {target_year}</b>')

        header = f"<b>Showing Active Fellows from Cohort {target_year}:</b><br>"
        items = "".join([f"<li>{f.name}</li>" for f in fellows])
        return format_html(f"{header}<ul>{items}</ul>")

    def get_brac_outcomes(self, obj):
        return ", ".join([o.course.code for o in obj.brac_outcomes.all()])

    get_brac_outcomes.short_description = "BRAC Alignment"

    def bulk_attendance_link(self, obj):
        url = reverse('bulk_attendance', args=[obj.id])
        return format_html(
            '<a class="bg-blue-600 text-white px-3 py-1 rounded text-xs font-bold" href="{}">'
            'Manage Attendance</a>',
            url,
        )

    bulk_attendance_link.short_description = "Attendance"

    def security_report_link(self, obj):
        url = reverse('export_violations', args=[obj.id])
        return format_html(
            '<a class="bg-red-600 text-white px-3 py-1 rounded text-xs font-bold" href="{}">'
            'Security Report</a>',
            url,
        )

    def form_status_link(self, obj):
        # Attempt to find linked forms
        feedback = FeedbackForm.objects.filter(training_space=obj).first()
        assessment = Assessment.objects.filter(training_space=obj).first()

        links = []
        if feedback:
            url = f"/admin/meal/feedbackform/{feedback.id}/change/"
            links.append(f'<a href="{url}" style="color:#6366f1; font-weight:bold;">Feedback Builder</a>')

        if assessment:
            url = f"/admin/meal/assessment/{assessment.id}/change/"
            links.append(f'<a href="{url}" style="color:#10b981; font-weight:bold;">Quiz Builder</a>')

        if not links:
            return format_html('<span style="color:#cbd5e1; font-style:italic;">No Forms Linked</span>')

        return format_html(" | ".join(links))

    form_status_link.short_description = "Form Connections"

    security_report_link.short_description = "Integrity"

    def get_readonly_fields(self, request, obj=None):
        # This allows you to see the Form Links while editing the Training Space
        return self.readonly_fields + ('form_status_display',)

    def form_status_display(self, obj):
        feedback = getattr(obj, 'feedback_form', None)
        assessment = Assessment.objects.filter(training_space=obj).first()

        html = "<div>"
        if feedback:
            html += f"<p>✅ <b>Feedback:</b> {feedback.title} <a href='/admin/meal/feedbackform/{feedback.id}/change/'>[Edit]</a></p>"
        else:
            html += "<p>❌ No Feedback Form linked.</p>"

        if assessment:
            html += f"<p>✅ <b>Assessment:</b> {assessment.title} <a href='/admin/meal/assessment/{assessment.id}/change/'>[Edit]</a></p>"
        else:
            html += "<p>❌ No Assessment linked.</p>"
        html += "</div>"

        return format_html(html)

    form_status_display.short_description = "Active Form Connections"

    @admin.display(description='Outcome Summary')
    def get_outcome_summary(self, obj):
        # Calculate totals dynamically
        sync = obj.specific_outcomes.filter(outcome_type='Sync').count()
        vision = obj.vision_links.count()
        return format_html(f"<span style='color:#4f46e5'><b>{sync}</b> Sync</span> | <span style='color:#059669'><b>{vision}</b> Vision</span>")


@admin.register(TrainingSpaceOutcome, site=aether_site)
class TrainingSpaceOutcomeAdmin(admin.ModelAdmin):
    list_display = ('get_space_title', 'outcome_text_short')
    list_filter = ('training_space__assigned_year',)

    # This now works because TrainingSpace has search_fields
    autocomplete_fields = ['training_space']

    def get_space_title(self, obj):
        return obj.training_space.title
    get_space_title.short_description = 'Training Space'

    def outcome_text_short(self, obj):
        return obj.outcome_text[:75] + "..." if len(obj.outcome_text) > 75 else obj.outcome_text
    outcome_text_short.short_description = 'Outcome Statement'

# =====================================================
# FORM ADMINS
# =====================================================

# VIEW ONLY: Form Sessions
@admin.register(FormSession, site=aether_site)
class FormSessionAdmin(admin.ModelAdmin):
    """This should be READ ONLY for the admin, populated by Fellow submissions."""
    list_display = ('fellow', 'training_space', 'get_form_type', 'is_submitted')
    list_filter = ('is_submitted', 'training_space')
    readonly_fields = ('fellow', 'training_space', 'is_submitted', 'answers_display')

    def answers_display(self, obj):
        # We look for all answers linked to this session
        answers = obj.answers.all()
        if not answers:
            return "No answers recorded."

        html = '<div style="background: #f8fafc; padding: 15px; border-radius: 10px; border: 1px solid #e2e8f0;">'
        html += '<ul style="list-style: none; padding: 0;">'
        for a in answers:
            html += f'''
                <li style="margin-bottom: 10px; padding-bottom: 10px; border-bottom: 1px solid #cbd5e1;">
                    <strong style="display: block; font-size: 11px; color: #64748b; text-transform: uppercase;">Question</strong>
                    <div style="font-weight: bold; color: #1e293b; margin-bottom: 4px;">{a.question_text if hasattr(a, "question_text") else "Question"}</div>
                    <strong style="display: block; font-size: 11px; color: #64748b; text-transform: uppercase;">Response</strong>
                    <div style="color: #475569;">{a.answer_text}</div>
                    {f'<span style="font-size: 10px; background: #e0f2fe; color: #0369a1; padding: 2px 6px; border-radius: 4px;">Score: {a.score_value}</span>' if a.score_value else ""}
                </li>
            '''
        html += "</ul></div>"
        return format_html(html)

    answers_display.short_description = "Fellow Responses"

    def has_add_permission(self, request):
        return False # Prevents manual adding; must come from Fellow submission

    def get_form_type(self, obj):
        return "Feedback" if obj.feedback else "Assessment"
    get_form_type.short_description = "Form Category"

@admin.register(FormAnswer, site=aether_site)
class FormAnswerAdmin(GlobalActionsMixin, ImportExportModelAdmin):
    """Admin for form answers."""
    list_display = ('session_fellow', 'question_preview', 'score_value', 'row_actions')
    list_filter = ('session__assessment', 'session__feedback_form')
    search_fields = ('session__fellow__name', 'answer')

    def session_fellow(self, obj):
        return obj.session.fellow.name
    session_fellow.short_description = "Fellow"

    def question_preview(self, obj):
        if obj.assessment_question:
            return f"Q: {obj.assessment_question.text[:30]}..."
        if obj.feedback_question:
            return f"Q: {obj.feedback_question.text[:30]}..."
        return "N/A"
    question_preview.short_description = "Question"

@admin.register(AntiCheatSession, site=aether_site)
class AntiCheatSessionAdmin(GlobalActionsMixin, ModelAdmin):
    """Admin for anti-cheat sessions."""
    list_display = ('fellow_name', 'get_target_title', 'device_fingerprint', 'violation_count', 'is_bypassed', 'row_actions')
    list_filter = ('session__assessment', 'session__fellow__school__thana__region')
    search_fields = ('session__fellow__name', 'device_fingerprint')
    readonly_fields = ('device_fingerprint', 'violation_count')

    def get_target_title(self, obj):
        if obj.assessment:
            return obj.assessment.title
        if obj.feedback_form:
            return obj.feedback_form.title
        return "N/A"

    get_target_title.short_description = 'Form/Assessment Title'

    def fellow_name(self, obj):
        return obj.session.fellow.name

    def form_title(self, obj):
        return obj.session.form.title

    def is_bypassed(self, obj):
        return obj.is_bypassed()

    is_bypassed.boolean = True
    is_bypassed.short_description = "Unlocked?"

@admin.register(Violation, site=aether_site)
class ViolationAdmin(GlobalActionsMixin, ModelAdmin):
    """Admin for violations."""
    list_display = ('session', 'violation_type', 'timestamp', 'row_actions')
    list_filter = ('violation_type', 'session__fellow__school__thana__region')

    def get_queryset(self, request):
        return super().get_queryset(request).order_by('-timestamp')

# 3. Attendance Admin
@admin.register(Attendance, site=aether_site)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('fellow', 'training_space', 'present', 'exit_ticket_score')
    list_filter = ('training_space', 'present')
    search_fields = ('fellow__name', 'training_space__title')

# =====================================================
# SIMPLE REGISTRATIONS
# =====================================================

aether_site.register(User, UserAdmin)
aether_site.register(Group, GroupAdmin)
aether_site.register(Submission)