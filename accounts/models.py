from django.db import models
from django.contrib.auth.models import User

# -------------------------------
# PROFILE
# -------------------------------
class Profile(models.Model):
    ROLE_CHOICES = [
        ('BAO', 'BAO'),
        ('EOR', 'EOR'),
        ('TPC', 'TPC'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='EOR')

    def __str__(self):
        return f"{self.user.username} ({self.role})"


# -------------------------------
# EVENT APPLICATION
# -------------------------------
class EventApplication(models.Model):
    eor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="events")
    event_name = models.CharField(max_length=255)
    location = models.CharField(max_length=255)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=50, default="Under Review")
    remarks = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.event_name


# -------------------------------
# REQUIREMENTS
# -------------------------------
class Requirement(models.Model):
    event = models.ForeignKey(EventApplication, on_delete=models.CASCADE)
    uploader = models.ForeignKey(User, on_delete=models.CASCADE)
    file = models.FileField(upload_to="requirements/")
    description = models.TextField()
    category = models.CharField(max_length=50, default="EOR")
    status = models.CharField(max_length=50, default="Pending")
    remarks = models.TextField(blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.description} ({self.status})"


# -------------------------------
# STATEMENT OF ACCOUNT
# -------------------------------
# models.py
class SoA(models.Model):
    eor = models.ForeignKey(User, on_delete=models.CASCADE)
    event = models.ForeignKey(EventApplication, on_delete=models.CASCADE)
    payment_code = models.CharField(max_length=50)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    issued_date = models.DateField(auto_now_add=True)
    payment_status = models.CharField(max_length=50, default="Pending")
    soa_file = models.FileField(upload_to="soa_uploads/", blank=True, null=True)
    issued_by_eor = models.BooleanField(default=False)
    eor_issued_amount = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)  # ✅ new field

    def __str__(self):
        return f"SoA {self.payment_code}"



# -------------------------------
# PAYMENT
# -------------------------------
class Payment(models.Model):
    related_soa = models.ForeignKey(SoA, on_delete=models.CASCADE)
    proof = models.FileField(upload_to="payments/", blank=True, null=True)
    status = models.CharField(max_length=50, default="Pending")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment for {self.related_soa.payment_code}"


# -------------------------------
# AUDIT LOG
# -------------------------------
class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=255)
    timestamp = models.DateTimeField(auto_now_add=True)
    details = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.user} - {self.action}"


# -------------------------------
# TPC APPLICATION
# -------------------------------
class TPCApplication(models.Model):
    event = models.ForeignKey(EventApplication, on_delete=models.CASCADE, related_name="tpc_applications")
    tpc = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tpc_applications")
    eor_status = models.CharField(max_length=50, default="Pending")
    bao_status = models.CharField(max_length=50, default="Pending")
    payment_proof = models.FileField(upload_to="tpc_payments/", blank=True, null=True)
    payment_status = models.CharField(max_length=50, default="Unpaid")
    
    # 🟢 NEW: EOR Remarks field (to fix error)
    eor_remarks = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.tpc.username} for {self.event.event_name}"



# -------------------------------
# EOR PAYMENT DETAIL (MULTIPLE IMAGES)
# -------------------------------
class EORPaymentDetail(models.Model):
    event = models.ForeignKey(EventApplication, related_name="payment_details", on_delete=models.CASCADE)
    image = models.ImageField(upload_to="payment_details/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment image for {self.event.event_name}"

