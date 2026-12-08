import React from 'react';
import {driver} from 'driver.js';
import 'driver.js/dist/driver.css';
import {identityToken} from '../../../shared/auth/cognito.mjs';
import GuidedHelp from '../../../shared/guided-help/GuidedHelp.jsx';

function tourScope(tenant, company) {
  const token = identityToken();
  if (!token || !tenant || !company) return null;
  try {
    const claims = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
    if (!claims.iss || !claims.sub) return null;
    return [claims.iss, claims.sub, tenant, company, 'ecommerce'].map(encodeURIComponent).join('.');
  } catch {
    return null;
  }
}

export default function EcommerceHelp({runtime, tourKey, version = 1, steps}) {
  const scope = tourScope(runtime.tenant, runtime.company);
  return <GuidedHelp key={JSON.stringify([scope,tourKey,version])} createTour={driver} {...{tourKey,scope,version,steps}}/>;
}
