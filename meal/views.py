from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Avg, Count, Q, Case, When, IntegerField, Sum
from django.http import HttpResponse, JsonResponse
from django.core.serializers.json import DjangoJSONEncoder
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from django.db import transaction
from django.contrib import messages
from .models import *
from .feedback_models import *
from .formprocessor_models import *
from .vision_models import *
from .assessment_models import *
from .attendance_models import *
from .fellows_models import *
from .trainingspace_models import *
import json
import csv

# ------------------------------------------------------
# UTILITIES
# ------------------------------------------------------
def is_admin(user):
    return user.is_superuser or user.is_staff

def landing_page(request):
    visions = Vision.objects.filter(is_public=True)
    now = timezone.now()
    available_spaces = TrainingSpace.objects.filter(
        date=now.date()
    ).order_by('title')

    return render(request, 'meal/landing.html', {
        'visions': visions,
        'available_spaces': available_spaces
    })

# ------------------------------------------------------
# DASHBOARD
# ------------------------------------------------------
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Case, When, Q, IntegerField, F
from django.core.serializers.json import DjangoJSONEncoder
import json
from .models import *

@login_required
def dashboard(request):
    user = request.user

    # --- 1. AUTH & PROFILE ---
    staff_profile = getattr(user, 'staff', None) or Staff.objects.filter(email=user.email).first()
    is_admin = user.is_superuser or user.is_staff

    # Role Title & Flags
    if user.is_superuser:
        role_title, is_coach, is_facilitator = "Superuser", False, False
    elif staff_profile and staff_profile.designation:
        role_title = staff_profile.designation.title
        is_coach = staff_profile.designation.is_coach_role
        is_facilitator = staff_profile.designation.title == "Facilitator" # Or custom flag
    else:
        role_title, is_coach, is_facilitator = "Staff Member", False, False

    if not is_admin and not staff_profile:
        return render(request, 'meal/error.html', {'message': "Access Denied."})

    # ---------------------------------------------------------
    # 2. FILTER INPUTS
    # ---------------------------------------------------------
    # Fetch all possible filters from URL parameters
    selected_year = request.GET.get('year')
    f_region = request.GET.get('region')
    f_cohort = request.GET.get('cohort')

    # Get available years for dropdown
    available_years = Cohort.objects.values_list('start_year', flat=True).distinct().order_by('-start_year')

    # ---------------------------------------------------------
    # 3. DATA SCOPING (Base QuerySets)
    # ---------------------------------------------------------
    # A. Training Spaces (For Global Table & Charts)
    spaces_qs = TrainingSpace.objects.select_related('brac_course', 'space_type')

    # B. Attendance (For Charts & Stats)
    attendance_qs = Attendance.objects.select_related('fellow', 'training_space')

    # Apply Year Filter
    if selected_year:
        spaces_qs = spaces_qs.filter(date__year=selected_year)
        attendance_qs = attendance_qs.filter(fellow__cohort__start_year=selected_year)

    # Apply Role-Based Restrictions
    if is_coach:
        # Coaches see their fellows' data
        attendance_qs = attendance_qs.filter(fellow__coach=staff_profile.name)
        # Coaches might want to see all sessions to benchmark, or just their region's
        # keeping spaces_qs global for now, or filter by region if needed:
        # spaces_qs = spaces_qs.filter(region__name=staff_profile.region)

    elif is_facilitator:
        # Facilitators see sessions they are assigned to
        # Assuming you have a ManyToMany or FK for facilitators on TrainingSpace
        spaces_qs = spaces_qs.filter(assigned_facilitators__facilitator=staff_profile)
        # Attendance for those specific spaces
        attendance_qs = attendance_qs.filter(training_space__in=spaces_qs)

    # ---------------------------------------------------------
    # 4. GLOBAL FACILITATION DATA (The Big Table)
    # ---------------------------------------------------------
    global_facilitation_data = []

    # Note: iterating loop is okay for <100 items, but use aggregation for large datasets
    for space in spaces_qs:
        # 1. INITIALIZE VARIABLES (Fixes UnboundLocalError)
        has_assessment = False
        has_feedback = False
        et_avg = "N/A"
        outcome_pct = "No Data"  # Default string or 0
        eff_pct = "No Data"      # Default string or 0

        assessment_obj = Assessment.objects.filter(training_space=space).first()
        if assessment_obj:
            has_assessment = True

        if has_assessment:
            et_metric = Attendance.objects.filter(training_space=space, present=True).aggregate(
                avg=Avg('exit_ticket_score')
            )
            val = et_metric['avg']
            if val is not None:
                et_avg = round(val, 2)

        # 2. Feedback Metrics (Now using FormAnswer)
        feedbacks = FormAnswer.objects.filter(session__training_space=space)

        if feedbacks.exists():
            has_feedback = True # Validated by existence of data

            # Calculate Outcome %
            outcome_stats = feedbacks.filter(feedback_question__question_category='OUTCOME').aggregate(
                total=Count('id'),
                pos=Count(Case(When(score_value__gt=2, then=1)))
            )
            if outcome_stats['total'] > 0:
                outcome_pct = round(outcome_stats['pos'] / outcome_stats['total'] * 100, 1)
            else:
                outcome_pct = 0

            # Calculate Effectivity %
            eff_stats = feedbacks.filter(feedback_question__question_category='EFFECTIVITY').aggregate(
                total=Count('id'),
                pos=Count(Case(When(score_value__gt=2, then=1)))
            )
            if eff_stats['total'] > 0:
                eff_pct = round(eff_stats['pos'] / eff_stats['total'] * 100, 1)
            else:
                eff_pct = 0

    spaces_qs = TrainingSpace.objects.all().order_by('-date')[:6]
    global_facilitation_data = []

    for space in spaces_qs:
        # Total people who were marked "Present"
        total_present = Attendance.objects.filter(training_space=space, present=True).count()

        # Total unique fellows who submitted ANY form for this space
        total_submissions = FormSession.objects.filter(
            training_space=space,
            is_submitted=True
        ).values('fellow').distinct().count()

        # Calculate percentage
        completion_rate = 0
        if total_present > 0:
            completion_rate = round((total_submissions / total_present) * 100)

        global_facilitation_data.append({
            'id': space.id,
            'title': space.title,
            'present_count': total_present,
            'submission_count': total_submissions,
            'completion_rate': completion_rate,
            # ... other metrics
        })

    return render(request, 'meal/dashboard.html', {'stats': stats, 'global_facilitation_data': global_facilitation_data})

    # -------------------------------------------------
    # 3. METADATA HELPERS
    # -------------------------------------------------

    # A. Cohort Display (Based on who actually attended)
    # This finds the unique cohort names of the fellows marked 'present' or just listed in attendance
    attendee_cohorts = space.attendance_set.values_list('fellow__cohort__name', flat=True).distinct()
    cohort_display = ", ".join(attendee_cohorts) if attendee_cohorts else "No Attendance Yet"

    # B. Regional Facilitator Logic
    # This fetches the allocations we created in Part 1 to show who is teaching where
    # Returns a string like: "Dhaka: John Doe | Chittagong: Sarah Smith"
    allocations = space.allocations.all().select_related('region').prefetch_related('facilitators')

    region_list = []
    facilitator_map = []

    if allocations.exists():
        for alloc in allocations:
            region_name = alloc.region.name
            if region_name not in region_list:
                region_list.append(region_name)

            fac_names = [f.name for f in alloc.facilitators.all()]
            if fac_names:
                facilitator_map.append(f"{region_name}: {', '.join(fac_names)}")
            else:
                facilitator_map.append(f"{region_name}: (Unassigned)")

        regions_display = ", ".join(region_list)
        facilitators_display = " | ".join(facilitator_map)
    else:
        # Fallback (Note: You removed 'regions' field from model, so just use generic text)
        regions_display = "Global / All"
        facilitators_display = "Global Team"

    behavioral_data = FellowBehavioralTracking.objects.filter(
        fellow__attendance__training_space=space
        ).aggregate(
            total=Count('id'),
            achieved=Count(Case(When(achieved=True, then=1)))
        )

    behavior_pct = 0
    if behavioral_data['total'] > 0:
        behavior_pct = round((behavioral_data['achieved'] / behavioral_data['total']) * 100, 1)

    # -------------------------------------------------
    # 4. APPEND FINAL DATA ROW
    # -------------------------------------------------
    global_facilitation_data.append({
        'title': space.title,
        'session_name': space.session_name or "N/A",
        'assigned_year': space.get_assigned_year_display(),
        'cohort': cohort_display,
        'regions': regions_display,
        'facilitators': facilitators_display,
        'outcome_pct': outcome_pct,
        'effectivity_pct': eff_pct,
        'exit_ticket_avg': et_avg,
        'behavior_pct': behavior_pct,
    })

    # ---------------------------------------------------------
    # 5. BREAKDOWN ANALYTICS
    # ---------------------------------------------------------
    def get_breakdown(group_field, label_name):
        # Filter submissions based on the already filtered attendance/fellow scope
        # Note: We use the IDs from the filtered attendance_qs to ensure year/role consistency
        relevant_fellows = attendance_qs.values_list('fellow_id', flat=True)

        data = Submission.objects.filter(fellow__in=relevant_fellows).values(group_field).annotate(
            avg_score=Avg('total_score'),
            count=Count('id')
        ).order_by(group_field)

        return [
            {'label': item[group_field] or "Unknown", 'et_avg': round(item['avg_score'], 2)}
            for item in data if item[group_field]
        ]

    breakdowns = {
        'coach': get_breakdown('fellow__coach', 'Coach'),
        'region': get_breakdown('fellow__school__thana__region__name', 'Region'),
        'cohort': get_breakdown('fellow__cohort__name', 'Cohort'),
        'level': get_breakdown('fellow__level', 'Level'),
    }

    # ---------------------------------------------------------
    # 6. CHARTS & KEY STATS
    # ---------------------------------------------------------

    # A. Completed Assessments Chart
    completed_qs = Submission.objects.filter(
        assessment__training_space__in=spaces_qs
    ).values('assessment__training_space__title').annotate(count=Count('id'))

    chart_completed = {
        'labels': [i['assessment__training_space__title'] for i in completed_qs],
        'datasets': [{'label': 'Submissions', 'data': [i['count'] for i in completed_qs], 'backgroundColor': '#005B3F'}]
    }

    # B. Attendance Trends Chart
    trend_qs = attendance_qs.values('training_space__date').annotate(
        total=Count('id'),
        present_count=Count(Case(When(present=True, then=1)))
    ).order_by('training_space__date')

    chart_trends = {
        'labels': [i['training_space__date'].strftime('%Y-%m-%d') if i['training_space__date'] else 'N/A' for i in trend_qs],
        'datasets': [{
            'label': 'Attendance %',
            'data': [round((i['present_count']/i['total']*100), 1) if i['total'] > 0 else 0 for i in trend_qs],
            'borderColor': '#005B3F',
            'tension': 0.4
        }]
    }

    # C. Average Scores by Fellow (Top 20 to prevent overcrowding)
    fellow_scores = attendance_qs.values('fellow__name').annotate(avg=Avg('exit_ticket_score')).order_by('-avg')[:20]
    chart_scores = {
        'labels': [i['fellow__name'] for i in fellow_scores],
        'datasets': [{'label': 'Avg Score', 'data': [round(i['avg'], 2) for i in fellow_scores], 'backgroundColor': '#D65641'}]
    }

    # D. Stats Dictionary
    my_stats = {
        'attendance_pct': attendance_qs.aggregate(
            pct=Avg(Case(When(present=True, then=100), default=0, output_field=IntegerField()))
        )['pct'],
        'avg_exit_score': attendance_qs.aggregate(Avg('exit_ticket_score'))['exit_ticket_score__avg']
    }

    # ---------------------------------------------------------
    # 7. FINAL CONTEXT & RENDER
    # ---------------------------------------------------------
    context = {
        # User Info
        'role': role_title,
        'user_name': staff_profile.name if staff_profile else user.username,
        'staff': staff_profile,
        'is_admin': is_admin,
        'is_coach': is_coach,
        'is_facilitator': is_facilitator,

        'global_data': global_facilitation_data,
        'available_years': available_years,

        # Filters
        'available_years': available_years,
        'selected_year': int(selected_year) if selected_year else None,
        'active_filters': {'region': f_region, 'cohort': f_cohort},

        # Data Tables
        'global_data': global_facilitation_data,
        'breakdowns': breakdowns,
        'my_stats': my_stats,

        # Charts (JSON for JS)
        'completed_chart_data': json.dumps(chart_completed, cls=DjangoJSONEncoder),
        'attendance_chart_data': json.dumps(chart_trends, cls=DjangoJSONEncoder),
        'avg_score_chart_data': json.dumps(chart_scores, cls=DjangoJSONEncoder),
        'session_dist_chart_data': json.dumps({}, cls=DjangoJSONEncoder), # Placeholder if not using
    }

    return render(request, 'meal/dashboard.html', context)

