import { type ReactNode } from 'react';
import { useLocalSearchParams, useRouter } from 'expo-router';
import './shopping-floors.css';

export const shoppingFloors = [
  {id:'piso-2', name:'Piso 2', shop:'Tu Mandaito', title:'Más de Tu Mandaito', copy:'Espacio reservado para una nueva selección de la tienda.'},
  {id:'piso-1', name:'Piso 1', shop:'Tu Mandaito', title:'Descubre otro piso', copy:'Una nueva planta de Tu Mandaito. Su surtido está pendiente de definir.'},
  {id:'principal', name:'Planta principal', shop:'Tu Mandaito', title:'', copy:''},
  {id:'sotano-1', name:'Sótano 1', shop:'La Mesa · Para llevar', title:'Algo rico para llevar', copy:'Restaurante de muestra: platos preparados y comida para llevar.'},
  {id:'sotano-2', name:'Sótano 2', shop:'Pausa · Café y comida', title:'Haz una pausa', copy:'Comercio de muestra: café, bocados y comida para llevar.'},
];
export function ShoppingFloors({children}: {children: ReactNode}) {
  const {nivel} = useLocalSearchParams<{nivel?: string}>();
  const router = useRouter();
  const found = shoppingFloors.findIndex(floor => floor.id === nivel);
  const index = found < 0 ? 2 : found;
  const floor = shoppingFloors[index];
  return <div className="shopping-floors">
    {index===2 ? children : <section className={`shopping-floor-content ${index>2?'shopping-floor-food':''}`} key={floor.id}>
      <span className="shopping-floor-label">{floor.name} · Vista de muestra</span><h2>{floor.title}</h2><p>{floor.copy}</p>
      <div className="shopping-floor-art" aria-hidden="true">{index>2?'♨':'↑'}</div>
      <p>{index>2?'Sin pedidos, precios ni conexión con restaurantes.':'Sin productos ni operaciones nuevas. El catálogo actual sigue en la planta principal.'}</p>
    </section>}
    <nav className="shopping-floor-controls" aria-label="Cambiar de piso">
      <button disabled={index===0} onClick={()=>router.setParams({nivel:shoppingFloors[index-1].id})} aria-label={index>0?`Subir a ${shoppingFloors[index-1].name}`:'Último piso'}>↑</button>
      <span aria-live="polite">{floor.name}</span>
      <button disabled={index===shoppingFloors.length-1} onClick={()=>router.setParams({nivel:shoppingFloors[index+1].id})} aria-label={index<shoppingFloors.length-1?`Bajar a ${shoppingFloors[index+1].name}`:'Último sótano'}>↓</button>
    </nav>
  </div>;
}
