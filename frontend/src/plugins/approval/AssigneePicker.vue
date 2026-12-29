<script setup>
defineProps({ node: Object, members: Array, departments: Array })
</script>
<template>
  <v-select :model-value="node.assignee?.type || 'users'" :items="[{title:$label('指定人员'),value:'users'},{title:$label('指定部门负责人'),value:'department_manager'},{title:$label('发起人部门负责人'),value:'starter_manager'}]" :label="$label(&quot;选人方式&quot;)" @update:model-value="value => { node.assignee = {type:value}; node.users = [] }" />
  <v-select v-if="!node.assignee || node.assignee.type === 'users'" v-model="node.users" :items="members" item-title="username" item-value="id" :label="$label(&quot;处理人员&quot;)" multiple chips />
  <v-select v-else-if="node.assignee.type === 'department_manager'" v-model="node.assignee.department_code" :items="departments" item-title="name" item-value="code" :label="$label(&quot;审批部门&quot;)" />
  <p v-if="node.assignee && node.assignee.type !== 'users'" class="text-caption mb-4">{{ $label("发起时读取当前部门负责人，已发起的流程保留当时的处理人。") }}</p>
  <v-select v-if="node.kind==='approval'" v-model="node.substitutes" multiple chips :items="members" item-title="username" item-value="id" :label="$label('允许转交给（留空禁用）')"/>
</template>
