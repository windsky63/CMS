<script setup>
import { ref } from 'vue'
import { workbenchTheme } from '../../src/services/themeSettings'
const open=ref(false)
const variants=['elevated','flat','tonal','outlined','text']
const colors=[undefined,'primary','secondary','success','warning','error','info']
</script>
<template>
 <v-theme-provider :theme="workbenchTheme" with-background><v-card class="style-probe pa-4" style="position:fixed;inset:80px 20px auto auto;z-index:1900;width:1100px;max-width:calc(100vw - 40px);max-height:80vh;overflow:auto">
  <v-card-title>按钮配色检查</v-card-title><v-btn id="probe-open" @click="open=true">打开检查弹窗</v-btn>
  <div v-for="variant in variants" :key="variant" class="d-flex ga-2 my-2"><v-btn v-for="color in colors" :key="color||'neutral'" :data-probe="`${variant}:${color||'neutral'}`" :variant="variant" :color="color">{{color||'默认'}}操作</v-btn></div>
  <v-dialog v-model="open" max-width="560"><v-card title="统一弹窗样式"><v-card-text><v-text-field label="名称"/><p v-for="index in 60" :key="index">用于验证弹窗内容滚动、标题与操作栏的固定位置。</p></v-card-text><v-card-actions><v-spacer/><v-btn @click="open=false">取消</v-btn><v-btn color="primary" variant="flat">保存</v-btn></v-card-actions></v-card></v-dialog>
 </v-card></v-theme-provider>
</template>
