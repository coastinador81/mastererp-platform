import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import * as client from '@/shared/api/client';
import { useMastererp } from '../erp/hooks/useMastererp';
import { workspaceRoutes } from './routes';
import { workspaceCache } from './workspaceCache';
import './OrdersWorkspace';

vi.mock('@/modules/auth', async original => ({
  ...(await original<typeof import('@/modules/auth')>()), currentAccountEmail: () => 'inventory@example.test',
}));
vi.mock('@/modules/workspace', async original => ({
  ...(await original<typeof import('@/modules/workspace')>()),
  TopbarCenter: ({ children }: {children: import('react').ReactNode}) => <div>{children}</div>,
}));

const initial = useMastererp.getState();
const root = '/espacio/ecommerce/inventario';
const nodes = [{id:'north',name:'Norte'},{id:'south',name:'Sur'}];
const row = (stock = 5, name = 'Producto uno') => ({
  product_id:'product-1',product_name:name,product_code:'PRD-1',stock,reserved:1,available:stock-1,version:1,
});

function show(path = root, write = false, metadata = {country_code:'PT',base_currency_code:'EUR'}, permissions?: string[]) {
  useMastererp.setState({status:'connected',check:async()=>{},tenant:'tenant',company:'one',context:{
    tenant_id:'tenant',modules:['digital_sales.ecommerce','erp.catalog'],
    permissions: permissions ?? ['catalog.inventory.read','operations.nodes.read',...(write?['catalog.inventory.write']:[])],
    companies:[{id:'one',name:'Primera',...metadata},{id:'two',name:'Segunda'}],
  }});
  const router = createMemoryRouter([{path:'/espacio',children:workspaceRoutes}],{initialEntries:[path]});
  return {...render(<RouterProvider router={router}/>),router};
}

afterEach(()=>{cleanup();workspaceCache(null,'');useMastererp.setState(initial,true);vi.restoreAllMocks();sessionStorage.clear();});

test('abre existencias y su ficha con enlaces canónicos y conserva el acceso de solo lectura',async()=>{
  vi.spyOn(client.api,'get').mockImplementation(async path=>({items:path.endsWith('/nodes')?nodes:[row()]}) as never);
  const user=userEvent.setup(),view=show();
  const link=await screen.findByRole('link',{name:'Producto uno'});
  expect(link).toHaveAttribute('href',root+'/product-1');
  await user.click(link);
  expect(view.router.state.location.pathname).toBe(root+'/product-1');
  expect(await screen.findByText(/Tienes acceso de solo lectura/)).toBeVisible();
  expect(screen.queryByRole('button',{name:'Guardar existencias'})).not.toBeInTheDocument();
  await user.click(screen.getByRole('link',{name:/Volver a existencias/}));
  expect(await screen.findByRole('link',{name:'Producto uno'})).toBeVisible();
  act(()=>useMastererp.setState({company:'two'}));
  await waitFor(()=>expect(client.api.get).toHaveBeenCalledWith(expect.stringContaining('/companies/two/nodes'),expect.anything()));
});

test('guarda stock con motivo, versión e idempotencia y refresca las existencias',async()=>{
  let stock=5;
  vi.spyOn(client.api,'get').mockImplementation(async path=>({items:path.endsWith('/nodes')?nodes:[row(stock)]}) as never);
  const write=vi.spyOn(client,'request').mockImplementation(async()=>{stock=7;return {} as never;});
  const user=userEvent.setup();show(root+'/product-1',true);
  await user.clear(await screen.findByRole('spinbutton',{name:/Stock final/}));
  await user.type(screen.getByRole('spinbutton',{name:/Stock final/}),'7');
  await user.type(screen.getByRole('textbox',{name:/Motivo del ajuste/}),'Conteo físico');
  await user.click(screen.getByRole('button',{name:'Guardar existencias'}));
  expect(await screen.findByText('Las existencias se actualizaron correctamente.')).toBeVisible();
  expect(write).toHaveBeenCalledWith('PUT',expect.stringContaining('/nodes/north/inventory/product-1/stock'),expect.objectContaining({
    body:{stock:7,version:1,reason:'Conteo físico'},headers:expect.objectContaining({'idempotency-key':expect.any(String)}),
  }));
});

