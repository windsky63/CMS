from django.urls import path
from .views import accounts as account_views, business_tables as business_table_views, assistant as assistant_views
from .views import core
urlpatterns = [
    path('accounts/roles/', account_views.roles),
    path('accounts/me/', account_views.account),
    path('accounts/users/', account_views.users),
    path('business-tables/apply-proposal/', business_table_views.apply_proposal),
    path('business-tables/', business_table_views.tables, name='pipecloud-business-tables'),
    path('business-tables/target-options/', business_table_views.target_options, name='pipecloud-business-table-options'),
    path('business-tables/<int:table_id>/', business_table_views.table_detail, name='pipecloud-business-table'),
    path('business-tables/<int:table_id>/rows/', business_table_views.rows, name='pipecloud-business-table-rows'),
    path('business-tables/<int:table_id>/rows/<int:row_id>/', business_table_views.row_detail, name='pipecloud-business-table-row'),
    path('business-tables/<int:table_id>/rows/<int:row_id>/links/', business_table_views.linked_records, name='pipecloud-business-table-links'),
    path('assistant/status/', assistant_views.status, name='pipecloud-assistant-status'),
    path('assistant/dashboard-session/', assistant_views.dashboard_session, name='pipecloud-dashboard-session'),
    path('assistant/csrf/', assistant_views.csrf_token, name='pipecloud-assistant-csrf'),
    path('assistant/chat/', assistant_views.chat, name='pipecloud-assistant-chat'),
    path('assistant/document/', assistant_views.document, name='pipecloud-assistant-document'),
    path('assistant/conversations/', assistant_views.conversations, name='pipecloud-assistant-conversations'),
    path('assistant/balance/', assistant_views.balance, name='pipecloud-assistant-balance'),
    path('projects/', core.spaces),
    path('projects/<int:project_id>/', core.space),
    path('projects/<int:project_id>/data-dashboard/', core.dashboard),
]
