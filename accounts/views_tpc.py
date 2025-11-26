from datetime import date
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from accounts.models import EventApplication, TPCApplication, Requirement

@login_required
def tpc_dashboard(request):
    if request.user.profile.role != "TPC":
        return redirect("login")


    applications = (
        TPCApplication.objects.filter(tpc=request.user)
        .select_related("event")
        .order_by("-id")
    )

    # Get IDs of events the TPC already applied to
    applied_event_ids = applications.values_list("event_id", flat=True)

    # Show events with status "Approved" or "Available"

    available_events = (
        EventApplication.objects.filter(status__in=["Approved", "Available"])
        .exclude(
            id__in=applied_event_ids
        )
        .order_by("start_date")
    )

    # Debugging 
    print(f"\n✅ TPC DASHBOARD for {request.user.username}")
    print("Applied event IDs:", list(applied_event_ids))
    print("Available events:", list(available_events.values_list("event_name", "status")))

    # Add property to track 
    today = date.today()
    for app in applications:
        app.is_past_due = hasattr(app, "resubmission_due") and app.resubmission_due and app.resubmission_due < today

    context = {
        "applications": applications,
        "available_events": available_events,
        "today": today,
    }

    return render(request, "dashboards/tpc_dashboard.html", context)





@login_required
def tpc_apply_event(request, event_id):
    if request.user.profile.role != "TPC":
        return redirect("login")

    event = get_object_or_404(EventApplication, id=event_id, status__in=["Approved", "Available"])

    # If an app already exists, reuse it for uploads
    existing = TPCApplication.objects.filter(event=event, tpc=request.user).first()

    if request.method == "POST":
        app = existing or TPCApplication.objects.create(
            tpc=request.user,
            event=event,
            eor_status="Pending",
            bao_status="Pending",
            payment_status="Locked",
        )

        # ✅ keep event status as-is
        if event.status not in ["Under Review", "Pending", "Re-submitted"]:
            EventApplication.objects.filter(id=event.id).update(status=event.status)

        # handle uploaded files from this page 
        uploads = {
            "List of Products & Prices": request.FILES.get("product_list"),
            "Mayor’s/Business Permit or Barangay Clearance": request.FILES.get("business_permit"),
            "Government ID / NBI Clearance": request.FILES.get("gov_id"),
            "Valid Keep Food Safe Certificate (if applicable)": request.FILES.get("kfs_cert"),
        }
        for desc, file in uploads.items():
            if file:
                Requirement.objects.create(
                    event=event,
                    tpc_application=app,
                    uploader=request.user,
                    file=file,
                    description=desc,
                    category="TPC",
                    status="Pending",
                )

        messages.success(request, f"Application submitted for '{event.event_name}'.")
        return redirect("tpc_dashboard")

    # GET → show the application/upload page
    return render(request, "dashboards/tpc_apply_event.html", {"event": event, "existing": existing})



# Upload Payment Proof
@login_required
def tpc_upload_payment(request, app_id):
    if request.user.profile.role != "TPC":
        return redirect("login")

    app = get_object_or_404(TPCApplication, id=app_id, tpc=request.user)

    if request.method == "POST" and request.FILES.get("payment_file"):
        app.payment_proof = request.FILES["payment_file"]
        app.payment_status = "Pending"
        app.save()
        messages.success(request, "Payment proof uploaded successfully.")
    else:
        messages.error(request, "No payment file uploaded.")

    return redirect("tpc_dashboard")


# Upload Requirements
@login_required
def tpc_upload_requirements(request, app_id):
    #TPC uploads requirement files after EOR approval.
    app = get_object_or_404(TPCApplication, id=app_id, tpc=request.user)

    # Security check: Only allow if EOR approved
    if app.eor_status != "Approved":
        messages.error(request, "You can only upload requirements after EOR approval.")
        return redirect("tpc_dashboard")

    if request.method == "POST":
        description = request.POST.get("description", "")
        uploaded_file = request.FILES.get("file")

        if not uploaded_file:
            messages.error(request, "Please attach a file before submitting.")
            return redirect("tpc_upload_requirements", app_id=app.id)

        Requirement.objects.create(
            event=app.event,
            uploader=request.user,
            file=uploaded_file,
            description=description,
            status="Pending"
        )

        app.bao_status = "Pending"  # Mark for BAO review
        app.save()

        messages.success(request, "Requirement uploaded successfully! Waiting for BAO review.")
        return redirect("tpc_dashboard")

    return render(request, "dashboards/tpc_upload_requirements.html", {"app": app})

@login_required
def tpc_pay_eor(request, app_id):
    """TPC view: Pay to EOR (shows multiple payment methods and upload proof)."""
    tpc_app = get_object_or_404(TPCApplication, id=app_id)
    event = tpc_app.event

    # Multiple payment images from related model
    eor_payment_details = event.payment_details.all()

    if request.method == "POST":
        proof = request.FILES.get("proof_of_payment")
        if proof:
            tpc_app.payment_proof = proof
            tpc_app.payment_status = "Paid"
            tpc_app.save(update_fields=["payment_proof", "payment_status"])
            messages.success(request, "✅ Payment proof uploaded successfully!")
            return redirect("tpc_dashboard")

    context = {
        "tpc_app": tpc_app,
        "event": event,
        "eor_payment_details": eor_payment_details,
    }
    return render(request, "dashboards/tpc_pay_eor.html", context)



