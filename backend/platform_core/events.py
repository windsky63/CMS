"""Transactional outbox with per-subscriber retries and database-locked delivery."""
import logging
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

_handlers = {}

def subscribe(event, key, handler):
    _handlers.setdefault(event, {})[key] = handler

def publish(event, **payload):
    from .models import Event, Delivery
    with transaction.atomic():
        record = Event.objects.create(name=event, payload=payload)
        deliveries = [Delivery(event=record, subscriber=key) for key in _handlers.get(event, {})]
        Delivery.objects.bulk_create(deliveries)
        def dispatch():
            try: process(event_id=record.pk)
            except Exception: logging.getLogger(__name__).exception('Outbox fast delivery failed; worker will retry')
        if deliveries:
            transaction.on_commit(dispatch)
    return record.pk


def publish_many(event, payloads):
    """Persist a bounded batch; subscribed events retain normal per-event dispatch.

    Unlike publish(), this operation does not return event IDs. MySQL need not
    return generated IDs for the unsubscribed bulk insert.
    """
    from .models import Event
    if not isinstance(payloads, list) or not 1 <= len(payloads) <= 500:
        raise ValueError('Event batches require 1 to 500 payloads')
    with transaction.atomic():
        if _handlers.get(event):
            for payload in payloads:
                publish(event, **payload)
        else:
            Event.objects.bulk_create([Event(name=event, payload=payload) for payload in payloads], batch_size=500)


def process(event_id=None, limit=100):
    from .models import Delivery, DeliveryAttempt
    now = timezone.now()
    query = Delivery.objects.filter(status='pending').filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
    runnable = Q(pk__in=[])
    for event, subscribers in _handlers.items():
        if subscribers:
            runnable |= Q(event__name=event, subscriber__in=list(subscribers))
    query = query.filter(runnable)
    if event_id is not None: query = query.filter(event_id=event_id)
    ids = list(query.order_by('id').values_list('id', flat=True)[:limit])
    completed = 0
    for pk in ids:
        with transaction.atomic():
            delivery = Delivery.objects.select_for_update(skip_locked=True).select_related('event').filter(pk=pk).first()
            if delivery is None: continue
            if delivery.status != 'pending' or delivery.next_attempt_at and delivery.next_attempt_at > timezone.now(): continue
            handler = _handlers.get(delivery.event.name, {}).get(delivery.subscriber)
            if handler is None: continue  # Disabled subscribers retain their durable backlog.
            delivery.attempts += 1
            try:
                with transaction.atomic(): handler(**delivery.event.payload)
            except Exception as exc:
                delivery.last_error = f'{type(exc).__name__}: {str(exc)[:1000]}'
                delivery.status = 'dead' if delivery.attempts >= 8 else 'pending'
                delivery.next_attempt_at = timezone.now() + timedelta(seconds=min(3600, 2 ** delivery.attempts))
                logging.getLogger(__name__).exception('Outbox delivery failed: %s', pk)
            else:
                delivery.status = 'done'; delivery.completed_at = timezone.now(); delivery.last_error = ''
                completed += 1
            delivery.save()
            DeliveryAttempt.objects.create(delivery=delivery,status=delivery.status,error=delivery.last_error)
    return completed
