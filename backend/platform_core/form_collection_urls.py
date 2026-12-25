from django.urls import path
from . import form_collection_views as views
urlpatterns=[path('',views.manage),path('<int:link_id>/',views.manage),path('public/<uuid:token>/',views.public)]