@login_required
def fellow_deep_dive(request, fellow_id):
    fellow = get_object_or_404(Fellow.objects.select_related('school__thana__region', 'cohort'), pk=fellow_id)

    total_students = fellow.get_total_students()

    # 1. Gather Profile Data
    attendance_qs = Attendance.objects.filter(fellow=fellow).select_related('training_space')
    # Use your existing get_total_students helper

    training_data = []
    attended_space_ids = []
    for att in attendance_qs:
        attended_space_ids.append(att.training_space.id)

        # Logic for Exit Ticket Score
        session = FormSession.objects.filter(
            fellow=fellow,
            training_space=att.training_space,
            assessment__isnull=False
        ).first()

        score = "N/A"
        if session and session.is_submitted:
            from django.db.models import Sum
            total = session.answers.aggregate(Sum('score_value'))['score_value__sum']
            score = f"{total or 0}"

        training_data.append({
            'space': att.training_space,
            'present': att.present,
            'score': score,
        })

    behaviors = BehavioralOutcome.objects.filter(
        training_space_id__in=attended_space_ids
    ).select_related('training_space')
    tracking = FellowBehavioralTracking.objects.filter(fellow=fellow).select_related('evaluator')

    # 2. Gather Behavioral Outcomes grouped by Training Space
    # We look at outcomes linked to the sessions this fellow attended
    # Create a map for easy lookup in the template
    tracking_map = {t.behavior_id: t for t in tracking}
    outcomes = VisionOutcome.objects.filter(
        training_spaces__attendance__fellow=fellow
    ).distinct()

    behavioral_records = []
    for b in behaviors:
        # Check if this specific behavior has been evaluated for this fellow
        record = FellowBehavioralTracking.objects.filter(
            fellow=fellow,
            behavior=b
        ).first()

        behavioral_records.append({
            'behavior': b,
            'record': record, # This is None if no evaluation exists yet
            'space': b.training_space
        })

    context = {
        'fellow': fellow,
        'attendance': attendance,
        'behaviors': behaviors,
        'tracking_map': tracking_map,
    }
    return render(request, 'meal/fellow_profile_detail.html', context)

