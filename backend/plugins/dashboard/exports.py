import csv
import io

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from platform_core import files, job_exports
from .services import boards


def selection(ctx,payload):
    board = boards.read(ctx)
    if payload.get('revision') != board['revision']:
        raise ValidationError('看板版本已变化，请刷新后重新导出')
    widgets = {item['id']:item for item in boards.iter_widgets(board['widgets'])}
    widget = widgets.get(payload.get('widget_id'))
    if not widget or widget.get('kind','metric') != 'metric':
        raise ValidationError('请选择已保存的指标组件')
    filters,_,link = boards.runtime(board,payload)
    if link:
        source = widgets[link[0]]
        boards.metric_query(ctx,source,source['query'])
    return widget,boards.filtered(ctx,widget,filters,link)


def authorize(ctx,payload):
    if not isinstance(payload.get('widget_id'),str) or set(payload)-{'revision','widget_id','filters','link'}:
        raise ValidationError('看板导出参数无效')
    widget,spec = selection(ctx,payload)
    boards.metric_query(ctx,widget,spec)


def execute(job,payload):
    job.checkpoint(5,'读取看板数据')
    widget,spec = selection(job.context,payload)
    if widget.get('chart')=='details':
        return job_exports.export_csv(job,{'table_id':widget['table_id'],
            'query':{'filter':spec.get('filter',{}),'fields':widget['columns_data']}})
    data = boards.metric_query(job.context,widget,spec)
    keys = [*data['group_by'],*[metric['name'] for metric in data['metrics'] if not metric.get('hidden')]]
    stream = io.StringIO()
    writer = csv.writer(stream)
    def safe(value):
        if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@')):
            return "'"+value
        return value
    writer.writerow(keys)
    for row in data['groups']:
        writer.writerow([safe(row[key]) for key in keys])
    job.checkpoint(90,'保存看板数据')
    with job.atomic():
        item = files.generate(job.context,ContentFile(stream.getvalue().encode('utf-8-sig'),name='看板统计.csv'),widget['table_id'])
        job.complete({'file_id':item['id'],'file_version':item['version'],'rows':len(data['groups']),'table_id':widget['table_id']})
    return {}
