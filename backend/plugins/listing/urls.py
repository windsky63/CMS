from django.urls import path
from . import views as application
from . import excel_views, records
urlpatterns = [
    path('projects/<int:project_id>/forms/<int:table_id>/rows/<int:row_id>/comments/', records.records),
    path('projects/<int:project_id>/forms/<int:table_id>/draft/', records.records),
    path('projects/<int:project_id>/excel-forms/', excel_views.preview),
    path('projects/<int:project_id>/excel-forms/<int:plan_id>/', excel_views.detail),
    path('projects/<int:project_id>/excel-forms/<int:plan_id>/confirm/', excel_views.confirm),
    path('projects/<int:project_id>/forms/<int:table_id>/presentation/', application.presentation),
]
