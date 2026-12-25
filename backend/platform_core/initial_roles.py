"""Race-safe first initialization, including callers inside an outer transaction."""
from django.db import IntegrityError, transaction


def get_or_initialize(model,lookup,create):
    existing=model.objects.select_related('role' if model.__name__=='PresetRole' else 'default_role').filter(**lookup).first()
    if existing:return existing
    for attempt in range(4):
        try:
            # A losing initializer rolls back its role and scope as well as its marker.
            with transaction.atomic():return create()
        except IntegrityError:
            existing=model.objects.select_related('role' if model.__name__=='PresetRole' else 'default_role').filter(**lookup).first()
            if existing:return existing
            if attempt==3:raise
