"""Optional UI controls using the platform's existing field types and write service."""
import re
from decimal import Decimal
from pathlib import PurePosixPath
from django.core.exceptions import ValidationError
from django.core.validators import validate_email, URLValidator


def choices_options(options):
    if not isinstance(options,dict) or set(options)-{'choices'}:raise ValidationError('复选组选项配置无效')
    choices=options.get('choices')
    if not isinstance(choices,list) or not 1<=len(choices)<=100 or any(not isinstance(value,str) or not value.strip() or len(value)>120 for value in choices):
        raise ValidationError('请设置 1 至 100 个不重复的复选选项')
    choices=[value.strip() for value in choices]
    if len(set(choices))!=len(choices):raise ValidationError('复选选项不能重复')
    return {'choices':choices}


def validate(field,value):
    if value is None:return None
    kind=field['control'].split('.')[-1]
    if kind=='email':
        if len(value)>254:raise ValidationError('邮箱长度不能超过 254 个字符')
        validate_email(value)
    elif kind=='url':
        if len(value)>2048:raise ValidationError('网址过长')
        URLValidator(schemes=['http','https'])(value)
    elif kind=='phone':
        if not re.fullmatch(r'\+?[0-9][0-9 ()-]{4,29}',value):raise ValidationError('请输入有效电话，可包含国际区号、空格和短横线')
    elif kind=='rating':
        score=Decimal(str(value))
        if score!=score.to_integral_value() or not 0<=score<=5:raise ValidationError('评分须为 0 至 5 的整数')
        return str(int(score))
    elif kind=='checkboxes':
        choices=choices_options(field.get('control_options',{}))['choices']
        if not isinstance(value,list) or any(not isinstance(item,str) or item not in choices for item in value) or len(value)!=len(set(value)) or field['required'] and not value:
            raise ValidationError('请选择有效且不重复的复选选项')
        return [choice for choice in choices if choice in value]
    elif kind=='images':
        from platform_core.models import StoredFile
        names=list(StoredFile.objects.filter(pk__in=value).values_list('name',flat=True))
        if len(names)!=len(value) or any(PurePosixPath(name).suffix.lower() not in {'.png','.jpg','.jpeg','.gif','.webp'} for name in names):
            raise ValidationError('图片控件只支持 PNG、JPEG、GIF 和 WebP 文件')
    return value
