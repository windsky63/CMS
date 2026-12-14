from django.core import signing
from .rbac import require_permission
from pipecloud.services.dashboard_access import require_dashboard_access
from .business_tables import validate_fields, save_definition

SALT = 'pipecloud.table-proposal.v1'


def prepare(project, user, payload):
    require_permission(user,project,'form.design'); require_permission(user,project,'form.ai')
    name = str(payload.get('name') or '').strip()
    if not name or len(name) > 120: raise ValueError('请填写有效表名')
    fields = validate_fields(project, payload.get('fields'))
    config = {'name': name, 'fields': fields}
    owner = user.pk if user and user.is_authenticated else None
    return {'projectId': project.pk, 'config': config, 'token': signing.dumps({'projectId': project.pk, 'owner': owner, 'config': config}, salt=SALT, compress=True)}


def apply(project, user, token):
    require_permission(user,project,'form.design'); require_permission(user,project,'form.ai')
    payload = signing.loads(token, salt=SALT, max_age=3600)
    owner = user.pk if user and user.is_authenticated else None
    if payload['projectId'] != project.pk or payload['owner'] != owner: raise ValueError('草稿不属于当前项目或用户')
    return save_definition(project, payload['config'])
