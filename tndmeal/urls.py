from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from meal.admin_site import aether_site
from meal import views

urlpatterns = [
    # 1. Landing & Admin
    path('', views.landing_page, name='landing'),
    #path('admin/', admin.site.urls),
    path('admin/', aether_site.urls),
    path('_nested_admin/', include('nested_admin.urls')),

    # 2. Dashboard & Analytics
    # We removed the coach_dashboard duplicate; only one 'dashboard' path is needed
    path('dashboard/', views.dashboard, name='dashboard'),
    path('scheduled-sessions/', views.scheduled_sessions, name='scheduled_sessions'),
    path('vision-progress/', views.vision_progress, name='vision_progress'),
    # New Deep Dive & Tracking Paths
    path('fellow/<int:fellow_id>/', views.fellow_deep_dive, name='fellow_deep_dive'),
    path('fellow/<int:fellow_id>/track/<int:behavior_id>/', views.track_behavior, name='track_behavior'),

    # 3. Training & Attendance
    path('meal/attendance/<int:space_id>/', views.bulk_attendance_view, name='bulk_attendance'),
    path('export-violations/<int:space_id>/', views.export_violation_report, name='export_violations'),

    # 4. Form Builder
    path('builder/<uuid:form_uuid>/', views.form_builder, name='form_builder'),
    path('api/save-form/<uuid:form_uuid>/', views.api_save_form, name='api_save_form'),
    path('feedback/<uuid:form_uuid>/', views.public_exit_ticket, name='public_feedback'),
    path('api/upload-image/', views.api_upload_image, name='api_upload_image'),
    path('assessment/take/<uuid:form_uuid>/', views.public_exit_ticket, name='public_exit_ticket'),
    path('assessment/result/<int:submission_id>/', views.assessment_result, name='assessment_result'),
    path('fellow/login/', views.fellow_login, name='fellow_login'),
    path('fellow/logout/', views.fellow_logout, name='fellow_logout'),
    path('fellow/dashboard/', views.fellow_dashboard, name='fellow_dashboard'),
    path('feedback/take/<int:form_id>/', views.take_feedback, name='take_feedback'),
    path('feedback/submit/<int:form_id>/', views.submit_feedback, name='submit_feedback'),
    path('assessment/submit/<int:assessment_id>/', views.submit_assessment, name='submit_assessment'),
    path('admin/analytics/', views.feedback_analytics, name='admin_analytics_home'),
    path('admin/analytics/<int:form_id>/', views.feedback_analytics, name='admin_analytics_detail'),
    path('submit/<str:form_type>/<int:form_id>/', views.submit_form_public, name='submit_form_public'),
]

# This part tells Django to serve uploaded images (Logo, Photos)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)