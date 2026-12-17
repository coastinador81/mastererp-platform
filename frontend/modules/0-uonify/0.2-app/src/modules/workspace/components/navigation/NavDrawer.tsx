import { Projects } from './Projects';
import { MessagesSquare } from 'lucide-react';
import { closeAccountMenu, closeNavDrawer, startNewThread, toggleNavDrawer } from '../../hooks/actions';
import '../../styles/nav-edge-tab.css';
import { useUiStore } from '../../hooks/uiStore';
import { CloseIcon, PlusIcon } from '../ShellIcons';
import { RecentThreads } from './NavLists';

export function NavDrawer() {
  const open = useUiStore(state => state.navOpen);
  return (
    <>
      {/* 17-12-2026 (dueño): pestañita discreta en el borde izquierdo para abrir los hilos desde cualquier pantalla. */}
      <button type="button" className="nav-edge-tab" aria-label="Abrir hilos" title="Hilos" aria-controls="nav-drawer"
        aria-expanded={open} hidden={open} onClick={event => toggleNavDrawer(event.currentTarget)}>
        <MessagesSquare size={16} strokeWidth={1.8} aria-hidden="true" />
      </button>
      <div className="nav-drawer-scrim" id="nav-drawer-scrim" hidden={!open} onClick={() => closeNavDrawer()} />
      <aside className="nav-drawer" id="nav-drawer" role="dialog" aria-modal="true" aria-labelledby="nav-drawer-title" hidden={!open}>
        <div className="nav-drawer-head">
          <h2 id="nav-drawer-title">Hilos</h2>
          <button className="nav-drawer-close" id="nav-drawer-close" type="button" aria-label="Cerrar hilos" onClick={() => closeNavDrawer()}>
            <CloseIcon />
          </button>
        </div>
        <button
          className="nav-drawer-new js-new-thread"
          type="button"
          onClick={() => {
            closeAccountMenu();
            startNewThread();
          }}
        >
          <PlusIcon />
          Nuevo hilo
        </button>
        <div className="nav-drawer-body">
          <Projects />
          <section className="nav-drawer-section" aria-labelledby="nav-recents-title">
            <div className="nav-drawer-section-head">
              <h2 id="nav-recents-title">Recientes</h2>
            </div>
            <div className="nav-drawer-list" id="nav-drawer-recents">
              <RecentThreads />
            </div>
          </section>
        </div>
      </aside>
    </>
  );
}
