from django.http import JsonResponse
from datetime import datetime, date, timedelta
import io
import csv
import pandas as pd
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Q
from django.http import HttpResponse, HttpResponseForbidden, FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from io import BytesIO
from collections import defaultdict
from accounts.models import TPCApplication
from .models import (
    Profile,
    EventApplication,
    SoA,
    Payment,
    TPCApplication,
    Requirement,
    AuditLog,
    EORPaymentDetail,
)
# ---------------------------
# Auth
# ---------------------------
def register(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')
        role = request.POST.get('role', '').strip()

        if password != confirm_password:
            messages.error(request, 'Passwords do not match')
            return render(request, 'accounts/register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already taken')
            return render(request, 'accounts/register.html')

        user = User.objects.create_user(username=username, password=password)
        # ensure exactly one profile
        Profile.objects.filter(user=user).delete()
        Profile.objects.update_or_create(user=user, defaults={'role': role})
        messages.success(request, 'Account created successfully!')
        return redirect('login')

    return render(request, 'accounts/register.html')


def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "")
        password = request.POST.get("password", "")

        user = authenticate(request, username=username, password=password)
        if not user:
            messages.error(request, "Invalid username or password.")
            return redirect("login")

        login(request, user)
        try:
            profile = Profile.objects.get(user=user)
        except Profile.DoesNotExist:
            messages.error(request, "Profile not found for this user.")
            return redirect("login")

        if profile.role == 'EOR':
            return redirect('eor_home')
        elif profile.role == 'TPC':
            return redirect('tpc_dashboard')
        elif profile.role == 'BAO':
            return redirect('bao_home')

        messages.error(request, "Invalid role assigned to this user.")
        return redirect('login')

    return render(request, "accounts/login.html")


def logout_view(request):
    logout(request)
    return redirect('login')


def home(request):
    if request.user.is_authenticated:
        role = request.user.profile.role
        if role == 'EOR':
            return redirect('eor_dashboard')
        elif role == 'TPC':
            return redirect('tpc_dashboard')
        elif role == 'BAO':
            return redirect('bao_home')
    return redirect('login')  # ✅ redirect to login if not authenticated



# ---------------------------
# EOR dashboard (simple version)
# ---------------------------


from django.utils import timezone

