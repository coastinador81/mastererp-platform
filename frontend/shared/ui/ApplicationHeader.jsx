import React from 'react';
import ModuleLauncher from '../module-launcher/ModuleLauncher.jsx';
import {ApplicationAssistantToggle} from './ApplicationAssistant.jsx';
import UonifyChatLink from './UonifyChatLink.jsx';
import ApplicationThemeToggle from './ApplicationThemeToggle.jsx';
import './design-tokens.css';
import './application-header.css';

export default function ApplicationHeader({
  workspace,
  currentApp,
  brand,
  brandHref,
  brandCaption,
  menuOpen,
  onToggleMenu,
  menuTrigger,
  showAssistant = true,
  children,
}) {
  const displayAssistant = showAssistant && currentApp !== 'uonify';
  const company = workspace?.context?.companies?.find(item => item.id === workspace.company);
  const space = workspace?.spaces?.find(item => item.id === workspace.tenant);
  return (
    <header className="integrated-header application-header">
      <button
        ref={menuTrigger}
        type="button"
        className="menu-toggle secondary"
        aria-controls={`${currentApp}-navigation`}
        aria-label="Abrir menú"
        aria-expanded={menuOpen}
        onClick={onToggleMenu}
      >
        ☰
      </button>
      <a className="brand" href={brandHref}>
        {brand}
        {brandCaption ? <span>{brandCaption}</span> : null}
      </a>
      <div className="context-controls">
        {company ? (
          <div className="application-scope" title={`${space?.name || 'Espacio actual'} · ${company.name}`}>
            <span>Empresa</span>
            <strong>{company.name}</strong>
          </div>
        ) : null}
        {children}
        {['finance','ecommerce','transport'].includes(currentApp)&&<ApplicationThemeToggle/>}
        {displayAssistant && <ApplicationAssistantToggle />}
        {displayAssistant && <UonifyChatLink />}
        <ModuleLauncher currentApp={currentApp} />
        {workspace && (
          <button
            className="secondary"
            disabled={workspace.authenticating}
            onClick={workspace.signedIn ? workspace.signOut : workspace.startLogin}
          >
            {workspace.signedIn ? 'Salir' : workspace.authenticating ? 'Redirigiendo…' : 'Acceder'}
          </button>
        )}
      </div>
    </header>
  );
}
