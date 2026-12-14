import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { LayoutAnimation, Linking, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';
import { collectProductInformation } from '../product-sheet-information.mjs';
import { colors } from '../theme';
import type { Product, ProductVariant } from '../types';
import { useReducedMotion } from './useReducedMotion';

type InfoRow = { key: string; value: string; href?: string };
const labels: Record<string, string> = { brand: 'Marca', category: 'Categoria', reference: 'Referência interna', barcode: 'Código de barras', format: 'Formato', unitsPerBox: 'Unidades por caixa', packaging: 'Embalagem', storage: 'Conservação', itf:'ITF da caixa', details:'Detalhes', logistics:'Logística', ingredients:'Ingredientes', allergens:'Alergénios', nutrition:'Informação nutricional', technicalSheet:'Ficha técnica' };
const values: Record<string, string> = { box: 'Caixa', bulto: 'Volume', paquete: 'Pacote', dry: 'Seco', refrigerated: 'Refrigerado', frozen: 'Congelado', delicate: 'Delicado' };
const icons: Record<string, keyof typeof Ionicons.glyphMap> = { format: 'cube-outline', unitsPerBox: 'layers-outline', brand: 'ribbon-outline', category: 'grid-outline' };

/** Salas-only information view; uses optional public facts from the canonical product attributes. */
export function ProductInformation({ product, variant, categoryName, initialExpanded, onExpanded }: { product: Product; variant?: ProductVariant; categoryName?: string; initialExpanded: string[]; onExpanded: (sections:string[])=>void }) {
  const brand = useBrand();
  const [expanded,setExpanded]=useState(initialExpanded);
  const toggle=(key:string)=>{const next=expanded.includes(key) ? expanded.filter(value=>value!==key) : [...expanded,key];setExpanded(next);onExpanded(next);};
  const info = collectProductInformation(product, variant, categoryName);
  return <View style={styles.root}>
    {info.quick.length > 0 && <View style={styles.quick}>{info.quick.map((item: InfoRow) => <View key={item.key} style={styles.attribute}>
      <Ionicons name={icons[item.key] || 'information-circle-outline'} size={18} color={brand.primary}/>
      <View style={styles.copy}><Text style={styles.label}>{labels[item.key]}</Text><Text style={[styles.value,{color:brand.primary}]}>{item.value}</Text></View>
    </View>)}</View>}
    {info.nutrition.some((item:InfoRow)=>item.key==='allergens') && <Text style={[styles.label,{color:brand.primary}]}>{labels.allergens}: {info.nutrition.find((item:InfoRow)=>item.key==='allergens')?.value}</Text>}
    {info.details.length > 0 && <InformationSection title="Detalhes do produto" icon="information-circle-outline" section="details" rows={info.details} open={expanded.includes('details')} onToggle={()=>toggle('details')}/>}
    {info.nutrition.length > 0 && <InformationSection title="Ingredientes e nutrição" icon="leaf-outline" section="nutrition" rows={info.nutrition} open={expanded.includes('nutrition')} onToggle={()=>toggle('nutrition')}/>}
    {info.documents.length > 0 && <InformationSection title="Documentação" icon="document-text-outline" section="documents" rows={info.documents} open={expanded.includes('documents')} onToggle={()=>toggle('documents')}/>}
    {info.logistics.length > 0 && <InformationSection title="Informação logística" icon="cube-outline" section="logistics" rows={info.logistics} open={expanded.includes('logistics')} onToggle={()=>toggle('logistics')}/>}
  </View>;
}

function InformationSection({ title, icon, section, rows, open, onToggle }: { title: string; icon: keyof typeof Ionicons.glyphMap; section: string; rows: InfoRow[]; open:boolean; onToggle:()=>void }) {
  const reduced = useReducedMotion();
  const brand = useBrand();
  return <View style={styles.section}>
    <Pressable accessibilityRole="button" accessibilityState={{expanded:open}} style={styles.toggle} onPress={() => {
      if (Platform.OS !== 'web' && !reduced) LayoutAnimation.configureNext({duration:220,update:{type:'easeInEaseOut'}});
      onToggle();
    }}>
      <View style={styles.icon}><Ionicons name={icon} size={19} color={brand.primary}/></View>
      <Text style={[styles.sectionTitle,{color:brand.primary}]}>{title}</Text>
      <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={17} color={brand.primary}/>
    </Pressable>
    <View nativeID={`salas-product-info-${section}-${open ? 'open' : 'closed'}`} accessibilityElementsHidden={!open} importantForAccessibility={open ? 'auto' : 'no-hide-descendants'} style={Platform.OS !== 'web' && !open ? {display:'none'} : undefined}>
      <View style={styles.clip}><View style={styles.rows}>{rows.map(item => <View key={item.key} style={styles.row}>
        <Text style={styles.rowLabel}>{labels[item.key]}</Text>{item.href ? <Pressable disabled={!open} accessibilityRole="link" accessibilityLabel="Ver ficha técnica" style={styles.documentLink} onPress={()=>{void Linking.openURL(item.href!);}}><Text style={{color:brand.primary}}>Ver ficha técnica ↗</Text></Pressable> : <Text selectable style={[styles.rowValue,{color:brand.primary}]}>{(item.key === 'packaging' || item.key === 'storage') ? values[item.value] || item.value : item.value}</Text>}
      </View>)}</View></View>
    </View>
  </View>;
}
const styles=StyleSheet.create({
  root:{gap:12},quick:{flexDirection:'row',flexWrap:'wrap',gap:8},
  attribute:{flexBasis:'46%',flexGrow:1,flexDirection:'row',alignItems:'center',gap:8,padding:12,borderRadius:12,backgroundColor:colors.canvas},
  copy:{flex:1,minWidth:0,gap:3},label:{fontSize:10,lineHeight:15,color:colors.muted},value:{fontSize:12,lineHeight:18,fontWeight:'700'},
  section:{borderTopWidth:1,borderTopColor:colors.line},toggle:{minHeight:64,flexDirection:'row',alignItems:'center',gap:10},
  icon:{width:34,height:34,borderRadius:11,backgroundColor:colors.canvas,alignItems:'center',justifyContent:'center'},
  sectionTitle:{flex:1,fontSize:13,lineHeight:19,fontWeight:'700'},clip:{minHeight:0,overflow:'hidden'},rows:{padding:12,gap:12,borderRadius:12,backgroundColor:colors.canvas},
  documentLink:{minHeight:44,justifyContent:'center'},
  row:{flexDirection:'row',alignItems:'flex-start',gap:12},rowLabel:{flex:1,fontSize:11,lineHeight:18,color:colors.muted},rowValue:{flex:1,fontSize:12,lineHeight:18,fontWeight:'600',textAlign:'right'},
});
