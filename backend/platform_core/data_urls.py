from django.urls import path
from . import data_views as views

urlpatterns=[
    path('tables/<int:table_id>/upgrades/',views.schema_plans),
    path('tables/<int:table_id>/upgrades/<int:plan_id>/apply/',views.apply_schema),
    path('tables/<int:table_id>/master-detail/',views.master_detail),
    path('tables/<int:table_id>/query/',views.records),
    path('tables/<int:table_id>/batch/',views.batch_records),
    path('tables/<int:table_id>/batch-delete/',views.batch_delete),
    path('tables/<int:table_id>/formula-preview/',views.preview_formulas),
    path('tables/<int:table_id>/capabilities/',views.capabilities),
    path('tables/<int:table_id>/behavior/',views.behavior),
    path('tables/<int:table_id>/trash/',views.trash),
    path('tables/<int:table_id>/rows/<int:row_id>/history/',views.history),
    path('tables/<int:table_id>/rows/<int:row_id>/restore/',views.restore),
    path('tables/<int:table_id>/rows/<int:row_id>/purge/',views.purge),
    path('tables/<int:table_id>/rows/<int:row_id>/actions/<slug:action_id>/',views.action),
]
