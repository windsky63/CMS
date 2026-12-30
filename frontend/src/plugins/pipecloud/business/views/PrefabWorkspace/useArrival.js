import { computed, ref, watch } from 'vue'
import { useWorkspaceRead } from './useWorkspaceReads'
import { fetchArrivalFiles, fetchArrivalFileRows, fetchTodayArrival, uploadArrivalFileRequest, withdrawArrivalImport } from '../../api/workflow'
import { t, loadSummary } from '../../services/pipecloudState'
import { selectedProjectId, selectedProjectParams } from '../../../../../services/projectState'
import { showNotice } from '../../../../../platform/feedback'

export function useArrival(showArrivalTabs, loadArrivalDashboard) {
  const arrivalError = ref('')
  const todayError = ref('')
  const withdrawalError = ref('')
  const withdrawing = ref(false)
  const arrivalFiles = ref({
    path: '',
    total: 0,
    files: [],
  })
  const todayArrival = ref({
    date: '',
    file: null,
    sheet: '',
    sheets: [],
    total: 0,
    columns: [],
    rows: [],
    summary: {},
  })
  const arrivalFileDetail = ref({
    file: null,
    sheet: '',
    sheets: [],
    total: 0,
    columns: [],
    rows: [],
    summary: {},
  })
  const selectedArrivalFile = ref('')
  const selectedArrivalSheet = ref('')
  const arrivalImportFeedback = ref(null)
  const arrivalSubmitting = ref(false)

  const files = useWorkspaceRead('arrivalFilesReadFailed',ref(false),arrivalError)
  const detail = useWorkspaceRead('arrivalFileReadFailed',ref(false),arrivalError)
  const today = useWorkspaceRead('todayArrivalReadFailed',ref(false),todayError)
  const arrivalLoading = computed(()=> files.loading.value || detail.loading.value || today.loading.value)
  const emptyDetails = () => ({file:null,sheet:'',sheets:[],total:0,columns:[],rows:[],summary:{}})
  watch(selectedProjectId,()=>{
    selectedArrivalFile.value=selectedArrivalSheet.value=''
    todayArrival.value={...emptyDetails(),date:''}
    arrivalFileDetail.value=emptyDetails()
    arrivalFiles.value={files:[],total:0,path:''}
    arrivalImportFeedback.value=null
    todayError.value=arrivalError.value=withdrawalError.value=''
  })
  function loadTodayArrival(options={}) {
    if(!showArrivalTabs.value)return
    return today.run(signal=>fetchTodayArrival(selectedProjectParams(),{signal}),value=>{todayArrival.value=value},
      {signal:options.signal,failure:()=>{todayArrival.value={...emptyDetails(),date:''}}})
  }
  function loadArrivalFiles(options={}) {
    if(!showArrivalTabs.value)return
    detail.cancel()
    return files.run(signal=>fetchArrivalFiles(selectedProjectParams(),{signal}),async (payload,signal)=>{
      arrivalFiles.value=payload
      const selected=payload.files?.find(file=>file.name===selectedArrivalFile.value) || payload.files?.[0]
      selectedArrivalFile.value=selected?.name || ''
      if(selected)return loadArrivalFileDetail(selected.name,'',{signal})
      arrivalFileDetail.value=emptyDetails()
      selectedArrivalSheet.value=''
    },{signal:options.signal,failure:()=>{
      arrivalFiles.value={files:[],total:0,path:''}
      arrivalFileDetail.value=emptyDetails()
    }})
  }
  function loadArrivalFileDetail(fileName,sheet,options={}) {
    if(!showArrivalTabs.value || !fileName)return
    return detail.run(signal=>fetchArrivalFileRows(selectedProjectParams(),fileName,sheet,{signal}),payload=>{
      arrivalFileDetail.value=payload
      selectedArrivalFile.value=payload.file?.name || fileName
      selectedArrivalSheet.value=payload.sheet || ''
    },{signal:options.signal,failure:()=>{arrivalFileDetail.value=emptyDetails()}})
  }
  function refreshArrival() {
    return Promise.all([loadArrivalFiles(),loadTodayArrival(),loadArrivalDashboard(),loadSummary()])
  }
  async function changeArrivalFile(fileName) {
    selectedArrivalSheet.value = ''
    await loadArrivalFileDetail(fileName, '')
  }

  async function changeArrivalSheet(sheet) {
    await loadArrivalFileDetail(selectedArrivalFile.value, sheet)
  }

  async function confirmArrivalImport(payload) {
    const files = Array.isArray(payload) ? payload : Array.from(payload?.target?.files || [])
    if (payload?.target) payload.target.value = ''
    if (files.length) {
      await uploadArrivalFile(files)
    }
  }

  async function withdrawArrival(receiptId) {
    if (withdrawing.value) return
    const project = selectedProjectId.value
    withdrawing.value = true
    withdrawalError.value = ''
    try {
      const result = await withdrawArrivalImport(selectedProjectParams(), receiptId)
      if(project!==selectedProjectId.value)return
      selectedArrivalFile.value = ''
      showNotice('success', result.message || t('operationDone'))
      await refreshArrival()
    } catch (error) {
      if(project!==selectedProjectId.value)return
      withdrawalError.value = error.message
    } finally {
      withdrawing.value = false
    }
  }

  async function uploadArrivalFile(files) {
    if (arrivalSubmitting.value) return
    const project = selectedProjectId.value
    arrivalSubmitting.value = true
    let posted = false
    try {
      const payload = await uploadArrivalFileRequest(selectedProjectParams(), files)
      if(project!==selectedProjectId.value)return
      posted = true
      arrivalImportFeedback.value = { type: 'success', text: t('arrivalImportSuccess', { count: payload.files?.length ?? files.length }) }
      selectedArrivalFile.value = payload.file?.name || selectedArrivalFile.value
      selectedArrivalSheet.value = ''
      await refreshArrival()
      if(project!==selectedProjectId.value)return
      if (arrivalError.value || todayError.value) {
        arrivalImportFeedback.value = { type: 'warning', text: t('arrivalRefreshFailed', { message: '' }) }
      }
    } catch (error) {
      if(project!==selectedProjectId.value)return
      const text = error.uncertain ? error.message : t(posted ? 'arrivalRefreshFailed' : 'arrivalFileUploadFailed', { message: error.message })
      arrivalImportFeedback.value = { type: posted || error.uncertain ? 'warning' : 'error', text, errors: error.payload?.errors }
    } finally {
      arrivalSubmitting.value = false
    }
  }

  return { arrivalError, todayError, withdrawalError, withdrawing, arrivalFiles, todayArrival,
    arrivalFileDetail, selectedArrivalFile, selectedArrivalSheet, arrivalImportFeedback, arrivalSubmitting,
    arrivalLoading, loadTodayArrival, loadArrivalFiles, changeArrivalFile, changeArrivalSheet, confirmArrivalImport, withdrawArrival }
}
