from platform_core.registry import Plugin

plugin = Plugin(id='listing', version='1.3.0', permissions={}, urls="plugins.listing.urls", django_app='plugins.listing.apps.ListingConfig',
    job_handlers={'listing.excel_form': {'handler': 'plugins.listing.excel_forms.execute',
        'authorize': 'plugins.listing.excel_forms.authorize_job', 'title': 'Excel 生成表单', 'timeout': 1200, 'attempts': 1}})
