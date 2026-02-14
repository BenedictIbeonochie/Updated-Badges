from django.core.management.base import BaseCommand
from badges.services.badge_definitions import BADGE_DEFINITIONS
from badges.models import BadgeDefinition


class Command(BaseCommand):
    help = "Load or update badge definitions"

    def handle(self, *args, **kwargs):
        for badge_type, data in BADGE_DEFINITIONS.items():
            obj, created = BadgeDefinition.objects.update_or_create(
                badge_type=data["badge_type"],
                defaults=data,
            )
            self.stdout.write(f"{'Created' if created else 'Updated'} badge {badge_type}")
