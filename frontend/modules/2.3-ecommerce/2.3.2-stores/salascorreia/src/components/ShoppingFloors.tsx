import { type ReactNode } from 'react';
import { useLocalSearchParams } from 'expo-router';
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
  const found = shoppingFloors.findIndex(floor => floor.id === nivel);
  const index = found < 0 ? 2 : found;
  const floor = shoppingFloors[index];
  return <div className="shopping-floors">
    <div className="shopping-floor-viewport">
      <div className="shopping-floor-track" style={{transform:`translateY(-${index*100}%)`}}>
        {shoppingFloors.map((item, number)=><div key={item.id} className="shopping-floor-slide" inert={number!==index} aria-hidden={number!==index}>
          {number===2 ? children : <section className={`shopping-floor-content ${number>2?'shopping-floor-food':''}`}>
            <span className="shopping-floor-label">{item.name} · Vista de muestra</span><h2>{item.title}</h2><p>{item.copy}</p>
            <div className="shopping-floor-art" aria-hidden="true">{number>2?'♨':'↑'}</div>
            <p>{number>2?'Sin pedidos, precios ni conexión con restaurantes.':'Sin productos ni operaciones nuevas. El catálogo actual sigue en la planta principal.'}</p>
          </section>}
        </div>)}
      </div>
    </div>
    <span className="shopping-floor-status" aria-live="polite">{floor.name}</span>
  </div>;
}
