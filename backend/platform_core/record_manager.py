from django.db import models
from django.db.models import Q


class LiveRecordManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(Q(platform_metadata__isnull=True) | Q(platform_metadata__deleted_at__isnull=True))
