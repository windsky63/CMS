from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('pipecloud', '0005_workflowtask_due_at_workflowtask_reminded_at')]
    operations = [migrations.AddField(model_name='project', name='icon', field=models.CharField(max_length=32, default='document'))]