def submit_feedback(request, form_id):
    """
    Handles the public submission of a feedback form by a Fellow.
    """
    feedback_form = get_object_or_404(FeedbackForm, id=form_id)
    training_space = feedback_form.training_space

    if request.method == "POST":
        # 1. Capture the Fellow (Assuming they are logged in)
        fellow = getattr(request.user, 'fellow_profile', None)

        # 2. Create the FormSession (The 'Receipt' of the submission)
        session = FormSession.objects.create(
            fellow=fellow,
            training_space=training_space,
            feedback=feedback_form,
            is_submitted=True
        )

        # 3. Loop through all questions in the form and save answers
        for section in feedback_form.sections.all():
            for question in section.questions.all():
                # Get the answer from the POST data based on question ID
                answer_text = request.POST.get(f'question_{question.id}')

                if answer_text:
                    FormAnswer.objects.create(
                        session=session,
                        question=question,
                        answer_text=answer_text,
                        # If it's a Likert/Scale question, save as score
                        score_value=int(answer_text) if question.is_likert else None
                    )

        messages.success(request, "Thank you! Your feedback has been recorded.")
        return render(request, 'meal/form_success.html')

    # GET: Display the form
    return render(request, 'meal/public_form.html', {
        'form': feedback_form,
        'training_space': training_space
    })

def submit_assessment(request, assessment_id):
    assessment = get_object_or_404(Assessment, id=assessment_id)

    if request.method == "POST":
        fellow = getattr(request.user, 'fellow_profile', None)

        # Create the session
        session = FormSession.objects.create(
            fellow=fellow,
            training_space=assessment.training_space,
            assessment=assessment,
            is_submitted=True
        )

        total_score = 0
        for question in assessment.questions.all():
            submitted_answer = request.POST.get(f'q_{question.id}')

            # Simple grading logic: compare submitted answer to answer_config
            # This assumes your answer_config stores the correct key
            is_correct = (submitted_answer == question.answer_config)
            score = question.total_marks if is_correct else 0
            total_score += score

            FormAnswer.objects.create(
                session=session,
                question_text=question.text, # Store text in case question changes later
                answer_text=submitted_answer,
                score_value=score
            )

        # Update session with final results
        session.final_score = total_score
        session.save()

        return render(request, 'meal/form_success.html', {'score': total_score})

    return render(request, 'meal/public_form.html', {'form': assessment, 'type': 'Assessment'})

