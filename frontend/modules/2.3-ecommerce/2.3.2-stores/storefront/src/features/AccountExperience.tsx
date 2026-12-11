import Ionicons from '@expo/vector-icons/Ionicons';
import DateTimePicker from '@react-native-community/datetimepicker';
import { createElement, useEffect, useState, type ChangeEvent } from 'react';
import { useRouter } from 'expo-router';
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { loadProfile, saveProfile } from '../api';
import { sessionEmail, signOut, startLogin, startRegistration } from '../auth';
import { AppLoading } from '../components/AppLoading';
import { AddressManager } from '../components/AddressManager';
import { Screen } from '../components/Screen';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';
import type { CustomerProfile, PhoneCountry } from '../types';
import { PhoneField } from '../components/PhoneField';
import { useBrand } from '../brand';
import { isPortugueseStore, storeCopy as t } from '../storefront-copy';

type Icon = keyof typeof Ionicons.glyphMap;
const SHORTCUTS: { label: string; icon: Icon; route: string }[] = [
  { label: t('Dados pessoais', 'Información personal'), icon: 'person-outline', route: '/profile' },
  { label: t('As minhas compras', 'Mis compras'), icon: 'receipt-outline', route: '/orders' },
  { label: t('Ajuda', 'Ayuda'), icon: 'headset-outline', route: '/help' },
];
const SECTIONS: { title: string; items: { label: string; detail: string; icon: Icon; route: string }[] }[] = [
  { title: 'Perfil', items: [{ label: t('Moradas', 'Direcciones'), detail: t('Locais de entrega', 'Lugares de entrega'), icon: 'location-outline', route: '/addresses' }, { label: t('Métodos de pagamento', 'Métodos de pago'), detail: t('Opções guardadas', 'Opciones guardadas'), icon: 'card-outline', route: '/payment-methods' }] },
  { title: t('Atividade', 'Actividad'), items: [{ label: t('O meu carrinho', 'Mi carrito'), detail: t('Produtos selecionados', 'Productos seleccionados'), icon: 'cart-outline', route: '/cart' }] },
  { title: t('Definições', 'Configuración'), items: [{ label: t('Notificações', 'Notificaciones'), detail: t('Encomendas, ofertas e segurança', 'Pedidos, ofertas y seguridad'), icon: 'notifications-outline', route: '/notifications' }, { label: t('Segurança', 'Seguridad'), detail: t('Acesso e palavra-passe', 'Acceso y contraseña'), icon: 'lock-closed-outline', route: '/security' }, { label: t('Privacidade', 'Privacidad'), detail: t('Utilização dos seus dados', 'Uso de tus datos'), icon: 'information-circle-outline', route: '/privacy' }] },
];

function profileSaveError(reason: unknown) {
  const status = typeof reason === 'object' && reason && 'status' in reason ? Number(reason.status) : 0;
  const code = typeof reason === 'object' && reason && 'code' in reason ? String(reason.code) : reason instanceof Error ? reason.message : '';
  if (status === 401) return t('A sua sessão expirou. Inicie sessão novamente.', 'Tu sesión expiró. Inicia sesión nuevamente.');
  if (code === 'invalid_profile_name') return t('Introduza o seu nome completo.', 'Escribe tu nombre completo.');
  if (code === 'invalid_profile_phone') return t('Reveja o país e os dígitos do telefone.', 'Revisa el país y los dígitos del teléfono.');
  if (code === 'invalid_profile_birth_date') return t('Indique uma data de nascimento válida. É necessário ter pelo menos 13 anos.', 'Selecciona una fecha de nacimiento válida y confirma que tienes al menos 13 años.');
  if (status === 400) return t('Reveja o nome, telefone e data de nascimento e tente novamente.', 'Revisa el nombre, el teléfono y la fecha de nacimiento e inténtalo nuevamente.');
  return t('Não foi possível guardar o seu perfil. Tente novamente.', 'No pudimos guardar tu perfil. Inténtalo nuevamente en unos minutos.');
}

