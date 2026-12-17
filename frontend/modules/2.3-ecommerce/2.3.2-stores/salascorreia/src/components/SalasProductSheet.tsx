import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useRef, useState, type ComponentRef, type ReactNode, type RefObject } from 'react';
import { ActivityIndicator, Animated, Platform, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { useBrand } from '../brand';
import { colors } from '../theme';
import { activePresentations, hasBasePresentation, presentationLabel } from '../standalone-presentations';
import type { Product, ProductVariant } from '../types';
import { FavoriteButton } from './FavoriteButton';
import { ProductImage } from './ProductImage';
import { ProductImageViewer } from './ProductImageViewer';
import { galleryImageWindow } from '../gallery-window.mjs';
import { ProductModel } from './ProductModel';
import { ProductInformation } from './ProductInformation';
import type { ProductSheetView } from './useProductSheetTrail';
import { useSalasDesktop } from '../useSalasDesktop';
import { useReducedMotion } from './useReducedMotion';

type Props = {
  animateEntrance: boolean; product: Product; categoryName?: string; variant?: ProductVariant;
  panelWidth: number; images: string[]; activeImage: number; onImage: (index: number) => void;
  galleryRef: RefObject<ComponentRef<typeof ScrollView> | null>;
  productImageRef: RefObject<ComponentRef<typeof View> | null>;
  favorite: boolean; onFavorite: () => void;
  quantity: number; maxQuantity: number; available: boolean; adding: boolean; addConfirmed: boolean;
  price: number; unitSuffix: string; onOffer: boolean; money: (value: number) => string;
  onQuantity: (quantity: number) => void; onVariant: (variant?: ProductVariant) => void;
  onAdd: () => void; onClose: () => void; onCart: () => void; cartCount: number;
  zoomOpen: boolean; onZoomOpen:()=>void; onZoomClose:()=>void;
  recommendations: ReactNode; cartFull: boolean; initialView: ProductSheetView; onViewChange: (patch: Partial<ProductSheetView>) => void;
};

/** Presentation only, opted into by Salas; cart and inventory stay in ProductDetail. */
export function SalasProductSheet(props: Props) {
  const { product, variant, panelWidth, images, activeImage, onImage, galleryRef,
    productImageRef, favorite, onFavorite, quantity, maxQuantity, available, adding, addConfirmed,
    price, onOffer, unitSuffix, money, onQuantity, onVariant, onAdd, onClose,
    onCart, cartCount, categoryName, recommendations, cartFull, initialView, onViewChange, zoomOpen, onZoomOpen, onZoomClose: closeZoom } = props;
  const brand = useBrand();
  const reduced = useReducedMotion();
  const desktop = useSalasDesktop();
  const { height } = useWindowDimensions();
  const [expandedDescription, setExpandedDescription] = useState(initialView.descriptionExpanded);
  const contentRef=useRef<ComponentRef<typeof View>>(null);
  const loadedImages=galleryImageWindow(images.length,activeImage);
  useEffect(()=>{
    if(Platform.OS!=='web')return;
    const node=contentRef.current as unknown as HTMLElement | null;
    if(node)node.inert=zoomOpen;
  },[zoomOpen]);
  const [entrance]=useState(() => new Animated.Value(reduced || !props.animateEntrance ? 1 : 0));
  useEffect(()=>{
    const animation=Animated.timing(entrance,{toValue:1,duration:reduced || !props.animateEntrance ? 0 : 240,useNativeDriver:true});
    animation.start();
    return ()=>animation.stop();
  },[entrance,reduced,props.animateEntrance]);
  useEffect(()=>{
    if(Platform.OS!=='web')return;
    // Lock only the covered page; the shell navigation and assistant stay usable.
    const nodes=Array.from(document.querySelectorAll<HTMLElement>('#storefront-main-scroll, #storefront-home-products, #salas-desktop-scroll, #salas-desktop-header'));
    const snapshots=nodes.map(node=>({node,overflow:node.style.overflowY,inert:node.inert}));
    nodes.forEach(node=>{node.style.overflowY='hidden';node.inert=true;});
    return ()=>snapshots.forEach(({node,overflow,inert})=>{node.style.overflowY=overflow;node.inert=inert;});
  },[]);
  const [scrollMetrics,setScrollMetrics]=useState({viewport:0,content:0,offset:initialView.scrollOffset});
  const bodyRef=useRef<ComponentRef<typeof ScrollView>>(null);
  const restored=useRef(false);
  const galleryWidth = desktop ? 360 : Math.max(0, panelWidth - 32);
  const galleryHeight = desktop ? Math.min(380, height * .52) : Math.max(120, Math.min(250, galleryWidth * .82, height * .29));
  const variants = activePresentations(product);
  const description = product.description?.trim();
  const unitLabel = variant?.sale_unit === 'BOX' || variant?.sale_unit === 'CASE' ? ' / caixa' : unitSuffix;
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (!zoomOpen && event.key === 'Escape' && !event.defaultPrevented) { event.preventDefault(); onClose(); }
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [onClose,zoomOpen]);
  useEffect(() => {
    if (!desktop || Platform.OS !== 'web' || zoomOpen) return;
    const panel = document.getElementById('salas-smart-product-panel');
    if (!panel) return;
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const controls = () => Array.from(panel.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input:not(:disabled), [tabindex="0"]'))
      .filter(node => !node.closest('[inert]') && node.getClientRects().length > 0);
    const frame = requestAnimationFrame(() => controls()[0]?.focus({ preventScroll: true }));
    const trap = (event: KeyboardEvent) => {
      if (event.key !== 'Tab') return;
      const elements = controls();
      const first = elements[0], last = elements[elements.length - 1];
      if (!first) return;
      if (event.shiftKey && (document.activeElement === first || !panel.contains(document.activeElement))) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first.focus();
      }
    };
    panel.addEventListener('keydown', trap);
    return () => { cancelAnimationFrame(frame); panel.removeEventListener('keydown', trap); if (previous?.isConnected) previous.focus({ preventScroll: true }); };
  }, [desktop, zoomOpen]);
  const chooseImage = (index: number) => {
    onImage(index);
    galleryRef.current?.scrollTo({ x: index * galleryWidth, animated: !reduced });
  };
  return <View style={styles.overlay}>
    {desktop && <Pressable style={StyleSheet.absoluteFill} accessibilityRole="button" accessibilityLabel="Fechar ficha do produto" onPress={onClose} />}
    <Animated.View nativeID="salas-smart-product-panel" accessibilityViewIsModal style={[styles.sheet,{width:desktop ? 920 : panelWidth,opacity:entrance,transform:[{scale:entrance.interpolate({inputRange:[0,1],outputRange:[.98,1]})}]}]}>
      <View ref={contentRef} pointerEvents={zoomOpen ? 'none' : 'auto'} accessibilityElementsHidden={zoomOpen} importantForAccessibility={zoomOpen ? 'no-hide-descendants' : 'auto'} style={styles.sheetContent}>
      <View style={styles.header}>
        <Pressable accessibilityRole="button" accessibilityLabel="Voltar à loja" style={[styles.headerButton,{backgroundColor:brand.primary}]} onPress={onClose}><Ionicons name="arrow-back" size={21} color={brand.onPrimary}/></Pressable>
        <Text numberOfLines={1} style={[styles.category,{color:brand.primary}]}>{categoryName || product.name}</Text>
        <Pressable accessibilityRole="link" accessibilityLabel={`Ver carrinho, ${cartCount} produtos`} style={[styles.headerButton,{backgroundColor:brand.primary}]} onPress={onCart}><Ionicons name="cart-outline" size={21} color={brand.onPrimary}/></Pressable>
      </View>
      <View style={styles.body}>
      <ScrollView ref={bodyRef} nativeID="salas-product-scroll" style={styles.scroll}
        contentOffset={{x:0,y:initialView.scrollOffset}} scrollEventThrottle={32}
        onLayout={event=>{const viewport=event.nativeEvent.layout.height;setScrollMetrics(value=>({...value,viewport}));}}
        onScroll={event=>{const offset=event.nativeEvent.contentOffset.y;onViewChange({scrollOffset:offset});setScrollMetrics(value=>({...value,offset}));}}
        onContentSizeChange={(_width,content)=>{setScrollMetrics(value=>({...value,content}));if(!restored.current){bodyRef.current?.scrollTo({y:initialView.scrollOffset,animated:false});restored.current=true;}}} contentContainerStyle={styles.content} showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled">
        <View nativeID={desktop ? "salas-desktop-product-overview" : undefined}>
        <View nativeID={desktop ? "salas-desktop-product-gallery" : undefined}>
        <View style={[styles.gallery,{height:galleryHeight}]}>
          <ScrollView ref={galleryRef} contentOffset={{x:initialView.activeImage*galleryWidth,y:0}} horizontal scrollEnabled={images.length>1} pagingEnabled directionalLockEnabled showsHorizontalScrollIndicator={false}
            scrollEventThrottle={32} onScroll={event => onImage(Math.max(0,Math.min(Math.max(0,images.length-1),Math.round(event.nativeEvent.contentOffset.x/Math.max(1,galleryWidth)))))}>
            {(images.length ? images : [undefined]).map((uri,index) => <View key={uri || `image-${index}`} style={{width:galleryWidth,height:galleryHeight}}>
              {loadedImages.includes(index) || !images.length ? <ProductModel uri={index===0 ? product.attributes?._catalog?.model_url : undefined} name={product.name} fallback={<ProductImage uri={uri} style={styles.image} resizeMode="contain" iconSize={60}/>} /> : null}
            </View>)}
          </ScrollView>
          <FavoriteButton selected={favorite} onPress={onFavorite} color={brand.primary} label={favorite ? 'Remover dos favoritos' : 'Guardar nos favoritos'} style={styles.favorite}/>
        </View>
        {images.length>0 && <Pressable accessibilityRole="button" accessibilityLabel="Ampliar imagem do produto" style={styles.enlarge} onPress={onZoomOpen}><Ionicons name="search-outline" size={16} color={brand.primary}/><Text style={[styles.label,{color:brand.primary}]}>Ampliar imagem</Text></Pressable>}
        {images.length > 1 && <View style={styles.dots}>{images.map((_,index) => <Pressable key={index} accessibilityRole="button" accessibilityLabel={`Ver fotografia ${index+1}`} accessibilityState={{selected:index===activeImage}} style={styles.dotTarget} onPress={()=>chooseImage(index)}><View style={[styles.dot,{backgroundColor:index===activeImage ? brand.primary : colors.line,width:index===activeImage ? 16 : 5}]}/></Pressable>)}</View>}
        </View>
        <View nativeID={desktop ? "salas-desktop-product-details" : undefined}>
        <View style={styles.identity}>
          <View style={styles.nameBlock}>
            <Text accessibilityRole="header" style={[styles.name,{color:brand.primary}]}>{product.name}</Text>
            {product.brand_ref ? <Text style={styles.meta}>{product.brand_ref}</Text> : null}
            {presentationLabel(product,variant) && presentationLabel(product,variant)!==product.name ? <Text style={styles.meta}>{presentationLabel(product,variant)}</Text> : null}
          </View>
          <View style={styles.priceBlock}><Text style={[styles.price,{color:brand.primary}]}>{money(price)}</Text>{unitLabel ? <Text style={styles.meta}>{unitLabel}</Text> : null}{onOffer && <Text style={styles.original}>{money(product.price)}</Text>}</View>
        </View>
        {variants.length > 0 && <View style={styles.options}>
          <Text style={styles.label}>Apresentação</Text>
          <View style={styles.variantRow}>{[...(hasBasePresentation(product) ? [undefined] : []),...variants].map(option => {
            const selected=option?.key===variant?.key;
            return <Pressable key={option?.key || 'base'} disabled={adding || addConfirmed} accessibilityRole="button" accessibilityState={{selected,disabled:adding || addConfirmed}} style={[styles.variant,{borderColor:selected ? brand.primary : colors.line,backgroundColor:selected ? brand.primarySoft : colors.surface}]} onPress={()=>onVariant(option)}><Text style={{color:brand.primary,fontSize:12,lineHeight:18}}>{presentationLabel(product,option) || product.name}</Text></Pressable>;
          })}</View>
        </View>}
        {description ? <View style={styles.description}>
          <Text style={styles.descriptionText} numberOfLines={expandedDescription ? undefined : 3}>{description}</Text>
          {description.length>110 && <Pressable accessibilityRole="button" accessibilityState={{expanded:expandedDescription}} style={styles.readMore} onPress={()=>{const next=!expandedDescription;setExpandedDescription(next);onViewChange({descriptionExpanded:next});}}><Text style={[styles.label,{color:brand.primary}]}>{expandedDescription ? 'Ler menos' : 'Ler mais'}</Text><Ionicons name={expandedDescription ? 'chevron-up' : 'chevron-down'} size={14} color={brand.primary}/></Pressable>}
        </View> : null}
        <ProductInformation product={product} variant={variant} categoryName={categoryName} initialExpanded={initialView.expandedSections} onExpanded={expandedSections=>onViewChange({expandedSections})}/>
        </View></View>
        {recommendations}
      </ScrollView>
      {scrollMetrics.viewport>0 && scrollMetrics.content>scrollMetrics.viewport+1 && <View pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={styles.scrollTrack}>
        <View style={{position:'absolute',right:0,width:3,borderRadius:3,backgroundColor:brand.secondary,
          height:Math.min(scrollMetrics.viewport,Math.max(24,scrollMetrics.viewport*scrollMetrics.viewport/scrollMetrics.content)),
          top:(scrollMetrics.viewport-Math.min(scrollMetrics.viewport,Math.max(24,scrollMetrics.viewport*scrollMetrics.viewport/scrollMetrics.content)))*Math.max(0,Math.min(1,scrollMetrics.offset/(scrollMetrics.content-scrollMetrics.viewport)))}}/>
      </View>}
      </View>
      <View ref={productImageRef} collapsable={false} style={[styles.footer, desktop && styles.desktopFooter]}>
        <View style={[styles.purchaseRow, desktop && styles.desktopPurchaseRow]}>
          <View style={styles.unitPrice}><Text style={[styles.meta, desktop && styles.desktopPriceLabel]}>Preço unitário{unitLabel}</Text><Text style={[styles.unitPriceValue,desktop && styles.desktopPriceValue,{color:brand.primary}]}>{money(price)}</Text></View>
          <View style={[styles.quantityControl, desktop && styles.desktopQuantityControl]}>
            <Pressable disabled={!available || adding || addConfirmed || quantity<=1} accessibilityRole="button" accessibilityLabel="Diminuir quantidade" accessibilityState={{disabled:!available || adding || addConfirmed || quantity<=1}} style={[styles.step,desktop && styles.desktopStep,(!available || adding || addConfirmed || quantity<=1)&&styles.disabled]} onPress={()=>onQuantity(Math.max(1,quantity-1))}><Ionicons name="remove" size={18} color={brand.primary}/></Pressable>
            <Text accessibilityLiveRegion="polite" style={[styles.quantity,desktop && styles.desktopQuantity,{color:brand.primary}]}>{quantity}</Text>
            <Pressable disabled={!available || adding || addConfirmed || quantity>=maxQuantity} accessibilityRole="button" accessibilityLabel="Aumentar quantidade" accessibilityState={{disabled:!available || adding || addConfirmed || quantity>=maxQuantity}} style={[styles.step,desktop && styles.desktopStep,(!available || adding || addConfirmed || quantity>=maxQuantity)&&styles.disabled]} onPress={()=>onQuantity(Math.min(maxQuantity,quantity+1))}><Ionicons name="add" size={18} color={brand.primary}/></Pressable>
          </View>
        </View>
        <Pressable disabled={!available || adding || addConfirmed} accessibilityRole="button" accessibilityState={{disabled:!available || adding || addConfirmed,busy:adding && !addConfirmed}} style={[styles.buy,desktop && styles.desktopBuy,{backgroundColor:brand.primary},(!available || adding)&&styles.disabled]} onPress={onAdd}>
          {adding && !addConfirmed ? <ActivityIndicator size="small" color={brand.onPrimary}/> : <Ionicons name={addConfirmed ? "checkmark-outline" : "bag-handle-outline"} size={19} color={brand.onPrimary}/>}
          <Text numberOfLines={desktop ? 1 : undefined} style={[styles.buyText,desktop && styles.desktopBuyText,{color:brand.onPrimary}]}>{addConfirmed ? 'Adicionado ao carrinho' : adding ? 'A adicionar…' : cartFull ? 'Stock disponível já no carrinho' : !available ? 'Produto esgotado' : 'Adicionar ao carrinho'}</Text>
          <Text accessibilityLabel="Total" accessibilityLiveRegion="polite" style={[styles.buttonTotal,desktop && styles.desktopButtonTotal,{color:brand.onPrimary}]}>{money(price*quantity)}</Text>
        </Pressable>
      </View>
      </View>
      {zoomOpen && images[activeImage] && <ProductImageViewer key={images[activeImage]} uri={images[activeImage]} name={product.name} onClose={closeZoom}/>}
    </Animated.View>
  </View>;
}

