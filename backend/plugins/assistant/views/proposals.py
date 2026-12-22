from django.core.signing import BadSignature

from pipecloud.services.business_tables import TableError, describe
from platform_core.form_api import form_api
from ..services.table_proposals import apply


@form_api({'POST'}, permission='form.ai')
def apply_proposal(request, project, body):
    token = body.get('token')
    if not isinstance(token, str) or not token:
        raise TableError('请提供建表草稿')
    try:
        table = apply(project, request.user, token)
    except BadSignature as exc:
        raise TableError('草稿已失效，请重新生成') from exc
    return {'table': describe(table)}
