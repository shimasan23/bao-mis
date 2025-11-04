from django.urls import path
from . import views
from . import views_eor
from . import views_tpc
from accounts.views_tpc import tpc_dashboard


urlpatterns = [
    path('bao/create-event/', views.bao_create_event, name='bao_create_event'),
#BAO/GENERAL URLS

    path('register/', views.register, name='register'),
    path('login/', views.login_view, name='login'),
    path('dashboards/bao/', views.bao_dashboard, name='bao_dashboard'),
    path('logout/', views.logout_view, name='logout'),
    path('', views.home, name='home'),
    path('bao/create_soa/<int:event_id>/', views.create_soa, name='create_soa'),
    path('bao/upload-soa/<int:event_id>/', views.bao_upload_soa, name='bao_upload_soa'),  # ✅ add this line
    path('bao/reports/', views.bao_reports, name='bao_reports'),
    path('bao/verify_payment/<int:soa_id>/', views.bao_verify_payment, name='bao_verify_payment'),
    path('bao/export_csv/', views.bao_export_csv, name='bao_export_csv'),
    path('bao/audit-logs/', views.bao_audit_logs, name='bao_audit_logs'),
    path('receipt/<int:soa_id>/', views.download_receipt, name='download_receipt'),
    path("dashboards/bao/home/", views.bao_home, name="bao_home"),
    path("dashboards/bao/tpc/", views.bao_review_tpc_list, name="bao_review_tpc_list"),   
    path("dashboards/bao/tpc/<int:app_id>/", views.bao_review_tpc_requirements, name="bao_review_tpc_requirements"),
    path("bao/update-eor-amount/<int:event_id>/", views.update_eor_amount, name="update_eor_amount"),

# EOR URLs
    path('eor/dashboard/', views_eor.eor_dashboard, name='eor_dashboard'),
    path('eor/event/<int:event_id>/tpc_applications/', views_eor.eor_manage_tpc_applications, name='eor_manage_tpc_applications'),
    path('eor/', views_eor.eor_home, name='eor_home'),
    path('eor/create-event/', views_eor.eor_create_event, name='eor_create_event'),
    path('eor/manage-events/', views_eor.eor_manage_events, name='eor_manage_events'),
    path('eor/upload/', views_eor.upload_requirement, name='upload_requirement'),
    path("eor/resubmit-event/<int:event_id>/", views_eor.eor_resubmit_event, name="eor_resubmit_event"),
    path('eor/soa/upload/<int:soa_id>/', views_eor.eor_upload_payment_proof, name='eor_upload_payment_proof'),
    path('eor/manage-tpc-applications/<int:event_id>/', views_eor.eor_manage_tpc_applications, name='eor_manage_tpc_applications'),
    path('eor/pay-soa/', views_eor.eor_pay_soa_list, name='eor_pay_soa_list'),
    path('eor/pay-soa/<int:event_id>/', views_eor.eor_pay_soa_detail, name='eor_pay_soa_detail'),
    path('eor/tpc-payment-tracker/<int:event_id>/', views_eor.eor_tpc_payment_tracker, name='eor_tpc_payment_tracker'),


# TPC URLs
    # TPC URLs
    path('dashboards/tpc/', views_tpc.tpc_dashboard, name='tpc_dashboard'),
    path('tpc/apply/<int:event_id>/', views_tpc.tpc_apply_event, name='tpc_apply_event'),
    path('tpc/payment/upload/<int:app_id>/', views_tpc.tpc_upload_payment, name='tpc_upload_payment'),
    path('tpc/requirements/upload/<int:app_id>/', views_tpc.tpc_upload_requirements, name='tpc_upload_requirements'),
    path('tpc/pay-eor/<int:app_id>/', views_tpc.tpc_pay_eor, name='tpc_pay_eor'),
]

from django.shortcuts import redirect

def redirect_old_eor(request):
    event_id = request.GET.get('event_id', '')
    return redirect(f"/eor/dashboard/?event_id={event_id}")

urlpatterns += [
    path('dashboards/eor/', redirect_old_eor),
]




    

