"""Read retained ownership metadata without importing an optionally disabled app."""
from django.db import connection, ProgrammingError


def design_policies(table_ids):
    if not table_ids:return {}
    placeholders=','.join(['%s']*len(table_ids))
    quote=connection.ops.quote_name
    try:
        with connection.cursor() as cursor:
            cursor.execute(f'SELECT table_id FROM {quote("erp_pipecloud_formbinding")} WHERE table_id IN ({placeholders}) UNION SELECT table_id FROM {quote("erp_pipecloud_provisionedform")} WHERE table_id IN ({placeholders})',[*table_ids,*table_ids])
            protected={row[0] for row in cursor.fetchall()}
    except ProgrammingError as error:
        # A fresh deployment may never have installed this optional plugin.
        if error.args and error.args[0]==1146:return {}
        raise
    return {pk:{'schema_locked':True,'behavior_locked':True,'delete_locked':True,'owner':'PipeCloud'} for pk in protected}
