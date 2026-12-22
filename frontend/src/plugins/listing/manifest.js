export default {
  id:'listing', version:'1.3.0',apiVersion:1,
  designTabs:[
    {id:'list',title:'列表设计',order:30,load:()=>import('./ListDesigner.vue')},
    {id:'behavior',title:'业务规则',order:35,load:()=>import('./BehaviorDesigner.vue')},
    {id:'settings',title:'表单设置',order:40,load:()=>import('./FormSettings.vue')},
    {id:'excel-form',title:'Excel 建表',order:50,scope:'application',pageTypes:['form','dashboard'],permissions:['project.view','project.edit','form.view','form.design'],load:()=>import('./ExcelFormDesigner.vue')},
  ],
}
