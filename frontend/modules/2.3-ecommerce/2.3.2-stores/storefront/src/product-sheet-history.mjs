/** A modal-local history; never writes cart, router history or persistent storage. */
export function rememberProductVisit(trail,visit){
  return [...trail,{...visit,view:{...visit.view,expandedSections:[...visit.view.expandedSections]}}];
}
export function previousProductVisit(trail){
  return {previous:trail.at(-1),remaining:trail.slice(0,-1)};
}
