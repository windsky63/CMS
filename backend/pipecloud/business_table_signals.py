from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from types import SimpleNamespace
from .models import BusinessTable


@receiver(post_delete, sender=BusinessTable)
def delete_business_storage(sender, instance, **kwargs):
    from .services.business_table_storage import drop_table
    snapshot = SimpleNamespace(pk=instance.pk, fields=instance.fields)
    transaction.on_commit(lambda: drop_table(snapshot))
