
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from accounts.models import Profile, EventApplication, TPCApplication, EORPaymentDetail
import os

class Command(BaseCommand):
    help = "Seed demo users and data (bao_admin, eor_test, tpc_test) and a sample event."

    def handle(self, *args, **kwargs):
        # Delete existing demo users if present
        for uname in ["bao_admin", "eor_test", "tpc_test", "tpc_test2"]:
            try:
                User.objects.get(username=uname).delete()
            except User.DoesNotExist:
                pass

        # Create users
        bao = User.objects.create_user(username="bao_admin", password="bao123", is_staff=True, is_superuser=True)
        eor = User.objects.create_user(username="eor_test", password="eor123")
        tpc = User.objects.create_user(username="tpc_test", password="tpc123")
        tpc2 = User.objects.create_user(username="tpc_test2", password="tpc123")

        Profile.objects.update_or_create(user=bao, defaults={"role":"BAO"})
        Profile.objects.update_or_create(user=eor, defaults={"role":"EOR"})
        Profile.objects.update_or_create(user=tpc, defaults={"role":"TPC"})
        Profile.objects.update_or_create(user=tpc2, defaults={"role":"TPC"})

        # Create demo event owned by EOR and mark Closed
        ev = EventApplication.objects.create(
            eor=eor,
            event_name="UPLB Bazaar 2025",
            description="Demo bazaar with food and merch stalls.",
            location="UPLB Grounds",
            start_date=timezone.now().date(),
            end_date=timezone.now().date(),
            status="Closed",
        )

        # Attach payment methods (use bundled placeholder if available)
        placeholder_path = "/mnt/data/13 (1).png"
        if os.path.exists(placeholder_path):
            with open(placeholder_path, "rb") as f:
                img = f.read()
            EORPaymentDetail.objects.create(event=ev, uploader=eor, file=ContentFile(img, name="payment1.png"))
            EORPaymentDetail.objects.create(event=ev, uploader=eor, file=ContentFile(img, name="payment2.png"))

        # Two approved TPC applications
        TPCApplication.objects.create(event=ev, tpc=tpc, eor_status="Approved", bao_status="Approved", payment_status="Locked")
        TPCApplication.objects.create(event=ev, tpc=tpc2, eor_status="Approved", bao_status="Approved", payment_status="Locked")

        # Set uniform issued amount so TPC page shows it
        ev.issued_amount = 1500
        ev.save(update_fields=["issued_amount"])

        self.stdout.write(self.style.SUCCESS("Seeded users: bao_admin/bao123, eor_test/eor123, tpc_test/tpc123, tpc_test2/tpc123; Event: UPLB Bazaar 2025"))