def bulk_attendance_view(request, space_id):
    space = get_object_or_404(TrainingSpace, id=space_id)

    # 1. Who SHOULD be there? (Dynamic Logic)
    expected_fellows = space.get_expected_fellows().order_by('name')

    # 2. Who is ALREADY recorded?
    existing_records = Attendance.objects.filter(training_space=space).select_related('fellow')
    existing_map = {record.fellow.id: record for record in existing_records}

    # 3. Build the Merge List for the Template
    attendance_list = []
    for fellow in expected_fellows:
        record = existing_map.get(fellow.id)
        attendance_list.append({
            'fellow': fellow,
            'is_present': record.present if record else True, # Default to True (Smart Default)
            'exit_ticket': record.exit_ticket_score if record else 0,
            'has_record': record is not None
        })

    if request.method == "POST":
        # 4. Handle Bulk Save
        for item in attendance_list:
            fellow_id = str(item['fellow'].id)

            # Get form data
            is_present = request.POST.get(f'present_{fellow_id}') == 'on'
            score = request.POST.get(f'score_{fellow_id}', 0)

            # Create or Update
            Attendance.objects.update_or_create(
                training_space=space,
                fellow=item['fellow'],
                defaults={
                    'present': is_present,
                    'exit_ticket_score': int(score) if score else 0
                }
            )

        messages.success(request, f"Attendance updated for {space.title}")
        return redirect('dashboard') # Redirect back to your new dashboard

    context = {
        'space': space,
        'attendance_list': attendance_list
    }
    return render(request, 'meal/bulk_attendance.html', context)

# ------------------------------------------------------
# FORM BUILDER (Google Forms Clone)
# ------------------------------------------------------
@login_required
def form_builder(request, form_uuid):
    form = get_object_or_404(Form, uuid=form_uuid)
    # Prepare existing questions for Alpine.js
    questions = []
    for q in form.questions.all().order_by('order'):
        questions.append({
            'text': q.text,
            'type': q.question_type,
            'required': q.required,
            'choices': list(q.choices.values_list('text', flat=True)),
            'rows': list(q.grid_rows.values_list('text', flat=True)) # If using Multiple Choice Grid
        })

    return render(request, 'meal/form_builder.html', {
        'form': form,
        'questions_json': json.dumps(questions, cls=DjangoJSONEncoder)
    })

def start_form_session(request):
    if request.method == "POST":
        raw_code = request.POST.get('form_code', '').strip().upper()

        try:
            # 1. Parse the code (e.g., F-12)
            prefix, form_id = raw_code.split('-')

            # 2. Identify the Form
            feedback_form = None
            assessment = None

            if prefix == 'F':
                feedback_form = get_object_or_404(FeedbackForm, id=form_id)
            elif prefix == 'A':
                assessment = get_object_or_404(Assessment, id=form_id)
            else:
                raise ValueError("Invalid Prefix")

            # 3. Check for existing session (Anti-Double-Submission)
            # Assuming request.user.fellow exists
            existing = FormSession.objects.filter(
                fellow=request.user.fellow,
                feedback_form=feedback_form,
                assessment=assessment,
                is_submitted=True
            ).exists()

            if existing:
                messages.error(request, "You have already submitted this form.")
                return redirect('dashboard')

            # 4. Create or get active session
            session, created = FormSession.objects.get_or_create(
                fellow=request.user.fellow,
                feedback_form=feedback_form,
                assessment=assessment,
                is_submitted=False
            )

            return redirect('form_runner', session_uuid=session.uuid)

        except Exception:
            messages.error(request, "Invalid Form Code. Please check and try again.")

    return render(request, 'meal/enter_code.html')

# meal/views.py
@csrf_exempt
def save_answer_ajax(request):
    data = json.loads(request.body)
    session = get_object_or_404(FormSession, uuid=data['session_uuid'])

    # Logic to update or create FormAnswer
    answer, created = FormAnswer.objects.update_or_create(
        session=session,
        feedback_question_id=data.get('question_id'),
        defaults={
            'answer': data['value'],
            'score_value': data.get('score', 0)
        }
    )
    return JsonResponse({'status': 'saved'})

# 1. API to add image
@login_required
@csrf_exempt
def api_upload_image(request):
    """
    Handles async image uploads from the Form Builder.
    Returns the URL of the uploaded file.
    """
    if request.method == "POST" and request.FILES.get('file'):
        uploaded_file = request.FILES['file']

        # Save securely
        from django.core.files.storage import default_storage
        from django.core.files.base import ContentFile

        # Determine path based on type (banner vs question)
        upload_type = request.POST.get('type', 'question')
        path = f"form_uploads/{upload_type}/{uploaded_file.name}"

        saved_path = default_storage.save(path, ContentFile(uploaded_file.read()))
        file_url = default_storage.url(saved_path)

        return JsonResponse({'status': 'success', 'url': file_url})

    return JsonResponse({'status': 'error'}, status=400)

# 2. API to Save the Form (Called by JavaScript)
@login_required
@csrf_exempt
def api_save_form(request, form_uuid):
    if request.method == "POST":
        data = json.loads(request.body)
        form = get_object_or_404(Form, uuid=form_uuid)

        with transaction.atomic():
            # 1. Update Form Details
            form.title = data.get('title', form.title)
            form.description = data.get('description', '')
            form.theme_color = data.get('theme_color', '#673AB7') # Save Color
            form.save()

            # Process Questions
            # (Simplification: We delete existing and recreate to handle reordering/deletion easily)
            # In production, you might want to update existing IDs to preserve data
            form.questions.all().delete()

            for q_index, q_data in enumerate(data.get('questions', [])):
                question = Question.objects.create(
                    form=form,
                    text=q_data['text'],
                    question_type=q_data['type'],
                    required=q_data['required'],
                    order=q_index
                )

                # Save Choices (Columns)
                for c_index, c_text in enumerate(q_data.get('choices', [])):
                    Choice.objects.create(question=question, text=c_text, position=c_index)

                # Save Rows (For Grids)
                for r_index, r_text in enumerate(q_data.get('rows', [])):
                    GridRow.objects.create(question=question, text=r_text, position=r_index)

        return JsonResponse({'status': 'success'})
    return JsonResponse({'status': 'error'}, status=400)


# ------------------------------------------------------
# 2. SCHEDULED SESSIONS (Navbar Link)
# ------------------------------------------------------
@login_required
def scheduled_sessions(request):
    """List sessions with assigned facilitators"""
    # Filter: Must have a facilitator assigned
    sessions = TrainingSpace.objects.filter(
        assigned_facilitators__isnull=False
    ).select_related('outcome', 'vision_statement').distinct().order_by('date', 'start_time')

    return render(request, 'meal/scheduled_sessions.html', {'sessions': sessions})