test('Actualizar consulta stock nuevo aunque el contexto tenga lecturas en caché',async()=>{
  let stock=5;
  vi.spyOn(client.api,'get').mockImplementation(async path=>({items:path.endsWith('/nodes')?nodes:[row(stock)]}) as never);
  const user=userEvent.setup();show();
  await screen.findByRole('link',{name:'Producto uno'});stock=12;
  await user.click(screen.getByRole('button',{name:'Actualizar'}));
  await waitFor(()=>expect(within(screen.getByRole('link',{name:'Producto uno'}).closest('tr')!).getByText('12')).toBeVisible());
});

test('una respuesta tardía del nodo anterior no sustituye el inventario seleccionado',async()=>{
  let finish: (value:unknown)=>void=()=>{};
  const slow=new Promise(resolve=>{finish=resolve;});
  vi.spyOn(client.api,'get').mockImplementation(async path=>{
    if(path.endsWith('/nodes'))return {items:nodes} as never;
    if(path.includes('/nodes/north/'))return await slow as never;
    return {items:[row(8,'Producto del sur')]} as never;
  });
  const user=userEvent.setup();show();
  await screen.findByRole('option',{name:'Sur'});
  await user.selectOptions(await screen.findByRole('combobox',{name:'Nodo de inventario'}),'south');
  expect(await screen.findByRole('link',{name:'Producto del sur'})).toBeVisible();
  await act(async()=>finish({items:[row(5,'Producto del norte')]}));
  expect(screen.queryByRole('link',{name:'Producto del norte'})).not.toBeInTheDocument();
});

test('sin permiso de inventario no se consulta stock ni nodos',async()=>{
  const get=vi.spyOn(client.api,'get');show(root,false,undefined,[]);
  expect(await screen.findByText('Tu cuenta no tiene acceso a esta sección en este espacio.')).toBeVisible();
  expect(get).not.toHaveBeenCalled();
});

test('si falla el nodo nuevo no permite guardar con cantidades del nodo anterior',async()=>{
  vi.spyOn(client.api,'get').mockImplementation(async path=>{
    if(path.includes('/nodes/south/'))throw new Error('Nodo no disponible');
    return {items:path.endsWith('/nodes')?nodes:[row()]} as never;
  });
  const user=userEvent.setup();show(root+'/product-1',true);
  await screen.findByRole('spinbutton',{name:/Stock final/});
  await user.selectOptions(screen.getByRole('combobox',{name:'Nodo de inventario'}),'south');
  expect(await screen.findByRole('alert')).toBeVisible();
  expect(screen.queryByRole('spinbutton',{name:/Stock final/})).not.toBeInTheDocument();
  expect(screen.queryByRole('button',{name:'Guardar existencias'})).not.toBeInTheDocument();
});

test('BCV consulta la tasa actual en empresas VE/VES y evita reutilizar la tasa de la caché general',async()=>{
  let rate='440';
  const get=vi.spyOn(client.api,'get').mockImplementation(async path=>
    (path.endsWith('/exchange-rates/current')?{rate}:{items:path.endsWith('/nodes')?nodes:[row()]}) as never);
  const company={country_code:'VE',base_currency_code:'VES'};
  const first=show(root,false,company);
  expect(await screen.findByText('440,00 Bs/USD')).toBeVisible();
  first.unmount();rate='450';show(root,false,company);
  expect(await screen.findByText('450,00 Bs/USD')).toBeVisible();
  expect(get.mock.calls.filter(([path])=>path.endsWith('/exchange-rates/current'))).toHaveLength(2);
});

test('Salas Correia PT/EUR no consulta ni muestra BCV',async()=>{
  const get=vi.spyOn(client.api,'get').mockImplementation(async path=>({items:path.endsWith('/nodes')?nodes:[row()]}) as never);
  show();await screen.findByRole('link',{name:'Producto uno'});
  expect(screen.queryByText(/Bs\/USD|BCV/)).not.toBeInTheDocument();
  expect(get.mock.calls.some(([path])=>path.endsWith('/exchange-rates/current'))).toBe(false);
});
