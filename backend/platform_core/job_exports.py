"""Snapshot-consistent CSV export using the public data and private file services."""
import csv
import io
import json
from tempfile import SpooledTemporaryFile
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files import File
from django.db import connection, transaction
from .data import DataContext, query
from .form_access import resolve
from . import files


def authorize(ctx, payload):
    if not isinstance(payload,dict) or set(payload)-{'table_id','query'} or type(payload.get('table_id'))is not int:
        raise ValidationError('导出需要表单标识')
    spec=payload.get('query',{})
    if not isinstance(spec,dict) or set(spec)-{'filter','sort','fields'}: raise ValidationError('导出查询参数无效')
    query(DataContext(ctx.user,ctx.project,'export'),payload['table_id'],{**spec,'page_size':1})


def export_xlsx(job,payload):
    return export_csv(job,payload,xlsx=True)


def export_csv(job, payload, xlsx=False):
    job.checkpoint(5,'读取表单数据')
    ctx=job.context
    table=resolve(ctx.project,payload['table_id'])
    spec=payload.get('query',{})
    keys=spec.get('fields',[f['key'] for f in table.fields])
    fields={f['key']:f for f in table.fields}
    def safe_text(value):
        text=str(value)
        return "'"+text if text.lstrip().startswith(('=','+','-','@')) else text
    def cell(key,value):
        if value is None: return ''
        kind=fields[key]['type']
        if kind in {'json','attachment'}:return safe_text(json.dumps(value,ensure_ascii=False))
        return safe_text(value) if kind in {'text','enum','dictionary'} else str(value)
    with SpooledTemporaryFile(max_size=1024*1024) as raw:
        text=io.TextIOWrapper(raw,encoding='utf-8-sig',newline='')
        workbook=None
        try:
            if xlsx:
                from openpyxl import Workbook
                from openpyxl.cell import WriteOnlyCell
                workbook=Workbook(write_only=True);sheet=workbook.create_sheet('数据')
                class Writer:
                    def writerow(self,values):
                        cells=[]
                        for value in values:
                            if len(str(value))>32767:raise ValidationError('字段超过 XLSX 单元格长度上限，请改用 CSV')
                            item=WriteOnlyCell(sheet,value=str(value));item.data_type='s';cells.append(item)
                        sheet.append(cells)
                writer=Writer()
            else:writer=csv.writer(text)
            writer.writerow([fields[key]['label'] if xlsx else safe_text(fields[key]['label']) for key in keys])
            count=0;page=1
            if connection.in_atomic_block: raise ValidationError('导出必须在独立工作事务中运行')
            # A one-transaction MySQL read snapshot keeps later pages consistent.
            with connection.cursor() as cursor: cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            with transaction.atomic():
                while True:
                    result=query(DataContext(ctx.user,ctx.project,'export'),table.pk,{**spec,'page':page,'page_size':500})
                    for row in result['rows']:
                        values=[cell(key,row['values'].get(key)) for key in keys]
                        if xlsx:
                            # Explicit string cells preserve IDs, decimals and literal formulas.
                            values=[json.dumps(row['values'][key],ensure_ascii=False) if fields[key]['type'] in {'json','attachment'} and row['values'].get(key) is not None else str(row['values'].get(key)) if row['values'].get(key) is not None else '' for key in keys]
                            if count>=1048575:raise ValidationError('记录超过 XLSX 行数上限')
                        writer.writerow(values);count+=1
                    text.flush()
                    if raw.tell()>settings.ERP_MAX_FILE_SIZE: raise ValidationError('导出超过文件大小限制，请缩小筛选范围')
                    if page>=result['totalPages']: break
                    page+=1
            if xlsx:
                workbook.save(raw)
                if raw.tell()>settings.ERP_MAX_FILE_SIZE:raise ValidationError('导出超过文件大小限制')
            job.checkpoint(90,'保存导出文件')
            raw.seek(0)
            # The output reference and successful job state commit together.
            with job.atomic():
                item=files.generate(job.context,File(raw,name=f'{table.name[:100]}.{ "xlsx" if xlsx else "csv"}'),table.pk)
                job.complete({'file_id':item['id'],'file_version':item['version'],'table_id':table.pk,'rows':count})
            return {}
        finally:
            if workbook:workbook.close()
            text.detach()
