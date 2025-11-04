from django.shortcuts import render
from django.contrib.auth.decorators import login_required

@login_required
def eor_dashboard(request):
    return render(request, 'dashboards/eor_dashboard.html')

@login_required
def tpc_dashboard(request):
    return render(request, 'dashboards/tpc_dashboard.html')

@login_required
def bao_dashboard(request):
    return render(request, 'dashboards/bao_dashboard.html')