export function AccountExperience() {
  const router = useRouter(), { authenticated, sessionLoading } = useStore();
  const brand=useBrand();
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  useEffect(() => { if (authenticated) loadProfile().then(setProfile).catch(() => undefined); }, [authenticated]);
  if (sessionLoading) return <Screen><AppLoading title={t('A preparar a sua conta…', 'Preparando tu cuenta…')} detail={t('A recuperar a sessão.', 'Recuperando tu sesión.')} /></Screen>;
  const firstName = profile?.name?.trim().split(/\s+/)[0];
  const email = sessionEmail();
  return <Screen><View style={styles.page}>
    {!authenticated ? <><View><Text style={styles.title}>{t('A minha conta', 'Mi cuenta')}</Text><Text style={styles.accountSubtitle}>{t('Inicie sessão para gerir os seus dados e encomendas.', 'Inicia sesión para administrar tus datos y pedidos.')}</Text></View><View style={[styles.login,{backgroundColor:brand.primarySoft,shadowColor:brand.primary}]}><View style={[styles.loginAvatar,{backgroundColor:brand.primary}]}><Ionicons name="person-outline" size={28} color={brand.onPrimary} /></View><Text style={[styles.loginEyebrow,{color:brand.secondary}]}>{t('A SUA CONTA', 'TU CUENTA')}</Text><Text style={[styles.loginTitle,{color:brand.primaryDark}]}>{t('As suas compras, mais simples', 'Compra más rápido')}</Text><Text style={styles.loginBody}>{t('Guarde moradas, acompanhe encomendas e faça as suas compras.', 'Guarda direcciones, consulta pedidos y completa tus compras con seguridad.')}</Text><Pressable style={[styles.loginButton,{backgroundColor:brand.primary}]} onPress={() => void startLogin()}><Text style={[styles.whiteText,{color:brand.onPrimary}]}>{t('Iniciar sessão', 'Iniciar sesión')}</Text><Ionicons name="arrow-forward" size={18} color={brand.onPrimary} /></Pressable><Pressable style={styles.google} onPress={() => void startLogin('Google')}><Ionicons name="logo-google" size={18} color={colors.ink} /><Text style={styles.googleText}>{t('Continuar com Google', 'Continuar con Google')}</Text></Pressable><Pressable style={styles.registerButton} onPress={() => void startRegistration()}><Text style={[styles.register,{color:brand.primaryDark}]}>{t('Criar conta', 'Crear una cuenta')}</Text></Pressable></View><View style={styles.publicLinks}><Pressable onPress={() => router.push('/help')}><Text style={[styles.publicLink,{color:brand.primaryDark}]}>{t('Ajuda', 'Ayuda')}</Text></Pressable><View style={styles.publicDivider}/><Pressable onPress={() => router.push('/privacy')}><Text style={[styles.publicLink,{color:brand.primaryDark}]}>{t('Privacidade', 'Privacidad')}</Text></Pressable></View></> : <>
      <View><Text style={styles.title}>{t('A minha conta', 'Mi cuenta')}</Text><Text style={styles.accountSubtitle}>{firstName ? isPortugueseStore ? `Olá, ${firstName}! Gira os seus dados e preferências.` : `¡Hola, ${firstName}! Administra tus datos y preferencias.` : t('Gira os seus dados e preferências.', 'Administra tus datos y preferencias.')}</Text></View>
      <Pressable style={[styles.profileSummary,{backgroundColor:brand.primarySoft}]} onPress={() => router.push('/profile')} accessibilityLabel={t('Dados pessoais', 'Información personal')}><View style={[styles.profileAvatar,{backgroundColor:brand.primary}]}><Text style={styles.profileAvatarText}>{(profile?.name || email || '?').slice(0, 1).toUpperCase()}</Text></View><View style={styles.profileCopy}><Text style={styles.profileName} numberOfLines={1}>{profile?.name || t('Dados pessoais', 'Información personal')}</Text>{email ? <Text style={styles.profileEmail} numberOfLines={1}>{email}</Text> : null}</View><View style={styles.profileAction}><Ionicons name="chevron-forward" size={18} color={brand.primaryDark} /></View></Pressable>
      <View style={styles.shortcuts}>{SHORTCUTS.map(item => <Pressable key={item.route} style={styles.shortcut} onPress={() => router.push(item.route)}><View style={styles.shortcutIcon}><Ionicons name={item.icon} size={22} color={colors.ink} /></View><Text style={styles.shortcutLabel}>{item.label}</Text></Pressable>)}</View>
      {SECTIONS.map(section => <View key={section.title} style={styles.section}><Text style={styles.sectionLabel}>{section.title}</Text><View style={styles.rowGroup}>{section.items.map(item => <Row key={item.route} label={item.label} detail={item.detail} icon={item.icon} onPress={() => router.push(item.route)} />)}</View></View>)}
      <Pressable style={styles.logout} onPress={signOut}><Ionicons name="log-out-outline" size={18} color={colors.muted} /><Text style={styles.logoutText}>{t('Terminar sessão', 'Cerrar sesión')}</Text></Pressable>
    </>}
  </View></Screen>;
}

