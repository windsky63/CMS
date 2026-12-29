"""Declarative formulas, cross-field checks and registered transactional business hooks."""
import ast
import re
from decimal import Decimal, InvalidOperation
from django.core.exceptions import ValidationError
from django.utils.module_loading import import_string
from .models import FormBehavior
from .record_context import current
from .registry import validation_registry as installed

COMPARISONS = {'eq': lambda a,b:a==b, 'ne':lambda a,b:a!=b, 'gt':lambda a,b:a>b,
               'gte':lambda a,b:a>=b, 'lt':lambda a,b:a<b, 'lte':lambda a,b:a<=b}


def formula(expression, values):
    if not isinstance(expression, str) or len(expression) > 1000: raise ValidationError('计算公式过长或格式无效')
    try: tree = ast.parse(expression, mode='eval')
    except SyntaxError as exc: raise ValidationError('计算公式语法无效') from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 100: raise ValidationError('计算公式过于复杂')
    def evaluate(node):
        if isinstance(node, ast.Expression): return evaluate(node.body)
        if isinstance(node, ast.Name) and node.id in values:
            return Decimal(str(values[node.id] or 0))
        if isinstance(node, ast.Constant) and type(node.value) in (int, float): return Decimal(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand); return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a,b = evaluate(node.left),evaluate(node.right)
            return {ast.Add:lambda:a+b,ast.Sub:lambda:a-b,ast.Mult:lambda:a*b,ast.Div:lambda:a/b}[type(node.op)]()
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            if node.func.id in ('length','days','year','flag'):
                from datetime import date
                if (len(node.args)!=(2 if node.func.id=='days' else 1)
                        or not all(isinstance(arg,ast.Name) and arg.id in values for arg in node.args)):
                    raise ValidationError('函数参数须为对应类型的字段')
                raw=[values[arg.id] for arg in node.args]
                if any(v is None for v in raw):
                    return Decimal(0)
                if node.func.id=='length' and isinstance(raw[0],str):
                    return Decimal(len(raw[0]))
                if node.func.id=='flag' and type(raw[0]) is bool:
                    return Decimal(int(raw[0]))
                if node.func.id in ('days','year'):
                    dates=[date.fromisoformat(str(v)[:10]) for v in raw]
                    return Decimal((dates[0]-dates[1]).days if len(dates)==2 else dates[0].year)
                raise ValidationError('函数参数类型不匹配')
            args = [evaluate(arg) for arg in node.args]
            if node.func.id in ('min','max') and 1 <= len(args) <= 10: return (min if node.func.id=='min' else max)(args)
            if node.func.id == 'round' and 1 <= len(args) <= 2:
                digits = int(args[1]) if len(args)==2 else 0
                if not 0 <= digits <= 12: raise ValidationError('小数位数须在 0 至 12 之间')
                return round(args[0], digits)
        raise ValidationError('请使用已注册的数值函数和四则运算')
    try:
        value = evaluate(tree)
        if not value.is_finite(): raise ValidationError('公式结果非有限数')
        return format(value, 'f')
    except (InvalidOperation, ValueError, TypeError, ArithmeticError) as exc:
        raise ValidationError('计算公式无法求值') from exc


def behavior(table):
    from .write_preparation import prepared_table
    if prepared_table(table.project, table.pk) is table and supports_batch_creation():
        return getattr(table, 'formbehavior', None)
    return FormBehavior.objects.filter(table=table).first()


def supports_batch_creation():
    """Unknown hooks retain sequential visibility through the ordinary write path."""
    return all(getattr(import_string(path), 'batch_safe', False) is True
               for plugin in installed() for path in plugin.record_hooks)


def assert_mutable(table, row, deleting=False):
    if row is None: return
    context = current()
    locked = getattr(row, '_platform_workflow_locked', None)
    if row.pk not in context.workflow_rows and (locked if locked is not None else row.workflows.filter(status__in=['running','approved']).exists()):
        raise ValidationError('审批中或已通过的记录不能直接修改或删除')
    config = behavior(table)
    if config:
        meta = getattr(row, 'platform_metadata', None)
        state = meta.state if meta else 'draft'
        if state in config.locked_states and not context.action:
            raise ValidationError('当前业务状态不允许直接修改或删除')


def prepare(table, values):
    config = behavior(table)
    if not config: return values
    pending = dict(config.formulas)
    while pending:
        progressed = False
        for key, expression in list(pending.items()):
            names = {n.id for n in ast.walk(ast.parse(expression, mode='eval')) if isinstance(n, ast.Name)}
            if names & pending.keys(): continue
            values[key] = formula(expression, values); pending.pop(key); progressed = True
        if not progressed: raise ValidationError('计算字段存在循环依赖')
    return values


