import Ionicons from '@expo/vector-icons/Ionicons';
import DateTimePicker from '@react-native-community/datetimepicker';
import { createElement, useEffect, useRef, useState, type ChangeEvent } from 'react';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { loadProfile, saveProfile } from '../api';
import { sessionEmail, signOut, startLogin, startRegistration } from '../auth';
import { AppLoading } from '../components/AppLoading';
import { AccountPage } from '../components/AccountPage';
import { AddressManager } from '../components/AddressManager';
import { Screen, useAssistantControls } from '../components/Screen';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';
import type { CustomerProfile } from '../types';
import { ProfileSkeleton } from '../components/StorefrontSkeleton';
import { PhoneField } from '../components/PhoneField';
import { useBrand } from '../brand';
import { isPortugueseStore, storeCopy as t, storeLocale } from '../storefront-copy';

type Icon = keyof typeof Ionicons.glyphMap;
const SHORTCUTS: { label: string; icon: Icon; route: string }[] = [
  { label: t("storefront.40138ffe47c8021dc418"), icon: 'person-outline', route: '/profile' },
  { label: t("storefront.7f0c8fec3d48840532ab"), icon: 'receipt-outline', route: '/orders' },
  { label: t("storefront.e346e08442802c184f28"), icon: 'headset-outline', route: '/help' },
];
const SECTIONS: { title: string; items: { label: string; detail: string; icon: Icon; route: string }[] }[] = [
  { title: 'Perfil', items: [{ label: t("storefront.c76e3bc831e19613ebd0"), detail: t("storefront.40a47dd7e7f61ca9744d"), icon: 'location-outline', route: '/addresses' }, { label: t("storefront.7b16d4d3babc30d1f591"), detail: t("storefront.f31a67942d527a5e1d32"), icon: 'card-outline', route: '/payment-methods' }] },
  { title: t("storefront.039cf462138b2b6a9c2d"), items: [{ label: t("storefront.d743cc5b179a082f2475"), detail: t("storefront.ac5fdea940e155bb21e6"), icon: 'cart-outline', route: '/cart' }] },
  { title: t("storefront.b93c4d2ed58efe4a8829"), items: [{ label: t("storefront.604e6744bb8d1e097ed3"), detail: t("storefront.84b31ac288be72bc849f"), icon: 'notifications-outline', route: '/notifications' }, { label: t("storefront.ad98002d0368f1530f5a"), detail: t("storefront.b33fa8c6b913c8add703"), icon: 'lock-closed-outline', route: '/security' }, { label: t("storefront.64be609b2a74fbdc2e95"), detail: t("storefront.b25d35d4cf40f41c0ebb"), icon: 'information-circle-outline', route: '/privacy' }] },
];

function profileSaveError(reason: unknown) {
  const status = typeof reason === 'object' && reason && 'status' in reason ? Number(reason.status) : 0;
  const code = typeof reason === 'object' && reason && 'code' in reason ? String(reason.code) : reason instanceof Error ? reason.message : '';
  if (status === 401) return t("storefront.21eb580b332beac6e0e4");
  if (code === 'invalid_profile_name') return t("storefront.6e8cb97d7af092aabb0e");
  if (code === 'invalid_profile_phone') return t("storefront.122c69a9933c771cfd3b");
  if (code === 'invalid_profile_birth_date') return t("storefront.6eda28c7f44756784d4d");
  if (status === 400) return t("storefront.923e42d562f44c13be1d");
  return t("storefront.da03c2ca1f5d291cb58a");
}

