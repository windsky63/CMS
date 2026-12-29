"""Retire obsolete generated forms without silently discarding existing records."""
import json
from pathlib import Path
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from pipecloud.models import Project, BusinessTable, BusinessTableRow, ApplicationMenu
from pipecloud.services import business_tables as forms
from .models import FormBinding, ProvisionedForm, BindingAudit, MenuProvisioningAudit
from .services import retired_specs


def candidates(project):
    return ProvisionedForm.objects.filter(project=project, role__in=retired_specs()).select_related('table')


@transaction.atomic
def retire(project, backup_dir=None):
    Project.objects.select_for_update(nowait=True).get(pk=project.pk)
    result=[]
    for provenance in candidates(project):
        table=provenance.table
        bindings=FormBinding.objects.filter(workspace__project=project,role=provenance.role,table=table)
        if table.project_id!=project.pk or FormBinding.objects.filter(table=table).exclude(pk__in=bindings.values('pk')).exists():
            raise ValidationError('停用表单的归属或绑定不一致，未执行清理')
        count=BusinessTableRow.all_objects.filter(table=table).count()
        if count and backup_dir is None:
            result.append({'table_id':table.pk,'rows':count,'retained':True})
            continue
        from platform_core.models import StoredFile
        if StoredFile.objects.filter(table=table).exists():
            raise ValidationError('停用表单仍有专属文件，未执行清理')
        for other in BusinessTable.objects.exclude(pk=table.pk):
            if any((field.get('reference') or {}).get('table')==f'custom:{table.pk}' for field in other.fields):
                raise ValidationError('停用表单仍被其他表单关联，未执行清理')
        backup=None
        if backup_dir is not None:
            directory=Path(backup_dir);directory.mkdir(parents=True,exist_ok=True)
            backup=directory/f'project-{project.pk}-{provenance.role}-{uuid4().hex}.json'
            with backup.open('x',encoding='utf-8') as stream:
                json.dump({'table_id':table.pk,'project_id':project.pk,'role':provenance.role,'name':table.name,
                           'fields':table.fields,'revision':table.revision,
                           'records':list(BusinessTableRow.all_objects.filter(table=table).order_by('id').values('id','values','revision'))},
                          stream,ensure_ascii=False,cls=DjangoJSONEncoder)
        for binding in bindings.select_related('workspace'):
            BindingAudit.objects.create(workspace=binding.workspace,actor=None,role=binding.role,
                previous={'table_id':table.pk,'fields':binding.fields},current={'retired':True,'backup':str(backup) if backup else None})
            binding.workspace.revision+=1;binding.workspace.save(update_fields=['revision'])
        bindings.delete();provenance.delete()
        menu=ApplicationMenu.objects.filter(project=project).first()
        if menu:
            def remove(nodes):
                return [{**node,**({'children':remove(node.get('children',[]))} if node['kind']=='group' else {})}
                        for node in nodes if not(node['kind']=='form' and node.get('table_id')==table.pk)]
            updated=remove(menu.nodes)
            if updated!=menu.nodes:
                MenuProvisioningAudit.objects.create(project=project,previous=menu.nodes,current=updated,
                    previous_revision=menu.revision,revision=menu.revision+1)
                menu.nodes=updated;menu.revision+=1;menu.save(update_fields=['nodes','revision'])
        table_id=table.pk
        forms.delete_definition(project,table.pk,table.revision)
        result.append({'table_id':table_id,'rows':count,'retained':False,'backup':str(backup) if backup else None})
    return result
