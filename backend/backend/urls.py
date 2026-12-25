"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path

from platform_core.views import catalog, management, configuration, form_sharing
from platform_core.ai_views import confirm_plan, cancel_plan
from platform_core.health import readiness

urlpatterns = [
    path('api/pipecloud/platform/form-collections/', include('platform_core.form_collection_urls')),
    path('api/pipecloud/platform/form-templates/', include('platform_core.template_urls')),
    path('health/', readiness),
    path('api/pipecloud/platform/ai/plans/<int:plan_id>/confirm/',confirm_plan),
    path('api/pipecloud/platform/ai/plans/<int:plan_id>/cancel/',cancel_plan),
    path('api/pipecloud/platform/directory/', include('platform_core.directory_urls')),
    path('api/pipecloud/platform/jobs/', include('platform_core.job_urls')),
    path('api/pipecloud/platform/files/', include('platform_core.file_urls')),
    path('api/pipecloud/platform/data/', include('platform_core.data_urls')),
    path('api/pipecloud/platform/forms/<int:table_id>/sharing/', form_sharing),
    path('api/pipecloud/platform/plugins/<slug:plugin_id>/configuration/', configuration),
    path("api/pipecloud/platform/plugins/manage/", management),
    path("api/pipecloud/platform/plugins/", catalog),
    path('admin/', admin.site.urls),
    path('api/pipecloud/', include('pipecloud.urls')),
]
