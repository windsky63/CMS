"""One bounded read snapshot for an already authorized form catalog."""
from platform_core.role_access import permission_read
from django.db.models import Count,Q,Exists,OuterRef
from pipecloud.models import BusinessTableRow
from pipecloud.services import business_tables as forms
from pipecloud.services.rbac import require_permission,permissions_for
from .models import FormShare
from .role_access import grants,allowed_codes


@permission_read()
def catalog_descriptions(project,actor,tables,*,statistics=True,summary=False):
    if not tables:return []
    ids=[table.pk for table in tables]
    from .form_design import policies
    design_policies={} if summary else policies(ids)
    counts={}
    if not summary:
        if statistics:
            counts={item['table_id']:item for item in BusinessTableRow.all_objects.filter(table_id__in=ids).values('table_id').annotate(stored=Count('pk'),active=Count('pk',filter=Q(platform_metadata__deleted_at__isnull=True)))}
        else:
            from pipecloud.models import BusinessTable
            counts={item['pk']:{'stored':item['stored'],'active':None} for item in BusinessTable.objects.filter(pk__in=ids).annotate(stored=Exists(BusinessTableRow.all_objects.filter(table_id=OuterRef('pk')))).values('pk','stored')}
    modes=dict(FormShare.objects.filter(project=project,table_id__in=ids).values_list('table_id','mode'))
    available=permissions_for(actor,project) if actor is not None else set()
    if actor is not None:require_permission(actor,project,'form.view')
    snapshot=grants(actor,project) if actor is not None and not actor.is_superuser else []
    groups={};dictionaries={};result=[]
    for table in tables:
        stats=counts.get(table.pk,{'stored':0,'active':0});own=table.project_id==project.pk
        definition={'id':table.pk,'key':forms.custom_key(table),'name':table.name,'revision':table.revision} if summary else forms.describe(table,row_count=stats['active'],has_stored_rows=stats['stored']>0,statistics=statistics,design_policy=design_policies.get(table.pk,{}))
        item={**definition,
              'owner_project_id':table.project_id,'shared':not own,'access':'owner' if own else modes.get(table.pk,'none')}
        if actor is not None:
            item['permissions']=sorted(allowed_codes(actor,project,available,table,snapshot=snapshot,group_cache=groups))
            if not summary:item['fields']=[]
            for field in [] if summary else table.fields:
                if field['type']=='dictionary':
                    from .directory import dictionary
                    key=tuple(sorted(field['dictionary'].items()))
                    if key not in dictionaries:dictionaries[key]=dictionary(table.project,field['dictionary'])
                    field={**field,'options':[{'title':entry['label'],'value':entry['key'],'props':{'disabled':not entry['active']}} for entry in dictionaries[key].items]}
                item['fields'].append(field)
        result.append(item)
    return result