@login_required
def bao_dashboard(request):
    """BAO main dashboard: handle event + requirement AJAX updates, and render lists."""

    if request.method == "POST" and request.POST.get("action") == "verify_payment":
        payment_id = request.POST.get("payment_id")
        payment = get_object_or_404(Payment, id=payment_id)

        # ✅ Mark payment verified
        payment.status = "Verified"
        payment.save(update_fields=["status"])

        # ✅ Update SoA
        soa = payment.related_soa
        soa.payment_status = "Verified"
        soa.save(update_fields=["payment_status"])

        # ✅ Fetch fresh event from DB to avoid stale cache
        event = EventApplication.objects.get(id=soa.event.id)
        event.status = "Archived"
        event.save(update_fields=["status"])

        messages.success(request, f"✅ Payment for {event.event_name} verified and archived successfully.")
        return redirect("bao_dashboard")


    # ---------------------------- POST (AJAX/actions) ----------------------------
    if request.method == "POST":
        event_id = request.POST.get("event_id")
        req_id = request.POST.get("req_id")
        action = (request.POST.get("action") or "").strip().lower()
        remarks = request.POST.get("remarks", "")
        is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"

        # 1️⃣ Requirement-level Approve / Reject
        if req_id:
            try:
                req = Requirement.objects.get(id=req_id)
            except Requirement.DoesNotExist:
                msg = {"status": "error", "message": "Requirement not found."}
                return JsonResponse(msg) if is_ajax else redirect("bao_dashboard")

            req.remarks = remarks
            if action in ["approve", "approved"]:
                req.status = "Approved"
            elif action in ["reject", "rejected"]:
                req.status = "Rejected"
            elif action in ["needs resubmission", "resubmit", "needs_resubmission"]:
                req.status = "Needs Resubmission"
            else:
                req.status = "Pending"
            req.save()

            if is_ajax:
                return JsonResponse({
                    "status": "success",
                    "new_status": req.status,
                    "remarks": req.remarks,
                })
            messages.success(request, f"Requirement '{req.description}' marked as {req.status}.")
            return redirect("bao_dashboard")

        # 2️⃣ Event-level Approve / Reject / Resubmit
        if event_id:
            try:
                event = EventApplication.objects.get(id=event_id)
            except EventApplication.DoesNotExist:
                msg = {"status": "error", "message": "Event not found."}
                return JsonResponse(msg) if is_ajax else redirect("bao_dashboard")

            # ✅ Handle SoA Upload
            if action == "upload_soa":
                soa_file = request.FILES.get("soa_file")
                if not soa_file:
                    return JsonResponse({"status": "error", "message": "No file uploaded."})
                event.soa_file = soa_file
                event.soa_uploaded_at = timezone.now()
                event.status = "For Payment"
                event.save(update_fields=["soa_file", "soa_uploaded_at", "status"])
                AuditLog.objects.create(
                    user=request.user,
                    action="Uploaded SoA",
                    related_event=event,
                    details=f"SoA uploaded for event {event.event_name}"
                )
                return JsonResponse({"status": "success", "message": "SoA uploaded successfully."})

            # ✅ Normal event status logic
            event.remarks = remarks
            event.reviewed_by_bao = request.user
            if action in ["approve", "approved"]:
                event.status = "Approved"
            elif action in ["reject", "rejected"]:
                event.status = "Rejected"
            elif action in ["needs resubmission", "resubmit", "needs_resubmission"]:
                event.status = "Needs Resubmission"
                event.requirement_set.filter(status="Rejected").update(status="Needs Resubmission")
            elif action in ["close", "closed", "Closed"]:
                event.status = "Closed"
            else:
                event.status = "Under Review"
            event.save()

            if is_ajax:
                return JsonResponse({
                    "status": "success",
                    "new_status": event.status,
                    "remarks": event.remarks,
                })
            messages.success(request, f"Event '{event.event_name}' updated as {event.status}.")
            return redirect("bao_dashboard")

        # Invalid POST
        return JsonResponse({"status": "error", "message": "Invalid POST data."}) if is_ajax else redirect("bao_dashboard")

    # ---------------------------- GET (Render Dashboard) ----------------------------
    search = request.GET.get("search", "")
    status = request.GET.get("status", "")

    all_events = EventApplication.objects.all().order_by("-id")
    if search:
        all_events = all_events.filter(
            Q(event_name__icontains=search) | Q(eor__username__icontains=search)
        )
    if status:
        all_events = all_events.filter(status__icontains=status)

    # ✅ Applications: pending or active
    active_events = all_events.filter(
        status__in=["Pending", "Under Review", "Approved", "For Payment", "Rejected", "Closed", "For TPC Payment", "For Payment"]
    )

    # ✅ Re-submissions: explicitly match real DB values
    resubmitted_events = all_events.filter(
        status__in=["Re-submitted", "Needs Resubmission"]
    )

    # ✅ Archived: finalized or closed
    archived_events = all_events.filter(status__in=["Archived"])

    soas = SoA.objects.all()
    payments = Payment.objects.select_related("related_soa__event", "related_soa__event__eor")
    active_count = EventApplication.objects.filter(
        status__in=["Pending", "Under Review", "Approved", "Rejected", "Closed", "For Payment", "For TPC Payment"]
    ).count()

    resubmit_count = EventApplication.objects.filter(
        status__in=["Re-submitted", "Needs Resubmission"]
    ).count()

    archived_count = EventApplication.objects.filter(
        status__in=["Archived"]
    ).count()

    payment_pending_count = Payment.objects.filter(status="Pending Verification").count()

    context = {
        "active_events": active_events,
        "resubmitted_events": resubmitted_events,
        "archived_events": archived_events,
        "soas": soas,
        "payments": payments,
        "total_events": all_events.count(),
        "total_soas": soas.count(),
        "total_payments": payments.filter(status="Verified").count(),
        "pending_soas": soas.filter(payment_status__in=["Pending", "", None]).count(),
        "active_count": active_count,
        "resubmit_count": resubmit_count,
        "archived_count": archived_count,
        "payment_pending_count": payment_pending_count,
    }

    return render(request, "dashboards/bao_dashboard.html", context)

# ---------------------------
# SoA create / upload / verify
# ---------------------------

