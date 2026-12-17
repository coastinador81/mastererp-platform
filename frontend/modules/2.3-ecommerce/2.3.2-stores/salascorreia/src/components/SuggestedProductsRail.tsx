import { useSalasDesktop } from '../useSalasDesktop';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useRef, useState, type ComponentRef } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';
import { useStore } from '../store/StoreProvider';
import { cartLineAvailability, cartLineKey, type Product, type ProductVariant } from '../types';
import { colors } from '../theme';
import { ProductImage } from './ProductImage';
import { useCartFeedback } from './CartFeedback';
import { useReducedMotion } from './useReducedMotion';

export type SuggestedItem = { product:Product; variant?:ProductVariant; image?:string; price:number; inStock:boolean };
type Props={items:SuggestedItem[];width:number;money:(value:number)=>string;onOpen:(id:string,presentation?:string)=>void;initialOffset:number;onOffset:(offset:number)=>void};

export function SuggestedProductsRail({items,width,money,onOpen,initialOffset,onOffset}:Props){
  const brand=useBrand(),reduced=useReducedMotion();
  const desktop=useSalasDesktop();
  const [measuredWidth,setMeasuredWidth]=useState(0);
  const rail=useRef<ComponentRef<typeof ScrollView>>(null);
  const [offset,setOffset]=useState(initialOffset),[contentWidth,setContentWidth]=useState(0);
  const viewport=desktop && measuredWidth>0 ? measuredWidth : width;
  const cardWidth=desktop ? Math.max(150,(viewport-32)/4.5) : Math.max(104,(width-16)/2.4);
  const end=Math.max(0,contentWidth-viewport);
  if(!items.length)return null;
  return <View style={styles.section}>
    <View style={styles.heading}><Text accessibilityRole="header" style={[styles.title,{color:brand.primary}]}>Produtos sugeridos</Text>
      <Pressable accessibilityRole="button" accessibilityLabel="Produtos sugeridos anteriores" disabled={offset<=1} style={[styles.arrow,offset<=1&&styles.disabled]} onPress={()=>rail.current?.scrollTo({x:Math.max(0,offset-2*(cardWidth+8)),animated:!reduced})}><Ionicons name="chevron-back" size={17} color={brand.primary}/></Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel="Mais produtos sugeridos" disabled={offset>=end-1} style={[styles.arrow,offset>=end-1&&styles.disabled]} onPress={()=>rail.current?.scrollTo({x:Math.min(end,offset+2*(cardWidth+8)),animated:!reduced})}><Ionicons name="chevron-forward" size={17} color={brand.primary}/></Pressable>
    </View>
    <ScrollView ref={rail} onLayout={event=>setMeasuredWidth(event.nativeEvent.layout.width)} horizontal directionalLockEnabled showsHorizontalScrollIndicator={false} contentOffset={{x:initialOffset,y:0}} contentContainerStyle={styles.rail}
      onContentSizeChange={value=>setContentWidth(value)} scrollEventThrottle={32} onScroll={event=>{const next=event.nativeEvent.contentOffset.x;setOffset(next);onOffset(next);}}>
      {items.map(item=><SuggestedCard key={item.product.id} item={item} width={cardWidth} desktop={desktop} money={money} onOpen={()=>onOpen(item.product.id,item.variant?.key)}/>)}
    </ScrollView>
  </View>;
}
function SuggestedCard({item,width,desktop,money,onOpen}:{item:SuggestedItem;width:number;desktop:boolean;money:(value:number)=>string;onOpen:()=>void}){
  const brand=useBrand(),{catalog,cart,add}=useStore(),feedback=useCartFeedback();
  const [added,setAdded]=useState(false);
  const addOrigin=useRef<ComponentRef<typeof View>>(null);
  const lock=useRef(false),timer=useRef<ReturnType<typeof setTimeout>|null>(null);
  useEffect(()=>()=>{if(timer.current)clearTimeout(timer.current);},[]);
  const key=cartLineKey(item);
  const remaining=cartLineAvailability(catalog,{...item,quantity:1})-(cart.find(line=>cartLineKey(line)===key)?.quantity || 0);
  const available=item.inStock && remaining>=1;
  const quickAdd=()=>{
    if(!available || lock.current)return;
    lock.current=true;
    try{
      add(item.product,1,item.variant);
      setAdded(true);feedback.showToast('Adicionado ao carrinho');
      addOrigin.current?.measureInWindow((x,y,width,height)=>feedback.animateToCart({x,y,width,height},item.image));
      timer.current=setTimeout(()=>{lock.current=false;setAdded(false);timer.current=null;},650);
    }catch{lock.current=false;feedback.showToast('Não foi possível adicionar o produto. Tente novamente.','error');}
  };
  return <View style={[styles.card,{width}]}>
    <Pressable accessibilityRole="link" accessibilityLabel={`${item.product.name}, ${money(item.price)}`} style={styles.open} onPress={onOpen}>
      <ProductImage uri={item.image} resizeMode="contain" style={[styles.image,desktop && {height:132}]} iconSize={30}/>
      <Text numberOfLines={2} style={[styles.name,desktop && {fontSize:12,lineHeight:17,minHeight:36},{color:brand.primary}]}>{item.product.name}</Text>
      <Text style={[styles.price,{color:brand.primary}]}>{money(item.price)}</Text>
    </Pressable>
    <Pressable accessibilityRole="button" accessibilityLabel={available ? `Adicionar ${item.product.name} ao carrinho` : `${item.product.name}: sem mais stock disponível`} accessibilityState={{disabled:!available || added}} disabled={!available || added} style={styles.buyTarget} onPress={quickAdd}>
      <View ref={addOrigin} collapsable={false} style={[styles.buy,(!available && !added)&&styles.unavailable]}><Ionicons name={added ? 'checkmark' : 'add'} size={18} color="#fff"/></View>
    </Pressable>
  </View>;
}
const styles=StyleSheet.create({
  section:{paddingTop:8,borderTopWidth:1,borderTopColor:colors.line,gap:8},heading:{flexDirection:'row',alignItems:'center'},title:{flex:1,fontSize:14,lineHeight:20,fontWeight:'700'},arrow:{width:44,height:44,alignItems:'center',justifyContent:'center'},disabled:{opacity:.35},
  rail:{gap:8,paddingBottom:2},card:{borderWidth:1,borderColor:colors.line,borderRadius:12,overflow:'hidden',backgroundColor:colors.surface},open:{gap:6,paddingBottom:12},image:{width:'100%',height:104,backgroundColor:colors.canvas},
  name:{paddingHorizontal:8,minHeight:34,fontSize:11,lineHeight:16,fontWeight:'700'},price:{paddingLeft:8,paddingRight:42,minHeight:24,fontSize:12,lineHeight:24,fontWeight:'800'},
  buyTarget:{position:'absolute',right:0,bottom:0,width:44,height:44,alignItems:'center',justifyContent:'center'},buy:{width:28,height:28,borderRadius:14,alignItems:'center',justifyContent:'center',backgroundColor:'#218700'},unavailable:{backgroundColor:colors.muted},
});
