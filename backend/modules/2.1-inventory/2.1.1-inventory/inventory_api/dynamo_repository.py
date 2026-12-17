"""Candidate Standard inventory administration; uses canonical control-plane auth."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4
from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from standard_serverless.inventory import ReservationPlanner
from tenant_security.http import HttpError


def invalid(message):raise HttpError(400,message,code='invalid_request')


class DynamoInventoryRepository:
    def __init__(self,context,name_sort_key):
        self.context,self.storage,self.sort_key=context,context.storage,name_sort_key

    def scope(self,company,node,permission):
        if str(UUID(str(company)))!=self.storage.scope.company_id:raise PermissionError('Company differs from binding')
        node=str(UUID(str(node))) if node is not None else None
        self.context.require('erp.catalog',permission,node)
        return node

    def list(self,company,node,product=None,limit=100):
        node=self.scope(company,node,'catalog.inventory.read')
        if type(limit) is not int or not 1<=limit<=201:invalid('Invalid limit')
        products={row['id']:row for row in self.storage.query('catalogo.productos')}
        rows=[row for row in self.storage.query('catalogo.inventarios') if row['nodo_id']==node
              and row['producto_id'] in products and (product is None or row['producto_id']==str(product))]
        rows.sort(key=lambda row:(self.sort_key(products[row['producto_id']]['nombre']),row['producto_id']))
        result=[{'company_id':company,'node_id':node,'product_id':row['producto_id'],
                 'product_code':products[row['producto_id']]['codigo'],'product_name':products[row['producto_id']]['nombre'],
                 'stock':row['existencia'],'reserved':row['reservado'],'available':row['existencia']-row['reservado'],
                 'sales_enabled':row['ventas_habilitadas'],'updated_at':row['actualizado_en'],'version':row['version']} for row in rows[:limit]]
        if product is not None:
            if not result:raise HttpError(404,'Inventory not found',code='not_found')
            return result[0]
        return result

    def list_page(self,company,node,limit=100,offset=0):
        # Full bound-node read before slicing; never advertise a page-local total.
        node=self.scope(company,node,'catalog.inventory.read')
        if type(limit) is not int or not 1<=limit<=200 or type(offset) is not int or offset<0:invalid('Invalid pagination')
        if self.storage.get('operaciones.nodos',{'id':node}) is None:raise HttpError(404,'Node not found',code='not_found')
        products=self.storage.query('catalogo.productos')
        products.sort(key=lambda row:(self.sort_key(row['nombre']),row['id']))
        inventory={row['producto_id']:row for row in self.storage.query('catalogo.inventarios') if row['nodo_id']==node}
        categories={row['slug']:row for row in self.storage.query('catalogo.categorias')}
        providers={row['tercero_id']:row for row in self.storage.query('catalogo.proveedores_catalogo')}
        thirds={row['id']:row for row in self.storage.query('catalogo.terceros')}
        links=self.storage.query('catalogo.producto_proveedores')
        views=[]
        for product in products[offset:offset+limit]:
            row=inventory.get(product['id'],{})
            preferred=[link for link in links if link['producto_id']==product['id'] and link['preferido']
                       and link['tercero_id'] in providers and link['tercero_id'] in thirds]
            preferred.sort(key=lambda link:(self.sort_key(thirds[link['tercero_id']]['nombre']),link['tercero_id']))
            supplier=preferred[0] if preferred else None
            stock,reserved=row.get('existencia',Decimal(0)),row.get('reservado',Decimal(0))
            category=product.get('categoria_ref')
            views.append({'company_id':company,'node_id':node,'product_id':product['id'],'product_code':product['codigo'],
                          'product_name':product['nombre'],'category_ref':category,'category_name':categories.get(category,{}).get('nombre',category),
                          'preferred_supplier_id':supplier['tercero_id'] if supplier else None,
                          'preferred_supplier_name':thirds[supplier['tercero_id']]['nombre'] if supplier else None,
                          'preferred_supplier_code':(supplier.get('codigo_proveedor') or providers[supplier['tercero_id']]['codigo']) if supplier else None,
                          'stock':stock,'reserved':reserved,'available':stock-reserved,'initialized':bool(row),
                          'sales_enabled':row.get('ventas_habilitadas',True),'updated_at':row.get('actualizado_en'),'version':row.get('version',0)})
        return {'items':views,'total':len(products),'limit':limit,'offset':offset}

    @staticmethod
    def reason(value):
        if not isinstance(value,str) or not 1<=len(value.strip())<=500:invalid('Inventory reason required')
        return value.strip()

    def movement(self,node,product,kind,quantity,before,after,reason,reference=None):
        identifier=str(uuid4())
        return Mutation('catalogo.movimientos_inventario',{'id':identifier},None,
          {'id':identifier,'tenant_id':self.storage.scope.tenant_id,'empresa_id':self.storage.scope.company_id,
           'nodo_id':node,'producto_id':product,'tipo':kind,'cantidad':quantity,'anterior':before,'nuevo':after,
           'motivo':reason,'referencia':reference,'actor_id':self.context.actor_id,'correlation_id':self.context.correlation_id,
           'creado_en':datetime.now(timezone.utc).isoformat()})

    def set_stock(self,company,node,product,payload,key):
        node=self.scope(company,node,'catalog.inventory.write');product=str(UUID(str(product)))
        reason=self.reason(payload.get('reason'))
        if isinstance(payload.get('stock'),bool):invalid('Invalid stock')
        try:stock=Decimal(str(payload['stock']))
        except (KeyError,InvalidOperation):invalid('Invalid stock')
        if not stock.is_finite() or stock<0 or stock.as_tuple().exponent < -6:invalid('Invalid stock')
        version=payload.get('version',0)
        if type(version) is not int or version<0:invalid('Invalid version')
        command=Command(self.storage,self.context.actor_id,'catalog.inventory.set',key,
                        {'node':node,'product':product,'stock':stock,'version':version,'reason':reason})
        replay,result=command.replay()
        if replay:return result
        primary={'tenant_id':self.storage.scope.tenant_id,'empresa_id':company,'nodo_id':node,'producto_id':product}
        before=self.storage.get('catalogo.inventarios',primary)
        if before is None and version!=0 or before is not None and before['version']!=version:raise StorageConflict('Inventory version changed')
        old_stock=before['existencia'] if before else Decimal(0)
        reserved=before['reservado'] if before else Decimal(0)
        if stock<reserved:raise StorageConflict('Stock below existing reservations')
        parent=self.storage.get('catalogo.productos',{'id':product});branch=self.storage.get('operaciones.nodos',{'id':node})
        if parent is None or branch is None:invalid('Product or node unavailable')
        after={**(before or primary),'existencia':stock,'reservado':reserved,'disponible':stock-reserved,
               'ventas_habilitadas':before['ventas_habilitadas'] if before else True,'version':version+1,
               'actualizado_por':self.context.actor_id,'actualizado_en':datetime.now(timezone.utc).isoformat()}
        result={'company_id':company,'node_id':node,'product_id':product,'product_code':parent['codigo'],'product_name':parent['nombre'],
                'stock':stock,'reserved':reserved,'available':stock-reserved,'sales_enabled':after['ventas_habilitadas'],
                'updated_at':after['actualizado_en'],'version':after['version']}
        changes=[Mutation('catalogo.inventarios',primary,before,after),Mutation('catalogo.productos',{'id':product},parent,parent),
                 Mutation('operaciones.nodos',{'id':node},branch,branch),command.mutation(product,result),
                 self.context.audit('inventario',product,'catalog.inventory.set')]
        if stock!=old_stock:changes.append(self.movement(node,product,'SET',stock-old_stock,old_stock,stock,reason))
        self.context.transact(changes)
        return result

    def reserve(self,company,node,payload,key):
        node=self.scope(company,node,'catalog.inventory.reserve')
        items=payload.get('items')
        if not isinstance(items,list) or not items:invalid('Reservation items required')
        quantities=[]
        for item in items:
            if not isinstance(item,dict) or not {'product_id','quantity'}<=set(item):invalid('Invalid reservation item')
            if isinstance(item['quantity'],bool):invalid('Invalid quantity')
            quantities.append((str(UUID(str(item['product_id']))),Decimal(str(item['quantity']))))
        reference=payload.get('reference')
        if reference is not None and (not isinstance(reference,str) or not 1<=len(reference.strip())<=128):invalid('Invalid reservation reference')
        command=Command(self.storage,self.context.actor_id,'catalog.inventory.reserve',key,
                        {'node':node,'items':quantities,'reference':reference})
        replay,result=command.replay()
        if replay:return result
        branch=self.storage.get('operaciones.nodos',{'id':node})
        if branch is None or branch['estado']!='ACTIVE' or not branch['acepta_pedidos']:invalid('Node unavailable')
        changes,lines=ReservationPlanner(self.storage).reserve(node,quantities)
        identifier=str(uuid4());stamp=datetime.now(timezone.utc).isoformat()
        reservation={'id':identifier,'tenant_id':self.storage.scope.tenant_id,'empresa_id':company,'nodo_id':node,
                     'estado':'ACTIVE','referencia_externa':reference,'idempotency_key':key,'creado_por':self.context.actor_id,
                     'creado_en':stamp,'actualizado_en':stamp}
        additions=[]
        for change in changes:
            change.after.update(actualizado_por=self.context.actor_id,actualizado_en=stamp)
            line=next(row for row in lines if row['product_id']==change.key['producto_id'])
            primary={'tenant_id':self.storage.scope.tenant_id,'empresa_id':company,'reserva_id':identifier,'producto_id':line['product_id']}
            additions.append(Mutation('catalogo.reserva_inventario_lineas',primary,None,{**primary,'nodo_id':node,'cantidad':line['quantity']}))
            additions.append(self.movement(node,line['product_id'],'RESERVE',line['quantity'],change.before['reservado'],change.after['reservado'],'RESERVATION',identifier))
        result={'reservation_ref':identifier,'status':'ACTIVE'}
        self.context.transact([*changes,*additions,Mutation('catalogo.reservas_inventario',{'id':identifier},None,reservation),
                              Mutation('operaciones.nodos',{'id':node},branch,branch),command.mutation(identifier,result),
                              self.context.audit('reserva',identifier,'catalog.inventory.reserve')])
        return result

    def finalize(self,company,reservation,payload):
        self.scope(company,None,'catalog.inventory.reserve')
        reservation=str(UUID(str(reservation)));action=payload.get('action');reason=self.reason(payload.get('reason'))
        if action not in ['RELEASE','COMMIT']:invalid('Invalid finalization action')
        before=self.storage.get('catalogo.reservas_inventario',{'id':reservation})
        if before is None:raise HttpError(404,'Reservation not found',code='not_found')
        self.scope(company,before['nodo_id'],'catalog.inventory.reserve')
        expected='COMMITTED' if action=='COMMIT' else 'RELEASED'
        if before['estado']==expected:return {'reservation_ref':reservation,'status':expected}
        if before['estado']!='ACTIVE':raise StorageConflict('Reservation already finalized differently')
        # Linked orders must finalize reservation inside their owning command.
        linked=[row for row in self.storage.query('operaciones.pedidos') if row['reserva_inventario_ref']==reservation]
        if linked:raise StorageConflict('Order owns reservation; use its transition command')
        lines=[row for row in self.storage.query('catalogo.reserva_inventario_lineas') if row['reserva_id']==reservation]
        changes=ReservationPlanner(self.storage).finish(before['nodo_id'],[(row['producto_id'],row['cantidad']) for row in lines],commit=action=='COMMIT')
        stamp=datetime.now(timezone.utc).isoformat()
        movements=[]
        for change in changes:
            change.after.update(actualizado_por=self.context.actor_id,actualizado_en=stamp)
            quantity=next(row['cantidad'] for row in lines if row['producto_id']==change.key['producto_id'])
            field='existencia' if action=='COMMIT' else 'reservado'
            movements.append(self.movement(before['nodo_id'],change.key['producto_id'],action,-quantity,change.before[field],change.after[field],reason,reservation))
        self.context.transact([*changes,*movements,Mutation('catalogo.reservas_inventario',{'id':reservation},before,
                              {**before,'estado':expected,'actualizado_en':stamp}),self.context.audit('reserva',reservation,'catalog.inventory.reservation.finalize')])
        return {'reservation_ref':reservation,'status':expected}
