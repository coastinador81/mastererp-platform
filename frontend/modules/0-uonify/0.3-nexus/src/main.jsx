import React from 'react';
import {createRoot} from 'react-dom/client';
import {WorkspaceProvider} from '../../../../app-shell/src/session.jsx';
import {initializeApplicationTheme} from '../../../../shared/ui/application-theme.mjs';
import NexusApp from './NexusApp.jsx';
import '../../../../shared/ui/design-tokens.css';
import '../../../../app-shell/src/shell.css';
import '../../../../shared/ui/admin-application.css';
import '../../../../shared/ui/application-header.css';
import '../../../../shared/ui/application-theme.css';
import './nexus.css';

initializeApplicationTheme();
createRoot(document.getElementById('root')).render(<WorkspaceProvider><NexusApp /></WorkspaceProvider>);
