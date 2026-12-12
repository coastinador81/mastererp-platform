/** Only the current image and immediate neighbours need image elements/network requests. */
export function galleryImageWindow(count,active){
  if(!Number.isSafeInteger(count)||count<=0)return [];
  const selected=Math.min(count-1,Math.max(0,Number.isFinite(active)?Math.floor(active):0));
  return Array.from({length:Math.min(count-1,selected+1)-Math.max(0,selected-1)+1},(_,offset)=>Math.max(0,selected-1)+offset);
}
