from django.urls import path
from .views import accounts as account_views, business_tables as business_table_views
from .views import core, application
from platform_core.application_features import features
urlpatterns = [
    path('projects/<int:project_id>/plugins/', features),
    path('projects/<int:project_id>/plugins/<str:plugin_id>/enable/', features),
    path('projects/<int:project_id>/application/', application.layout),
    path('accounts/session/', account_views.session, name='account-session'),
    path('accounts/register/', account_views.register, name='account-register'),
    path('accounts/csrf/', account_views.csrf_token, name='account-csrf'),
    path('accounts/roles/default/', account_views.registration_default),
    path('accounts/roles/', account_views.roles),
    path('accounts/me/', account_views.account),
    path('accounts/users/', account_views.users),
    path('business-tables/', business_table_views.tables, name='pipecloud-business-tables'),
    path('business-tables/target-options/', business_table_views.target_options, name='pipecloud-business-table-options'),
    path('business-tables/<int:table_id>/', business_table_views.table_detail, name='pipecloud-business-table'),
    path('business-tables/<int:table_id>/rows/', business_table_views.rows, name='pipecloud-business-table-rows'),
    path('business-tables/<int:table_id>/rows/<int:row_id>/', business_table_views.row_detail, name='pipecloud-business-table-row'),
    path('business-tables/<int:table_id>/rows/<int:row_id>/links/', business_table_views.linked_records, name='pipecloud-business-table-links'),
    path('projects/', core.spaces),
    path('projects/order/', core.order_spaces),
    path('projects/<int:project_id>/', core.space),
    path('projects/<int:project_id>/deletion/', core.deletion_preview),
]

from platform_core.registry import urls as plugin_urls
CORE_URLPATTERNS = list(urlpatterns)
urlpatterns += plugin_urls()
