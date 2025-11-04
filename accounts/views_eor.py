from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from .models import EventApplication, Requirement, TPCApplication, SoA, EORPaymentDetail
from datetime import date
from accounts.models import AuditLog, SoA, Payment


@login_required
def eor_home(request):
    return render(request, 'dashboards/eor_home.html')


@login_required
def eor_create_event(request):
    if request.user.profile.role != 'EOR':
        return redirect('login')

    if request.method == "POST":
        event_name = request.POST.get("event_name")
        location = request.POST.get("location")
        start_date = request.POST.get("start_date")
        end_date = request.POST.get("end_date")

        # 🟡 Create event record
        event = EventApplication.objects.create(
            eor=request.user,
            event_name=event_name,
            location=location,
            start_date=start_date,
            end_date=end_date,
            status="Under Review"
        )

        # 🧾 Regular EOR requirements
        file_fields = {
            "Approved Request from Building Administrator for Venue": request.FILES.get("building_request"),
            "Activity Permit (OVCSA)": request.FILES.get("activity_permit"),
            "Business Profile / Information on Existing Business": request.FILES.get("business_profile"),
            "Mayor’s / Business Permit": request.FILES.get("mayors_permit"),
            "Government ID (with picture and signature)": request.FILES.get("gov_id"),
        }

        for desc, f in file_fields.items():
            if f:
                Requirement.objects.create(
                    event=event,
                    uploader=request.user,
                    file=f,
                    description=desc,
                    category="EOR",
                    status="Pending"
                )

        # 🟢 NEW: Handle Multiple Payment Images (QR codes, GCash, BPI, etc.)
        if request.FILES.getlist("payment_images"):
            for image in request.FILES.getlist("payment_images"):
                EORPaymentDetail.objects.create(event=event, image=image)

        messages.success(request, "Event, requirements, and payment details submitted for BAO review.")
        return redirect("eor_manage_events")

    return render(request, "dashboards/eor_create_event.html")







@login_required
def eor_manage_events(request):
    events = EventApplication.objects.filter(eor=request.user).order_by('-id')
    return render(request, 'dashboards/eor_manage_events.html', {'events': events})


@login_required
def eor_dashboard(request):
    if request.user.profile.role != "EOR":
        return redirect("login")

    event_id = request.GET.get("event_id")
    event = None
    if event_id:
        event = get_object_or_404(EventApplication, id=event_id, eor=request.user)

    if event:
        requirements = Requirement.objects.filter(
            uploader=request.user,
            event=event
        ).order_by("-uploaded_at")
        issue_requirements = requirements.filter(status__in=["Rejected", "Needs Resubmission"])
    else:
        requirements = Requirement.objects.filter(uploader=request.user).order_by("-uploaded_at")
        issue_requirements = Requirement.objects.filter(
            uploader=request.user,
            status__in=["Rejected", "Needs Resubmission"]
        ).order_by("-uploaded_at")

    context = {
        "event": event,
        "requirements": requirements,
        "issue_requirements": issue_requirements,
        "today": date.today(),
    }
    return render(request, "dashboards/eor_dashboard.html", context)


@login_required
def upload_requirement(request):
    if request.method == "POST":
        event_id = request.GET.get("event_id")
        file = request.FILES.get("file")
        description = request.POST.get("description", "").strip()

        if not file or not description:
            messages.error(request, "Please provide both a file and a description.")
            return redirect(request.META.get("HTTP_REFERER", "eor_dashboard"))

        event = None
        if event_id:
            event = EventApplication.objects.filter(id=event_id, eor=request.user).first()
            if not event:
                messages.error(request, "Event not found or not yours.")
                return redirect("eor_manage_events")

        Requirement.objects.create(
            uploader=request.user,
            event=event,
            file=file,
            description=description,
            status="Pending",
        )

        if event:
            messages.success(request, f"Requirement uploaded for event {event.event_name}.")
            return redirect(f"/eor/dashboard/?event_id={event.id}")
        else:
            messages.success(request, "Requirement uploaded.")
            return redirect("eor_dashboard")

    return redirect("eor_dashboard")

