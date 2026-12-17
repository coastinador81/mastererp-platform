import { StyleSheet, Text, TextInput, View } from 'react-native';
import type { CustomPaymentMethod } from '../types';
import { storeCopy as t } from '../storefront-copy';
import { colors } from '../theme';

type Props = {method?:CustomPaymentMethod;reference:string;values:Record<string,string>;onReference:(value:string)=>void;onValue:(id:string,value:string)=>void};
export function CustomPaymentStep({method,reference,values,onReference,onValue}:Props){
  return <View style={styles.wrap}>
    <Text style={styles.title}>{method?.name}</Text><Text style={styles.hint}>{method?.instructions}</Text>
    <Text style={styles.hint}>{t('storefront.92cc3809a2292deee0d0')}</Text>
    <Text style={styles.label}>{t('storefront.920ccf4668b5baa0b03e')}</Text>
    <TextInput accessibilityLabel={t('storefront.920ccf4668b5baa0b03e')} value={reference} onChangeText={onReference} inputMode={method?.referenceFormat==='text'?'text':'numeric'} autoCapitalize="none" maxLength={40} style={styles.input}/>
    {(method?.fields||[]).map(field=><View key={field.id}><Text style={styles.label}>{field.label}{field.required?' *':''}</Text>
      <TextInput accessibilityLabel={field.label} value={values[field.id]||''} onChangeText={value=>onValue(field.id,value)} inputMode={field.type==='tel'?'tel':'text'} maxLength={120} placeholder={field.type==='tel'?'+351912345678':undefined} style={styles.input}/>
    </View>)}
  </View>;
}
const styles=StyleSheet.create({wrap:{gap:8},title:{fontSize:16,fontWeight:'700',color:colors.ink},hint:{fontSize:13,lineHeight:19,color:colors.muted},label:{fontSize:13,color:colors.ink,marginBottom:5},input:{minHeight:48,borderWidth:1,borderColor:colors.line,borderRadius:12,paddingHorizontal:12,color:colors.ink,backgroundColor:colors.surface}});