@ login_required
def create_soa(request, event_id):
    if request.user.profile.role != 'BAO':
        return HttpResponseForbidden("You are not authorized to perform this action.")

    event = get_object_or_404(EventApplication, id=event_id)

    if SoA.objects.filter(event=event).exists():
        messages.warning(request, "An SoA already exists for this event.")
        return redirect('bao_dashboard')

    code = f"SOA{datetime.now().strftime('%Y%m%d%H%M%S')}"

    SoA.objects.create(
        payment_code=code,
        eor=event.eor,
        event=event,
        total_amount=0,  # adjust as needed
        issued_date=datetime.now().date()
    )

    messages.success(request, f"Statement of Account {code} created successfully.")
    return redirect('bao_dashboard')


@login_required
def bao_upload_soa(request, event_id):
    # Guard: BAO only
    if getattr(request.user.profile, "role", None) != "BAO":
        return redirect("login")

    event = get_object_or_404(EventApplication, id=event_id)

    if request.method == "POST":
        file = request.FILES.get("soa_file")
        if not file:
            messages.error(request, "Please choose a file to upload.")
            return redirect("bao_dashboard")

        # Create or fetch the SoA for this event
        soa, created = SoA.objects.get_or_create(
            event=event,
            defaults={
                "eor": event.eor,
                "payment_code": f"SOA-{event.id}",
                "total_amount": Decimal("0.00"),
            },
        )

        # (Optional) remove old file if replacing
        if soa.soa_file:
            soa.soa_file.delete(save=False)

        # Attach/replace the file
        soa.soa_file = file
        soa.save(update_fields=["soa_file"])

        messages.success(
            request,
            "SoA uploaded successfully." if created else "SoA replaced successfully."
        )

    return redirect("bao_dashboard")


@login_required
def bao_verify_payment(request, soa_id):
    if request.user.profile.role != 'BAO':
        return redirect('login')

    soa = get_object_or_404(SoA, id=soa_id)
    soa.payment_status = "Verified"
    soa.save()

    messages.success(request, f"SoA {soa.payment_code} marked as Verified.")
    return redirect('bao_dashboard')


# ---------------------------
# Reports / export / receipts / audit logs
# ---------------------------

@login_required
def bao_reports(request):
    """BAO Event Reports filtered by event name, month, and year with export options."""
    # 🔒 Restrict to BAO only
    if request.user.profile.role != 'BAO':
        return redirect('login')

    # -------------------------------------------------------------------------
    # 🧭 Filters
    # -------------------------------------------------------------------------
    selected_name = request.GET.get('name', '').strip()
    selected_month = request.GET.get('month', '')
    selected_year = request.GET.get('year', '')
    export = request.GET.get('export', '')

    # 🟢 Archived events only
    events = EventApplication.objects.filter(status="Archived")

    # Apply filters
    if selected_name:
        events = events.filter(event_name__icontains=selected_name)
    if selected_month:
        try:
            events = events.filter(start_date__month=int(selected_month))
        except ValueError:
            pass
    if selected_year:
        try:
            events = events.filter(start_date__year=int(selected_year))
        except ValueError:
            pass

    events = events.order_by("start_date")

    # -------------------------------------------------------------------------
    # 🧮 Gather export data (with SoA issued amount)
    # -------------------------------------------------------------------------
    export_data = []
    total_issued = 0.0

    for e in events:
        soa = SoA.objects.filter(event=e).first()
        issued = float(soa.eor_issued_amount) if soa and soa.eor_issued_amount else 0.0
        total_issued += issued
        export_data.append({
            "Event Name": e.event_name,
            "Center": e.location,
            "Start Date": e.start_date.strftime("%b %d, %Y"),
            "End Date": e.end_date.strftime("%b %d, %Y"),
            "Status": e.status,
            "Issued Amount": issued,
        })

    # -------------------------------------------------------------------------
    # 📤 Excel Export (Total moved to top right)
    # -------------------------------------------------------------------------
    if export == 'excel':
        df = pd.DataFrame(export_data)

        # Create Excel in memory
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Archived Events')
            ws = writer.sheets['Archived Events']

            # Write TOTAL at top-right (H1, I1)
            ws['H1'] = "TOTAL ISSUED AMOUNT"
            ws['I1'] = f"₱{total_issued:,.2f}"

            # Make H1 bold
            from openpyxl.styles import Font
            ws['H1'].font = Font(bold=True)

        output.seek(0)
        response = HttpResponse(
            output,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = 'attachment; filename="ArchivedEventReports.xlsx"'
        return response


    # -------------------------------------------------------------------------
    # 📄 PDF Export (Filtered)
    # -------------------------------------------------------------------------
    elif export == 'pdf':
        buffer = io.BytesIO()
        p = canvas.Canvas(buffer, pagesize=letter)
        p.setFont("Helvetica-Bold", 12)
        p.drawString(180, 750, "Archived Event Reports Summary")
        p.setFont("Helvetica", 9)

        y = 720
        for e in export_data:
            line = f"{e['Event Name']} | {e['Center']} | {e['Start Date']} - {e['End Date']} | {e['Status']} | ₱{e['Issued Amount']:,.2f}"
            p.drawString(40, y, line)
            y -= 15
            if y < 50:
                p.showPage()
                p.setFont("Helvetica", 9)
                y = 750

        # Total line
        p.setFont("Helvetica-Bold", 10)
        p.drawString(40, y - 10, f"Total Issued Amount: ₱{total_issued:,.2f}")
        p.save()
        buffer.seek(0)
        return HttpResponse(buffer, content_type='application/pdf')

    # -------------------------------------------------------------------------
    # 📅 Dropdown data for months and years
    # -------------------------------------------------------------------------
    months = [
        {"num": i, "name": datetime(2000, i, 1).strftime("%B")}
        for i in range(1, 13)
    ]
    current_year = datetime.now().year
    years = list(range(2020, current_year + 2))

    # -------------------------------------------------------------------------
    # 🧩 Render Page
    # -------------------------------------------------------------------------
    context = {
        "events": events,
        "selected_name": selected_name,
        "selected_month": selected_month,
        "selected_year": selected_year,
        "months": months,
        "years": years,
    }
    return render(request, "dashboards/reports.html", context)



# -------------------------------------------------------------------------
# 🧾 Update Issued Amount (AJAX)
# -------------------------------------------------------------------------
@require_POST
@login_required
def update_eor_amount(request, event_id):
    """BAO manually records EOR-issued amount (one-time editable)."""
    if request.user.profile.role != 'BAO':
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)

    amount = request.POST.get("amount")
    try:
        event = EventApplication.objects.get(id=event_id)
        soa = SoA.objects.filter(event=event).first()
        if soa:
            soa.eor_issued_amount = amount
            soa.save(update_fields=["eor_issued_amount"])
            return JsonResponse({"status": "success", "amount": amount})
        else:
            return JsonResponse({"status": "error", "message": "No SoA found for this event."})
    except EventApplication.DoesNotExist:
        return JsonResponse({"status": "error", "message": "Event not found."})

