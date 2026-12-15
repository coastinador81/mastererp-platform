import Ionicons from '@expo/vector-icons/Ionicons';
import { type CSSProperties, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, radii, spacing } from '../theme';
import { useBrand } from '../brand';

type Props = {
  autoLocate?: boolean;
  latitude: string;
  longitude: string;
  onChange: (latitude: string, longitude: string) => void;
  onAddressChange: (address: string) => void;
};

const CARACAS = { latitude: 10.4806, longitude: -66.9036 };

export function DeliveryMapPicker({ latitude, longitude, onChange, onAddressChange, autoLocate = false }: Props) {
  const brand=useBrand();
  const iframe = useRef<HTMLIFrameElement | null>(null);
  const request = useRef(0);
  const [message, setMessage] = useState('');
  const [locating, setLocating] = useState(autoLocate);
  const [accuracy,setAccuracy]=useState<number|null>(null);
  // Keep the iframe mounted; coordinate changes update its marker through messages.
  const document=useMemo(()=>mapHtml(CARACAS.latitude,CARACAS.longitude,brand.primary),[brand.primary]);
  const coordinate = useMemo(() => {
    const lat = Number(latitude), lng = Number(longitude);
    return latitude && longitude && Number.isFinite(lat) && Number.isFinite(lng)
      ? { latitude: lat, longitude: lng }
      : CARACAS;
  }, [latitude, longitude]);

  const syncMapPoint=useCallback(()=>{
    iframe.current?.contentWindow?.postMessage({type:'mastererp-set-map-point',...coordinate},'*');
  },[coordinate]);
  useEffect(syncMapPoint,[syncMapPoint]);

  const setPoint = useCallback(async (lat: number, lng: number) => {
    onChange(lat.toFixed(7), lng.toFixed(7));
    const current = ++request.current;
    setMessage('Buscando la dirección del punto seleccionado…');
    try {
      const response = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&addressdetails=1&accept-language=es&lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}`);
      if (!response.ok) throw new Error('Reverse geocoding failed');
      const result = await response.json() as { display_name?: string };
      if (current !== request.current) return;
      if (result.display_name?.trim()) {
        onAddressChange(result.display_name.trim());
        setMessage('');
      } else setMessage('No encontramos una dirección exacta. Puedes escribirla manualmente.');
    } catch {
      if (current === request.current) setMessage('No pudimos identificar la dirección. Puedes escribirla manualmente.');
    }
  }, [onAddressChange, onChange]);

  useEffect(() => {
    const receivePoint = (event: MessageEvent) => {
      if (event.source !== iframe.current?.contentWindow || event.data?.type !== 'mastererp-map-point') return;
      const lat = Number(event.data.latitude), lng = Number(event.data.longitude);
      if (Number.isFinite(lat) && Number.isFinite(lng)) void setPoint(lat, lng);
    };
    window.addEventListener('message', receivePoint);
    return () => window.removeEventListener('message', receivePoint);
  }, [setPoint]);

  const requestCurrentLocation = useCallback(() => {
    if (!navigator.geolocation) {setLocating(false);setMessage('Tu navegador no permite obtener la ubicación. Selecciona el punto en el mapa.');return;}
    setLocating(true);
    setMessage('Obteniendo tu ubicación…');
    navigator.geolocation.getCurrentPosition(
      position => {setAccuracy(Number.isFinite(position.coords.accuracy)?Math.round(position.coords.accuracy):null);void setPoint(position.coords.latitude, position.coords.longitude).finally(() => setLocating(false));},
      () => { setLocating(false); setMessage('No pudimos obtener tu ubicación. Revisa el permiso del navegador.'); },
      { enableHighAccuracy: true, timeout: 12000 },
    );
  },[setPoint]);
  const locationRequested=useRef(false);
  useEffect(()=>{
    if(!autoLocate || locationRequested.current)return;
    locationRequested.current=true;
    requestCurrentLocation();
  },[autoLocate,requestCurrentLocation]);

  return <View style={styles.wrapper}>
    {autoLocate && locating && !latitude && !longitude ? <Text style={styles.message} accessibilityLiveRegion="polite">Buscando tu ubicación actual…</Text> : <iframe ref={iframe} title="Punto de entrega" srcDoc={document} onLoad={syncMapPoint} style={iframeStyle} sandbox="allow-scripts allow-same-origin" referrerPolicy="strict-origin-when-cross-origin" />}
    {!autoLocate && <Pressable style={[styles.locationButton,{borderColor:brand.primary},locating&&styles.disabled]} onPress={requestCurrentLocation} disabled={locating} accessibilityRole="button">
      <Ionicons name="locate-outline" size={20} color={brand.primaryDark} />
      <Text style={[styles.locationText,{color:brand.primaryDark}]}>{locating ? 'Ubicando…' : 'Usar mi ubicación actual'}</Text>
    </Pressable>}
    <Text style={styles.hint}>Toca el mapa o arrastra el pin hasta la entrada.</Text>
    {accuracy!==null && <Text style={styles.hint}>Precisión aproximada del dispositivo: {accuracy} m. Comprueba y ajusta el pin.</Text>}
    {message ? <Text style={styles.message} accessibilityLiveRegion="polite">{message}</Text> : null}
  </View>;
}

function mapHtml(latitude: number, longitude: number, primary: string) {
  return `<!doctype html><html><head><meta name="referrer" content="strict-origin-when-cross-origin"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"><link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"><style>html,body,#map{height:100%;margin:0;background:#eef2f0}.leaflet-control-attribution{font-size:9px}.pin{width:34px;height:34px;border-radius:50% 50% 50% 0;background:${primary};border:4px solid white;box-shadow:0 2px 8px #0005;transform:rotate(-45deg)}</style></head><body><div id="map"></div><script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script><script>const map=L.map('map').setView([${latitude},${longitude}],17);L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap'}).addTo(map);const icon=L.divIcon({className:'',html:'<div class="pin"></div>',iconSize:[42,42],iconAnchor:[17,38]});const marker=L.marker([${latitude},${longitude}],{draggable:true,icon}).addTo(map);function send(point){marker.setLatLng(point);parent.postMessage({type:'mastererp-map-point',latitude:point.lat,longitude:point.lng},'*')}addEventListener('message',event=>{if(event.source!==parent||event.data?.type!=='mastererp-set-map-point')return;const next=L.latLng(event.data.latitude,event.data.longitude);marker.setLatLng(next);map.panTo(next)});map.on('click',event=>send(event.latlng));marker.on('dragend',()=>send(marker.getLatLng()));</script></body></html>`;
}

const iframeStyle: CSSProperties = { width: '100%', height: 240, border: 0, borderRadius: radii.md };
const styles = StyleSheet.create({
  wrapper: { gap: spacing.sm },
  locationButton: { minHeight: 46, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderWidth: 1, borderColor: colors.primary, borderRadius: radii.md, backgroundColor: colors.surface },
  locationText: { color: colors.primaryDark, fontSize: 13, fontWeight: '800' },
  hint: { color: colors.muted, fontSize: 11, textAlign: 'center' },
  message: { color: colors.text, fontSize: 11, lineHeight: 17, textAlign: 'center' },
  disabled: { opacity: 0.6 },
});
