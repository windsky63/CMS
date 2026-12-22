from django.urls import path
from . import views

urlpatterns = [path('pcf_idf/uploads/', views.upload), path('pcf_idf/jobs/<int:job_id>/result/', views.result)]
