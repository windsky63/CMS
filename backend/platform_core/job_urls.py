from django.urls import path
from . import job_views as views

urlpatterns=[
    path('imports/<int:run_id>/start/',views.bulk_start),
    path('imports/inspect/',views.import_inspect),
    path('',views.collection),
    path('schedules/',views.schedules),
    path('schedules/<int:schedule_id>/',views.schedule_detail),
    path('<int:job_id>/',views.detail),
    path('<int:job_id>/cancel/',views.cancel),
    path('<int:job_id>/retry/',views.retry),
]