export function ProfileExperience() {
  const { authenticated, sessionLoading } = useStore();
  const brand=useBrand();
  const [name,setName]=useState(''),[phone,setPhone]=useState(''),[birthDate,setBirthDate]=useState(''),[loading,setLoading]=useState(true),[profileLoaded,setProfileLoaded]=useState(false),[saving,setSaving]=useState(false),[message,setMessage]=useState(''),[messageType,setMessageType]=useState<'error'|'success'>('success');
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [phoneCountry, setPhoneCountry] = useState(isPortugueseStore ? 'PT' : 'VE');
  const [phoneCountries, setPhoneCountries] = useState<PhoneCountry[]>([]);
  const [photoUrl, setPhotoUrl] = useState('');
  useEffect(() => {
    let active = true;
    if (!authenticated) return;
    loadProfile().then(profile => {
      if (!active) return;
      setProfileLoaded(true); setName(profile.name);
      setPhone(profile.phone || '');
      setPhoneCountry(profile.phoneCountry || (isPortugueseStore ? 'PT' : 'VE'));
      setPhoneCountries(profile.phoneCountries?.items || []); setPhotoUrl(profile.photoUrl || ''); setBirthDate(profile.birthDate || '');
    }).catch(() => {
      if (active) { setMessageType('error'); setMessage(t('Não foi possível carregar o seu perfil.', 'No pudimos cargar tu perfil.')); }
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [authenticated, loadAttempt]);
  const update=async()=>{
    if (!profileLoaded || saving || !phoneCountries.length) return;
    const cleanPhone=phone.replace(/[\s()-]/g,'');
    setMessage('');setMessageType('error');
    if(!name.trim())return setMessage(t('Introduza o seu nome completo.', 'Escribe tu nombre completo.'));
    if(!/^[+0-9.]+$/.test(cleanPhone)||cleanPhone.replace(/\D/g,'').length<4)return setMessage(t('Reveja o país e os dígitos do telefone.', 'Revisa el país y los dígitos del teléfono.'));
    if(birthDate&&Number.isNaN(new Date(`${birthDate}T00:00:00`).getTime()))return setMessage(t('Selecione uma data de nascimento válida.', 'Selecciona una fecha de nacimiento válida.'));
    setSaving(true);
    try{await saveProfile({name:name.trim(),phone:cleanPhone,phoneCountry,birthDate,photoUrl});setMessageType('success');setMessage(t('Dados guardados com sucesso.', 'Perfil actualizado correctamente.'));}
    catch(reason){setMessage(profileSaveError(reason));}
    finally{setSaving(false);}
  };
  if(sessionLoading||authenticated&&loading)return <Screen><AppLoading title={t('A carregar os seus dados…', 'Cargando tu perfil…')} detail={t('A consultar os seus dados.', 'Consultando tus datos.')} /></Screen>;
  if(!authenticated)return <SignedOut title={t('Dados pessoais', 'Información personal')}/>;
  if(!profileLoaded)return <Screen><View style={styles.page}><Back/><Text accessibilityRole="alert" style={styles.message}>{message}</Text><Pressable accessibilityRole="button" style={[styles.primary,{backgroundColor:brand.primary}]} onPress={()=>{setLoading(true);setMessage('');setLoadAttempt(value=>value+1);}}><Text style={[styles.whiteText,{color:brand.onPrimary}]}>{t('Tentar novamente','Reintentar')}</Text></Pressable></View></Screen>;
  const email=sessionEmail();
  return <Screen><View style={styles.page}><Back/><Text style={styles.title}>{t('Dados pessoais', 'Información personal')}</Text>
    <View style={styles.formCard}><Field label={t('Nome completo', 'Nombre completo')} value={name} onChange={setName}/><PhoneField value={phone} country={phoneCountry} countries={phoneCountries} onChangeText={setPhone} onCountryChange={setPhoneCountry}/><DateField label={t('Data de nascimento', 'Fecha de nacimiento')} value={birthDate} onChange={setBirthDate}/>{email?<View><Text style={styles.fieldLabel}>{t('Email', 'Correo')}</Text><Text style={styles.readOnly}>{email}</Text><Text style={styles.optionDetail}>{t('Este é o email que utiliza para iniciar sessão.', 'Es el correo con el que inicias sesión.')}</Text></View>:null}{message?<View style={[styles.formMessage,messageType==='error'?styles.formError:{backgroundColor:brand.primarySoft}]}><Ionicons name={messageType==='error'?'alert-circle-outline':'checkmark-circle-outline'} size={19} color={messageType==='error'?colors.danger:brand.primaryDark}/><Text style={[styles.formMessageText,{color:messageType==='error'?colors.danger:brand.primaryDark}]}>{message}</Text></View>:null}<Pressable disabled={saving||!profileLoaded||!phoneCountries.length} style={[styles.primary,{backgroundColor:brand.primary},(saving||!profileLoaded||!phoneCountries.length)&&styles.disabled]} onPress={()=>void update()}><Text style={styles.whiteText}>{saving?t('A guardar…','Guardando…'):t('Guardar alterações','Guardar mis datos')}</Text></Pressable></View>
  </View></Screen>;
}

export function AddressesExperience() {
  const router = useRouter(), { authenticated, sessionLoading } = useStore();
  if(sessionLoading)return <Screen><AppLoading title={t('A carregar as suas moradas…', 'Cargando tus direcciones…')} detail={t('A recuperar a sessão.', 'Recuperando tu sesión.')} /></Screen>;
  if(!authenticated)return <SignedOut title={t('Moradas', 'Direcciones')}/>;
  return <Screen><View style={styles.page}><AddressManager onBack={()=>router.back()} /></View></Screen>;
}

function Back(){const router=useRouter();return <Pressable style={styles.back} onPress={()=>router.replace('/account')}><Ionicons name="arrow-back" size={19} color={colors.ink}/><Text style={styles.backText}>{t('A minha conta', 'Mi cuenta')}</Text></Pressable>;}
function SignedOut({title}:{title:string}){const brand=useBrand();return <Screen><View style={styles.page}><Back/><Text style={styles.title}>{title}</Text><Text style={[styles.message,{color:brand.primaryDark}]}>{t('Inicie sessão para consultar os seus dados nesta loja.', 'Inicia sesión para consultar los datos de esta tienda.')}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={()=>void startLogin()}><Text style={[styles.whiteText,{color:brand.onPrimary}]}>{t('Iniciar sessão', 'Iniciar sesión')}</Text></Pressable></View></Screen>;}

function Row({ label, detail, icon, onPress }: { label: string; detail: string; icon: Icon; onPress: () => void }) {
  const brand=useBrand();
  return <Pressable style={styles.row} onPress={onPress} accessibilityRole="button"><View style={[styles.rowIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name={icon} size={19} color={brand.primaryDark} /></View><View style={styles.rowCopy}><Text style={styles.rowLabel}>{label}</Text><Text style={styles.rowDetail}>{detail}</Text></View><Ionicons name="chevron-forward" size={17} color={colors.muted} /></Pressable>;
}

function Field({label,value,onChange,placeholder,keyboardType}: {label:string;value:string;onChange:(value:string)=>void;placeholder?:string;keyboardType?:'phone-pad'}) { return <View><Text style={styles.fieldLabel}>{label}</Text><TextInput accessibilityLabel={label} keyboardType={keyboardType} value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor={colors.muted} style={styles.input}/></View>; }

function DateField({label,value,onChange}:{label:string;value:string;onChange:(value:string)=>void}){
  const [open,setOpen]=useState(false);
  const maximumDate=new Date();maximumDate.setFullYear(maximumDate.getFullYear()-13);
  const selected=value?new Date(`${value}T00:00:00`):maximumDate;
  if(Platform.OS==='web')return <View><Text style={styles.fieldLabel}>{label}</Text>{createElement('input',{type:'date',value,onChange:(event:ChangeEvent<HTMLInputElement>)=>onChange(event.target.value),max:maximumDate.toISOString().slice(0,10),style:webDateStyle,'aria-label':label})}</View>;
  return <View><Text style={styles.fieldLabel}>{label}</Text><Pressable style={styles.input} onPress={()=>setOpen(true)}><Text style={value?styles.dateValue:styles.datePlaceholder}>{value?new Intl.DateTimeFormat(isPortugueseStore ? 'pt-PT' : 'es-VE').format(selected):t('Selecionar data', 'Seleccionar fecha')}</Text><Ionicons name="calendar-outline" size={19} color={colors.muted}/></Pressable>{open?<DateTimePicker value={selected} mode="date" maximumDate={maximumDate} onChange={(event,date)=>{setOpen(Platform.OS==='ios');if(event.type==='set'&&date)onChange(date.toLocaleDateString('en-CA'));}}/>:null}</View>;
}

const webDateStyle={minHeight:50,width:'100%',boxSizing:'border-box' as const,padding:'0 14px',border:`1px solid ${colors.line}`,borderRadius:radii.md,background:colors.canvas,color:colors.ink,fontFamily:'inherit'};

const styles=StyleSheet.create({page:{width:'100%',maxWidth:720,alignSelf:'center',paddingTop:28,paddingBottom:40,gap:spacing.md},eyebrow:{color:colors.primary,fontSize:11,fontWeight:'900',letterSpacing:1.2},title:{color:'#202124',fontSize:31,lineHeight:34,fontWeight:'900',letterSpacing:-1},accountSubtitle:{marginTop:8,color:'#6B7280',fontSize:13,lineHeight:20},login:{marginTop:8,padding:24,borderRadius:24,shadowOpacity:.14,shadowRadius:18,shadowOffset:{width:0,height:10}},loginAvatar:{width:52,height:52,alignItems:'center',justifyContent:'center',borderRadius:16},loginEyebrow:{marginTop:20,color:colors.text,fontSize:9,fontWeight:'900',letterSpacing:1.2},loginTitle:{marginTop:5,fontSize:22,fontWeight:'900'},loginBody:{marginTop:9,color:colors.text,fontSize:12,lineHeight:20},loginButton:{minHeight:48,marginTop:22,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:9,paddingHorizontal:18,borderRadius:14,backgroundColor:colors.primary},whiteText:{color:colors.surface,fontWeight:'900'},google:{minHeight:48,marginTop:spacing.sm,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8,borderRadius:14,backgroundColor:colors.surface},googleText:{color:colors.ink,fontWeight:'800'},registerButton:{minHeight:44,alignItems:'center',justifyContent:'center'},register:{color:colors.text,fontSize:12,fontWeight:'800',textAlign:'center'},publicLinks:{minHeight:46,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:18},publicLink:{color:colors.primaryDark,fontSize:12,fontWeight:'800'},publicDivider:{width:1,height:14,backgroundColor:colors.line},profileSummary:{minHeight:80,flexDirection:'row',alignItems:'center',gap:12,padding:14,borderRadius:18,backgroundColor:'#F7F8FA'},profileAvatar:{width:50,height:50,alignItems:'center',justifyContent:'center',borderRadius:15,backgroundColor:colors.primary},profileAvatarText:{color:colors.surface,fontSize:17,fontWeight:'900'},profileCopy:{flex:1,minWidth:0},profileName:{color:colors.ink,fontSize:14,fontWeight:'900'},profileEmail:{marginTop:4,color:colors.muted,fontSize:10},profileAction:{width:36,height:36,alignItems:'center',justifyContent:'center',borderRadius:12,backgroundColor:colors.surface},shortcuts:{marginTop:4,flexDirection:'row',justifyContent:'space-between',gap:spacing.sm},shortcut:{flex:1,maxWidth:110,alignItems:'center',gap:8},shortcutIcon:{width:76,height:60,alignItems:'center',justifyContent:'center',borderRadius:16,backgroundColor:colors.canvas},shortcutLabel:{color:colors.ink,fontSize:11,lineHeight:15,textAlign:'center'},section:{marginTop:10},sectionLabel:{marginBottom:7,color:colors.ink,fontSize:16,fontWeight:'900'},rowGroup:{overflow:'hidden',borderWidth:1,borderColor:'#E5E7EB',borderRadius:18,backgroundColor:colors.surface},row:{minHeight:70,flexDirection:'row',alignItems:'center',gap:12,paddingHorizontal:12,borderBottomWidth:1,borderBottomColor:'#E5E7EB'},rowIcon:{width:40,height:40,alignItems:'center',justifyContent:'center',borderRadius:13,backgroundColor:'#F7F8FA'},rowCopy:{flex:1},rowLabel:{color:colors.ink,fontSize:13,fontWeight:'800'},rowDetail:{marginTop:3,color:colors.muted,fontSize:9},logout:{minHeight:48,marginTop:8,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8,borderWidth:1,borderColor:colors.line,borderRadius:14},logoutText:{color:colors.muted,fontSize:12,fontWeight:'800'},back:{alignSelf:'flex-start',minHeight:42,flexDirection:'row',alignItems:'center',gap:7},backText:{color:colors.ink,fontWeight:'800'},readOnly:{minHeight:50,paddingHorizontal:14,paddingVertical:15,borderRadius:radii.md,backgroundColor:colors.canvas,color:colors.muted},optionDetail:{marginTop:3,color:colors.muted,fontSize:11,lineHeight:16},formCard:{gap:spacing.md,padding:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},sectionHeading:{flexDirection:'row',alignItems:'center',gap:12},sectionTitle:{color:colors.ink,fontSize:18,fontWeight:'900'},fieldLabel:{marginBottom:6,color:colors.text,fontSize:12,fontWeight:'800'},input:{minHeight:50,paddingHorizontal:14,flexDirection:'row',alignItems:'center',justifyContent:'space-between',borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.canvas,color:colors.ink},dateValue:{color:colors.ink},datePlaceholder:{color:colors.muted},formMessage:{minHeight:48,flexDirection:'row',alignItems:'center',gap:9,paddingHorizontal:12,borderRadius:radii.md},formError:{backgroundColor:'#fef2f2'},formMessageText:{flex:1,fontSize:12,lineHeight:17,fontWeight:'700'},primary:{minHeight:52,alignItems:'center',justifyContent:'center',paddingHorizontal:spacing.lg,borderRadius:radii.md,backgroundColor:colors.primary},disabled:{opacity:.55},addressCard:{flexDirection:'row',alignItems:'flex-start',gap:12,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.surface},addressIcon:{width:40,height:40,alignItems:'center',justifyContent:'center',borderRadius:12,backgroundColor:colors.primarySoft},reference:{marginTop:4,color:colors.text,fontSize:10},coordinates:{flexDirection:'row',gap:spacing.sm},flex:{flex:1},message:{color:colors.primaryDark,fontWeight:'800',textAlign:'center'}});
