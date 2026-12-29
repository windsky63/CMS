from decimal import Decimal

from django.core.exceptions import ValidationError


def present(widget, result):
    options = widget.get('display', {})
    if not isinstance(options, dict) or options.keys() - {
        'sort', 'desc', 'top', 'other', 'skipNull', 'target', 'warning', 'palette', 'legend', 'axis', 'yoy'
    }:
        raise ValidationError('显示选项无效')
    if any(type(options.get(k, False)) is not bool for k in ('desc','other','skipNull','legend','axis')):
        raise ValidationError('显示开关无效')
    if options.get('palette') not in (None,'blue','warm'):
        raise ValidationError('配色无效')
    metrics = result['metrics']
    names = [m['name'] for m in metrics if not m.get('hidden')]
    dims = result['group_by']
    kind = widget.get('chart')
    if kind in ('gauge','progress'):
        target = options.get('target')
        warning = options.get('warning', 60)
        if (dims or len(names)!=1 or type(target) not in (int,float) or not 0 < target <= 1e30
                or type(warning) not in (int,float) or not 0 <= warning <= 100):
            raise ValidationError('目标图需要一个指标、正目标值、0 至 100 的预警百分比且不可分组')
    if kind in ('stack','ratio','scatter') and (not dims or len(names)<2 or kind=='scatter' and len(names)!=2):
        raise ValidationError('请配置分组和至少两个指标，散点图只支持两个指标')
    rows = result['groups']
    source = options.get('yoy')
    if source:
        from datetime import date
        if (source not in names or kind!='table' or len(dims)!=1
                or widget.get('periods',{}).get(dims[0]) not in ('day','month','quarter','year')
                or options.get('other') or '同比' in dims+[m['name'] for m in metrics]
                or next(m for m in metrics if m['name']==source)['op'] in ('min','max')):
            raise ValidationError('同比需要统计表格、一个年季月日维度与有效数值指标')
        samples={str(r[dims[0]])[:10]:r[source] for r in rows}
        for row in rows:
            row['同比']=None
            try:
                stamp=date.fromisoformat(str(row[dims[0]])[:10])
                prior=samples.get(stamp.replace(year=stamp.year-1).isoformat())
            except ValueError:
                continue
            if prior is not None and row[source] is not None and Decimal(str(prior)):
                row['同比']=Decimal(str(row[source]))/Decimal(str(prior))-1
        result['metrics']=[*metrics,{'name':'同比','op':'yoy'}]
    if options.get('skipNull'):
        rows = [r for r in rows if all(r[k] is not None for k in dims)]
    sort = options.get('sort')
    top = options.get('top',0)
    if type(top) is not int or not 0 <= top <= 500 or sort and sort not in names or top and not sort:
        raise ValidationError('请选择有效排序指标，前 N 项范围为 0 至 500')
    if sort:
        rows = sorted((r for r in rows if r[sort] is not None),key=lambda r:r[sort],
                      reverse=options.get('desc',True)) + [r for r in rows if r[sort] is None]
    if options.get('other') and (not top or len(dims)!=1 or kind in ('pivot','calendar')
            or any(m['op'] not in ('count','sum') for m in metrics)):
        raise ValidationError('合并其他需要单维度、前 N 项且仅使用求和或计数')
    if top and len(rows)>top:
        rest,rows = rows[top:],rows[:top]
        if options.get('other'):
            item = {dims[0]:'其他'}
            for metric in metrics:
                key = metric['name']
                values = [Decimal(str(r[key])) for r in rest if r[key] is not None]
                item[key] = sum(values) if values else None
            result['otherIndex'] = len(rows)
            rows.append(item)
    if kind=='ratio' and any(r[k] is not None and Decimal(str(r[k]))<0 for r in rows for k in names):
        raise ValidationError('百分比堆叠不支持负值')
    result['groups'] = rows
