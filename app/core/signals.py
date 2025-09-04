"""
Signal handlers for the core application.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.contrib.auth import get_user_model

User = get_user_model()


@receiver(post_save, sender=User)
def user_post_save(sender, instance, created, **kwargs):
    """Handle user creation."""
    if created:
        # Perform any post-user-creation tasks here
        # e.g., send welcome email, create user profile, etc.
        pass