# ------------------------------------------------------
# 3. VISION PROGRESS (Navbar Link)
# ------------------------------------------------------
@login_required
def vision_progress(request):
    user = request.user
    staff_profile = Staff.objects.filter(email=user.email).first()

    # 1. Determine Scope of Fellows
    if user.is_superuser:
        fellows = Fellow.objects.all()
    elif staff_profile and staff_profile.role == 'Coach':
        fellows = Fellow.objects.filter(coach=staff_profile.name)
    else:
        fellows = Fellow.objects.none() # Facilitators usually don't track long-term vision progress per fellow

    outcomes = VisionOutcome.objects.all()
    progress_data = []

    for f in fellows:
        row = {'fellow': f, 'scores': []}
        for o in outcomes:
            # Logic: Find all behaviors linked to this Vision Outcome via Training Spaces
            # Assuming: VisionOutcome -> TrainingSpace -> BehavioralOutcome
            # Note: You said behaviors are in Outcome linked to TrainingSpace.
            # Adjust query path based on exact model relations.

            related_behaviors = BehavioralOutcome.objects.filter(training_space__outcome__vision_outcome=o)
            total_b = related_behaviors.count()

            if total_b > 0:
                yes_count = FellowBehavioralTracking.objects.filter(
                    fellow=f,
                    behavior__in=related_behaviors,
                    achieved=True
                ).count()
                pct = int((yes_count / total_b) * 100)
            else:
                pct = 0 # No behaviors defined for this outcome yet

            row['scores'].append({'pct': pct, 'statement': o.description})
        progress_data.append(row)

    return render(request, 'meal/vision_progress.html', {
        'outcomes': outcomes,
        'progress_data': progress_data
    })


@login_required
def fellow_deep_dive(request, fellow_id):
    fellow = get_object_or_404(Fellow, pk=fellow_id)

    # 1. Gather Profile Data
    attendance_qs = Attendance.objects.filter(fellow=fellow).select_related('training_space')
    # Use your existing get_total_students helper
    total_students = fellow.get_total_students()

    training_data = []
    for att in attendance_qs:
        # Find the exit ticket (Assessment) session for this specific training space
        session = FormSession.objects.filter(
            fellow=fellow,
            training_space=att.training_space,
            assessment__isnull=False # Only look for assessments
        ).first()

        score = "N/A"
        if session and session.is_submitted:
            # Aggregate score from FormAnswers
            total = session.answers.aggregate(Sum('score_value'))['score_value__sum']
            score = f"{total or 0}"

        training_data.append({
            'space': att.training_space,
            'present': att.present,
            'score': score,
            'session': session
        })
    # 2. Gather Behavioral Outcomes grouped by Training Space
    # We look at outcomes linked to the sessions this fellow attended
    outcomes = VisionOutcome.objects.filter(
        training_spaces__attendance__fellow=fellow
    ).distinct()

    behavioral_records = []
    for outcome in outcomes:
        # Check if a tracking record already exists
        record = FellowBehavioralTracking.objects.filter(
            fellow=fellow,
            behavior__outcome=outcome
        ).first()

        behavioral_records.append({
            'outcome': outcome,
            'record': record, # This will be None if empty
            'space': outcome.training_spaces.first() # Linked session
        })

    context = {
        'fellow': fellow,
        'attendance': attendance_qs,
        'total_students': total_students,
        'behavioral_records': behavioral_records,
    }
    return render(request, 'meal/fellow_profile_detail.html', context)

@login_required
def track_behavior(request, fellow_id, behavior_id):
    fellow = get_object_or_404(Fellow, pk=fellow_id)
    behavior = get_object_or_404(BehavioralOutcome, id=behavior_id)

    # Get or create the record
    record, created = FellowBehavioralTracking.objects.get_or_create(
        fellow=fellow,
        behavior=behavior
    )

    if request.method == "POST":
        status = request.POST.get('status')
        record.achieved = (status == 'yes')
        record.evaluator = request.user  # Auto-capture the logged-in coach
        record.save()
        return redirect('fellow_deep_dive', fellow_id=fellow.id)

    return render(request, 'meal/behavior_toggle.html', {
        'fellow': fellow,
        'behavior': behavior,
        'record': record
    })

# ------------------------------------------------------
# 5. SCHEDULING CHECKER (For Public Forms)
# ------------------------------------------------------
def check_form_schedule(obj):
    """Helper to validate start/end times"""
    if obj.manual_open:
        return True, ""

    now = timezone.now() # GMT/UTC based on settings

    if obj.start_time and now < obj.start_time:
        return False, f"This form opens at {obj.start_time.strftime('%Y-%m-%d %H:%M UTC')}."

    if obj.end_time and now > obj.end_time:
        return False, "This form is closed."

    return True, ""

# Use this inside your existing public_exit_ticket view:
# is_open, msg = check_form_schedule(assessment)
# if not is_open: return render(request, 'error.html', {'message': msg})

# --- Result View (Fellow Side) ---

def assessment_result(request, submission_id):

    submission = get_object_or_404(Submission, id=submission_id)
    # Visibility Logic
    if not submission.assessment.release_grades:
        return render(request, 'meal/result_pending.html', {'message': "Grades are not released yet."})
    return render(request, 'meal/result_detail.html', {'submission': submission})

