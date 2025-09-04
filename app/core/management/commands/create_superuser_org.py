from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from app.organizations.models import Organization, Membership

User = get_user_model()


class Command(BaseCommand):
    help = 'Create a superuser with an organization'

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True, help='Superuser email')
        parser.add_argument('--password', required=True, help='Superuser password')
        parser.add_argument('--org-name', required=True, help='Organization name')

    def handle(self, *args, **options):
        email = options['email']
        password = options['password']
        org_name = options['org_name']

        # Create superuser
        if User.objects.filter(email=email).exists():
            self.stdout.write(
                self.style.ERROR(f'User with email {email} already exists')
            )
            return

        user = User.objects.create_superuser(
            username=email,  # Use email as username
            email=email,
            password=password,
            first_name='Super',
            last_name='Admin'
        )

        # Create organization
        org = Organization.objects.create(
            name=org_name,
            created_by=user
        )

        # Add user as owner
        Membership.objects.create(
            organization=org,
            user=user,
            role='OWNER'
        )

        self.stdout.write(
            self.style.SUCCESS(
                f'Successfully created superuser {email} with organization {org_name}'
            )
        )