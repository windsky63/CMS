import json
from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import OperationalError
from pipecloud.models import Project, BusinessTableRow
from plugins.pipecloud.retirement import candidates, retire


class Command(BaseCommand):
    help='Preview obsolete PipeCloud record metadata forms; --apply archives and removes only plugin-provisioned forms.'

    def add_arguments(self,parser):
        parser.add_argument('--project',type=int,required=True)
        parser.add_argument('--apply',action='store_true')
        parser.add_argument('--backup-dir')

    def handle(self,*args,**options):
        try:
            project=Project.objects.get(pk=options['project'])
            if not options['apply']:
                plan=[{'table_id':item.table_id,'role':item.role,'rows':BusinessTableRow.all_objects.filter(table=item.table).count()}
                      for item in candidates(project)]
                self.stdout.write(json.dumps({'preview':True,'tables':plan}));return
            if not options['backup_dir']:raise CommandError('--apply requires --backup-dir')
            self.stdout.write(json.dumps({'tables':retire(project,options['backup_dir'])}))
        except (Project.DoesNotExist,ValidationError,OperationalError) as error:
            raise CommandError(str(error)) from error
