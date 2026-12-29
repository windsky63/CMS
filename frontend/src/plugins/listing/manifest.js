export default {
  id:'listing', version:'1.10.0',apiVersion:1,
  recordTools:()=>import('./RecordTools.vue'),
  fieldControls:[
    ...[
      ['people','人员多选','json','mdi-account-multiple'],['department','所属部门','integer','mdi-office-building'],['signature','手写签名','json','mdi-draw'],
      ['multiline','多行文本','text','mdi-text-long'],['radio','单选按钮','enum','mdi-radiobox-marked'],
      ['checkboxes','复选组','json','mdi-checkbox-marked-outline'],['images','图片','attachment','mdi-image-outline'],
      ['email','邮箱','text','mdi-email-outline'],['url','网址','text','mdi-link-variant'],['phone','电话','text','mdi-phone-outline'],['rating','评分','number','mdi-star-outline'],
    ].map(([key,title,baseType,icon])=>({id:`listing.${key}`,title,baseType,icon,load:()=>import('./FieldControl.vue'),...(['checkboxes','images','rating','url','people','department','signature'].includes(key)?{displayLoad:()=>import('./FieldDisplay.vue')} : {}),...(key==='checkboxes'?{defaultOptions:{choices:['选项一','选项二']},editorLoad:()=>import('./FieldOptions.vue')}:{}),...(key==='radio'?{defaults:{options:['选项一','选项二']}}:{})})),
  ],
  formImporters:[{id:'listing.excel',title:'导入',description:'从 Excel 生成字段，可同时导入已有数据',icon:'mdi-microsoft-excel',permissions:['project.view','project.edit','form.view','form.design'],load:()=>import('./ExcelFormDesigner.vue')}],
  designTabs:[
    {id:'list',title:'视图设计',icon:'mdi-table-cog',order:30,load:()=>import('./ListDesigner.vue')},
    {id:'behavior',title:'业务规则',featureMenu:true,visibleFor:table=>!table?.design_policy?.behavior_locked,icon:'mdi-function-variant',order:35,load:()=>import('./BehaviorDesigner.vue')},
    {id:'settings',title:'表单设置',featureMenu:true,icon:'mdi-file-cog-outline',order:40,load:()=>import('./FormSettings.vue')},
  ],
}
