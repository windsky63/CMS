<script setup>
import { ref } from 'vue'
import { workbenchTheme } from '../../src/services/themeSettings'
import DateInput from '../../src/platform/forms/DateInput.vue'
import DateCalendar from '../../src/platform/forms/DateCalendar.vue'
const day=ref('2026-12-25'),stamp=ref('2026-12-25T09:15:30.123+08:00'),multiple=ref(['2026-11-02']),limit=ref('2026-12-25')
</script>
<template>
  <v-app :theme="workbenchTheme"><div class="pa-5" style="width:600px;max-width:100%">
    <DateInput v-model="day" label="日期"/>
    <DateInput v-model="stamp" label="日期时间" mode="datetime" value-type="iso"/>
    <p id="stamp">{{ stamp }}</p>
    <DateInput v-model="limit" label="范围日期" min="2026-12-25" max="2026-12-27"/>
    <DateInput label="禁用日期" disabled/>
    <DateInput label="只读日期" model-value="2026-12-25" readonly/>
    <DateCalendar v-model="multiple" multiple :highlighted-dates="['2026-12-10']"/>
    <p id="multiple">{{ multiple.join(',') }}</p>
  </div></v-app>
</template>
