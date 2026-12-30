"""PipeCloud business endpoints backed by authorized CMS forms."""
from platform_core.role_access import permission_read
from copy import deepcopy
import json
from pathlib import Path
import re
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.http import JsonResponse
from django.db import OperationalError
from django.views.decorators.http import require_http_methods
from platform_core.context import Context
from platform_core.data_access import scoped_rows
from .models import Workspace, FormBinding
from .services import Repository, config, role_spec

LIBRARIES = {
    'initialization-weld-library': ('焊口库', 'InitializationWeldRow'),
    'weld-library': ('预制焊口库', 'WeldLibraryRow'),
    'pipe-library': ('管子材料库', 'PipeMaterialRow'),
    'fitting-library': ('管件法兰材料库', 'FittingMaterialRow'),
    'anti-pipe-library': ('防腐管子材料库', 'PipeMaterialRow'),
    'anti-fitting-library': ('防腐管件法兰材料库', 'FittingMaterialRow'),
    'master-schedule-library': ('排产计划库', 'MasterScheduleRow'),
}
SYSTEM_FIELDS = {'record_key', 'source_file', 'common_data', 'row_index', 'sheet_name'}


def records(project, actor, role):
    state = config(project, actor)
    if role not in state['values']['bindings']:
        return []
    repo = Repository(project, actor, role)
    if repo.table.rows.count() > 10000:
        raise ValidationError('当前业务界面读取适配最多支持 10000 条记录，请在 CMS 表单中分页查看')
    return repo.rows(limit=10001)


def library_records(project, actor, key):
    rows = records(project, actor, LIBRARIES[key][1])
    if key in ('pipe-library', 'fitting-library', 'anti-pipe-library', 'anti-fitting-library'):
        sources = {r['values']['record_key']: r['values'].get('source_key') for r in records(project, actor, 'DataSourceFile')}
        if key.startswith('anti-'):
            rows = [row for row in rows if sources.get(row['values'].get('source_file')) == key]
        else:
            rows = [row for row in rows if not str(sources.get(row['values'].get('source_file'), '')).startswith('anti-')]
    return rows


def table_payload(project, actor, key, params):
    if key not in LIBRARIES:
        raise ValidationError('未知业务库')
    name, role = LIBRARIES[key]
    repo, row_query = library_queryset(project, actor, key)
    total = row_query.count()
    fields = [f for f in role_spec(role)['fields'] if f['key'] not in SYSTEM_FIELDS]
    columns = [f['label'] for f in fields]
    page_size = min(500, max(1, int(params.get('page_size', 300))))
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(pages, max(1, int(params.get('page', 1))))
    offset = max(0, int(params.get('offset', (page - 1) * page_size)))
    subset = [{'id': row.pk, 'values': repo.values(row)} for row in row_query.order_by('pk')[offset:offset + page_size]]
    return {'key': key, 'name': name, 'path': f'erp://forms/{role}', 'total': total, 'columns': columns,
            'rows': [{f['label']: row['values'].get(f['key']) for f in fields} for row in subset],
            'rowIds': [row['id'] for row in subset], 'page': page, 'pageSize': page_size, 'totalPages': pages,
            'primaryKeyColumns': [f['label'] for f in fields if f['unique']], 'readonlyColumns': columns,
            'stageColumns': [], 'statusColumns': [], 'columnSources': {}, 'sourceStyles': [],
            'readOnly': True}


@permission_read()
def library_queryset(project, actor, key):
    repo = Repository(project, actor, LIBRARIES[key][1])
    rows = scoped_rows(project, actor, repo.table)
    if key in ('pipe-library', 'fitting-library', 'anti-pipe-library', 'anti-fitting-library'):
        sources = Repository(project, actor, 'DataSourceFile')
        source_key = sources.binding['fields']['source_key']
        source_rows = scoped_rows(project, actor, sources.table).filter(**{f'values__{source_key}': key})
        identities = [row.values[sources.binding['fields']['record_key']] for row in source_rows]
        rows = rows.filter(**{f'values__{repo.binding["fields"]["source_file"]}__in': identities})
    return repo, rows


