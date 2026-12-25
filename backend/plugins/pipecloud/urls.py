from django.urls import path, re_path
from .views import workspace, publish_model
from .business_views import operations
from .field_upgrade import endpoint as field_upgrade

urlpatterns = [
    path('pipecloud/field-upgrade/', field_upgrade),
    path('pipecloud/models/publish/', publish_model),
    re_path(
        r'^pipecloud/business/(?P<path>file-parser/(?:confirm|preview)/|uploads/(?:initialization-upload|arrival-order)/'
        r'|(?:dashboard|summary|libraries|initialization/stats|cutting|anti-corrosion|welding|material-locking|arrival|files|schedule|plans|spools|factory)/.*)$',
        operations,
    ),
    path('pipecloud/', workspace),
    path('pipecloud/<str:role>/', workspace),
    re_path(r'^pipecloud/(?P<role>[A-Z][a-zA-Z0-9_]*)/(?P<action>create|bind|records)/$', workspace),
]
