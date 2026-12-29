"""Validate offsets before they reach database LIMIT/OFFSET clauses."""
from django.core.exceptions import ValidationError


def page_number(value, page_size=50):
    page = max(1, int(value))
    # Keep both the offset and upper slice bound within a signed 64-bit integer.
    if page > (2**63 - 1) // page_size:
        raise ValidationError('页码超出允许范围')
    return page
