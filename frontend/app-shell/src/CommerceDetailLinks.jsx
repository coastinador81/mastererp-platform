import React, {createContext, useContext} from "react";
import { detailHref, listHref } from "./detailRoutes.mjs";

const Navigation = createContext(null);
export function CommerceNavigation({href, children}) {
  return <Navigation.Provider value={href}>{children}</Navigation.Provider>;
}
export function useCommerceHref() {
  return useContext(Navigation) || ((route, id) => id ? detailHref(route, id) : listHref(route));
}

export function DetailLink({ route, id, label = "Ver detalle", className = "secondary detail-link" }) {
  const href = useCommerceHref();
  return <a className={className} href={href(route, id)}>{label}</a>;
}

export function DetailBackLink({ route, label }) {
  const href = useCommerceHref();
  return (
    <a className="quiet detail-back" href={href(route)}>
      ← Volver a {label}
    </a>
  );
}
