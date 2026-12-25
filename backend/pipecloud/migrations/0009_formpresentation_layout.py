from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('pipecloud', '0008_project_sort_order')]
    operations = [migrations.AddField(model_name='formpresentation', name='layout', field=models.JSONField(default=list))]