const styles=StyleSheet.create({
  desktopFooter: { paddingHorizontal: 28, paddingTop: 16, paddingBottom: 18, gap: 16 },
  desktopPurchaseRow: { width: '100%', maxWidth: 520, alignSelf: 'center', gap: 32 },
  desktopPriceLabel: { fontSize: 13, lineHeight: 20 },
  desktopPriceValue: { fontSize: 26, lineHeight: 34 },
  desktopQuantityControl: { minHeight: 54, paddingHorizontal: 4, borderRadius: 28, borderWidth: 1, borderColor: colors.line },
  desktopStep: { width: 52, height: 52 },
  desktopQuantity: { minWidth: 36, fontSize: 20, lineHeight: 28 },
  desktopBuy: { width: '100%', maxWidth: 440, alignSelf: 'center', minHeight: 52, paddingHorizontal: 20, gap: 12 },
  desktopBuyText: { flexGrow: 0, flexShrink: 0, flexBasis: 'auto', textAlign: 'center', fontSize: 15, lineHeight: 22 },
  desktopButtonTotal: { marginLeft: 6, fontSize: 16, lineHeight: 22 },

  overlay:{flex:1,minHeight:0,overflow:'hidden',alignItems:'center',justifyContent:'center',padding:8,backgroundColor:'#20212438'},
  sheet:{flex:1,maxHeight:'100%',minHeight:0,overflow:'hidden',borderRadius:22,backgroundColor:colors.surface},
  body:{flex:1,minHeight:0,position:'relative'},scrollTrack:{position:'absolute',top:0,bottom:0,right:2,width:3},
  sheetContent:{flex:1,minHeight:0},
  enlarge:{minHeight:44,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8,marginTop:-12},
  unitPrice:{flex:1,gap:3},unitPriceValue:{fontSize:15,lineHeight:21,fontWeight:'800'},buttonTotal:{fontSize:14,lineHeight:20,fontWeight:'800'},
  header:{flexShrink:0,minHeight:60,paddingHorizontal:12,flexDirection:'row',alignItems:'center',gap:8},
  headerButton:{width:44,height:44,borderRadius:22,alignItems:'center',justifyContent:'center'},category:{flex:1,minWidth:0,textAlign:'center',fontSize:15,fontWeight:'700'},
  scroll:{flex:1,minHeight:0},content:{paddingHorizontal:16,paddingBottom:16,gap:16},
  gallery:{overflow:'hidden',borderRadius:16,backgroundColor:colors.canvas},image:{width:'100%',height:'100%'},
  favorite:{position:'absolute',right:8,top:8,width:44,height:44,borderRadius:22,backgroundColor:'#ffffffed',alignItems:'center',justifyContent:'center'},
  dots:{marginTop:-12,marginBottom:-8,flexDirection:'row',alignItems:'center',justifyContent:'center'},dotTarget:{minWidth:32,minHeight:44,alignItems:'center',justifyContent:'center'},dot:{height:5,borderRadius:3},
  identity:{flexDirection:'row',alignItems:'flex-start',gap:12},nameBlock:{flex:1,minWidth:0,gap:4},name:{fontSize:19,lineHeight:25,fontWeight:'800'},
  meta:{fontSize:11,lineHeight:17,color:colors.muted},priceBlock:{alignItems:'flex-end',maxWidth:'43%',gap:3},price:{fontSize:23,lineHeight:29,fontWeight:'800'},original:{fontSize:11,color:colors.muted,textDecorationLine:'line-through'},
  options:{gap:8},label:{fontSize:12,lineHeight:18,color:colors.muted,fontWeight:'600'},variantRow:{flexDirection:'row',flexWrap:'wrap',gap:8},variant:{minHeight:44,borderWidth:1,borderRadius:12,paddingHorizontal:12,paddingVertical:8,justifyContent:'center'},
  description:{gap:4},descriptionText:{fontSize:13,lineHeight:20,color:colors.text},readMore:{alignSelf:'flex-start',minHeight:44,flexDirection:'row',alignItems:'center',gap:6},
  footer:{flexShrink:0,borderTopWidth:1,borderTopColor:colors.line,padding:12,gap:10,backgroundColor:colors.surface},purchaseRow:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:12},
  quantityControl:{flexDirection:'row',alignItems:'center',borderRadius:24,backgroundColor:colors.canvas},step:{width:44,height:44,alignItems:'center',justifyContent:'center'},quantity:{minWidth:24,textAlign:'center',fontSize:15,fontWeight:'700'},
  total:{flex:1,alignItems:'flex-end',gap:2},totalValue:{fontSize:20,lineHeight:25,fontWeight:'800'},
  buy:{minHeight:48,borderRadius:13,padding:10,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8},buyText:{flex:1,fontSize:14,lineHeight:20,fontWeight:'700',textAlign:'left'},disabled:{opacity:.5},
});