export function AccountExperience() {
  const router = useRouter(), { authenticated, sessionLoading, catalog } = useStore();
  const brand=useBrand();
  const { checkoutBusy } = useAssistantControls();
  const [confirmLogout, setConfirmLogout] = useState(false);
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  useEffect(() => {
    let active = true;
    if (authenticated) void loadProfile().then(value => { if (active) setProfile(value); }).catch(() => undefined);
    return () => { active = false; };
  }, [authenticated]);
  if (sessionLoading) return <Screen><AppLoading title={t("storefront.6500a1dd1ae8be22ed9f")} detail={t("storefront.f1815362afd2bdcd41bd")} /></Screen>;
  const displayName = profile?.name?.trim() || '';
  const firstName = displayName && !displayName.includes('@') ? displayName.split(/\s+/)[0] : undefined;
  const email = sessionEmail();
  return <Screen background={colors.canvas}><View style={styles.page}>
    {!authenticated ? <>
      <Text accessibilityRole="header" style={[styles.title, { color: brand.primary }]}>{t("storefront.bace55ce38560a148670")}</Text>
      <View style={[styles.login, { backgroundColor: brand.primary }]}>
        <View style={[styles.loginAvatar, { backgroundColor: '#ffffff18' }]}><Ionicons name="person-outline" size={25} color={brand.onPrimary} /></View>
        <Text style={[styles.loginTitle, { color: brand.onPrimary }]}>{t("storefront.c85baae87d43bb733e42")}{catalog?.store.name ? ` · ${catalog.store.name}` : ''}</Text>
        <Text style={[styles.loginBody, { color: brand.onPrimary }]}>{t("storefront.2fc679c9f96817859c9c")}</Text>
        {[{icon: 'cube-outline' as const, text: t("storefront.6215e6882445fcf801c1")},
          {icon: 'location-outline' as const, text: t("storefront.90edd65174782aeb6ce9")},
          {icon: 'bag-handle-outline' as const, text: t("storefront.1411fc06a71e97cfc635")}].map(item => <View key={item.icon} style={styles.welcomeBenefit}>
            <Ionicons name={item.icon} size={17} color={brand.onPrimary} /><Text style={[styles.welcomeBenefitText, { color: brand.onPrimary }]}>{item.text}</Text>
          </View>)}
      </View>
      <View style={styles.authActions}>
        <Pressable accessibilityRole="button" style={[styles.loginButton, { backgroundColor: brand.primary }]} onPress={() => void startLogin()}><Text style={[styles.whiteText, { color: brand.onPrimary }]}>{t("storefront.f82fff95be7fa9a0d033")}</Text><Ionicons name="arrow-forward" size={18} color={brand.onPrimary} /></Pressable>
        <Pressable accessibilityRole="button" style={styles.google} onPress={() => void startLogin('Google')}><Ionicons name="logo-google" size={19} color="#4285F4" /><Text style={styles.googleText}>{t("storefront.97eaa5687d1fe169ead9")}</Text></Pressable>
        <Pressable accessibilityRole="button" style={styles.registerButton} onPress={() => void startRegistration()}><Text style={styles.optionDetail}>{t("storefront.73aa11fcf198d034f372")} <Text style={[styles.register, { color: brand.primary }]}>{t("storefront.3d22130bddf57edbfe15")}</Text></Text></Pressable>
      </View>
      <View style={styles.publicLinks}><Pressable accessibilityRole="link" onPress={() => router.push('/help')}><Text style={[styles.publicLink, { color: brand.primary }]}>{t("storefront.e346e08442802c184f28")}</Text></Pressable><View style={styles.publicDivider}/><Pressable accessibilityRole="link" onPress={() => router.push('/privacy')}><Text style={[styles.publicLink, { color: brand.primary }]}>{t("storefront.64be609b2a74fbdc2e95")}</Text></Pressable></View>
    </> : <>
      <Text accessibilityRole="header" style={[styles.title, { color: brand.primary }]}>{t("storefront.bace55ce38560a148670")}</Text>
      <Pressable accessibilityRole="link" style={[styles.profileSummary,{backgroundColor:brand.primary}]} onPress={() => router.push('/profile')} accessibilityLabel={t("storefront.433e739c4348f1599cd4")}>
        <View style={styles.profileTop}>
          <View style={[styles.profileAvatar,{backgroundColor:'#ffffff18'}]}>{firstName ? <Text style={[styles.profileAvatarText,{color:brand.onPrimary}]}>{firstName.slice(0,1).toUpperCase()}</Text> : <Ionicons name="person-outline" size={23} color={brand.onPrimary} />}</View>
          <View style={styles.profileCopy}><Text style={[styles.profileName, { color: brand.onPrimary }]} numberOfLines={1}>{firstName ? `${t("storefront.4f898100939d90ba1aad")}, ${firstName}!` : t("storefront.45704d27c505f0c559d8")}</Text>
            {email ? <Text style={[styles.profileEmail, { color: brand.onPrimary }]} numberOfLines={1}>{email}</Text> : null}</View>
          <Ionicons name="chevron-forward" size={18} color={brand.onPrimary} />
        </View>
      </Pressable>
      <View nativeID="storefront-account-quick-actions" style={styles.shortcuts}>{SHORTCUTS.map(item => <Pressable accessibilityRole="link" key={item.route} style={styles.shortcut} onPress={() => router.push(item.route)}><Ionicons name={item.icon} size={23} color={brand.primary} /><Text style={[styles.shortcutLabel, { color: brand.primary }]}>{item.label}</Text></Pressable>)}</View>
      {SECTIONS.map(section => <View key={section.title} style={styles.section}><Text style={styles.sectionLabel}>{section.title}</Text><View style={styles.rowGroup}>{section.items.map(item => <Row key={item.route} label={item.label} detail={item.detail} icon={item.icon} onPress={() => router.push(item.route)} />)}</View></View>)}
      {confirmLogout ? <View style={styles.logoutConfirm}>
        <Text accessibilityRole="alert" style={styles.logoutQuestion}>{t("storefront.c5348e2844f876036160")}</Text>
        <View style={styles.logoutActions}>
          <Pressable accessibilityRole="button" style={styles.logoutChoice} onPress={() => setConfirmLogout(false)}><Text style={{ color: brand.primary }}>{t("storefront.1746390996590d0fdc84")}</Text></Pressable>
          <Pressable accessibilityRole="button" disabled={checkoutBusy} style={styles.logoutChoice} onPress={() => { if (!checkoutBusy) signOut(); }}><Text style={styles.logoutText}>{t("storefront.68891b681ede02e08492")}</Text></Pressable>
        </View>
      </View> : <Pressable accessibilityRole="button" disabled={checkoutBusy} style={styles.logout} onPress={() => setConfirmLogout(true)}><Ionicons name="log-out-outline" size={18} color={colors.muted} /><Text style={styles.logoutText}>{t("storefront.68891b681ede02e08492")}</Text></Pressable>}
    </>}
  </View></Screen>;
}

