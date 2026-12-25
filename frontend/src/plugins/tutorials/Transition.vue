<script setup>
import {onMounted} from 'vue'
import {useRouter} from 'vue-router'
import {readPreviewReturnPath} from '../../platform/previewNavigation'

const router=useRouter()
onMounted(()=>{if(!readPreviewReturnPath())router.replace('/home')})
</script>

<template><div aria-busy="true"/></template>
