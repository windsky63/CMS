BASE_PERMISSIONS = {'project.view': ('应用', '查看应用'), 'project.edit': ('应用', '编辑应用资料'), 'project.delete': ('应用', '永久删除应用及所属数据'), 'form.view': ('表单', '查看表及记录'), 'form.design': ('表单', '设计表结构与关联'), 'form.delete': ('表单', '删除表'), 'form.record.create': ('表单', '新增记录'), 'form.record.edit': ('表单', '修改记录'), 'form.record.delete': ('表单', '删除记录')}
BASE_PERMISSIONS.update({'directory.manage': ('组织与字典', '维护跨应用组织与字典'), 'directory.delete': ('组织与字典', '删除部门与字典')})

BASE_PERMISSIONS.update({'applications.manage': ('应用','创建应用与调整顺序'), 'files.delete': ('文件','删除文件到回收站')})
