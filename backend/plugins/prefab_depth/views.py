import json

from plugins.pcf_idf.api import endpoint, require_access, upload_inputs, result_preview
from .options import defaults, validate


@endpoint(['GET'])
def configuration(request, ctx):
    require_access(ctx, 'prefab_depth')
    return defaults()


@endpoint(['POST'])
def upload(request, ctx):
    options = validate(json.loads(request.POST.get('options', '{}')))
    return upload_inputs(ctx, request.FILES.getlist('files'),
                         json.loads(request.POST['units']) if 'units' in request.POST else None,
                         options, kind='prefab_depth.calculate', external=request.FILES.get('external'))


@endpoint(['GET'])
def result(request, ctx, job_id):
    return result_preview(ctx, job_id, request.GET, kind='prefab_depth.calculate')


@endpoint(['GET'])
def source_files(request, ctx):
    from .sources import listing
    return listing(ctx, int(request.GET.get('source_project_id', ctx.project.pk)), request.GET)


@endpoint(['POST'])
def run(request, ctx):
    from .sources import submit
    return submit(ctx, int(request.POST.get('source_project_id', 0)),
                  json.loads(request.POST.get('files', '[]')), json.loads(request.POST.get('options', '{}')),
                  request.FILES.get('external'),json.loads(request.POST.get('selection','null')))


@endpoint(['POST'])
def selection_preview(request,ctx):
    from plugins.pcf_idf.api import source_selection
    from django.core.exceptions import ValidationError
    body=json.loads(request.body or '{}')
    if not isinstance(body,dict):raise ValidationError('文件选择条件无效')
    return source_selection(ctx,int(body.get('source_project_id',0)),body,plugin_id='prefab_depth')
