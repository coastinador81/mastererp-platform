import {useState} from 'react';
import {Pressable,StyleSheet,Text,View} from 'react-native';
import type {InternationalBankTransfer} from '../types';
import {storeCopy as t} from '../storefront-copy';
import {copyText} from '../clipboard';
import {useBrand} from '../brand';
import {colors} from '../theme';

export function BankTransferInstructions({recipient,orderNumber,confirmation=false}:{recipient?:unknown;orderNumber?:string;confirmation?:boolean}) {
  const brand=useBrand(),[copied,setCopied]=useState(false),[copyError,setCopyError]=useState(false);
  if(!recipient||typeof recipient!=='object'||!('schemaVersion' in recipient)||recipient.schemaVersion!==2)return null;
  const data=recipient as InternationalBankTransfer;
  if(confirmation&&!data.showOnConfirmation)return null;
  return <View style={styles.card}>
    <Text style={styles.title}>{t('storefront.2a678b4268bd8209056c')}</Text><Text style={styles.help}>{t('storefront.3b3eca96d13bb537ba17')}</Text>
    <Text style={styles.label}>{t('storefront.c02d968746bc90125dbc')}</Text><Text selectable style={styles.value}>{data.accountHolder}</Text>
    <Text style={styles.label}>{t('storefront.114b4d276c734689b227')}</Text><Text selectable style={styles.value}>{data.accountDetails}</Text>
    {data.bankAddress?<><Text style={styles.label}>{t('storefront.7e8f6264b4ca2cff8229')}</Text><Text selectable style={styles.value}>{data.bankAddress}</Text></>:null}
    {orderNumber?<><Text style={styles.label}>{t('storefront.d4dd35528484051511d9')}</Text><Text selectable style={styles.value}>{orderNumber}</Text></>:null}
    {data.customerInformation?<Text style={styles.help}>{data.customerInformation}</Text>:null}
    <Pressable accessibilityRole="button" style={[styles.button,{borderColor:brand.primary}]} onPress={async()=>{try{await copyText([data.accountHolder,data.accountDetails,data.bankAddress,orderNumber].filter(Boolean).join('\n'));setCopied(true);setCopyError(false);}catch{setCopyError(true);}}}><Text style={{color:brand.primary}}>{copied?t('storefront.b954b8d1f9331a347e87'):t('storefront.47d0a2b1d3ba375b6617')}</Text></Pressable>
    {copyError?<Text accessibilityRole="alert">{t('storefront.d1573e076a6385a53d6e')}</Text>:null}
  </View>;
}
const styles=StyleSheet.create({card:{padding:16,gap:8,borderWidth:1,borderColor:colors.line,borderRadius:16,backgroundColor:colors.surface},title:{fontSize:17,fontWeight:'700',color:colors.ink},label:{fontSize:12,color:colors.muted,marginTop:6},value:{fontSize:14,lineHeight:21,color:colors.ink},help:{fontSize:13,lineHeight:20,color:colors.muted},button:{minHeight:44,alignItems:'center',justifyContent:'center',borderWidth:1,borderRadius:10}});
