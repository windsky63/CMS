from platform_core.registry import Plugin
plugin = Plugin(id='notifications', version='1.4.1', django_app='plugins.notifications.apps.NotificationsConfig', requires=('approval',), dependency_versions={'approval':'>=1.0.0,<2.0.0'}, urls='plugins.notifications.urls', setup='plugins.notifications.handlers.setup',
    job_handlers={'notifications.remind':{'handler':'plugins.notifications.reminders.execute',
        'authorize':'plugins.notifications.reminders.authorize','title':'记录提醒','timeout':600,'attempts':3}}, permission_rules=(('notifications/', ('GET','PATCH'), 'project.view'),))