@login_required
def bao_export_csv(request):
    if request.user.profile.role != 'BAO':
        return redirect('login')

    events = EventApplication.objects.filter(status="Archived").order_by("start_date")

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="ArchivedEventReports.csv"'

    writer = csv.writer(response)
    total = 0

    # Compute total issued
    for e in events:
        soa = SoA.objects.filter(event=e).first()
        issued = float(soa.eor_issued_amount) if soa and soa.eor_issued_amount else 0.0
        total += issued

    # 🟢 Write total first (top row)
    writer.writerow(["", "", "", "", "TOTAL ISSUED AMOUNT", f"₱{total:,.2f}"])
    writer.writerow([])  # empty spacer row

    # Write headers
    writer.writerow(["Event Name", "Center", "Start Date", "End Date", "Status", "Issued Amount"])

    # Write event rows
    for e in events:
        soa = SoA.objects.filter(event=e).first()
        issued = float(soa.eor_issued_amount) if soa and soa.eor_issued_amount else 0.0
        writer.writerow([
            e.event_name, e.location, e.start_date, e.end_date, e.status, f"{issued:.2f}"
        ])

    return response



@login_required
def bao_audit_logs(request):
    if request.user.profile.role != 'BAO':
        return redirect('login')

    logs = AuditLog.objects.all().order_by('-timestamp')
    return render(request, 'dashboards/audit_logs.html', {'logs': logs})