# ======================================
# PUBLIC EXIT TICKET
#=======================================
def public_exit_ticket(request, form_uuid):
    # 1. Fetch Assessment by UUID (Secure Link)
    # CHANGE 'Assessment' to 'Form' here if you haven't renamed your model yet
    assessment = get_object_or_404(Assessment, uuid=form_uuid)

    # Check scheduling
    if not assessment.is_active:
        return render(request, 'meal/error.html', {'message': 'This form is currently closed.'})

    # ---------------------------------------------------
    # 2. Login/Identity Check (PRESERVED)
    # ---------------------------------------------------
    fellow = None
    if request.user.is_staff or request.user.is_superuser:
        pass  # Admin Preview Mode
    elif 'fellow_id' not in request.session:
        if request.method == "POST" and 'email' in request.POST:
            email, phone = request.POST.get('email'), request.POST.get('phone')
            fellow_obj = Fellow.objects.filter(email__icontains=email, phone=phone).first()
            if fellow_obj:
                request.session['fellow_id'] = fellow_obj.id
                return redirect(request.path)
            else:
                return render(request, 'meal/login_form.html', {'error': 'Invalid Credentials.'})
        # Note: passed 'assessment' instead of 'form' to template
        return render(request, 'meal/login_form.html', {'assessment': assessment})
    else:
        fellow = Fellow.objects.get(id=request.session['fellow_id'])

    # ---------------------------------------------------
    # 3. Session & Anti-Cheat (PRESERVED)
    # ---------------------------------------------------
    submission = None
    if fellow:
        # CHANGE 'Submission' to 'FormSession' if using old models
        submission, created = Submission.objects.get_or_create(assessment=assessment, fellow=fellow)

        # Anti-Cheat Logic
        user_agent = request.META.get('HTTP_USER_AGENT', 'Unknown')
        try:
            # Check if you need to change 'submission' to 'session' based on your AntiCheat model
            ac_session, _ = AntiCheatSession.objects.get_or_create(submission=submission, defaults={'device_fingerprint': user_agent})

            if not ac_session.is_bypassed():
                if 'session_lock' not in request.session:
                    request.session['session_lock'] = user_agent
                    if ac_session.device_fingerprint != user_agent:
                        ac_session.device_fingerprint = user_agent
                        ac_session.save()
                elif request.session['session_lock'] != user_agent:
                    return render(request, 'meal/error.html', {'message': 'Security Alert: Device switching prohibited.'})
        except NameError:
            pass # Skip if AntiCheat model isn't fully migrated

    # ---------------------------------------------------
    # 4. Handle Submission (NEW GRADING LOGIC)
    # ---------------------------------------------------
    if request.method == "POST":
        # Handle Security Violation Report (AJAX)
        if 'violation' in request.POST and submission:
            Violation.objects.create(submission=submission, violation_type=request.POST['violation'])
            return JsonResponse({'status': 'logged'})

        # Skip login POSTs
        if 'email' in request.POST:
            pass

        total_score_gained = 0
        total_possible = 0

        # Loop through ALL questions (ensures skipped questions count as 0)
        for question in assessment.questions.all():
            total_possible += question.total_marks
            marks_gained = 0
            is_correct = False
            user_response_data = None

            config = question.answer_config or {}

            # --- A. MULTIPLE CHOICE ---
            if question.question_type == 'MCQ':
                selected = request.POST.get(f'q_{question.id}')
                user_response_data = selected
                if selected == config.get('correct'):
                    marks_gained = question.total_marks
                    is_correct = True

            # --- B. CHECKBOX (Granular) ---
            elif question.question_type == 'CHECKBOX':
                selected_list = request.POST.getlist(f'q_{question.id}')
                user_response_data = selected_list
                current_q_score = 0
                # Sum marks for every correct option checked
                for option in selected_list:
                    if option in config:
                        current_q_score += config[option]

                # Cap at total marks
                marks_gained = min(current_q_score, question.total_marks)
                if marks_gained == question.total_marks:
                    is_correct = True

            # --- C. GRIDS (Row-by-Row) ---
            elif question.question_type in ['GRID_RADIO', 'GRID_CHECK']:
                grid_response = {}
                rows = question.structure.get('rows', [])
                current_q_score = 0

                for row in rows:
                    row_key = f'q_{question.id}_row_{row}'
                    if question.question_type == 'GRID_RADIO':
                        val = request.POST.get(row_key)
                        if val:
                            grid_response[row] = val
                            if row in config and val in config[row]:
                                current_q_score += config[row][val]
                    elif question.question_type == 'GRID_CHECK':
                        vals = request.POST.getlist(row_key)
                        if vals:
                            grid_response[row] = vals
                            if row in config:
                                for v in vals:
                                    if v in config[row]:
                                        current_q_score += config[row][v]

                user_response_data = grid_response
                marks_gained = min(current_q_score, question.total_marks)
                if marks_gained >= question.total_marks:
                    is_correct = True

            # --- D. TEXT / PARAGRAPH ---
            elif question.question_type in ['SHORT_TEXT', 'LONG_TEXT']:
                user_response_data = request.POST.get(f'q_{question.id}')
                marks_gained = 0 # Text questions usually require manual grading

            # SAVE RESPONSE (Only if real fellow)
            if submission:
                # CHANGE 'Response' to 'FormAnswer' if using old models
                Response.objects.update_or_create(
                    submission=submission,
                    question=question,
                    defaults={
                        'answer_data': user_response_data,
                        'marks_obtained': marks_gained,
                        'is_correct': is_correct
                    }
                )

            total_score_gained += marks_gained

        # FINAL SUBMISSION UPDATES
        if submission:
            submission.total_score = total_score_gained
            submission.max_possible_score = total_possible
            submission.submitted_at = timezone.now()

            # Capture snapshot for filtering later
            if hasattr(fellow, 'school') and fellow.school:
                 submission.region_snapshot = fellow.school.thana.region
            submission.save()

            # UPDATE ATTENDANCE MODEL
            Attendance.objects.update_or_create(
                fellow=fellow,
                training_space=assessment.training_space,
                defaults={
                    'present': True,
                    'exit_ticket_score': total_score_gained
                }
            )
            # CHANGE: redirect to the new result view
            return redirect('assessment_result', submission_id=submission.id)
        else:
            return render(request, 'meal/landing.html', {
                'success_message': f"PREVIEW: You scored {total_score_gained} / {total_possible}"
            })

    # ---------------------------------------------------
    # 5. Render Form
    # ---------------------------------------------------
    questions = assessment.questions.all().order_by('order')

    return render(request, 'meal/secure_form.html', {
        'assessment': assessment,
        'questions': questions,
        'fellow': fellow,
    })


