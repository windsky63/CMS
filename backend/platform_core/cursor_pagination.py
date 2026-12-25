import hashlib
import json
from django.core import signing
from django.core.exceptions import ValidationError

SALT='erp.records.cursor.v1'


def page(context,table,rows,spec,size):
    if spec.get('sort'):raise ValidationError('连续浏览使用默认记录顺序')
    signature=hashlib.sha256(json.dumps({key:value for key,value in spec.items() if key not in ('cursor','page')},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    identity={'actor':context.actor.pk,'project':context.project.pk,'table':table.pk,'revision':table.revision,'query':signature}
    token=spec['cursor'];after=0
    if token!='start':
        try:decoded=signing.loads(token,salt=SALT,max_age=3600)
        except (signing.BadSignature,TypeError) as exc:raise ValidationError('连续浏览位置已失效，请重新查询') from exc
        if any(decoded.get(key)!=value for key,value in identity.items()) or type(decoded.get('after'))is not int:raise ValidationError('连续浏览位置不属于当前查询')
        after=decoded['after']
    result=list(rows.filter(pk__gt=after).order_by('pk').select_related('platform_metadata')[:size+1])
    more=len(result)>size;result=result[:size]
    next_cursor=signing.dumps({**identity,'after':result[-1].pk},salt=SALT,compress=True) if more else None
    return result,{'has_more':more,'next_cursor':next_cursor}
