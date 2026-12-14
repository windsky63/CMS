from django.contrib import admin

from pipecloud.models import ProjectDashboardMember, DashboardRevision, Project, BusinessTable
from pipecloud.models import AccessRole, UserProjectRole

@admin.register(AccessRole)
class AccessRoleAdmin(admin.ModelAdmin):
    list_display=('name','builtin')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request,obj=None): return False
    def has_delete_permission(self, request,obj=None): return False

@admin.register(UserProjectRole)
class UserProjectRoleAdmin(admin.ModelAdmin):
    list_display=('user','project','role')
    list_filter=('project','role')
    autocomplete_fields=('user',)

admin.site.site_header = 'PipeCloud 管理后台'
admin.site.site_title = 'PipeCloud 后台'
admin.site.index_title = '用户、项目与权限管理'

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('id', 'project_name')
    search_fields = ('project_name',)

@admin.register(BusinessTable)
class BusinessTableAdmin(admin.ModelAdmin):
    list_display = ('name', 'project', 'revision', 'updated_at')
    readonly_fields = ('project', 'name', 'fields', 'revision', 'schema_busy', 'created_at', 'updated_at')
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(ProjectDashboardMember)
class DashboardMemberAdmin(admin.ModelAdmin):
    list_display = ('project', 'user', 'role')
    list_filter = ('role', 'project')
    autocomplete_fields = ('user',)
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False
    def has_delete_permission(self,request,obj=None): return False


@admin.register(DashboardRevision)
class DashboardRevisionAdmin(admin.ModelAdmin):
    list_display = ('project', 'version', 'actor', 'restored_from', 'created_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
