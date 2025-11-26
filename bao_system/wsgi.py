"""
WSGI config for bao_system project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application
# --- AUTO CREATE SUPERUSER ON STARTUP (for Render free plan) ---
from django.core.management import call_command

application = get_wsgi_application()

try:
    call_command("createsu")
except Exception as e:
    print("Skipping auto superuser creation:", e)
# ---------------------------------------------------------------


os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bao_system.settings')