def validate_record(table, values, previous, row=None, deleting=False):
    config = behavior(table)
    if config and not deleting:
        types = {field['key']:field['type'] for field in table.fields}
        for rule in config.rules:
            left = values.get(rule['field'])
            right = values.get(rule['other_field']) if 'other_field' in rule else rule.get('value')
            if left is None or right is None: continue
            if types[rule['field']] in {'number','integer','money'}: left,right=Decimal(str(left)),Decimal(str(right))
            if not COMPARISONS[rule['op']](left,right): raise ValidationError(rule.get('message') or '记录未通过业务规则校验')
    context = current()
    for plugin in installed():
        for path in plugin.record_hooks:
            import_string(path)(context, table, dict(values), dict(previous or {}), row, 'delete' if deleting else 'save')


def validate_behavior(table, data):
    from .form_design import assert_action
    assert_action(table,'behavior')
    from .query_language import fields_for
    known=fields_for(table)
    if not isinstance(data,dict) or set(data)-{'revision','rules','formulas','transitions','locked_states'}: raise ValidationError('业务规则配置无效')
    rules,formulas,transitions,locked=(data.get('rules',[]),data.get('formulas',{}),data.get('transitions',{}),data.get('locked_states',[]))
    if not isinstance(rules,list) or len(rules)>100 or not isinstance(formulas,dict) or len(formulas)>30 or not isinstance(transitions,dict) or len(transitions)>50 or not isinstance(locked,list): raise ValidationError('规则数量或格式无效')
    for rule in rules:
        if not isinstance(rule,dict) or set(rule)-{'field','op','other_field','value','message'} or rule.get('field') not in known or rule.get('op') not in COMPARISONS or ('other_field' in rule and rule['other_field'] not in known): raise ValidationError('跨字段校验规则无效')
        if ('other_field' in rule)==('value' in rule):raise ValidationError('校验规则须选择另一个字段或固定值')
        if 'other_field' in rule and known[rule['field']]['type']!=known[rule['other_field']]['type']:raise ValidationError('比较字段类型必须一致')
        if 'value' in rule:
            from pipecloud.services.business_tables import _normalize_base
            rule['value']=_normalize_base(dict(known[rule['field']],required=False),rule['value'])
        if not isinstance(rule.get('message',''),str) or len(rule.get('message',''))>300: raise ValidationError('校验提示无效')
    for key,expression in formulas.items():
        if key in known and known[key].get('lookup'):raise ValidationError('计算字段不能同时配置关联联动')
        if key not in known or known[key]['type'] not in {'number','integer','money'}: raise ValidationError('计算字段必须为数字类型')
        sample={'text':'示例','date':'2026-01-01','boolean':True}
        formula(expression,{k:sample.get(f['type'],1) for k,f in known.items()
                            if f['type'] in ('text','date','boolean','number','integer','money') and not f.get('serial')})
        for call in ast.walk(ast.parse(expression,mode='eval')):
            if isinstance(call,ast.Call):
                expected={'length':'text','days':'date','year':'date','flag':'boolean'}.get(call.func.id)
                if expected and any(known[a.id]['type']!=expected for a in call.args):
                    raise ValidationError('函数参数类型不匹配')
    for name,transition in transitions.items():
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',name) or not isinstance(transition,dict) or set(transition)-{'from','to','permission','set','label'}: raise ValidationError('业务动作格式无效，标识须为英文、数字和下划线且不以数字开头')
        if not isinstance(transition.get('label',''),str) or len(transition.get('label',''))>80:raise ValidationError('业务动作名称最多80字')
        if not isinstance(transition.get('from'),list) or not isinstance(transition.get('to'),str) or not 1<=len(transition['to'])<=40: raise ValidationError('动作状态无效')
        if not transition['from'] or any(not isinstance(state,str) or not 1<=len(state)<=40 for state in transition['from']):raise ValidationError('来源状态不能为空且最多40字')
        from pipecloud.services.rbac import PERMISSIONS
        if transition.get('permission') not in PERMISSIONS: raise ValidationError('业务动作权限须为已注册权限')
        if not isinstance(transition.get('set',{}),dict) or set(transition.get('set',{}))-known.keys(): raise ValidationError('动作赋值字段无效')
    if any(not isinstance(state,str) or not 1<=len(state)<=40 for state in locked): raise ValidationError('锁定状态无效')
    # Detect formula cycles before accepting a configuration.
    pending=dict(formulas)
    while pending:
        ready=[key for key,expression in pending.items() if not ({n.id for n in ast.walk(ast.parse(expression,mode='eval')) if isinstance(n,ast.Name)}&pending.keys())]
        if not ready: raise ValidationError('计算字段存在循环依赖')
        for key in ready: pending.pop(key)
    return {'rules':rules,'formulas':formulas,'transitions':transitions,'locked_states':locked}
