from django.urls import path
from . import views


urlpatterns = [
    path('open-api/keys/', views.keys),
    path('open-api/keys/<uuid:key_id>/', views.key_detail),
    path('open-api/keys/<uuid:key_id>/rotate/', views.rotate),
    path('open-api/options/', views.options),
    path('open-api/audit/', views.audit),
    path('open-api/schema/', views.schema),
    path('open-api/v1/applications/', views.external_applications),
    path('open-api/v1/applications/<int:project_id>/tables/', views.external_tables),
    path('open-api/v1/applications/<int:project_id>/tables/<int:table_id>/', views.external_table),
    path('open-api/v1/applications/<int:project_id>/tables/<int:table_id>/query/', views.external_query),
    path('open-api/v1/openapi.json', views.external_schema),
]
