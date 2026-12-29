from platform_core.registry import Plugin

plugin = Plugin(id='listing', version='1.10.0', permissions={}, record_hooks=('plugins.listing.fields.validate_directory',), field_controls={
        **{f'listing.{key}': {'base_type':kind,'field_validator':'plugins.listing.fields.validate','directory':key,'internal_only':True}
           for key,kind in [('people','json'),('department','integer'),('signature','json')]},
        **{f'listing.{key}': {'base_type': kind, 'field_validator': 'plugins.listing.fields.validate'} for key, kind in [('multiline','text'),('email','text'),('url','text'),('phone','text'),('radio','enum'),('images','attachment'),('rating','number')]},
        'listing.checkboxes': {'base_type':'json','field_validator':'plugins.listing.fields.validate','options_validator':'plugins.listing.fields.choices_options'},
    }, urls="plugins.listing.urls", django_app='plugins.listing.apps.ListingConfig',
    job_handlers={'listing.excel_form': {'handler': 'plugins.listing.excel_forms.execute',
        'authorize': 'plugins.listing.excel_forms.authorize_job', 'title': 'Excel 生成表单', 'timeout': 1200, 'attempts': 1}})
