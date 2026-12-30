from platform_core.role_access import permission_read
from django.core import signing
from pipecloud.services.rbac import require_permission
from pipecloud.services.business_tables import validate_fields, save_definition

SALT = 'pipecloud.table-proposal.v1'


def prepare(project, user, payload):
    with permission_read():
        require_permission(user,project,'form.design'); require_permission(user,project,'form.ai')
        from platform_core.role_access import require
        require(user, project, 'form.design', whole=True)
    name = str(payload.get('name') or '').strip()
    if not name or len(name) > 120: raise ValueError('请填写有效表名')
    fields = validate_fields(project, payload.get('fields'))
    config = {'name': name, 'fields': fields}
    owner = user.pk if user and user.is_authenticated else None
    return {'projectId': project.pk, 'config': config, 'token': signing.dumps({'projectId': project.pk, 'owner': owner, 'config': config}, salt=SALT, compress=True)}


def apply(project, user, token):
    with permission_read():
        require_permission(user,project,'form.design'); require_permission(user,project,'form.ai')
        from platform_core.role_access import require
        require(user, project, 'form.design', whole=True)
    payload = signing.loads(token, salt=SALT, max_age=3600)
    owner = user.pk if user and user.is_authenticated else None
    if payload['projectId'] != project.pk or payload['owner'] != owner: raise ValueError('草稿不属于当前项目或用户')
    return save_definition(project, payload['config'])
