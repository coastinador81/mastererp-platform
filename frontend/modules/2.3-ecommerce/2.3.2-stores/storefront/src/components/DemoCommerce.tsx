import { useRouter } from 'expo-router';
import './demo-commerce.css';

export const demoCommerces = [
  {id: 'joyas', name: 'Áurea Joyas', label: 'Joyas', accent: '#785b37', background: '#f7f2e9',
    title: 'Pequeños detalles. Grandes momentos.', description: 'Una colección para brillar a tu manera.',
    products: [['Anillo Aurora', '◇'], ['Collar Sol', '◯'], ['Pendientes Luna', '☽'], ['Pulsera Esencia', '∞']]},
  {id: 'ropa', name: 'Lino & Forma', label: 'Ropa', accent: '#446458', background: '#eff4ef',
    title: 'Tu estilo, todos los días.', description: 'Prendas cómodas y esenciales para combinar.',
    products: [['Camisa de lino', '♧'], ['Vestido esencial', '♧'], ['Pantalón recto', '⋂'], ['Chaqueta ligera', '♧']]},
];
export function DemoCommerceHeader({id}: {id: string}) {
  const commerce = demoCommerces.find(item => item.id === id);
  const router = useRouter();
  if (!commerce) return null;
  return <header className="demo-commerce-header" style={{color: commerce.accent}}>
    <button aria-label="Volver a Tu Mandaito" onClick={() => router.setParams({pasillo: 'principal'})}>‹</button>
    <div><strong>{commerce.name}</strong><span>{commerce.label} · Comercio de muestra</span></div>
    <span aria-hidden="true">{id === 'joyas' ? '◇' : '♧'}</span>
  </header>;
}
export function DemoCommerce({id}: {id: string}) {
  const commerce = demoCommerces.find(item => item.id === id);
  if (!commerce) return null;
  return <div className="demo-commerce" style={{color: commerce.accent}}>
    <div className="demo-commerce-banner" style={{background: commerce.background}}>
      <span>Colección de muestra</span><h2>{commerce.title}</h2><p>{commerce.description}</p>
      <div aria-hidden="true">{id === 'joyas' ? '◇ ◯ ◇' : '♧'}</div>
    </div>
    <h3>Descubre la colección</h3><div className="demo-commerce-products">
      {commerce.products.map(([name, shape]) => <article key={name}>
        <div className="demo-commerce-art" style={{background: commerce.background}} aria-hidden="true">{shape}</div>
        <h4>{name}</h4><span>Vista de muestra</span>
      </article>)}
    </div><p className="demo-commerce-note">Prototipo visual: sin precios, compras ni conexión a otro comercio.</p>
  </div>;
}