# ------------------------------------------------------
# 1. FELLOW AUTH & DASHBOARD
# ------------------------------------------------------

def fellow_login(request):
    if request.method == "POST":
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        fellow = Fellow.objects.filter(email=email, phone=phone).first()

        if fellow:
            request.session['fellow_id'] = fellow.id
            return redirect('fellow_dashboard')
        else:
            return render(request, 'meal/login_form.html', {'error': "Invalid credentials"})

    return render(request, 'meal/login_form.html', {'is_portal_login': True})

def fellow_logout(request):
    request.session.flush()
    return redirect('landing_page')

def fellow_dashboard(request):
    if 'fellow_id' not in request.session:
        return redirect('fellow_login')

    fellow = Fellow.objects.get(id=request.session['fellow_id'])

    # 1. Logic for Exit Tickets (Assessments)
    # Assuming assessments are linked to training spaces the fellow is in
    # This logic depends on how you link Assessments to Fellows (via Space or Cohort)
    active_assessments = Assessment.objects.filter(is_active=True)

    submitted_assessment_ids = Submission.objects.filter(fellow=fellow).values_list('assessment_id', flat=True)

    due_assessments = active_assessments.exclude(id__in=submitted_assessment_ids)
    completed_assessments = Submission.objects.filter(fellow=fellow).order_by('-submitted_at')

    # 2. Logic for Feedback Forms
    active_feedback = FeedbackForm.objects.filter(is_active=True)
    completed_feedback_ids = FeedbackCompletionLog.objects.filter(fellow=fellow).values_list('form_id', flat=True)

    due_feedback = active_feedback.exclude(id__in=completed_feedback_ids)
    completed_feedback_log = FeedbackCompletionLog.objects.filter(fellow=fellow)

    return render(request, 'meal/fellow_dashboard.html', {
        'fellow': fellow,
        'due_assessments': due_assessments,
        'completed_assessments': completed_assessments,
        'due_feedback': due_feedback,
        'completed_feedback_log': completed_feedback_log
    })

# ------------------------------------------------------
# 2. FEEDBACK FORM SUBMISSION
# ------------------------------------------------------

def take_feedback(request, form_id):
    form_obj = get_object_or_404(FeedbackForm, id=form_id)

    # Identity Check (Optional context, but anonymity preserved in storage)
    fellow = None
    if 'fellow_id' in request.session:
        fellow = Fellow.objects.get(id=request.session['fellow_id'])

    if request.method == "POST":
        # 1. Create Submission Container
        submission = FeedbackSubmission.objects.create(
            form=form_obj,
            device_fingerprint=request.META.get('HTTP_USER_AGENT', 'Unknown'),
            # Snapshot demographics
            region_snapshot=fellow.school.thana.region if fellow else "Unknown",
            coach_snapshot=fellow.coach if fellow else "Unknown",
            # Only link Fellow ID if NOT anonymous
            fellow=fellow if not form_obj.is_anonymous else None
        )

        # 2. Process Questions
        for key, value in request.POST.items():
            if key.startswith('q_'):
                q_id = key.split('_')[1]
                question = FeedbackQuestion.objects.get(id=q_id)

                score_val = None
                text_val = ""

                if question.is_likert:
                    score_val = float(value) if value else 0
                else:
                    text_val = value

                FeedbackResponse.objects.create(
                    submission=submission,
                    question=question,
                    score_value=score_val,
                    text_value=text_val
                )

        # 3. Log Completion (Separately) to clear "Due" status
        if fellow:
            FeedbackCompletionLog.objects.get_or_create(fellow=fellow, form=form_obj)

        return render(request, 'meal/form_success.html', {'space': {'title': form_obj.title}})

    return render(request, 'meal/take_feedback.html', {'form': form_obj})

# ------------------------------------------------------
# 3. ADMIN ANALYTICS VIEW
# ------------------------------------------------------
@user_passes_test(lambda u: u.is_staff)
def feedback_analytics(request, form_id=None):
    forms = FeedbackForm.objects.all()

    if not form_id:
        # If no form selected, show the list or the impact dashboard stats
        # GLOBAL TRAINING EFFECTIVITY CALCULATION
        effectivity_questions = FeedbackQuestion.objects.filter(question_category='EFFECTIVITY')
        global_responses = FeedbackResponse.objects.filter(question__in=effectivity_questions)

        # Calculate Logic: Count where score > threshold (assuming GT 2 for now)
        total = global_responses.count()
        positive = global_responses.filter(score_value__gt=2).count()
        global_te_percent = (positive / total * 100) if total > 0 else 0

        return render(request, 'meal/admin_analytics_home.html', {
            'forms': forms,
            'global_te_percent': round(global_te_percent, 1)
        })

    # Specific Form Analysis
    selected_form = get_object_or_404(FeedbackForm, id=form_id)
    submissions = FeedbackSubmission.objects.filter(form=selected_form)

    # -- Filters --
    region_filter = request.GET.get('region')
    coach_filter = request.GET.get('coach')
    if region_filter:
        submissions = submissions.filter(region_snapshot=region_filter)
    if coach_filter:
        submissions = submissions.filter(coach_snapshot=coach_filter)

    # -- Aggregation Logic --
    report_data = []

    for section in selected_form.sections.all():
        section_data = {'title': section.title, 'facilitator': section.facilitator_name, 'questions': []}

        for q in section.questions.all():
            responses = FeedbackResponse.objects.filter(submission__in=submissions, question=q)

            if q.is_likert:
                # Dynamic Logic based on model fields
                if q.calc_logic == 'GT':
                    numerator = responses.filter(score_value__gt=q.calc_threshold).count()
                elif q.calc_logic == 'GTE':
                    numerator = responses.filter(score_value__gte=q.calc_threshold).count()
                # ... add other logics ...
                else:
                    numerator = responses.filter(score_value__gt=2).count() # Default

                denom = responses.count()
                percentage = (numerator / denom * 100) if denom > 0 else 0
                avg_score = responses.aggregate(Avg('score_value'))['score_value__avg'] or 0

                section_data['questions'].append({
                    'text': q.text,
                    'type': 'Likert',
                    'percent_favorable': round(percentage, 1),
                    'average': round(avg_score, 2),
                    'count': denom
                })
            else:
                # Qualitative
                answers = responses.values_list('text_value', flat=True)
                section_data['questions'].append({
                    'text': q.text,
                    'type': 'Text',
                    'answers': answers
                })

        report_data.append(section_data)

    return render(request, 'meal/admin_analytics_detail.html', {
        'form': selected_form,
        'report_data': report_data,
        'total_submissions': submissions.count(),
        'forms': forms # For sidebar
    })

