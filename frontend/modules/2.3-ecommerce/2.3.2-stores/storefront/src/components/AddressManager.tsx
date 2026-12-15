import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useRef, useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { loadAddressSuggestions, loadAddresses, saveAddress, updateAddress } from '../api';
import { colors, radii, spacing } from '../theme';
import type { CustomerAddress } from '../types';
import { DeliveryMapPicker } from './DeliveryMapPicker';
import { useBrand } from '../brand';

type Draft = Omit<CustomerAddress, 'id' | 'version'>;
const EMPTY: Draft = { label: 'Casa', address: '', zone: '', unit: '', reference: '', latitude: 0, longitude: 0, default: false };
const PRESETS = ['Casa', 'Trabajo'];
const saveError = (reason: unknown) => {
  const { status, code } = (reason || {}) as { status?: number; code?: string };
  if (status === 401 || code === 'session_expired') return 'Tu sesión expiró. Vuelve a iniciar sesión para guardar la dirección.';
  if (status === 404) return 'Tu cuenta aún no está vinculada a esta tienda. Cierra sesión e ingresa nuevamente.';
  if (status === 409) return 'Esta dirección cambió en otra sesión. Recarga la página e inténtalo nuevamente.';
  if (status === 403) return 'No tienes permiso para guardar direcciones en esta tienda.';
  if (status === 400) return 'Revisa los datos: la dirección debe tener al menos 5 caracteres y la zona al menos 2.';
  return 'No pudimos guardar la dirección. Inténtalo nuevamente en unos minutos.';
};

