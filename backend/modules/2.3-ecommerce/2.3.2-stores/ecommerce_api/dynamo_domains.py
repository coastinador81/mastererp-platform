"""Store domain requests; global ownership must be reserved by the control plane."""
from datetime import datetime, timezone
import re
from uuid import uuid4
from standard_serverless.store import Mutation, StorageConflict
from tenant_security.http import HttpError

TABLE='ventas_digitales.tienda_dominios'


def read(directory, company, store):
    directory.authorize(company)
    directory.store(store)
    rows=[row for row in directory.storage.query(TABLE) if row['tienda_id']==store and row['estado']!='REMOVED']
    rows.sort(key=lambda row:(not row['principal'],row['dominio']))
    mapping={'id':'id','domain':'dominio','type':'tipo','status':'estado','primary':'principal',
             'dns_instructions':'instrucciones_dns','last_error':'ultimo_error','verified_at':'verificado_en',
             'version':'version'}
    return [{key:row.get(column) for key,column in mapping.items()} for row in rows]


def request(directory, company, store_id, domain, kind, version):
    directory.authorize(company)
    before=directory.store(store_id)
    directory.context.require('digital_sales.ecommerce','digital_sales.ecommerce.write',before['nodo_id'])
    if before['estado']!='DRAFT':
        raise StorageConflict('Only draft stores can change domain')
    if type(version) is not int or before['version']!=version:
        raise StorageConflict('Stale store version')
    if (kind not in ('MANAGED_SUBDOMAIN','CUSTOM') or not isinstance(domain,str)
            or not re.fullmatch('[a-z0-9][a-z0-9.-]{1,251}[a-z0-9]',domain) or '.' not in domain):
        raise HttpError(400,'Invalid domain request',code='invalid_request')
    directory.reserve_domain(company,store_id,domain)
    stamp=datetime.now(timezone.utc).isoformat()
    rows=[row for row in directory.storage.query(TABLE) if row['tienda_id']==store_id]
    current=next((row for row in rows if row['dominio']==domain),None)
    identifier=current['id'] if current else str(uuid4())
    after={**(current or {}),'id':identifier,'tenant_id':directory.storage.scope.tenant_id,'empresa_id':company,
           'tienda_id':store_id,'dominio':domain,'tipo':kind,'principal':True,'ultimo_error':None,
           'estado':'DNS_PENDING' if not current or current['estado']=='FAILED' else current['estado'],
           'actualizado_en':stamp,'version':current['version']+1 if current else 1}
    if not current:
        after.update(instrucciones_dns={},referencias_recursos={},verificado_en=None)
    changes=[Mutation(TABLE,{'id':identifier},current,after)]
    for row in rows:
        if row['principal'] and row['id']!=identifier:
            changes.append(Mutation(TABLE,{'id':row['id']},row,
                                    {**row,'principal':False,'version':row['version']+1,'actualizado_en':stamp}))
    changes.extend([Mutation('ventas_digitales.tiendas',{'id':store_id},before,
                             {**before,'dominio':domain,'version':version+1,'actualizado_en':stamp}),
                    directory.context.audit('tienda_dominio',identifier,'digital_sales.ecommerce.domain.request')])
    directory.context.transact(changes)
    return next(row for row in read(directory,company,store_id) if row['id']==identifier)
