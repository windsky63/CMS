<script setup>
defineProps({ node: Object, members: Array, departments: Array })
</script>
<template>
  <v-select :model-value="node.assignee?.type || 'users'" :items="[{title:'指定人员',value:'users'},{title:'指定部门负责人',value:'department_manager'},{title:'发起人部门负责人',value:'starter_manager'}]" label="选人方式" @update:model-value="value => { node.assignee = {type:value}; node.users = [] }" />
  <v-select v-if="!node.assignee || node.assignee.type === 'users'" v-model="node.users" :items="members" item-title="username" item-value="id" label="处理人员" multiple chips />
  <v-select v-else-if="node.assignee.type === 'department_manager'" v-model="node.assignee.department_code" :items="departments" item-title="name" item-value="code" label="审批部门" />
  <p v-if="node.assignee && node.assignee.type !== 'users'" class="text-caption mb-4">发起时读取当前部门负责人，已发起的流程保留当时的处理人。</p>
</template>
