from django.contrib import admin
from .models import Profile, EventApplication, Requirement, SoA, Payment, AuditLog, TPCApplication, EORPaymentDetail

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role')
    list_filter = ('role',)

@admin.register(EventApplication)
class EventApplicationAdmin(admin.ModelAdmin):
    list_display = ('event_name', 'eor', 'location', 'start_date', 'end_date', 'status')
    list_filter = ('status',)
    search_fields = ('event_name', 'eor__username')

@admin.register(Requirement)
class RequirementAdmin(admin.ModelAdmin):
    list_display = ('uploader', 'description', 'uploaded_at')
    search_fields = ('uploader__username', 'description')

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('related_soa', 'proof', 'status', 'uploaded_at')
    list_filter = ('status',)

@admin.register(SoA)
class SoAAdmin(admin.ModelAdmin):
    list_display = ('payment_code', 'eor', 'event', 'total_amount', 'issued_date')
    search_fields = ('payment_code', 'eor__username', 'event__event_name')

@admin.register(EORPaymentDetail)
class EORPaymentDetailAdmin(admin.ModelAdmin):
    list_display = ("event", "image", "uploaded_at")
    search_fields = ("event__event_name",)
    list_filter = ("uploaded_at",)

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("user", "action", "timestamp")
    search_fields = ("user__username", "action")

@admin.register(TPCApplication)
class TPCApplicationAdmin(admin.ModelAdmin):
    list_display = ("event", "tpc", "eor_status", "bao_status", "payment_status")
    list_filter = ("eor_status", "bao_status", "payment_status")
    search_fields = ("event__event_name", "tpc__username")