def initialization_stats(project, actor):
    initialized = records(project, actor, 'InitializationWeldRow')
    prefab = records(project, actor, 'WeldLibraryRow')
    auto = [row for row in prefab if row['values'].get('welding_mode') == '自动焊']
    def diameter(rows):
        total = 0
        for row in rows:
            try:
                value = float(row['values'].get('diameter') or 0)
                if value == value and abs(value) < 1e12: total += value
            except (ValueError, TypeError): pass
        return round(total, 3)
    total_diameter, prefab_diameter, auto_diameter = diameter(initialized), diameter(prefab), diameter(auto)
    return {'totalWeldCount': len(initialized), 'prefabWeldCount': len(prefab), 'autoWeldCount': len(auto),
            'totalDiameter': total_diameter, 'prefabDiameter': prefab_diameter, 'autoDiameter': auto_diameter,
            'prefabRate': prefab_diameter / total_diameter * 100 if total_diameter else 0,
            'autoRate': auto_diameter / prefab_diameter * 100 if prefab_diameter else 0,
            'unitCount': len({r['values'].get('unit') for r in initialized if r['values'].get('unit')}),
            'units': [], 'sources': {}, 'projectId': project.pk}


def navigation(project, actor):
    source = Path(settings.BASE_DIR) / 'initial_data/pipecloud/v1/navigation.json'
    data = json.loads(source.read_text(encoding='utf-8'))
    modules = deepcopy(data['modules'])
    actions = {key: dict(value, key=key, available=False) for key, value in data['actions'].items()}
    for key in ('prefab-weld-library', 'material-locking', 'anti-corrosion-pre-schedule', 'weld-pre-schedule', 'welding-pre-schedule',
                'anti-corrosion-schedule', 'cutting-schedule', 'auto-weld-schedule', 'future-schedule'):
        if key in actions: actions[key]['available'] = True
    for module in modules:
        module['actions'] = [actions[key] for key in module['actions']]
        module['files'] = []
        module['readyCount'] = 0; module['totalCount'] = 0
    return {'projectId': project.pk, 'root': 'erp://pipecloud', 'dataRoot': f'erp://apps/{project.pk}',
            'modules': modules, 'actions': list(actions.values()),
            'configured': bool(config(project, actor)['values']['bindings'])}


