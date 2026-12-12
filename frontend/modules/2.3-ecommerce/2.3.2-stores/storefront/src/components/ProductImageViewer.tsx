import Ionicons from '@expo/vector-icons/Ionicons';
import { createElement, useEffect, useRef, useState, type ComponentRef } from 'react';
import { ActivityIndicator, BackHandler, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors } from '../theme';
import { useBrand } from '../brand';
import { ProductImage } from './ProductImage';

/** An image layer inside the current sheet, never a second product modal. */
export function ProductImageViewer({uri,name,onClose}:{uri:string;name:string;onClose:()=>void}){
  const brand=useBrand();
  const [scale,setScale]=useState(1),[loading,setLoading]=useState(Platform.OS==='web'),[failed,setFailed]=useState(false);
  const root=useRef<ComponentRef<typeof View>>(null);
  useEffect(()=>{
    if(Platform.OS!=='web'){
      const subscription=BackHandler.addEventListener('hardwareBackPress',()=>{onClose();return true;});
      return ()=>subscription.remove();
    }
    const node=root.current as unknown as HTMLElement | null;
    const previous=document.activeElement as HTMLElement | null;
    node?.setAttribute('role','dialog');node?.setAttribute('aria-modal','true');
    const controls=()=>Array.from(node?.querySelectorAll<HTMLElement>('button:not(:disabled),[role="button"][tabindex="0"],[tabindex="0"]') || []).filter(item=>item.getClientRects().length>0);
    const frame=requestAnimationFrame(()=>controls()[0]?.focus({preventScroll:true}));
    const keydown=(event:KeyboardEvent)=>{
      if(event.key==='Escape'){event.preventDefault();event.stopPropagation();onClose();return;}
      if(event.key!=='Tab')return;
      const items=controls(),first=items[0],last=items.at(-1);
      if(!first)return;
      if(event.shiftKey && (document.activeElement===first || !node?.contains(document.activeElement))){event.preventDefault();last?.focus();}
      else if(!event.shiftKey && (document.activeElement===last || !node?.contains(document.activeElement))){event.preventDefault();first.focus();}
    };
    document.addEventListener('keydown',keydown,true);
    return ()=>{cancelAnimationFrame(frame);document.removeEventListener('keydown',keydown,true);if(previous?.isConnected)previous.focus({preventScroll:true});};
  },[onClose]);
  return <View ref={root} accessibilityViewIsModal accessibilityLabel={`Fotografia ampliada: ${name}`} style={styles.viewer}>
    <View style={styles.header}><Text style={[styles.title,{color:brand.primary}]} numberOfLines={2}>{name}</Text><Pressable accessibilityRole="button" accessibilityLabel="Fechar imagem ampliada" style={styles.control} onPress={onClose}><Ionicons name="close" size={24} color={brand.primary}/></Pressable></View>
    <View style={styles.viewport}>
      {failed ? <Text accessibilityRole="alert" style={styles.error}>Não foi possível carregar a imagem ampliada.</Text> : Platform.OS==='web' ? createElement('div',{style:{width:'100%',height:'100%',overflow:'auto',touchAction:'pan-x pan-y pinch-zoom'}},
        createElement('img',{src:uri,alt:name,decoding:'async',onLoad:()=>setLoading(false),onError:()=>{setLoading(false);setFailed(true);},style:{display:'block',width:`${scale*100}%`,height:`${scale*100}%`,maxWidth:'none',objectFit:'contain'}}))
        : <ProductImage uri={uri} style={styles.image} resizeMode="contain"/>}
      {loading && <View pointerEvents="none" style={styles.loading}><ActivityIndicator color={brand.primary}/><Text style={styles.hint}>A carregar imagem…</Text></View>}
    </View>
    {Platform.OS==='web' && !failed && <View style={styles.toolbar}>
      <Pressable disabled={scale<=1} accessibilityRole="button" accessibilityLabel="Reduzir imagem" style={styles.control} onPress={()=>setScale(value=>Math.max(1,value-.5))}><Ionicons name="remove" size={22} color={scale<=1 ? colors.muted : brand.primary}/></Pressable>
      <Text accessibilityLiveRegion="polite" style={[styles.zoom,{color:brand.primary}]}>{Math.round(scale*100)}%</Text>
      <Pressable disabled={scale>=3} accessibilityRole="button" accessibilityLabel="Ampliar imagem" style={styles.control} onPress={()=>setScale(value=>Math.min(3,value+.5))}><Ionicons name="add" size={22} color={scale>=3 ? colors.muted : brand.primary}/></Pressable>
    </View>}
  </View>;
}
const styles=StyleSheet.create({
  viewer:{...StyleSheet.absoluteFill,zIndex:30,elevation:30,backgroundColor:colors.surface,padding:12,gap:12},
  header:{flexDirection:'row',alignItems:'center',gap:8},title:{flex:1,fontSize:14,lineHeight:20,fontWeight:'700'},control:{width:44,height:44,alignItems:'center',justifyContent:'center',borderRadius:22,backgroundColor:colors.canvas},
  viewport:{flex:1,minHeight:0,overflow:'hidden',borderRadius:16,backgroundColor:colors.canvas,alignItems:'center',justifyContent:'center'},image:{width:'100%',height:'100%'},
  loading:{...StyleSheet.absoluteFill,alignItems:'center',justifyContent:'center',gap:12,backgroundColor:colors.canvas},hint:{fontSize:12,color:colors.muted},error:{padding:20,fontSize:13,lineHeight:20,color:colors.danger},
  toolbar:{flexDirection:'row',alignItems:'center',justifyContent:'center',gap:16},zoom:{minWidth:48,textAlign:'center',fontSize:13,fontWeight:'700'},
});
