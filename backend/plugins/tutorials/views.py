import json
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def example(request):
    # Only publish the plugin's fixed example; accept no application ID or writes.
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({'error': '请先登录'}, status=401)
    if request.GET:
        return JsonResponse({'error': '教程使用固定临时示例，不接受应用参数'}, status=400)
    examples = json.loads((settings.BASE_DIR / 'initial_data/tutorials/examples-v1.json').read_text(encoding='utf-8'))
    schema = json.loads((settings.BASE_DIR / 'initial_data/tutorials/v1.json').read_text(encoding='utf-8'))
    # Virtual IDs are interpreted only by the browser's isolated transport.
    # Reading a lesson needs no Project, PluginApplication or business rows.
    response = JsonResponse({'project': {'id': 900000000, 'name': '教程示例应用',
                                    'project_name': '教程示例应用'},
                         # This ID belongs only to the browser's temporary dataset.
                         'table': {'id': 1, 'name': schema['forms'][0]['name'],
                                   'revision': 1, 'fields': schema['forms'][0]['fields']},
                         'rows': examples['rows']})
    response['Cache-Control'] = 'private, no-store'
    return response
