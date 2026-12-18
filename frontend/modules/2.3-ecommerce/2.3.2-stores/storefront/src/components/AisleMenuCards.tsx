import { aisleBanners } from '../aisle-banners';
import './aisle-menu-cards.css';

type Aisle = { id: string; name: string };

export function AisleMenuCards({ aisles, onSelect }: { aisles: Aisle[]; onSelect: (id: string) => void }) {
  return <section aria-labelledby="aisle-menu-title">
    <h2 className="aisle-menu-title" id="aisle-menu-title">Pasillos</h2>
    <div className="aisle-menu-grid">
      {aisles.map(({ id, name }) => (
        <button key={id} type="button" className="aisle-menu-card" onClick={() => onSelect(id)}>
          <span className="aisle-menu-card-title">{name}</span>
          <span className="aisle-menu-card-media" aria-hidden="true">
            <img src={aisleBanners[id]} alt="" draggable={false} />
          </span>
        </button>;
      ))}
    </div>
  </section>;
}