@login_required
def download_receipt(request, soa_id):
    """Generate a PDF receipt for an SoA payment."""
    soa = get_object_or_404(SoA, id=soa_id)

    if request.user.profile.role not in ["BAO", "EOR"]:
        messages.error(request, "You are not authorized to view this receipt.")
        return redirect("home")

    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=letter)

    # Header
    p.setFont("Helvetica-Bold", 14)
    p.drawString(200, 750, "Official Payment Receipt")

    # Details
    p.setFont("Helvetica", 11)
    y = 710
    p.drawString(50, y, f"Statement of Account: {soa.payment_code}"); y -= 20
    p.drawString(50, y, f"Event: {soa.event.event_name}"); y -= 20
    p.drawString(50, y, f"EOR: {soa.eor.username}"); y -= 20
    p.drawString(50, y, f"Total Amount: ₱{soa.total_amount:,.2f}"); y -= 20
    p.drawString(50, y, f"Payment Status: {soa.payment_status}"); y -= 20
    p.drawString(50, y, f"Issued Date: {soa.issued_date}"); y -= 40

    # Footer
    p.setFont("Helvetica-Oblique", 9)
    p.drawString(50, 100, "This is a system-generated receipt. No signature required.")
    p.drawString(50, 85, "© 2025 RTMIS | Bureau of Administrative Operations")

    p.showPage()
    p.save()
    buffer.seek(0)
    return FileResponse(buffer, as_attachment=True, filename=f"Receipt_{soa.payment_code}.pdf")

# -------------------------------
# 🏠 BAO HOME DASHBOARD
# -------------------------------
@login_required
def bao_home(request):
    """Summary dashboard for BAO"""
    if request.user.profile.role != "BAO":
        return redirect("login")

    from accounts.models import EventApplication, TPCApplication

    context = {
        "active_events_count": EventApplication.objects.filter(status__in=["Under Review", "Needs Resubmission"]).count(),
        "pending_tpc_count": TPCApplication.objects.filter(bao_status="Pending").count(),
        "approved_tpc_count": TPCApplication.objects.filter(bao_status="Approved").count(),
        "soas_issued": 0,  # placeholder if you don’t yet track SoA model
    }
    return render(request, "dashboards/bao_home.html", context)


# -------------------------------
# 👥 BAO – CONCESSIONAIRE APPLICATIONS LIST
# -------------------------------
@login_required
def bao_review_tpc_list(request):
    if request.user.profile.role != "BAO":
        return redirect("login")

    grouped_tpc_apps = defaultdict(list)
    tpc_apps = TPCApplication.objects.select_related("event", "tpc", "event__eor").filter(eor_status="Approved")

    for app in tpc_apps:
        grouped_tpc_apps[app.event].append(app)

    context = {"grouped_tpc_apps": dict(grouped_tpc_apps)}
    return render(request, "dashboards/bao_review_tpc_list.html", context)

from django.shortcuts import get_object_or_404

@login_required
def bao_review_tpc_requirements(request, app_id):
    # ✅ Fetch the TPCApplication first (for both GET and POST)
    app = get_object_or_404(TPCApplication, id=app_id)
    requirements = Requirement.objects.filter(event=app.event, uploader=app.tpc, category="TPC")

    # ✅ Handle Approve/Reject via AJAX POST
    if request.method == "POST":
        action = request.POST.get("action")
        remarks = request.POST.get("remarks", "")

        if action in ["approve", "reject"]:
            app.bao_status = "Approved" if action == "approve" else "Rejected"
            app.bao_remarks = remarks
            app.save()

            return JsonResponse({
                "status": "success",
                "new_status": app.bao_status,
                "remarks": app.bao_remarks,
            })

        return JsonResponse({"status": "error", "message": "Invalid action"})

    # ✅ Normal GET (display page)
    context = {
        "app": app,
        "requirements": requirements,
    }
    return render(request, "dashboards/bao_review_tpc_requirements.html", context)

@login_required
def bao_create_event(request):

    if request.user.profile.role == "BAO":
        messages.error(request, "BAO cannot create new events.")
        return redirect("bao_dashboard")

    """BAO can create events that go live immediately (no BAO approval needed)."""

    if request.method == "POST":
        event_name = request.POST.get("event_name")
        location = request.POST.get("location")
        start_date = request.POST.get("start_date")
        end_date = request.POST.get("end_date")

        if not all([event_name, location, start_date, end_date]):
            messages.error(request, "Please complete all required fields.")
            return redirect('bao_create_event')

        # Create EventApplication owned by BAO user and mark Approved
        event = EventApplication.objects.create(
            eor=request.user,
            event_name=event_name,
            location=location,
            start_date=start_date,
            end_date=end_date,
            status="Approved",
        )

        # Save multiple payment method images (jpg/png)
        files = request.FILES.getlist("payment_files")
        for f in files:
            if f.content_type.startswith("image/"):
                EORPaymentDetail.objects.create(event=event, uploader=request.user, file=f)

        messages.success(request, f"Event '{event.event_name}' created and published.")
        return redirect('bao_dashboard')

    return render(request, 'dashboards/bao_create_event.html')