"""Initialization presets; existing role names, permissions and scopes are never overwritten."""
import json
from pathlib import Path
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from pipecloud.models import AccessRole
from .models import AccountRole, PresetRole, RoleScopePolicy


def ensure():
    from .initial_roles import get_or_initialize
    def create():
        data = json.loads((Path(settings.BASE_DIR) / 'initial_data/platform/v1/roles.json').read_text(encoding='utf-8'))['administrator']
        name, number = data['name'], 1
        while AccessRole.objects.filter(name=name).exists():
            number += 1;name = f'{data["name"]}（预设 {number}）'
        role = AccessRole.objects.create(name=name, permissions=data['permissions'], builtin=True)
        marker=PresetRole.objects.create(key='administrator', role=role)
        RoleScopePolicy.objects.create(role=role, all_applications=True)
        return marker
    return get_or_initialize(PresetRole,{'key':'administrator'},create).role


def role_id():
    return PresetRole.objects.filter(key='administrator').values_list('role_id', flat=True).first()


def global_codes(user, requested):
    if not user or not user.is_authenticated or not user.is_active: return set()
    requested = set(requested)
    if user.is_superuser: return requested
    roles = AccountRole.objects.filter(user=user).values_list('role__permissions', flat=True)
    return {code for permissions in roles for code in permissions if code in requested}


def global_allows(user, code):
    return code in global_codes(user, [code])

