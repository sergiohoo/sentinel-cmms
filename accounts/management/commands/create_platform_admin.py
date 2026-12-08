"""Bootstrap command: create the first PLATFORM_ADMIN user."""
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = 'Create a PLATFORM_ADMIN user for initial bootstrap.'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True)
        parser.add_argument('--email', required=True)
        parser.add_argument('--password', required=True)
        parser.add_argument('--first-name', default='Platform')
        parser.add_argument('--last-name', default='Admin')
        parser.add_argument(
            '--superuser',
            action='store_true',
            help='Also grant Django superuser (full access to /admin/ native site).',
        )

    def handle(self, *args, **opts):
        username = opts['username']
        if User.objects.filter(username=username).exists():
            raise CommandError(f'User "{username}" already exists.')

        user = User.objects.create_user(
            username=username,
            email=opts['email'],
            password=opts['password'],
            first_name=opts['first_name'],
            last_name=opts['last_name'],
            role=User.Role.PLATFORM_ADMIN,
            is_staff=True,
            is_superuser=opts['superuser'],
        )
        self.stdout.write(self.style.SUCCESS(
            f'Created PLATFORM_ADMIN user "{user.username}" ({user.email}).'
        ))
