from django.db import migrations


class Migration(migrations.Migration):
    dependencies=[('erp_platform','0008_formshare_read_fields_formshare_row_filter_and_more')]
    operations=[
        migrations.RemoveField(model_name='formshare',name='read_fields'),
        migrations.RemoveField(model_name='formshare',name='write_fields'),
        migrations.RemoveField(model_name='formshare',name='row_filter'),
        migrations.DeleteModel(name='FormPolicy'),
        migrations.RenameModel(old_name='FormPolicyAudit',new_name='FormConfigurationAudit'),
    ]