export function ProfileExperience() {
  const { authenticated, sessionLoading } = useStore();
  const brand=useBrand();
  const [name,setName]=useState(''),[phone,setPhone]=useState(''),[birthDate,setBirthDate]=useState(''),[loading,setLoading]=useState(true),[profileLoaded,setProfileLoaded]=useState(false),[saving,setSaving]=useState(false),[message,setMessage]=useState(''),[messageType,setMessageType]=useState<'error'|'success'>('success');
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [phoneCountry, setPhoneCountry] = useState(isPortugueseStore ? 'PT' : 'VE');
  const [photoUrl, setPhotoUrl] = useState('');
  const saveLock = useRef(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  useEffect(() => {
    let active = true;
    if (!authenticated) return;
    loadProfile().then(profile => {
      if (!active) return;
      setProfileLoaded(true); setName(profile.name);
      setPhone(profile.phone || '');
      setPhoneCountry(profile.phoneCountry || (isPortugueseStore ? 'PT' : 'VE'));
      setPhotoUrl(profile.photoUrl || ''); setBirthDate(profile.birthDate || '');
    }).catch(() => {
      if (active) { setMessageType('error'); setMessage(t("storefront.e1850ae22c9e754b6231")); }
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [authenticated, loadAttempt]);
  const update=async()=>{
    if (!profileLoaded || saveLock.current) return;
    const cleanPhone=phone.replace(/[\s()-]/g,'');
    setMessage('');setMessageType('error');
    if(!name.trim())return setMessage(t("storefront.6e8cb97d7af092aabb0e"));
    if(!/^[+0-9.]+$/.test(cleanPhone)||cleanPhone.replace(/\D/g,'').length<4)return setMessage(t("storefront.122c69a9933c771cfd3b"));
    if(birthDate&&Number.isNaN(new Date(`${birthDate}T00:00:00`).getTime()))return setMessage(t("storefront.93eaa5e7d01d9b9cc354"));
    saveLock.current = true; setSaving(true);
    try{await saveProfile({name:name.trim(),phone:cleanPhone,phoneCountry,birthDate,photoUrl});if (!mounted.current) return;setMessageType('success');setMessage(t("storefront.2089244ba5d9a83cafaf"));}
    catch(reason){if(mounted.current){setMessageType('error');setMessage(profileSaveError(reason));}}
    finally{saveLock.current=false;if(mounted.current)setSaving(false);}
  };
  const title = t("storefront.40138ffe47c8021dc418");
  const subtitle = t("storefront.021a126efba6bf8fb378");
  if(sessionLoading || authenticated && loading) return <AccountPage title={title} subtitle={subtitle}><ProfileSkeleton /></AccountPage>;
  if(!authenticated) return <SignedOut title={title}/>;
  if(!profileLoaded) return <AccountPage title={title} subtitle={subtitle}>
    <View style={profileStyles.card}>
      <Ionicons name="alert-circle-outline" size={28} color={colors.danger}/>
      <Text accessibilityRole="alert" style={profileStyles.error}>{message}</Text>
      <Pressable accessibilityRole="button" style={[styles.primary,{backgroundColor:brand.primary}]} onPress={()=>{setLoading(true);setMessage('');setLoadAttempt(value=>value+1);}}><Text style={[styles.whiteText,{color:brand.onPrimary}]}>{t("storefront.5e68f8fcba355da80da1")}</Text></Pressable>
    </View>
  </AccountPage>;
  const email=sessionEmail();
  return <AccountPage title={title} subtitle={subtitle}>
    <View style={profileStyles.card}>
      <View style={profileStyles.heading}><View style={[profileStyles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name="person-outline" size={22} color={brand.primary}/></View><Text style={[profileStyles.headingText,{color:brand.primary}]}>{t("storefront.67311c6c2028166e206e")}</Text></View>
      <Field label={t("storefront.01f8bb783a10a1d7968b")} value={name} onChange={setName} disabled={saving}/>
      <PhoneField value={phone} country={phoneCountry} onChangeText={setPhone} onCountryChange={setPhoneCountry} disabled={saving}/>
      <DateField label={t("storefront.2f4a968656e8bf6b602b")} value={birthDate} onChange={setBirthDate} disabled={saving}/>
    </View>
    {email ? <View style={profileStyles.card}><View style={profileStyles.heading}><Ionicons name="mail-outline" size={21} color={brand.primary}/><Text style={profileStyles.headingText}>{t("storefront.cf7e2d5060a4742f8906")}</Text></View><Text selectable style={profileStyles.email}>{email}</Text><Text style={profileStyles.help}>{t("storefront.66264b0a1f4718d63785")}</Text></View> : null}
    {message ? <View key={message} nativeID="storefront-profile-feedback" accessibilityLiveRegion="polite" style={[styles.formMessage,profileStyles.feedback,messageType==='error'?styles.formError:{backgroundColor:brand.primarySoft}]}><Ionicons name={messageType==='error'?'alert-circle-outline':'checkmark-circle-outline'} size={20} color={messageType==='error'?colors.danger:brand.primary}/><Text style={[styles.formMessageText,{color:messageType==='error'?colors.danger:brand.primary}]}>{message}</Text></View> : null}
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: saving, busy: saving }} disabled={saving} style={[styles.primary,profileStyles.save,{backgroundColor:brand.primary},saving&&styles.disabled]} onPress={()=>void update()}>
      {saving ? <ActivityIndicator size="small" color={brand.onPrimary}/> : <Ionicons name="checkmark-outline" size={19} color={brand.onPrimary}/>}
      <Text style={[styles.whiteText,{color:brand.onPrimary}]}>{saving?t("storefront.379279173598631fb556"):t("storefront.0d68e6957722d1df347e")}</Text>
    </Pressable>
  </AccountPage>;
}

export function AddressesExperience() {
  const {mode}=useLocalSearchParams<{mode?:string}>();
  const router = useRouter(), { authenticated, sessionLoading } = useStore();
  if(sessionLoading)return <Screen><AppLoading title={t("storefront.34c26e75e7ca1623e532")} detail={t("storefront.f1815362afd2bdcd41bd")} /></Screen>;
  if(!authenticated)return <SignedOut title={t("storefront.c76e3bc831e19613ebd0")}/>;
  return <AccountPage title={t("storefront.c76e3bc831e19613ebd0")} subtitle={t("storefront.e36bdbd97e7cfcb004dc")}><AddressManager initialMode={mode==='current'?'current':mode==='manual'?'manual':undefined} embedded onBack={()=>{if(router.canGoBack())router.back();else router.replace('/account');}} /></AccountPage>;
}

function Back(){const router=useRouter();return <Pressable style={styles.back} onPress={()=>{if(router.canGoBack())router.back();else router.replace('/account');}}><Ionicons name="arrow-back" size={19} color={colors.ink}/><Text style={styles.backText}>{t("storefront.bace55ce38560a148670")}</Text></Pressable>;}
function SignedOut({title}:{title:string}){const brand=useBrand();return <Screen><View style={styles.page}><Back/><Text style={styles.title}>{title}</Text><Text style={[styles.message,{color:brand.primaryDark}]}>{t("storefront.f05e22501c737ffd90a6")}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={()=>void startLogin()}><Text style={[styles.whiteText,{color:brand.onPrimary}]}>{t("storefront.f82fff95be7fa9a0d033")}</Text></Pressable></View></Screen>;}

function Row({ label, detail, icon, onPress }: { label: string; detail: string; icon: Icon; onPress: () => void }) {
  const brand=useBrand();
  return <Pressable style={styles.row} onPress={onPress} accessibilityRole="button"><View style={[styles.rowIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name={icon} size={19} color={brand.primaryDark} /></View><View style={styles.rowCopy}><Text style={styles.rowLabel}>{label}</Text><Text style={styles.rowDetail}>{detail}</Text></View><Ionicons name="chevron-forward" size={17} color={colors.muted} /></Pressable>;
}

function Field({label,value,onChange,placeholder,keyboardType,disabled=false}: {label:string;value:string;onChange:(value:string)=>void;placeholder?:string;keyboardType?:'phone-pad';disabled?:boolean}) { return <View><Text style={styles.fieldLabel}>{label}</Text><TextInput editable={!disabled} accessibilityLabel={label} keyboardType={keyboardType} value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor={colors.muted} style={styles.input}/></View>; }

function DateField({label,value,onChange,disabled=false}:{label:string;value:string;onChange:(value:string)=>void;disabled?:boolean}){
  const [open,setOpen]=useState(false);
  const maximumDate=new Date();maximumDate.setFullYear(maximumDate.getFullYear()-13);
  const selected=value?new Date(`${value}T00:00:00`):maximumDate;
  if(Platform.OS==='web')return <View><Text style={styles.fieldLabel}>{label}</Text>{createElement('input',{type:'date',value,disabled,onChange:(event:ChangeEvent<HTMLInputElement>)=>onChange(event.target.value),max:maximumDate.toISOString().slice(0,10),style:webDateStyle,'aria-label':label})}</View>;
  return <View><Text style={styles.fieldLabel}>{label}</Text><Pressable disabled={disabled} accessibilityRole="button" accessibilityLabel={label} style={styles.input} onPress={()=>setOpen(true)}><Text style={value?styles.dateValue:styles.datePlaceholder}>{value?new Intl.DateTimeFormat(storeLocale()).format(selected):t("storefront.c1b3850cc0e8bc5803ae")}</Text><Ionicons name="calendar-outline" size={19} color={colors.muted}/></Pressable>{open?<DateTimePicker value={selected} mode="date" maximumDate={maximumDate} onChange={(event,date)=>{setOpen(Platform.OS==='ios');if(event.type==='set'&&date)onChange(date.toLocaleDateString('en-CA'));}}/>:null}</View>;
}

const webDateStyle={minHeight:50,width:'100%',boxSizing:'border-box' as const,padding:'0 14px',border:`1px solid ${colors.line}`,borderRadius:radii.md,background:colors.canvas,color:colors.ink,fontFamily:'inherit'};

const styles=StyleSheet.create({page:{width:'100%',maxWidth:720,alignSelf:'center',paddingTop:18,paddingBottom:24,gap:spacing.md},eyebrow:{color:colors.primary,fontSize:11,fontWeight:'900',letterSpacing:1.2},title:{color:'#202124',fontSize:25,lineHeight:31,fontWeight:'900',letterSpacing:-1},accountSubtitle:{marginTop:8,color:'#6B7280',fontSize:13,lineHeight:20},login:{padding:18,borderRadius:20,gap:10},loginAvatar:{width:46,height:46,alignItems:'center',justifyContent:'center',borderRadius:16},loginEyebrow:{marginTop:20,color:colors.text,fontSize:9,fontWeight:'900',letterSpacing:1.2},loginTitle:{marginTop:2,fontSize:20,fontWeight:'900'},loginBody:{marginTop:0,color:colors.text,fontSize:12,lineHeight:20},authActions:{gap:10},welcomeBenefit:{flexDirection:'row',alignItems:'center',gap:9,minHeight:28},welcomeBenefitText:{flex:1,fontSize:12,lineHeight:18},loginButton:{minHeight:46,marginTop:0,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:9,paddingHorizontal:18,borderRadius:14,backgroundColor:colors.primary},whiteText:{color:colors.surface,fontWeight:'900'},google:{minHeight:46,marginTop:0,borderWidth:1,borderColor:colors.line,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8,borderRadius:14,backgroundColor:colors.surface},googleText:{color:colors.ink,fontWeight:'800'},registerButton:{minHeight:44,alignItems:'center',justifyContent:'center'},register:{color:colors.text,fontSize:12,fontWeight:'800',textAlign:'center'},publicLinks:{minHeight:46,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:18},publicLink:{color:colors.primaryDark,fontSize:12,fontWeight:'800'},publicDivider:{width:1,height:14,backgroundColor:colors.line},profileSummary:{gap:16,padding:16,borderRadius:20},profileTop:{flexDirection:'row',alignItems:'center',gap:12},profileFooter:{minHeight:40,paddingTop:12,borderTopWidth:1,borderTopColor:'#ffffff35',flexDirection:'row',alignItems:'center',justifyContent:'space-between'},profileManage:{fontSize:12,fontWeight:'800'},profileAvatar:{width:50,height:50,alignItems:'center',justifyContent:'center',borderRadius:15,backgroundColor:colors.primary},profileAvatarText:{color:colors.surface,fontSize:17,fontWeight:'900'},profileCopy:{flex:1,minWidth:0},profileName:{color:colors.ink,fontSize:18,fontWeight:'900'},profileEmail:{marginTop:4,color:colors.muted,fontSize:12},profileAction:{width:36,height:36,alignItems:'center',justifyContent:'center',borderRadius:12,backgroundColor:colors.surface},shortcuts:{marginTop:4,flexDirection:'row',justifyContent:'space-between',gap:spacing.sm},shortcut:{flex:1,minHeight:88,paddingHorizontal:6,paddingVertical:12,borderRadius:16,borderWidth:1,borderColor:colors.line,backgroundColor:colors.surface,alignItems:'center',justifyContent:'center',gap:8},shortcutIcon:{width:76,height:60,alignItems:'center',justifyContent:'center',borderRadius:16,backgroundColor:colors.canvas},shortcutLabel:{color:colors.ink,fontSize:11,lineHeight:15,textAlign:'center'},section:{marginTop:10},sectionLabel:{marginBottom:7,color:colors.ink,fontSize:16,fontWeight:'900'},rowGroup:{overflow:'hidden',borderWidth:0,borderColor:'#E5E7EB',borderRadius:18,backgroundColor:colors.surface},row:{minHeight:70,flexDirection:'row',alignItems:'center',gap:12,paddingHorizontal:12,borderBottomWidth:1,borderBottomColor:'#E5E7EB'},rowIcon:{width:40,height:40,alignItems:'center',justifyContent:'center',borderRadius:13,backgroundColor:'#F7F8FA'},rowCopy:{flex:1},rowLabel:{color:colors.ink,fontSize:13,fontWeight:'800'},rowDetail:{marginTop:3,color:colors.muted,fontSize:9},logoutConfirm:{padding:14,gap:12,borderRadius:16,backgroundColor:colors.surface},logoutQuestion:{fontSize:13,lineHeight:20,color:colors.ink},logoutActions:{flexDirection:'row',flexWrap:'wrap',justifyContent:'space-between',gap:8},logoutChoice:{minHeight:44,justifyContent:'center',paddingHorizontal:8},logout:{minHeight:48,marginTop:8,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8,borderWidth:0,borderColor:colors.line,borderRadius:14},logoutText:{color:colors.muted,fontSize:12,fontWeight:'800'},back:{alignSelf:'flex-start',minHeight:42,flexDirection:'row',alignItems:'center',gap:7},backText:{color:colors.ink,fontWeight:'800'},readOnly:{minHeight:50,paddingHorizontal:14,paddingVertical:15,borderRadius:radii.md,backgroundColor:colors.canvas,color:colors.muted},optionDetail:{marginTop:3,color:colors.muted,fontSize:11,lineHeight:16},formCard:{gap:spacing.md,padding:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},sectionHeading:{flexDirection:'row',alignItems:'center',gap:12},sectionTitle:{color:colors.ink,fontSize:18,fontWeight:'900'},fieldLabel:{marginBottom:6,color:colors.text,fontSize:12,fontWeight:'800'},input:{minHeight:50,paddingHorizontal:14,flexDirection:'row',alignItems:'center',justifyContent:'space-between',borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.canvas,color:colors.ink},dateValue:{color:colors.ink},datePlaceholder:{color:colors.muted},formMessage:{minHeight:48,flexDirection:'row',alignItems:'center',gap:9,paddingHorizontal:12,borderRadius:radii.md},formError:{backgroundColor:'#fef2f2'},formMessageText:{flex:1,fontSize:12,lineHeight:17,fontWeight:'700'},primary:{minHeight:52,alignItems:'center',justifyContent:'center',paddingHorizontal:spacing.lg,borderRadius:radii.md,backgroundColor:colors.primary},disabled:{opacity:.55},addressCard:{flexDirection:'row',alignItems:'flex-start',gap:12,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.surface},addressIcon:{width:40,height:40,alignItems:'center',justifyContent:'center',borderRadius:12,backgroundColor:colors.primarySoft},reference:{marginTop:4,color:colors.text,fontSize:10},coordinates:{flexDirection:'row',gap:spacing.sm},flex:{flex:1},message:{color:colors.primaryDark,fontWeight:'800',textAlign:'center'}});

const profileStyles = StyleSheet.create({
  card: { backgroundColor: colors.surface, borderRadius: 18, padding: 16, gap: 16 },
  heading: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  icon: { width: 40, height: 40, borderRadius: 13, alignItems: 'center', justifyContent: 'center' },
  headingText: { flex: 1, fontSize: 15, lineHeight: 21, fontWeight: '700', color: colors.ink },
  email: { fontSize: 14, lineHeight: 21, color: colors.ink },
  help: { fontSize: 12, lineHeight: 19, color: colors.muted },
  error: { fontSize: 13, lineHeight: 20, color: colors.danger },
  feedback: { paddingVertical: 12, gap: 10 },
  save: { marginTop: 0, flexDirection: 'row', gap: 10 },
});
