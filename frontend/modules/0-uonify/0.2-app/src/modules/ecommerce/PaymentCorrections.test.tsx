import {cleanup,render,screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ManualPaymentReview from '../../../../../2.3-ecommerce/2.3.1-orders/src/ManualPaymentReview.jsx';
import TranslationConfiguration from '../../../../../2.3-ecommerce/2.3.2-stores/src/TranslationConfiguration.jsx';

afterEach(cleanup);
test('la comprobación del ingreso exige evidencia y confirmación explícita',async()=>{
 const user=userEvent.setup(),review=vi.fn(async()=>true);
 render(<ManualPaymentReview onReview={review}/>);
 expect(screen.getByRole('button',{name:'Confirmar ingreso y pedido'})).toBeDisabled();
 await user.type(screen.getByRole('textbox',{name:'Detalle de la comprobación'}),'Ingreso comprobado en la cuenta bancaria');
 expect(screen.getByRole('button',{name:'Confirmar ingreso y pedido'})).toBeDisabled();
 await user.click(screen.getByRole('checkbox'));
 await user.click(screen.getByRole('button',{name:'Confirmar ingreso y pedido'}));
 expect(review).toHaveBeenCalledWith('Ingreso comprobado en la cuenta bancaria');
});
test('Traducciones parte del español aunque la tienda tenga portugués como base',async()=>{
 const store={id:'salas',name:'Salas',version:12,domain:'salascorreia.pt',configuration:{localization:{baseLocale:'pt-PT',enabledLocales:['pt-PT'],messages:{}}}};
 const runtime={api:'/api',tenant:'tenant',company:'company',store:'salas',stores:[store],permissions:['digital_sales.ecommerce.read'],request:vi.fn(async()=>({items:[store]})),selectStore:vi.fn(),setStores:vi.fn(),refresh:vi.fn(async()=>{})};
 render(<TranslationConfiguration runtime={runtime}/>);
 expect(await screen.findByRole('textbox',{name:'Idioma original del sistema'})).toHaveValue('Español');
 expect(screen.getByRole('combobox',{name:'Traducir a'})).toHaveValue('pt-PT');
});
