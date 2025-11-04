from django.db.models.signals import post_save
from django.contrib.auth.models import User
from django.dispatch import receiver
from accounts.models import TPCApplication, EventApplication

@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    from accounts.models import Profile  # ✅ moved inside the function
    if created:
        Profile.objects.create(user=instance)

@receiver(post_save, sender=User)
def save_profile(sender, instance, **kwargs):
    from accounts.models import Profile  # ✅ moved inside the function
    if hasattr(instance, 'profile'):
        instance.profile.save()

@receiver(post_save, sender=TPCApplication)
def reopen_event_if_rejected(sender, instance, **kwargs):
    """
    If a TPC is rejected (by either EOR or BAO),
    reopen the event for new TPC applications — unless it’s closed/archived.
    """
    if instance.eor_status == "Rejected" or instance.bao_status == "Rejected":
        event = instance.event
        if event.status not in ["Closed", "Archived"]:
            event.status = "Available"
            event.save(update_fields=["status"])