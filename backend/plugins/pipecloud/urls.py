from django.urls import path, re_path
from .views import workspace
from .legacy import legacy
from .field_upgrade import endpoint as field_upgrade

urlpatterns = [
    path('pipecloud/field-upgrade/', field_upgrade),
    re_path(
        r'^pipecloud/legacy/(?P<path>file-parser/(?:confirm|preview|design-preview|design-confirm)/|uploads/(?:initialization-upload|arrival-order|design)/'
        r'|(?:summary|libraries|initialization/stats|cutting|anti-corrosion|welding|material-locking|arrival|files|schedule|plans|spools|factory)/.*)$',
        legacy,
    ),
    path('pipecloud/', workspace),
    path('pipecloud/<str:role>/', workspace),
    re_path(r'^pipecloud/(?P<role>[A-Z][a-zA-Z0-9_]*)/(?P<action>create|bind|records)/$', workspace),
]
