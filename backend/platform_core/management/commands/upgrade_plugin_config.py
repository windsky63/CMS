from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError, ObjectDoesNotExist, PermissionDenied
from pipecloud.models import Project
from platform_core.configuration import upgrade
import json

class Command(BaseCommand):
    help='Preview plugin JSON configuration upgrade; --apply writes audited changes. Never alters business table data.'
    def add_arguments(self, parser):
        parser.add_argument('plugin_id');parser.add_argument('--project',type=int,required=True)
        parser.add_argument('--actor',type=int,required=True);parser.add_argument('--apply',action='store_true')
    def handle(self,*args,**options):
        try:
            actor=get_user_model().objects.get(pk=options['actor'],is_superuser=True,is_active=True)
            result=upgrade(Project.objects.get(pk=options['project']),actor,options['plugin_id'],options['apply'])
        except (ValidationError,ObjectDoesNotExist,PermissionDenied) as exc:raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(result,ensure_ascii=False,indent=2))