export function AddressManager({ onBack, embedded = false, initialMode, authenticated = true, onAuthenticationRequired, onSaved }: { onBack: () => void; embedded?: boolean; initialMode?:'manual'|'current'; authenticated?:boolean; onAuthenticationRequired?:()=>void; onSaved?:(address:CustomerAddress)=>void }) {
  const brand=useBrand();
  const [addresses, setAddresses] = useState<CustomerAddress[]>([]);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [editing, setEditing] = useState<CustomerAddress | null>(null);
  const [formOpen, setFormOpen] = useState(Boolean(initialMode));
  const [menu, setMenu] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [loading, setLoading] = useState(authenticated);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  type Suggestion = { display_name: string; lat: string; lon: string };
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [searchEnabled,setSearchEnabled]=useState(false);
  const [searchStatus,setSearchStatus]=useState<'idle'|'loading'|'ready'|'error'>('idle');
  const [step,setStep]=useState(0);
  const [invalidField,setInvalidField]=useState('');
  const addressEdited=useRef(false);
  const applyLocatedAddress=(value:string)=>{
    if(addressEdited.current || !value.trim())return;
    setDraft(current=>({...current,address:value.trim()}));
    if(value.trim().length>=5)setStep(current=>Math.max(current,1));
  };
  const searchQuery=draft.address;

  useEffect(() => {
    let active=true;
    const timer=setTimeout(async()=>{
      if(!formOpen || !searchEnabled || searchQuery.trim().length<3 || !authenticated){setSuggestions([]);setSearchStatus('idle');return;}
      setSearchStatus('loading');
      try {
        const results=await loadAddressSuggestions(searchQuery.trim());
        if(active){setSuggestions(results.map(item=>({display_name:item.display_name,lat:String(item.latitude),lon:String(item.longitude)})));setSearchStatus('ready');}
      } catch {if(active){setSuggestions([]);setSearchStatus('error');}}
    },350);
    return ()=>{active=false;clearTimeout(timer);};
  },[searchQuery,formOpen,authenticated,searchEnabled]);
  const chooseSuggestion=(item:Suggestion)=>{
    // Explicit selection replaces the search text; a later GPS response must not replace it.
    addressEdited.current=true;setDraft(current=>({...current,address:item.display_name}));
    setLatitude(item.lat);setLongitude(item.lon);setSuggestions([]);setSearchEnabled(false);setSearchStatus('idle');
    setInvalidField('');setMessage('');setStep(current=>Math.max(current,1));
  };

  const reload = async () => {
    try { setAddresses(await loadAddresses()); }
    catch { setMessage('No pudimos cargar tus direcciones.'); }
    finally { setLoading(false); }
  };
  useEffect(() => {
    if(!authenticated)return;
    let active = true;
    void loadAddresses()
      .then(items => { if (active) setAddresses(items); })
      .catch(() => { if (active) setMessage('No pudimos cargar tus direcciones.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [authenticated]);

  const open = (item: CustomerAddress | null) => {
    setMenu(''); setMessage(''); setEditing(item); setFormOpen(true); setStep(item ? 4 : 0); setInvalidField('');setSuggestions([]);setSearchEnabled(false);setSearchStatus('idle'); addressEdited.current=Boolean(item?.address);
    setDraft(item ? { label: item.label, address: item.address, zone: item.zone, unit: item.unit || '', reference: item.reference || '', latitude: item.latitude, longitude: item.longitude, default: item.default } : EMPTY);
    setLatitude(item ? String(item.latitude) : '');
    setLongitude(item ? String(item.longitude) : '');
  };
  const close = () => { if(initialMode){onBack();return;} setFormOpen(false); setEditing(null); setDraft(EMPTY); setLatitude(''); setLongitude(''); };
  const save = async () => {
    const lat = Number(latitude), lng = Number(longitude);
    if (draft.address.trim().length < 5) {setInvalidField('address');return setMessage('Ingresa la dirección de entrega completa.');}
    if (draft.zone.trim().length < 2) {setInvalidField('zone');setStep(value=>Math.max(value,1));return setMessage('Completa la dirección más específica.');}
    if (!latitude || !longitude || !Number.isFinite(lat) || !Number.isFinite(lng)) return setMessage('Selecciona el punto de entrega en el mapa.');
    if (!draft.label.trim()) {setInvalidField('label');return setMessage('Escribe un nombre para esta dirección.');}
    if(!authenticated){onAuthenticationRequired?.();return;}
    setSaving(true); setMessage('');
    const payload = { ...draft, label: draft.label.trim(), address: draft.address.trim(), zone: draft.zone.trim(), latitude: lat, longitude: lng, default: editing?.default || addresses.length === 0 };
    try {
      const result=(editing ? await updateAddress({...payload,id:editing.id,version:editing.version}) : await saveAddress(payload)) as {id?:unknown;version?:unknown};
      if(onSaved){
        if(typeof result?.id!=='string' || !result.id || typeof result.version!=='number' || !Number.isInteger(result.version))throw new Error('invalid_address_response');
        onSaved({...payload,id:result.id,version:result.version});return;
      }
      close(); await reload(); setMessage(editing ? 'Dirección actualizada.' : 'Dirección guardada.');
    } catch (reason) { setMessage(saveError(reason)); }
    finally { setSaving(false); }
  };
  const makeDefault = async (item: CustomerAddress) => {
    setMenu(''); setMessage('');
    try { await updateAddress({ ...item, default: true }); await reload(); setMessage('Dirección de entrega actualizada.'); }
    catch (reason) { setMessage(saveError(reason)); }
  };
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft(current => ({ ...current, [key]: value }));

  const advance = (from=step) => {
    const field=from===0?'address':from===1?'zone':from===4?'label':'';
    if(field && draft[field].trim().length<(field==='address'?5:field==='zone'?2:1)){
      setInvalidField(field);setMessage(field==='address'?'Completa la dirección para continuar.':field==='zone'?'Completa la dirección más específica para continuar.':'Escribe un nombre para esta dirección.');return;
    }
    setInvalidField('');setMessage('');
    if(from<4)setStep(value=>Math.max(value,from+1));else void save();
  };
  const changeField=(key:'address'|'zone'|'unit'|'reference'|'label',value:string)=>{
    if(key==='address'){addressEdited.current=true;setSearchEnabled(true);setSuggestions([]);setSearchStatus('idle');}
    set(key,value);if(invalidField===key){setInvalidField('');setMessage('');}
  };

  if (formOpen) {
    const custom = !PRESETS.includes(draft.label);
    const locationPicker = <DeliveryMapPicker autoLocate={initialMode==='current' && !editing} latitude={latitude} longitude={longitude} onChange={(lat, lng) => { setLatitude(lat); setLongitude(lng); }} onAddressChange={applyLocatedAddress} />;
    return <View style={styles.section}>
      <Header title={editing ? 'Editar dirección' : 'Nueva dirección'} onBack={close} />
      <View style={styles.formCard}>
      {!initialMode && <Text style={styles.sectionTitle}>Detalles de la dirección</Text>}
      <Field label="Dirección" value={draft.address} onChangeText={value=>changeField('address',value)} progressive active={step===0} invalid={invalidField==='address'} onSubmitEditing={()=>advance(0)} onBlur={()=>{if(draft.address.trim().length>=5 && step===0)advance(0);}} placeholder="Calle, avenida, casa o edificio" />
      {suggestions.length>0 && <View style={styles.suggestions}>{suggestions.map(item=><Pressable key={`${item.lat}:${item.lon}`} style={styles.suggestion} accessibilityRole="button" accessibilityLabel={`Usar ${item.display_name}`} onPress={()=>chooseSuggestion(item)}><Ionicons name="location-outline" size={16} color={brand.primaryDark}/><Text style={styles.suggestionText}>{item.display_name}</Text></Pressable>)}</View>}
      {searchStatus==='loading' && <Text style={styles.help} accessibilityLiveRegion="polite">Buscando direcciones…</Text>}
      {searchStatus==='ready' && !suggestions.length && searchEnabled && <Text style={styles.help}>No encontramos opciones. Prueba con calle, sector y ciudad o ajusta el punto en el mapa.</Text>}
      {searchStatus==='error' && <Text style={styles.help} accessibilityLiveRegion="polite">No pudimos consultar las direcciones. Puedes ajustar el punto en el mapa.</Text>}
      {initialMode && locationPicker}
      {step>=1 && <Field label="Dirección más específica" help="Indica el sector o urbanización y los detalles para llegar: calle, número de casa o edificio, punto de referencia, color de la fachada u otra indicación útil." value={draft.zone} onChangeText={value=>changeField('zone',value)} placeholder="Sector, urbanización y referencia para llegar" progressive active={step===1} invalid={invalidField==='zone'} onSubmitEditing={()=>advance(1)} onBlur={()=>{if(draft.zone.trim().length>=2 && step===1)advance(1);}} />}
      {step>=2 && <Field label="Piso / Apartamento / Casa (opcional)" value={draft.unit || ''} onChangeText={value=>changeField('unit',value)} placeholder="Ej. Piso 2, apartamento 2-B" progressive active={step===2} onSubmitEditing={()=>advance(2)} onBlur={()=>{if(draft.unit?.trim() && step===2)advance(2);}} />}
      {!initialMode && <><Text style={styles.sectionTitle}>Punto de entrega</Text>{locationPicker}</>}
      {step>=3 && <Field label="Referencia para llegar (opcional)" value={draft.reference || ''} onChangeText={value=>changeField('reference',value.slice(0,100))} placeholder="Ej. Casa blanca al lado de la tienda" progressive active={step===3} onSubmitEditing={()=>advance(3)} onBlur={()=>{if(draft.reference?.trim() && step===3)advance(3);}} />}
      {step>=4 && <>
        <Text style={styles.sectionTitle}>¿Qué nombre le damos a esta dirección?</Text>
        <View style={styles.chips}>{[...PRESETS, 'Otro'].map(option => {
          const active = option === 'Otro' ? custom : draft.label === option;
          return <Pressable key={option} style={[styles.chip,active&&{backgroundColor:brand.primary}]} onPress={() => changeField('label', option === 'Otro' ? (custom ? draft.label : '') : option)} accessibilityRole="button" accessibilityState={{ selected: active }}><Text style={[styles.chipText,active&&{color:brand.onPrimary}]}>{option}</Text></Pressable>;
        })}</View>
        {custom && <Field label="Nombre de la dirección" value={draft.label} onChangeText={value=>changeField('label',value.slice(0,60))} placeholder="Ej. Casa de Luis" progressive active invalid={invalidField==='label'} />}
      </>}
      {message ? <Text style={[styles.message,{color:invalidField ? '#D50000' : brand.primaryDark}]} accessibilityLiveRegion="polite">{message}</Text> : null}
      <Pressable style={[styles.primary,{backgroundColor:brand.primary},saving&&styles.disabled]} onPress={() => advance()} disabled={saving}><Text style={[styles.primaryText,{color:brand.onPrimary}]}>{saving ? 'Guardando…' : step<4 || !authenticated ? 'Continuar' : editing ? 'Guardar cambios' : 'Guardar dirección'}</Text></Pressable>
      </View>
    </View>;
  }

  const main = addresses.find(item => item.default), others = addresses.filter(item => item !== main);
  const row = (item: CustomerAddress) => <View key={item.id} style={styles.addressCard}>
    <View style={styles.row}>
      <Pressable style={styles.rowMain} onPress={() => open(item)} accessibilityRole="button" accessibilityLabel={`Editar ${item.label}`}>
        <Ionicons name="location-outline" size={22} color={brand.primary} />
        <View style={styles.copy}>
          {!item.default ? <Text style={styles.rowLabel}>{item.label}</Text> : null}
          <Text style={styles.rowTitle}>{[item.address, item.unit].filter(Boolean).join(', ')}</Text>
          <Text style={styles.help}>{item.reference || item.zone}</Text>
        </View>
      </Pressable>
      <Pressable style={styles.more} onPress={() => setMenu(current => current === item.id ? '' : item.id)} accessibilityRole="button" accessibilityLabel="Opciones de la dirección" accessibilityState={{ expanded: menu === item.id }}>
        <Ionicons name="ellipsis-vertical" size={18} color={colors.ink} />
      </Pressable>
    </View>
    {menu === item.id ? <View style={styles.menu}>
      <Pressable style={styles.menuItem} onPress={() => open(item)}><Ionicons name="create-outline" size={18} color={colors.ink} /><Text style={styles.menuText}>Editar</Text></Pressable>
      {!item.default ? <Pressable style={styles.menuItem} onPress={() => void makeDefault(item)}><Ionicons name="checkmark-circle-outline" size={18} color={colors.ink} /><Text style={styles.menuText}>Usar como dirección de entrega</Text></Pressable> : null}
    </View> : null}
  </View>;

  return <View style={styles.section}>
    {!embedded && <Header title="Mis direcciones" onBack={onBack} />}
    {loading ? <Text style={styles.help}>Cargando direcciones…</Text> : !addresses.length ? <View style={styles.empty}><Ionicons name="location-outline" size={34} color={colors.muted} /><Text style={styles.rowTitle}>Aún no tienes direcciones</Text><Text style={styles.help}>Agrega una para seleccionarla durante la compra.</Text></View> : <>
      {main ? <><Text style={styles.sectionTitle}>Dirección de entrega</Text>{row(main)}</> : null}
      {others.length ? <><Text style={[styles.sectionTitle, styles.spaced]}>Otras direcciones</Text>{others.map(row)}</> : null}
    </>}
    {message ? <Text style={[styles.message,{color:invalidField ? '#D50000' : brand.primaryDark}]} accessibilityLiveRegion="polite">{message}</Text> : null}
    <Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => open(null)}><Text style={[styles.primaryText,{color:brand.onPrimary}]}>Agregar dirección</Text></Pressable>
  </View>;
}

function Header({ title, onBack }: { title: string; onBack: () => void }) {
  return <View style={styles.header}>
    <Pressable style={styles.backButton} onPress={onBack} accessibilityRole="button" accessibilityLabel="Volver"><Ionicons name="chevron-back" size={22} color={colors.ink} /></Pressable>
    <Text style={styles.headerTitle}>{title}</Text>
  </View>;
}

function Field(props: React.ComponentProps<typeof TextInput> & {label:string;help?:string;progressive?:boolean;active?:boolean;invalid?:boolean}) {
  const {label,help,multiline,progressive,active,invalid,...inputProps}=props;
  const [focused,setFocused]=useState(false);
  const [helpOpen,setHelpOpen]=useState(false);
  const accent=invalid?'#D50000':focused||active?'#0057FF':colors.line;
  return <View>
    <View style={{flexDirection:'row',alignItems:'center',gap:6}}><Text style={[styles.fieldLabel,active&&{color:'#0057FF'},invalid&&{color:'#D50000'}]}>{label}</Text>
      {help && <Pressable accessibilityRole="button" accessibilityLabel={`Ayuda: ${label}`} accessibilityState={{expanded:helpOpen}} onPress={()=>setHelpOpen(value=>!value)} hitSlop={10} style={{minWidth:32,minHeight:32,alignItems:'center',justifyContent:'center'}}><Ionicons name="help-circle-outline" size={19} color={invalid?'#D50000':'#0057FF'}/></Pressable>}
    </View>
    {help && <Modal visible={helpOpen} transparent animationType="fade" onRequestClose={()=>setHelpOpen(false)}>
      <View style={styles.helpOverlay}>
        <Pressable style={StyleSheet.absoluteFill} accessibilityRole="button" accessibilityLabel="Cerrar ayuda" onPress={()=>setHelpOpen(false)}/>
        <View style={styles.helpDialog} accessibilityViewIsModal>
          <View style={styles.helpHeading}><Text accessibilityRole="header" style={styles.helpTitle}>{label}</Text><Pressable accessibilityRole="button" accessibilityLabel="Cerrar ayuda" onPress={()=>setHelpOpen(false)} style={styles.helpClose}><Ionicons name="close" size={22} color={colors.ink}/></Pressable></View>
          <Text style={styles.helpBody}>{help}</Text>
          <Pressable accessibilityRole="button" onPress={()=>setHelpOpen(false)} style={styles.helpConfirm}><Text style={styles.helpConfirmText}>Entendido</Text></Pressable>
        </View>
      </View>
    </Modal>}
    <TextInput {...inputProps} accessibilityLabel={inputProps.accessibilityLabel||label} onFocus={event=>{setFocused(true);inputProps.onFocus?.(event);}} onBlur={event=>{setFocused(false);inputProps.onBlur?.(event);}} multiline={multiline} placeholderTextColor={colors.muted} style={[styles.input,multiline&&styles.multiline,progressive&&{borderWidth:0,borderBottomWidth:2,borderRadius:0,borderBottomColor:accent,paddingHorizontal:0}]} />
  </View>;
}

const styles = StyleSheet.create({
  helpOverlay:{flex:1,backgroundColor:'rgba(15,23,42,0.4)',alignItems:'center',justifyContent:'center',padding:20},
  helpDialog:{width:'100%',maxWidth:380,borderRadius:20,padding:20,gap:16,backgroundColor:colors.surface},
  helpHeading:{flexDirection:'row',alignItems:'center',gap:12},helpTitle:{flex:1,fontSize:17,fontWeight:'600',color:colors.ink},
  helpClose:{width:44,height:44,alignItems:'center',justifyContent:'center'},helpBody:{fontSize:14,lineHeight:22,color:colors.text},
  helpConfirm:{minHeight:44,borderRadius:12,backgroundColor:'#0057FF',alignItems:'center',justifyContent:'center'},helpConfirmText:{color:'#fff',fontSize:14,fontWeight:'600'},
  section: { gap: spacing.md },
  formCard: { gap: spacing.md, padding: 16, borderRadius: 18, backgroundColor: colors.surface },
  addressCard: { padding: 14, borderRadius: 18, backgroundColor: colors.surface },
  header: { minHeight: 48, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 56 }, backButton: { position: 'absolute', left: 0, width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 22, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.line }, headerTitle: { color: colors.ink, fontSize: 16, fontWeight: '900', textAlign: 'center' },
  sectionTitle: { marginTop: spacing.sm, color: colors.ink, fontSize: 16, fontWeight: '800' }, spaced: { marginTop: spacing.lg },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm }, rowMain: { flex: 1, minHeight: 56, flexDirection: 'row', alignItems: 'flex-start', gap: spacing.md, paddingVertical: 6 }, copy: { flex: 1, gap: 2 },
  rowLabel: { color: colors.muted, fontSize: 11, fontWeight: '800' }, rowTitle: { color: colors.ink, fontSize: 15, lineHeight: 21 }, help: { color: colors.muted, fontSize: 12, lineHeight: 17 },
  more: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 20 },
  menu: { marginLeft: 38, marginBottom: spacing.sm, paddingVertical: 4, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, backgroundColor: colors.surface }, menuItem: { minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.md }, menuText: { color: colors.ink, fontSize: 14 },
  empty: { alignItems: 'center', gap: 10, padding: 24, borderRadius: 18, backgroundColor: colors.surface },
  fieldLabel: { marginBottom: 6, color: colors.text, fontSize: 12, fontWeight: '700' }, input: { minHeight: 52, paddingHorizontal: 14, paddingVertical: 12, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, backgroundColor: colors.surface, color: colors.ink }, multiline: { minHeight: 88, textAlignVertical: 'top' },
  helperRow: { marginTop: -8, flexDirection: 'row', justifyContent: 'space-between', gap: spacing.sm },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm }, chip: { minHeight: 40, flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: spacing.md, borderRadius: radii.md, backgroundColor: colors.canvas }, chipActive: { backgroundColor: colors.ink }, chipText: { color: colors.ink, fontWeight: '700' }, chipTextActive: { color: colors.surface },
  primary: { marginTop: spacing.md, minHeight: 52, alignItems: 'center', justifyContent: 'center', borderRadius: 14, backgroundColor: colors.primary }, primaryText: { color: colors.surface, fontWeight: '900' }, disabled: { opacity: 0.6 }, message: { color: colors.primaryDark, fontWeight: '800', textAlign: 'center' }, suggestions: { marginTop: -spacing.sm, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, backgroundColor: colors.surface, overflow: 'hidden' }, suggestion: { minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: spacing.sm, borderBottomWidth: 1, borderBottomColor: colors.line }, suggestionText: { flex: 1, color: colors.ink, fontSize: 11, lineHeight: 16 },
});