@require_http_methods(['GET', 'POST', 'PUT', 'PATCH', 'DELETE'])
def operations(request, path):
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({'error': '请先登录 CMS'}, status=401)
    try:
        ctx = Context.from_request(request, None, plugin_id='pipecloud')
        project = ctx.project
        if path=='dashboard/analytics/' and request.method=='GET':
            from . import analytics
            return JsonResponse(analytics.query(ctx,json.loads(request.GET.get('options','{}')),page=request.GET.get('page',1),details=request.GET.get('details')))
        if path=='dashboard/catalog/' and request.method=='GET':
            from . import analytics
            return JsonResponse(analytics.catalog(ctx,{}))
        dashboard_match = re.fullmatch(r'(anti-corrosion|cutting|welding)/dashboard/', path)
        if dashboard_match and request.method == 'GET':
            from . import dashboards
            return JsonResponse(dashboards.query(ctx, dashboard_match[1]))
        if path == 'schedule/maintenance/':
            from . import maintenance
            if request.method == 'GET':
                return JsonResponse(maintenance.configuration(ctx))
            if request.method == 'POST':
                return JsonResponse(maintenance.configuration(ctx, json.loads(request.body or '{}')))
        patch_match = re.fullmatch(r'plans/(anti-corrosion|cutting|welding)/file/(import|export)/', path)
        if patch_match and request.method == 'POST':
            from . import plan_patches
            key, operation = patch_match.groups()
            if operation == 'import':
                return JsonResponse(plan_patches.import_patch(ctx, key, request.GET, request.POST, request.FILES.get('file')))
            return plan_patches.export_patch(ctx, key, request.GET, json.loads(request.body or '{}'))
        if path in ('files/export-tree/', 'files/batch-export/start/', 'files/batch-export/status/', 'files/batch-export/download/'):
            from platform_core import jobs
            from . import exports
            if request.method == 'GET' and path == 'files/export-tree/':
                return JsonResponse(exports.tree(ctx))
            if request.method == 'POST' and path == 'files/batch-export/start/':
                job = jobs.enqueue(ctx, 'pipecloud.export', json.loads(request.body or '{}'))
                return JsonResponse(exports.status(ctx, job))
            if request.method == 'GET' and path == 'files/batch-export/status/':
                return JsonResponse(exports.status(ctx, exports.owned(ctx, request.GET.get('jobId'), check_sources=False)))
            if request.method == 'GET' and path == 'files/batch-export/download/':
                return exports.download(ctx, request.GET.get('jobId'))
        if request.method == 'GET' and path in ('spools/', 'factory/today-pipe-materials/'):
            from . import model_queries
            return JsonResponse(model_queries.spools(ctx, request.GET) if path == 'spools/' else model_queries.factory(ctx))
        change_match = re.fullmatch(r'plans/(anti-corrosion|cutting|welding)/(move|delete)/', path)
        if change_match and request.method == 'POST':
            from . import plan_changes
            key, operation = change_match.groups()
            return JsonResponse(plan_changes.change(ctx, key, json.loads(request.body or '{}'), withdraw=operation == 'delete'))
        plan_match = re.fullmatch(r'plans/(all|anti-corrosion|cutting|welding)/(file/|file/save/)?', path)
        if plan_match:
            from . import plan_queries, plan_execution
            key, action = plan_match.groups()
            if request.method == 'GET' and action is None:
                return JsonResponse(plan_queries.listing(ctx, key, request.GET.get('date')))
            if request.method == 'GET' and action == 'file/':
                return JsonResponse(plan_queries.file_payload(ctx, key, request.GET))
            if request.method == 'POST' and action == 'file/save/':
                return JsonResponse(plan_execution.save_file(ctx, key, request.GET, json.loads(request.body or '{}')))
        if path.startswith('schedule/stage/'):
            from . import plan_stages
            if request.method == 'GET' and path == 'schedule/stage/file/':
                return JsonResponse(plan_stages.preview(ctx, request.GET.get('stageToken'), request.GET.get('path') or request.GET.get('sourceKey'), request.GET.get('sheet')))
            if request.method == 'POST':
                body = json.loads(request.body or '{}')
                if not isinstance(body, dict): raise ValidationError('计划参数必须是对象')
                if path == 'schedule/stage/commit/': return JsonResponse(plan_stages.commit(ctx, body.get('stageToken')))
                if path == 'schedule/stage/discard/': return JsonResponse(plan_stages.discard(ctx, body.get('stageTokens')))
        if request.method == 'GET' and path in ('cutting/visualization/', 'anti-corrosion/cutting-visualization/'):
            from . import visualization
            return JsonResponse(visualization.query(ctx, anti_only=path.startswith('anti-corrosion/')))
        pre_paths = {'anti-corrosion/pre-schedule/': 'anti-corrosion-pre-schedule', 'cutting/pre-schedule/': 'weld-pre-schedule', 'welding/pre-schedule/': 'welding-pre-schedule'}
        if request.method == 'GET' and path in pre_paths:
            from . import preschedule_jobs
            return JsonResponse(preschedule_jobs.query(ctx, pre_paths[path], request.GET.get('sheet')))
        if path in ('material-locking/release/', 'material-locking/pre-schedule/'):
            from . import material_jobs
            if request.method == 'GET' and path == 'material-locking/pre-schedule/':
                return JsonResponse(material_jobs.query(ctx, request.GET.get('sheet')))
            if request.method == 'POST' and path == 'material-locking/release/':
                result = material_jobs.release(ctx, json.loads(request.body or '{}'))
                return JsonResponse({'ok': True, **result, 'summary': navigation(project, request.user)['modules']})
        if path.startswith(('uploads/arrival-order/', 'arrival/')):
            from . import arrivals, arrival_queries
            if path == 'uploads/arrival-order/' and request.method == 'POST':
                return JsonResponse(arrivals.upload(ctx, request.FILES.getlist('files')))
            if request.method == 'GET':
                if path == 'arrival/files/': return JsonResponse(arrival_queries.files(ctx))
                if path == 'arrival/imports/': return JsonResponse(arrival_queries.files(ctx, include_withdrawn=True))
                if path == 'arrival/file/': return JsonResponse(arrival_queries.detail(ctx, request.GET.get('file'), request.GET.get('sheet')))
                if path == 'arrival/today/': return JsonResponse(arrival_queries.detail(ctx, today=True))
                if path == 'arrival/dashboard/': return JsonResponse(arrival_queries.dashboard(ctx))
            match = re.fullmatch(r'arrival/imports/(\d+)/withdraw/', path)
            if match and request.method == 'POST': return JsonResponse(arrivals.withdraw(ctx, int(match[1])))
        if path in ('uploads/initialization-upload/', 'file-parser/confirm/', 'file-parser/preview/'):
            from . import initialization
            if request.method == 'POST' and path == 'uploads/initialization-upload/':
                return JsonResponse(initialization.upload(ctx, request.FILES.getlist('files')))
            if request.method == 'POST' and path == 'file-parser/confirm/':
                body = json.loads(request.body)
                if not isinstance(body, dict): raise ValidationError('导入参数必须是对象')
                return JsonResponse(initialization.confirm(ctx, body))
            if request.method == 'GET' and path == 'file-parser/preview/':
                item = initialization.artifact(ctx, request.GET.get('artifactId'))
                return JsonResponse(initialization.preview(ctx, item, request.GET.get('sheet')))
        if request.method != 'GET':
            return JsonResponse({'error': '此业务写操作尚未完成 CMS 表单适配，请通过“CMS 表单”维护数据；当前未修改库存或计划。'}, status=501)
        actor = request.user
        if path == 'summary/':
            imported = Workspace.objects.filter(project=project, initialization_imported_at__isnull=False).exists()
            if not imported:
                binding = FormBinding.objects.filter(workspace__project=project, role='InitializationWeldRow',
                                                     table__project=project).select_related('table').first()
                imported = bool(binding and binding.table.rows.exists())
            return JsonResponse({**navigation(project, actor), 'hasInitializationData': imported,
                                 'initializationHint': '当前项目已导入初始化数据；再次导入请创建新项目' if imported else '请先上传并确认初始化数据'})
        if path == 'initialization/stats/': return JsonResponse(initialization_stats(project, actor))
        if path == 'libraries/':
            state = config(project, actor)['values']['bindings']
            return JsonResponse({'libraries': [dict(key=key, name=name, exists=role in state,
                                  rowCount=library_queryset(project, actor, key)[1].count(), path=f'erp://forms/{role}') for key, (name, role) in LIBRARIES.items()]})
        if path.startswith('libraries/'):
            key = path.strip('/').split('/')[1]
            return JsonResponse(table_payload(project, actor, key, request.GET))
        if path == 'files/':
            return JsonResponse({'files': []})
        return JsonResponse({'error': '此业务查询尚未完成 CMS 表单适配。业务页面已接入，数据可先在“CMS 表单”中查看。'}, status=501)
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except ObjectDoesNotExist:
        return JsonResponse({'error': '应用、表单不存在或未获得共享授权'}, status=404)
    except OperationalError as exc:
        if exc.args and exc.args[0] in (1205, 1213, 3572):
            return JsonResponse({'error': '当前项目正在写入数据，请等待当前导入或业务操作完成，勿重复提交', 'code': 'project_busy'}, status=409)
        raise
    except (ValidationError, ValueError, TypeError) as exc:
        status = 409 if isinstance(exc, ValidationError) and getattr(exc, 'code', None) == 'project_busy' else 400
        messages = exc.messages if isinstance(exc, ValidationError) else [str(exc)]
        body = {'error': '；'.join(messages)}
        if path == 'uploads/arrival-order/' and (len(messages) > 1 or len(body['error']) > 120):
            body['errors'] = messages
        return JsonResponse(body, status=status)
