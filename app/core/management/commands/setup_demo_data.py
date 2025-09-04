from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from app.organizations.models import Organization, OrganizationMember
from app.projects.models import Project, ProjectMember
from app.billing.models import SubscriptionPlan, Subscription
from django.utils import timezone
from datetime import timedelta

User = get_user_model()


class Command(BaseCommand):
    help = 'Set up demo data for development'

    def handle(self, *args, **options):
        self.stdout.write('Creating demo data...')
        
        # Create subscription plans
        plans = [
            {
                'name': 'Free',
                'plan_type': 'FREE',
                'price_monthly': 0,
                'price_yearly': 0,
                'max_users': 3,
                'max_projects': 2,
                'max_storage_gb': 1,
                'features': ['basic_support']
            },
            {
                'name': 'Starter',
                'plan_type': 'STARTER',
                'price_monthly': 29,
                'price_yearly': 290,
                'max_users': 10,
                'max_projects': 10,
                'max_storage_gb': 10,
                'features': ['basic_support', 'api_access']
            },
            {
                'name': 'Professional',
                'plan_type': 'PROFESSIONAL',
                'price_monthly': 99,
                'price_yearly': 990,
                'max_users': 50,
                'max_projects': 100,
                'max_storage_gb': 100,
                'features': ['priority_support', 'api_access', 'advanced_analytics']
            }
        ]
        
        for plan_data in plans:
            plan, created = SubscriptionPlan.objects.get_or_create(
                plan_type=plan_data['plan_type'],
                defaults=plan_data
            )
            if created:
                self.stdout.write(f'Created plan: {plan.name}')
        
        # Create demo users and organizations
        demo_users = [
            {
                'email': 'admin@example.com',
                'first_name': 'Admin',
                'last_name': 'User',
                'org_name': 'Acme Corporation'
            },
            {
                'email': 'user@example.com',
                'first_name': 'Regular',
                'last_name': 'User',
                'org_name': 'Startup Inc'
            }
        ]
        
        for user_data in demo_users:
            user, created = User.objects.get_or_create(
                email=user_data['email'],
                defaults={
                    'first_name': user_data['first_name'],
                    'last_name': user_data['last_name'],
                    'is_active': True
                }
            )
            if created:
                user.set_password('demo123')
                user.save()
                self.stdout.write(f'Created user: {user.email}')
            
            # Create organization
            org, created = Organization.objects.get_or_create(
                name=user_data['org_name'],
                defaults={'created_by': user}
            )
            if created:
                self.stdout.write(f'Created organization: {org.name}')
            
            # Add user as owner
            membership, created = OrganizationMember.objects.get_or_create(
                organization=org,
                user=user,
                defaults={'role': 'OWNER'}
            )
            
            # Create free subscription
            free_plan = SubscriptionPlan.objects.get(plan_type='FREE')
            subscription, created = Subscription.objects.get_or_create(
                organization=org,
                defaults={
                    'plan': free_plan,
                    'status': 'ACTIVE',
                    'current_period_start': timezone.now(),
                    'current_period_end': timezone.now() + timedelta(days=30)
                }
            )
            
            # Create demo projects
            for i in range(2):
                project, created = Project.objects.get_or_create(
                    organization=org,
                    name=f'Demo Project {i+1}',
                    defaults={
                        'description': f'This is demo project {i+1}',
                        'created_by': user
                    }
                )
                if created:
                    ProjectMember.objects.create(
                        project=project,
                        user=user,
                        role='OWNER'
                    )
                    self.stdout.write(f'Created project: {project.name}')
        
        self.stdout.write(
            self.style.SUCCESS('Demo data created successfully!')
        )