from django.db import transaction
@login_required
@transaction.atomic
def eor_resubmit_event(request, event_id):
    event = get_object_or_404(EventApplication, id=event_id, eor=request.user)

    if request.method == 'POST':
        # 1️⃣ Iterate through all uploaded requirement files
        for key, file in request.FILES.items():
            if key.startswith('req_') and key.endswith('_file'):
                # Extract requirement ID from field name
                try:
                    req_id = int(key.split('_')[1])
                except ValueError:
                    continue  # Skip invalid keys

                req = get_object_or_404(Requirement, id=req_id, event=event)

                # 2️⃣ Replace old file with the newly uploaded one
                req.file = file
                req.status = 'Under Review'
                req.save()

        # 3️⃣ After resubmission, mark the entire event for BAO re-review
        event.status = 'Re-submitted'
        event.save()

        messages.success(
            request,
            f"Event '{event.event_name}' requirements successfully re-submitted for BAO review."
        )
        return redirect('eor_manage_events')

    # 4️⃣ If not POST, redirect back safely
    return redirect('eor_manage_events')


from django.http import JsonResponse

@login_required
def eor_manage_tpc_applications(request, event_id):
    event = get_object_or_404(EventApplication, id=event_id, eor=request.user)
    tpc_apps = TPCApplication.objects.filter(event=event)

    # ✅ Handle “Close Applications” button
    if request.POST.get("action") == "close_applications":
        event_id = request.POST.get("event_id")
        event = get_object_or_404(EventApplication, id=event_id)

        # ✅ Check if there are pending TPCs
        from django.db.models import Q
        pending = TPCApplication.objects.filter(
            event=event
        ).filter(~Q(eor_status="Rejected"), ~Q(bao_status="Approved"))

        rejected = TPCApplication.objects.filter(event=event, eor_status="Rejected")

        if pending.exists():
            return JsonResponse({
                "status": "blocked",
                "message": "You can only close when every TPC is either BAO-approved or EOR-rejected."
            })

        if rejected.exists() and not request.POST.get("confirm"):
            return JsonResponse({
                "status": "confirm_rejected",
                "message": f"There are {rejected.count()} rejected TPCs. Are you sure you want to close applications?"
            })

        # ✅ Close applications
        event.status = "Closed"
        event.save(update_fields=["status"])

        # 🟢 Log the closure
        AuditLog.objects.create(
            user=request.user,
            action="Closed applications for event",
            details=f"All TPCs under {event.event_name} finalized for SoA preparation."
        )

        return JsonResponse({
            "status": "success",
            "message": f"Applications for {event.event_name} have been closed successfully."
        })

    # ✅ Handle status change via AJAX
    if request.method == "POST" and request.headers.get("x-requested-with") == "XMLHttpRequest":
        app_id = request.POST.get("app_id")
        action = request.POST.get("action")
        remarks = request.POST.get("remarks", "")

        try:
            app = TPCApplication.objects.get(id=app_id)
            if action == "approve":
                app.eor_status = "Approved"
                app.eor_remarks = ""
            elif action == "reject":
                app.eor_status = "Rejected"
                app.eor_remarks = remarks
            app.save(update_fields=["eor_status", "eor_remarks"])
            return JsonResponse({
                "status": "success",
                "new_status": app.eor_status,
                "remarks": app.eor_remarks or ""
            })
        except TPCApplication.DoesNotExist:
            return JsonResponse({"status": "error", "message": "Application not found."})

    # ✅ Render template
    return render(request, "dashboards/eor_manage_tpc_applications.html", {
        "event": event,
        "tpc_apps": tpc_apps,
    })

