import { useState } from 'react';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ManualPaymentEditor from '../../../../../2.3-ecommerce/2.3.2-stores/src/ManualPaymentEditor.jsx';
import type { CustomPaymentMethod } from '../../../../../2.3-ecommerce/2.3.2-stores/storefront/src/types';

afterEach(cleanup);
function Editor() {
  const [item,setItem]=useState<CustomPaymentMethod>({id:'mbway',name:'MB WAY manual',instructions:'Dados da loja',enabled:true,referenceFormat:'text',fields:[]});
  return <><ManualPaymentEditor item={item} onChange={(patch:Partial<CustomPaymentMethod>)=>setItem(current=>({...current,...patch}))}/><output data-testid="method">{JSON.stringify(item)}</output></>;
}
test('configura un teléfono requerido sin imponer campos bancarios venezolanos',async()=>{
  const user=userEvent.setup();
  render(<Editor/>);
  await user.click(screen.getByRole('button',{name:'Agregar dato del comprador'}));
  await user.type(screen.getByRole('textbox',{name:'Etiqueta'}),'Telefone');
  await user.selectOptions(screen.getByRole('combobox',{name:'Tipo'}),'tel');
  await user.click(screen.getByRole('checkbox',{name:'Obligatorio'}));
  const method=JSON.parse(screen.getByTestId('method').textContent!);
  expect(method.fields).toEqual([expect.objectContaining({label:'Telefone',type:'tel',required:true})]);
  expect(method.referenceFormat).toBe('text');
  expect(screen.queryByRole('textbox',{name:'Documento'})).not.toBeInTheDocument();
});