def submit_form_public(request, form_type, form_id):
    """Logic to handle public Feedback and Assessment submissions."""
    if form_type == 'feedback':
        form_obj = get_object_or_404(FeedbackForm, id=form_id)
        is_assessment = False
    else:
        form_obj = get_object_or_404(Assessment, id=form_id)
        is_assessment = True

    if request.method == "POST":
        # Identify the fellow (Assumes request.user has a fellow_profile)
        fellow = getattr(request.user, 'fellow_profile', None)

        # Create the Form Session record
        session = FormSession.objects.create(
            fellow=fellow,
            training_space=form_obj.training_space,
            feedback=form_obj if not is_assessment else None,
            assessment=form_obj if is_assessment else None,
            is_submitted=True
        )

        total_score = 0
        for key, value in request.POST.items():
            if key.startswith('question_'):
                q_id = key.split('_')[1]

                # Grading logic for Assessments
                current_score = 0
                if is_assessment:
                    try:
                        q_obj = Question.objects.get(id=q_id)
                        if value == q_obj.answer_config:
                            current_score = q_obj.total_marks
                            total_score += current_score
                    except Question.DoesNotExist:
                        continue

                FormAnswer.objects.create(
                    session=session,
                    answer_text=value,
                    score_value=current_score if is_assessment else (int(value) if value.isdigit() else None)
                )

        if is_assessment:
            session.final_score = total_score
            session.save()

        return render(request, 'meal/submission_success.html', {'form': form_obj, 'score': total_score})

    return render(request, 'meal/public_form.html', {
        'form': form_obj,
        'type': 'Assessment' if is_assessment else 'Feedback'
    })

# ------------------------------------------------------
# PDF EXPORT
# ------------------------------------------------------
@user_passes_test(is_admin)
def export_violation_report(request, space_id):
    space = get_object_or_404(TrainingSpace, id=space_id)
    # Violations linked to FormSession -> Form -> TrainingSpace
    violations = Violation.objects.filter(session__form__training_space=space).order_by('session__fellow__name', 'timestamp')

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Security_Report_{space.id}.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"Security Integrity Report: {space.title}", styles['Title']))
    elements.append(Paragraph(f"Session Date: {space.date}", styles['Normal']))
    elements.append(Paragraph(f"Total Violations: {violations.count()}", styles['Normal']))
    elements.append(Spacer(1, 20))

    data = [['Fellow Name', 'Violation Type', 'Timestamp']]
    for v in violations:
        data.append([
            v.session.fellow.name,
            v.violation_type,
            v.timestamp.strftime("%H:%M:%S")
        ])

    t = Table(data, colWidths=[200, 200, 100])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#252625")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
    ]))

    elements.append(t)
    doc.build(elements)
    return response

# ------------------------------------------------------
# BULK ATTENDANCE
# ------------------------------------------------------
@user_passes_test(is_admin)
def bulk_attendance(request, space_id):
    space = get_object_or_404(TrainingSpace, id=space_id)
    fellows = Fellow.objects.filter(status='Active').order_by('name')

    submissions = FormSession.objects.filter(
        form__title=space.title,
        is_submitted=True
    ).values_list('fellow_id', flat=True)

    if request.method == "POST":
        for fellow in fellows:
            # Check if this fellow was checked in the POST form
            is_present_in_post = request.POST.get(f"present_{fellow.id}") == "on"
            score_in_post = request.POST.get(f"score_{fellow.id}", 0)

            # Check if the manual checkbox differs from the auto-submission data
            has_submitted = fellow.id in submissions
            manual_override = (is_present_in_post != has_submitted)

            Attendance.objects.update_or_create(
                training_space=space,
                fellow=fellow,
                defaults={
                    'present': is_present_in_post,
                    'exit_ticket_score': score_in_post,
                    'is_override': manual_override
                }
            )
        messages.success(request, f"Attendance updated for {space.title}")
        return redirect('/admin/meal/trainingspace/')

    # 3. PRE-FILL DATA FOR THE TEMPLATE
    current_attendance = Attendance.objects.filter(training_space=space)
    att_dict = {a.fellow_id: a for a in current_attendance}

    fellow_data = []
    for f in fellows:
        att_record = att_dict.get(f.id)
        has_submitted = f.id in submissions

        # Logic: If no record exists, use submission data. If record exists, use record.
        is_present = att_record.present if att_record else has_submitted

        fellow_data.append({
            'id': f.id,
            'name': f.name,
            'region': f.region,
            'has_submitted': has_submitted,
            'is_present': is_present,
            'is_override': att_record.is_override if att_record else False,
            'score': att_record.exit_ticket_score if att_record else 0,
        })

    return render(request, 'meal/bulk_attendance.html', {
        'space': space,
        'fellow_data': fellow_data
    })


def export_session_report(request, space_id):
    space = get_object_or_404(TrainingSpace, id=space_id)
    # Get all submitted sessions for this space
    sessions = FormSession.objects.filter(training_space=space, is_submitted=True)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{space.title}_Report.csv"'

    writer = csv.writer(response)
    writer.writerow(['Fellow Name', 'Form Type', 'Total Score/Rating', 'Submission Date'])

    for s in sessions:
        form_type = "Assessment" if s.assessment else "Feedback"
        # For assessments we use final_score, for feedback we could use an average
        score = s.final_score if s.assessment else "Rating Recorded"
        writer.writerow([s.fellow.name, form_type, score, s.created_at])

    return response