@login_required
def eor_upload_payment_proof(request, soa_id):
    """Allows EOR to upload proof of payment for a specific Statement of Account."""
    soa = get_object_or_404(SoA, id=soa_id, eor=request.user)

    if request.method == 'POST' and 'proof_of_payment' in request.FILES:
        proof = request.FILES['proof_of_payment']

        # ✅ Create or update related Payment record
        payment, created = Payment.objects.get_or_create(soa=soa)
        payment.proof_of_payment = proof
        payment.status = 'Pending Verification'
        payment.save()

        messages.success(request, "✅ Payment proof uploaded successfully! Awaiting BAO verification.")
        return redirect('eor_manage_events')

    messages.error(request, "⚠️ No payment file uploaded. Please try again.")
    return redirect('eor_manage_events')

@login_required
def eor_pay_soa_list(request):
    if request.user.profile.role != "EOR":
        return redirect("login")

    events = EventApplication.objects.filter(
        eor=request.user, status__in=["For Payment", "Closed", "For TPC Payment"]
    ).order_by("-id")

    return render(request, "dashboards/eor_pay_soa_list.html", {"events": events})

@login_required
def eor_pay_soa_detail(request, event_id):
    event = get_object_or_404(EventApplication, id=event_id, eor=request.user)
    soa = SoA.objects.filter(event=event).first()
    payment = Payment.objects.filter(related_soa=soa).first() if soa else None

    # 💰 Issue Payment to Concessionaires
    if request.method == "POST" and "amount" in request.POST:
        amount = request.POST.get("amount")
        if not amount:
            messages.error(request, "Please enter a valid amount.")
            return redirect("eor_pay_soa_detail", event_id=event.id)

        if not soa:
            messages.error(request, "No SoA found for this event.")
            return redirect("eor_pay_soa_detail", event_id=event.id)

        soa.eor_issued_amount = amount
        soa.issued_by_eor = True
        soa.save(update_fields=["eor_issued_amount", "issued_by_eor"])

        event.status = "For TPC Payment"
        event.save(update_fields=["status"])

        messages.success(request, f"Amount ₱{amount} issued to concessionaires for {event.event_name}.")
        return redirect("eor_pay_soa_detail", event_id=event.id)

    # 🧾 Upload SoA Payment Proof to BAO
    elif request.method == "POST" and "proof_of_payment" in request.FILES:
        if not soa:
            messages.error(request, "No SoA found for this event.")
            return redirect("eor_pay_soa_detail", event_id=event.id)

        proof = request.FILES["proof_of_payment"]
        payment, _ = Payment.objects.get_or_create(related_soa=soa)
        payment.proof = proof
        payment.status = "Pending Verification"
        payment.save()

        soa.payment_status = "Paid"
        soa.save(update_fields=["payment_status"])

        messages.success(request, "✅ SoA payment proof uploaded successfully!")
        return redirect("eor_pay_soa_detail", event_id=event.id)

    return render(request, "dashboards/eor_pay_soa_detail.html", {"event": event, "soa": soa, "payment": payment})





@login_required
def eor_tpc_payment_tracker(request, event_id):
    event = get_object_or_404(EventApplication, id=event_id, eor=request.user)
    tpc_apps = TPCApplication.objects.filter(event=event)

    tpc_apps = TPCApplication.objects.filter(
        event=event,
        eor_status="Approved",
        bao_status="Approved"
    )
    # ✅ Handle AJAX (approve/remove)
    if request.method == "POST" and request.headers.get("x-requested-with") == "XMLHttpRequest":
        app_id = request.POST.get("app_id")
        action = request.POST.get("action")
        remarks = request.POST.get("remarks", "")

        try:
            app = TPCApplication.objects.get(id=app_id, event=event)
        except TPCApplication.DoesNotExist:
            return JsonResponse({"status": "error", "message": "TPC Application not found."})

        if action == "approve":
            app.eor_status = "Approved"
        elif action == "remove":
            app.eor_status = "Removed"
            app.eor_remarks = remarks or "No remarks provided."
        else:
            return JsonResponse({"status": "error", "message": "Invalid action."})

        app.save(update_fields=["eor_status", "eor_remarks"])

        return JsonResponse({"status": "success", "new_status": app.eor_status})

    # ✅ Render template normally
    return render(request, "dashboards/eor_tpc_payment_tracker.html", {
        "event": event,
        "tpc_apps": tpc_apps
    })


