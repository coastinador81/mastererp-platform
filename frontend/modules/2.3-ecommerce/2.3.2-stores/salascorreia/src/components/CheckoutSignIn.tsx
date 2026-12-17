import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { startLogin } from '../auth';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';

/** Google uses Cognito. Manual profile fields are local UI only, not an account creation API. */
export function CheckoutSignIn({onBack}: {onBack:()=>void}) {
  const brand=useBrand();
  const [manual,setManual]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [details,setDetails]=useState({name:'',lastName:'',document:'',phone:'',email:''});
  async function access() {
    if(busy)return;
    setBusy(true);setError('');
    try {await startLogin('Google','/checkout');}
    catch {setError(t('Não foi possível iniciar o acesso. Tenta novamente.','No se pudo iniciar el acceso. Inténtalo de nuevo.'));}
    finally {setBusy(false);}
  }
  return <View style={styles.page}>
    <Pressable disabled={busy} accessibilityRole="button" onPress={onBack} style={styles.back}><Ionicons name="arrow-back" size={18} color={brand.primary}/><Text style={{color:brand.primary}}>{t('Voltar ao carrinho','Volver al carrito')}</Text></Pressable>
    <Text accessibilityRole="header" style={[styles.title,{color:brand.primaryDark}]}>{manual ? t('Criar conta','Crear cuenta') : t('Acede para continuar','Accede para continuar')}</Text>
    {!manual && <Pressable disabled={busy} accessibilityRole="button" accessibilityState={{disabled:busy,busy}} onPress={()=>void access()} style={styles.google}>
      <Ionicons name="logo-google" size={20} color="#4285F4"/><Text style={styles.buttonText}>{t('Continuar com Google','Continuar con Google')}</Text>
    </Pressable>}
    <View style={styles.manual}>
      <Pressable disabled={busy} accessibilityRole="button" accessibilityState={{expanded:manual,disabled:busy}} style={[styles.manualToggle,{backgroundColor:brand.primary}]} onPress={()=>setManual(value=>!value)}>
        <Text style={[styles.manualText,{color:brand.onPrimary}]}>{t('Criar conta','Crear cuenta')}</Text><Ionicons name={manual?'chevron-up':'chevron-down'} size={16} color={brand.onPrimary}/>
      </Pressable>
      {manual && <View style={styles.manualBody}>
        {([
          ['name',t('Nome','Nombre'),'given-name','default'],
          ['lastName',t('Apelido','Apellido'),'family-name','default'],
          ['document',t('Documento de identificação','Cédula'),'off','default'],
          ['phone',t('Telefone','Teléfono'),'tel','phone-pad'],
          ['email',t('Email','Correo'),'email','email-address'],
        ] as const).map(([field,label,autoComplete,keyboardType])=><View key={field} style={styles.field}>
          <Text style={styles.label}>{label}</Text>
          <TextInput accessibilityLabel={label} value={details[field]} onChangeText={value=>setDetails(current=>({...current,[field]:value}))}
            style={styles.input} autoComplete={autoComplete} keyboardType={keyboardType} autoCapitalize={field==='name'||field==='lastName'?'words':'none'} autoCorrect={field==='name'||field==='lastName'} maxLength={field==='email'?254:field==='phone'?30:field==='document'?40:100}/>
        </View>)}
        <Pressable accessibilityRole="button" style={styles.register} onPress={()=>setManual(false)}><Text style={{color:brand.primary}}>{t('Voltar às opções de acesso','Volver a las opciones de acceso')}</Text></Pressable>
      </View>}
    </View>
    {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
  </View>;
}
const styles=StyleSheet.create({
  page:{paddingTop:18,gap:20},back:{minHeight:44,flexDirection:'row',alignItems:'center',gap:8,alignSelf:'flex-start'},
  title:{fontSize:23,lineHeight:29,fontWeight:'700'},google:{minHeight:52,borderWidth:1,borderColor:'#DADCE0',borderRadius:14,backgroundColor:'#fff',flexDirection:'row',alignItems:'center',justifyContent:'center',gap:12},
  buttonText:{fontSize:14,fontWeight:'600',color:'#202124'},manual:{gap:16},
  manualToggle:{minHeight:52,paddingHorizontal:18,borderRadius:14,flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:10},manualText:{fontSize:14,fontWeight:'600'},
  manualBody:{gap:16},field:{gap:6},label:{fontSize:13,fontWeight:'500',color:'#374151'},input:{minHeight:48,borderWidth:1,borderColor:'#D5DCE5',borderRadius:12,paddingHorizontal:12,backgroundColor:'#fff',color:'#202124',fontSize:14},email:{minHeight:46,borderWidth:1,borderRadius:12,alignItems:'center',justifyContent:'center'},register:{minHeight:44,alignItems:'center',justifyContent:'center'},error:{fontSize:13,color:'#B42318',lineHeight:19},
});
