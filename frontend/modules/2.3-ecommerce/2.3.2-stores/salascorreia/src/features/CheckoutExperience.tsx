import { useSalasDesktop } from '../useSalasDesktop';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useFocusEffect, usePreventRemove, useRouter, useLocalSearchParams } from 'expo-router';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { createPayPalOrder, createStripeCheckoutSession, loadAddresses, loadCatalog, loadDeliveryMethods, loadDeliveryQuote, loadPaymentMethods, submitCheckout } from '../api';
import { startLogin } from '../auth';
import { AppLoading } from '../components/AppLoading';
import { AddressManager } from '../components/AddressManager';
import { CheckoutSignIn } from '../components/CheckoutSignIn';
import { manualMethod, manualReferenceValid, manualFieldsValid } from '../vendor/commerce/manual-payments.mjs';
import { isGenericBankTransfer } from '../vendor/commerce/bank-transfer.mjs';
import { BankTransferInstructions } from '../components/BankTransferInstructions';
import { CustomPaymentStep } from '../components/CustomPaymentStep';
import { PaymentDetailsStep } from '../components/PaymentDetailsStep';
import { PaymentMethods, paymentLabel, paymentMethodConfigured } from '../components/PaymentMethods';
import { storeCopy as t } from '../storefront-copy';
import { OrderSuccess } from '../components/OrderSuccess';
import { Screen, useAssistantControls } from '../components/Screen';
import { cleanPayer, needsPayer, needsReference, payerError } from '../payer.mjs';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';
import {cartLineKey,cartLinePrice,cartLineAvailability,type CustomerAddress,type CustomerPaymentMethod,type DeliveryMethod,type PayerDetails,type PaymentMethod} from '../types';
import { useBrand } from '../brand';
import { isDeliveryQuoteCurrent } from '../checkout-confirmation.mjs';
import {addressOptionTitle} from '../checkoutDelivery.mjs';
import { readCheckoutDraft, writeCheckoutDraft, clearCheckoutDraft } from '../checkout-draft.mjs';
import { storefrontScope, storefrontConfig } from '../config';
import { formatStoreMoney, storeCurrency } from '../money';

type ResourceStatus='idle'|'loading'|'ready'|'error';
const hideOfflinePayments=storefrontConfig.tenant==='9095f990-c1f7-4ccb-953d-f84083331bd6';
const EMPTY_PAYER:PayerDetails={bankCode:'',document:'',phone:'',holder:''};
const savedPayer=(saved:CustomerPaymentMethod[],method:PaymentMethod):PayerDetails=>{const match=saved.find(item=>item.method===method);return match?{bankCode:match.bankCode,document:match.document,phone:match.phone||'',holder:match.holder||''}:EMPTY_PAYER;};
export function CheckoutExperience(){
  const desktop = useSalasDesktop();
  const router=useRouter(),{cart,catalog,authenticated,sessionLoading,clearCart,selectedNode}=useStore();
  const [restoredChoices] = useState(() => readCheckoutDraft(typeof sessionStorage === 'undefined' ? null : sessionStorage, storefrontScope(), selectedNode));
  const { setCheckoutBusy } = useAssistantControls();
  const submitLock = useRef(false);
  const providerRedirect = useRef(false);
  const {paso}=useLocalSearchParams<{paso?:string}>();
  const [locationMode,setLocationMode]=useState<'manual'|'current'|null>(null);
  const [manualValues,setManualValues]=useState<Record<string,string>>({});
  const currency=storeCurrency(catalog);
  const brand=useBrand();
  const[addresses,setAddresses]=useState<CustomerAddress[]>([]),[selected,setSelected]=useState<CustomerAddress|null>(null),[deliverySelected,setDeliverySelected]=useState(false);
  const[deliveryMethods,setDeliveryMethods]=useState<DeliveryMethod[]>([]),[selectedDelivery,setSelectedDelivery]=useState<DeliveryMethod|null>(null);
  const[method,setMethod]=useState<PaymentMethod>((restoredChoices?.payment || 'cash') as PaymentMethod),[paymentChosen,setPaymentChosen]=useState(Boolean(restoredChoices?.payment)),[reference,setReference]=useState(''),[error,setError]=useState(''),[submitting,setSubmitting]=useState(false),[receipt,setReceipt]=useState<{ id: string; number: string; total: number; currency: string; payment?:Record<string,unknown> } | null>(null);
  const[payer,setPayer]=useState<PayerDetails>(EMPTY_PAYER),[savedMethods,setSavedMethods]=useState<CustomerPaymentMethod[]>([]),[quotedFee,setQuotedFee]=useState<number|null>(null),[quoteStatus,setQuoteStatus]=useState<ResourceStatus>('idle'),[quoteError,setQuoteError]=useState('');
  const lastPrivateLoadKey=useRef(''),lastDeliveryLoadKey=useRef('');
  const [quoteAttempt, setQuoteAttempt] = useState(0);
  const [quoteFor, setQuoteFor] = useState('');
  const quoteFingerprint = JSON.stringify([selectedNode, selectedDelivery, selected, cart.map(line => [cartLineKey(line), line.quantity, cartLinePrice(line)])]);
  const[addressStatus,setAddressStatus]=useState<ResourceStatus>('idle'),[deliveryStatus,setDeliveryStatus]=useState<ResourceStatus>('idle'),[paymentStatus,setPaymentStatus]=useState<ResourceStatus>('idle');
  const subtotal = cart.reduce((sum, line) => sum + cartLinePrice(line) * line.quantity, 0);
  const deliveryFee = selectedDelivery ? quotedFee : null;
  const total = subtotal + (deliveryFee ?? 0);
  const refreshAddresses=useCallback(async()=>{if(!authenticated)return;setAddressStatus('loading');try{const items=await loadAddresses();setAddresses(items);setSelected(current=>items.find(item=>item.id===current?.id)||items.find(item=>item.default)||items[0]||null);setAddressStatus('ready');}catch{setAddressStatus('error');}},[authenticated]);
  const refreshPaymentMethods=useCallback(async()=>{if(!authenticated)return;setPaymentStatus('loading');try{setSavedMethods(await loadPaymentMethods());setPaymentStatus('ready');}catch{setPaymentStatus('error');}},[authenticated]);
  const refreshDeliveryMethods=useCallback(async()=>{if(!selectedNode)return;setDeliveryStatus('loading');try{const items=await loadDeliveryMethods(selectedNode);setDeliveryMethods(items);const requested=selectedDelivery?.id || (restoredChoices?.node===selectedNode ? restoredChoices.delivery : '');const restored=items.find(item=>item.id===requested)||null;setSelectedDelivery(restored);setDeliverySelected(Boolean(restored));setDeliveryStatus('ready');}catch{setDeliveryStatus('error');}},[selectedNode,selectedDelivery,restoredChoices]);
  useFocusEffect(useCallback(()=>{if(selectedNode&&lastDeliveryLoadKey.current!==selectedNode){lastDeliveryLoadKey.current=selectedNode;void refreshDeliveryMethods();}const privateKey=authenticated?'authenticated':'anonymous';if(lastPrivateLoadKey.current!==privateKey){lastPrivateLoadKey.current=privateKey;void refreshAddresses();void refreshPaymentMethods();}},[authenticated,selectedNode,refreshAddresses,refreshDeliveryMethods,refreshPaymentMethods]));
  useEffect(() => {
    let active = true;
    const validAddress = selectedDelivery?.type === 'PICKUP' ||
      (Boolean(selected?.address?.trim()) && Number.isFinite(selected?.latitude) && Number.isFinite(selected?.longitude));
    void Promise.resolve().then(async () => {
      if (!active) return;
      setQuotedFee(null);
      setQuoteError('');
      if (!authenticated || !selectedNode || !selectedDelivery || !validAddress) {
        setQuoteStatus('idle');
        return;
      }
      if(selectedDelivery.type!=='PICKUP' && !['resumen','pago','datos-pago','referencia-pago'].includes(paso || '')){setQuoteStatus('idle');return;}
      setQuoteStatus('loading');
      try {
        const quote = await loadDeliveryQuote(selectedNode, selectedDelivery, subtotal, selected);
        if (!active) return;
        if (!quote.eligible) throw new Error('outside_coverage');
        if (quote.fee === null || quote.fee === undefined) throw new Error('invalid_delivery_fee');
        const fee = Number(quote.fee);
        if (!Number.isFinite(fee) || fee < 0) throw new Error('invalid_delivery_fee');
        setQuotedFee(fee);
        setQuoteFor(quoteFingerprint);
        setQuoteStatus('ready');
      } catch (reason) {
        if (!active) return;
        const message = reason instanceof Error ? reason.message : '';
        setQuoteError(message === 'outside_coverage'
          ? t("storefront.0f5b682856d84578172c")
          : message.includes('Geocoded delivery locations')
            ? t("storefront.0d77be5e1bfb2fb59cb8")
            : t("storefront.1f538921c60dc6e2fc80"));
        setQuoteStatus('error');
      }
    });
    return () => { active = false; };
  }, [authenticated, selectedNode, selectedDelivery, selected, subtotal, quoteAttempt, quoteFingerprint, paso]);

  const loginForCheckout=()=>{
    writeCheckoutDraft(typeof sessionStorage==='undefined' ? null : sessionStorage,storefrontScope(),{
      node:selectedNode,delivery:deliverySelected ? selectedDelivery?.id : '',payment:paymentChosen ? method : '',
    });
    return startLogin(undefined,'/checkout');
  };
  useEffect(()=>{
    if(!cart.length)clearCheckoutDraft(typeof sessionStorage==='undefined' ? null : sessionStorage,storefrontScope());
  },[cart.length]);
  const chooseMethod=(value:PaymentMethod)=>{if(hideOfflinePayments && (value==='cash'||value==='pos'))return;if(!paymentChosen||value!==method){setReference('');setManualValues({});setPayer(savedPayer(savedMethods,value));}setMethod(value);setPaymentChosen(true);setError('');if(value==='mobile'||value==='transfer')router.setParams({paso:'datos-pago'});};
  const quoteReady = isDeliveryQuoteCurrent(quoteStatus, quoteFor, quoteFingerprint, quotedFee);
  const validAddress = selectedDelivery?.type === 'PICKUP' || Boolean(selected?.address?.trim() && Number.isFinite(selected.latitude) && Number.isFinite(selected.longitude));
  const deliverySelectionReady=Boolean(authenticated && selectedNode && deliverySelected && selectedDelivery && deliveryStatus==='ready' && validAddress);
  const genericTransfer = method==='transfer'&&isGenericBankTransfer(catalog?.store.configuration);
  const requiresPayer=needsPayer(method)&&!genericTransfer,requiresReference=needsReference(method)&&!genericTransfer;
  const custom = manualMethod(catalog?.store.configuration,method);
  const referenceError = method.startsWith('custom:')
    ? (!manualReferenceValid(custom,reference.trim()) || !manualFieldsValid(custom,manualValues) ? t('storefront.07e8d062bb31912da21e') : '')
    : requiresReference && !/^[0-9]{4,40}$/.test(reference.trim()) ? t("storefront.0b3f28142d1cc4e18061") : '';
  const paymentError=referenceError;
  const paymentReady = paymentChosen && paymentMethodConfigured(method,catalog?.store.configuration) && !paymentError;
  const showPayment = (desktop || paso==='pago'||paso==='datos-pago'||paso==='referencia-pago') && deliverySelected;
  const showPaymentDetails=showPayment && paso==='datos-pago' && paymentChosen && (method==='mobile'||method==='transfer');
  const showPaymentReference=showPayment && paso==='referencia-pago' && paymentChosen && (method==='mobile'||method==='transfer');
  const showSummary=paso==='resumen' && deliverySelected;
  const goToSummary=()=>{if(deliverySelectionReady){setError('');router.setParams({paso:'resumen'});}};
  const savedDeliveryAddress=(address:CustomerAddress)=>{
    setSelected(address);setAddresses(items=>[address,...items.filter(item=>item.id!==address.id)]);setAddressStatus('ready');
    setQuotedFee(null);setQuoteStatus('idle');setQuoteError('');setError('');setLocationMode(null);router.setParams({paso:'resumen'});
  };
  const goToPayment = () => { if(deliverySelectionReady){setError('');router.setParams({paso:'pago'});} };
  const goToDelivery = () => {setError('');router.setParams({paso:'entrega'});};
  const disableRemovalPrevention = usePreventRemove(submitting);

  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (!submitLock.current || providerRedirect.current) return;
      event.preventDefault();
      event.returnValue = '';
    };
    const restore = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      providerRedirect.current = false; submitLock.current = false;
      setSubmitting(false); setCheckoutBusy(false);
    };
    window.addEventListener('pageshow', restore);
    window.addEventListener('beforeunload', beforeUnload);
    return () => { window.removeEventListener('beforeunload', beforeUnload); window.removeEventListener('pageshow', restore); };
  }, [setCheckoutBusy]);
  useEffect(() => () => setCheckoutBusy(false), [setCheckoutBusy]);

  const confirm = async () => {
    if (submitLock.current) return;
    if (!authenticated) return loginForCheckout();
    if (!deliverySelectionReady) {
      router.setParams({paso:'entrega'});
      return setError(t("storefront.669f88ef254e63104c28"));
    }
    if(!quoteReady)return setError(t('Aguarda o cálculo do total da entrega.','Espera a que termine el cálculo del total de entrega.'));
    if (!paymentReady) {  return setError(paymentError || t("storefront.06e97af3a46a2e654912")); }
    submitLock.current = true;
    providerRedirect.current = false;
    setCheckoutBusy(true);
    setSubmitting(true); setError('');
    try {
      const current = await loadCatalog(selectedNode);
      const invalid = cart.find(line => !Number.isInteger(line.quantity) || line.quantity < 1 || cartLineAvailability(current, line) < line.quantity);
      if (invalid) return setError(t("storefront.d76b56d2039f63589e60"));
      const order = await submitCheckout(cart, selected, method, reference.trim(), (requiresPayer&&!payerError(method,cleanPayer(method,payer)))?cleanPayer(method,payer):undefined, selectedNode, selectedDelivery, manualValues);
      if (!order || typeof order.id !== 'string' || !order.id.trim() || typeof order.number !== 'string' || !order.number.trim() || !Number.isFinite(order.total) || !/^[A-Z]{3}$/.test(order.currency)) throw new Error('invalid_order_response');
      if (method === 'paypal' || method === 'stripe') {
        const url = method === 'paypal' ? await createPayPalOrder(order.id) : await createStripeCheckoutSession(order.id);
        // Preserve the checkout idempotency key until the existing provider-return flow resolves it.
        providerRedirect.current = true;
        disableRemovalPrevention();
        window.location.assign(url);
        return;
      }
      clearCheckoutDraft(typeof sessionStorage==='undefined' ? null : sessionStorage,storefrontScope());
      setReceipt(order); clearCart();
    } catch (reason) {
      const status = typeof reason === 'object' && reason && 'status' in reason ? Number(reason.status) : 0;
      const code = typeof reason === 'object' && reason && 'code' in reason ? String(reason.code) : '';
      const detail=reason instanceof Error?reason.message:'';
      setError(code === 'duplicate_payment_reference'
        ? t("storefront.9f4b53238a2892fd968a")
        : code === 'exchange_rate_unavailable' ? t('A loja não tem uma taxa de câmbio publicada válida.', 'La tienda no tiene una tasa de cambio publicada vigente.')
        : code === 'delivery_method_unavailable' && /Insufficient inventory/i.test(detail) ? t('Não há stock suficiente para concluir a compra.', 'No hay existencias suficientes para completar la compra.')
        : code === 'delivery_method_unavailable' && /outside coverage/i.test(detail) ? t('A entrega ultrapassa o limite de cobertura configurado no servidor.', 'La entrega supera el límite de cobertura configurado en el servidor.')
        : code === 'delivery_method_unavailable' && /currency|exchange rate/i.test(detail) ? t('A moeda ou taxa de câmbio da entrega não é compatível com o pedido.', 'La moneda o tasa de cambio de la entrega no es compatible con el pedido.')
        : code === 'delivery_method_unavailable' && /pricing rule/i.test(detail) ? t('A tarifa de entrega publicada tem uma configuração inválida.', 'La tarifa de entrega publicada tiene una configuración inválida.')
        : code === 'delivery_method_unavailable' && /method unavailable|method is not available/i.test(detail) ? t('O método de entrega não está habilitado para este nodo.', 'El método de entrega no está habilitado para este nodo.')
        : code === 'delivery_method_unavailable' ? t('O servidor rejeitou uma condição do pedido. Não foi confirmado.', 'El servidor rechazó una condición del pedido. No quedó confirmado.')
        : code === 'stale_version' ? t('Os dados do pedido mudaram. Atualiza e revê a compra.', 'Los datos del pedido cambiaron. Actualiza y revisa la compra.')
        : status === 409 ? t('O servidor rejeitou o pedido por um conflito. A compra não foi confirmada.', 'El servidor rechazó el pedido por un conflicto. La compra no fue confirmada.')
        : t("storefront.fcff531d5a6e5c495065"));
    } finally {
      if (!providerRedirect.current) {
        submitLock.current = false; setSubmitting(false); setCheckoutBusy(false);
      }
    }
  };

  const deliveryContent = <>
<DeliveryStep authenticated={authenticated} addressStatus={addressStatus} deliveryStatus={deliveryStatus} addresses={addresses} methods={deliveryMethods} selectedAddress={selected} selectedMethod={selectedDelivery} deliverySelected={deliverySelected} onAddress={value=>{setSelected(value);setQuotedFee(null);setQuoteError('');setQuoteStatus('idle');}} onMethod={value=>{setDeliverySelected(Boolean(value));setSelectedDelivery(value);if(value && value.type!=='PICKUP')setSelected(null);setQuotedFee(null);setQuoteError('');setQuoteStatus('idle');}} onManage={(mode)=>setLocationMode(mode || 'manual')} onRetryAddresses={()=>void refreshAddresses()} onRetryMethods={()=>{lastDeliveryLoadKey.current='';void refreshDeliveryMethods();}}/>
    {deliverySelected && <View accessibilityLiveRegion="polite">
      {quoteStatus === 'loading' && <ResourceNotice icon="time-outline" text={t("storefront.daf7b2be59e8165323f8")}/>}
      {quoteStatus === 'ready' && quotedFee !== null && <ResourceNotice icon="checkmark-circle-outline" text={quotedFee === 0 ? t("storefront.d54314e2df1020a3ba71") : t("storefront.6853637334be97330b35") + formatStoreMoney(quotedFee, currency)}/>}
      {quoteStatus === 'error' && <ResourceError text={quoteError} onRetry={() => { setError(''); setQuoteStatus('loading'); setQuoteAttempt(value => value + 1); }}/>}
    </View>}
  </>;
  const paymentContent = <>
    {paymentStatus==='loading' && <ResourceNotice icon="time-outline" text={t("storefront.7a271226b876e76361ae")}/>}
    {paymentStatus==='error' && <ResourceError text={t("storefront.5d675a1e948eab510b38")} onRetry={()=>void refreshPaymentMethods()}/>}
    {!showPaymentDetails && !showPaymentReference && <PaymentMethods configuration={catalog?.store.configuration} method={paymentChosen?method:undefined} onMethod={chooseMethod} excludedMethods={hideOfflinePayments?['cash','pos']:[]}/>}
    {showPaymentDetails && !quoteReady && quoteStatus!=='error' && <ResourceNotice icon="time-outline" text={t('A calcular o total…','Calculando el importe total…')}/>}
    {showPaymentDetails && quoteStatus==='error' && <ResourceError text={quoteError} onRetry={()=>setQuoteAttempt(value=>value+1)}/>}
    {showPaymentDetails && quoteReady && (genericTransfer ? <BankTransferInstructions recipient={catalog?.store.configuration?.paymentDetails?.bankTransfer}/> : <PaymentDetailsStep configuration={catalog?.store.configuration} method={method} phase="instructions" reference={reference} payer={payer} total={total} onReference={setReference} onPayer={setPayer}/>)}
    {showPaymentReference && <PaymentDetailsStep configuration={catalog?.store.configuration} method={method} phase="report" reference={reference} payer={payer} total={total} onReference={value=>{setReference(value);setError('');}} onPayer={setPayer} showValidation={false} referenceOnly referenceText={genericTransfer}/>}
    {paymentChosen && requiresReference && !needsPayer(method) && <CustomPaymentStep method={custom} reference={reference} onReference={setReference} values={manualValues} onValue={(id,value)=>setManualValues(current=>({...current,[id]:value}))}/>}
  </>;
  const purchaseActions = (
    <View nativeID="salas-checkout-total" style={styles.fastTotal}>
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      {!authenticated ? <ContinueButton label={t('Continuar','Continuar')} disabled={!deliverySelected || deliveryStatus!=='ready'} onPress={()=>router.setParams({paso:'acceso'})} /> :
        !showPayment ? <ContinueButton label={showSummary ? t('Continuar para pagamento','Continuar al pago') : t('Rever a compra','Revisar compra')} disabled={submitting || !deliverySelectionReady} onPress={showSummary ? goToPayment : goToSummary} /> :
        showPaymentDetails ? <ContinueButton label={t('Já paguei','Ya pagué')} disabled={submitting || !quoteReady} onPress={()=>{setError('');router.setParams({paso:'referencia-pago'});}} /> : !showPaymentReference && (!paymentChosen || method==='mobile' || method==='transfer') ? null : <Pressable accessibilityRole="button" accessibilityState={{ disabled: submitting || !deliverySelectionReady, busy: submitting }}
          disabled={submitting || !deliverySelectionReady} style={[styles.primary, { backgroundColor: brand.primary }, (submitting || !deliverySelectionReady) && styles.disabled]}
          onPress={() => void confirm()}><Ionicons name="lock-closed-outline" size={18} color={brand.onPrimary} />
          <Text style={[styles.primaryText, { color: brand.onPrimary }]}>{submitting ? t('A preparar o pedido…', 'Preparando el pedido…') : method === 'stripe' || method === 'paypal' ? t('Confirmar e continuar para pagamento', 'Confirmar y continuar al pago') : genericTransfer && reference.trim() ? t('storefront.report.confirmWithReference') : t('storefront.report.confirmOrder')}</Text></Pressable>}
    </View>
  );
  if (receipt) return <Screen background={colors.canvas}><OrderSuccess {...receipt} paid={false} payment={method === 'cash' && selectedDelivery?.type === 'PICKUP' ? t("storefront.874e4acb1c42fa46005f") : paymentLabel(method, catalog?.store.configuration)} verification={requiresReference} awaitingTransfer={genericTransfer && !reference.trim()} />{receipt.payment?.format==='bank-transfer-v2'?<BankTransferInstructions recipient={receipt.payment.recipient} orderNumber={receipt.number} confirmation/>:null}</Screen>;
  if(!cart.length)return <Screen><View style={styles.success}><Ionicons name="cart-outline" size={52} color={brand.primary}/><Text style={styles.successTitle}>{t("storefront.1980ec19c5cfd4e54469")}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={()=>router.replace('/catalog')}><Text style={styles.primaryText}>{t("storefront.d65978ca1faaf81196fb")}</Text></Pressable></View></Screen>;
  if(sessionLoading)return <Screen><AppLoading title={t('A verificar o acesso…','Verificando acceso…')} detail={t('A recuperar a sessão.','Recuperando tu sesión.')}/></Screen>;
  if(!authenticated)return <Screen><CheckoutSignIn onBack={()=>router.replace('/cart')}/></Screen>;
  if(locationMode)return <Screen><AddressManager embedded initialMode={locationMode} onSaved={savedDeliveryAddress} onBack={()=>{setLocationMode(null);void refreshAddresses();}}/></Screen>;
  if (desktop) return <Screen background={colors.canvas}>
    <View nativeID="salas-smart-checkout" style={styles.desktopPage}>
      <Text accessibilityRole="header" style={[styles.fastTitle, {color:brand.primary}]}>{t('storefront.checkout.desktopTitle')}</Text>
      <Text style={styles.choiceHint}>{t('storefront.checkout.desktopHint')}</Text>
      <View nativeID="salas-smart-checkout-columns" style={styles.desktopColumns}>
        <View style={styles.desktopMain} pointerEvents={submitting ? 'none' : 'auto'}>
          <View style={styles.deliveryPanel}><Text accessibilityRole="header" style={[styles.sectionTitle,{color:brand.primary}]}>{t('storefront.checkout.deliveryTitle')}</Text>{deliveryContent}</View>
          <View style={styles.deliveryPanel}><Text accessibilityRole="header" style={[styles.sectionTitle,{color:brand.primary}]}>{t('storefront.checkout.paymentTitle')}</Text>
            {deliverySelectionReady ? <>
              {(showPaymentDetails || showPaymentReference) && <Pressable disabled={submitting} accessibilityRole="button" style={styles.retryButton} onPress={()=>{setError('');router.setParams({paso:'pago'});}}><Text style={{color:brand.primary}}>{t('storefront.checkout.changePayment')}</Text></Pressable>}
              {paymentContent}
            </> : <Text style={styles.choiceHint}>{t('storefront.checkout.chooseDeliveryFirst')}</Text>}
          </View>
        </View>
        <View nativeID="salas-smart-checkout-summary" style={styles.desktopAside}>
          <Summary cart={cart} subtotal={subtotal} deliveryFee={quoteReady ? deliveryFee : null} currency={currency} />
          {purchaseActions}
        </View>
      </View>
    </View>
  </Screen>;
  return <Screen><View nativeID="salas-checkout-page" style={styles.fastPage}>
    <Text accessibilityRole="header" style={[styles.fastTitle, { color: brand.primaryDark }]}>{showSummary ? t('Resumo da compra','Resumen de tu compra') : showPaymentReference ? t('Referência do pagamento','Referencia del pago') : showPaymentDetails ? paymentLabel(method,catalog?.store.configuration) : showPayment ? t('Pagamento','Pago') : t('Entrega','Entrega')}</Text>
    <Text style={styles.hint}>{showSummary ? t('Confirma os produtos e a entrega.','Revisa tus productos y la dirección de entrega.') : showPayment ? t('Pagamento','Pago') : t('Entrega','Entrega')}</Text>
    {(showPayment || showSummary) && <Pressable accessibilityRole="button" disabled={submitting} style={styles.backButton} onPress={showPaymentReference ? ()=>{setError('');router.setParams({paso:'datos-pago'});} : showPaymentDetails ? ()=>{setError('');router.setParams({paso:'pago'});} : goToDelivery}><Ionicons name="arrow-back" size={18} color={brand.primaryDark}/><Text style={styles.backText}>{showPaymentReference ? t('Voltar aos dados para pagar','Volver a los datos para pagar') : showPaymentDetails ? t('Alterar o método de pagamento','Cambiar método de pago') : t('Voltar à entrega','Volver a entrega')}</Text></Pressable>}
    <View nativeID="salas-checkout-sections" pointerEvents={submitting ? 'none' : 'auto'} style={styles.fastSections}>
      {!showPayment && !showSummary && <View style={styles.deliveryPanel}>{deliveryContent}</View>}
      {showSummary && <>
        <Summary cart={cart} subtotal={subtotal} deliveryFee={quoteReady ? deliveryFee : null} currency={currency} />
        <View style={styles.deliveryPanel}><Text style={styles.sectionTitle}>{selectedDelivery?.name || 'Entrega'}</Text>
          <Text style={styles.addressText}>{selectedDelivery?.type==='PICKUP' ? catalog?.store.nodes.find(node=>node.id===selectedNode)?.name : [selected?.address,selected?.zone,selected?.unit,selected?.reference].filter(Boolean).join(', ')}</Text>
        </View>
      </>}
      {showPayment && <View style={styles.deliveryPanel}>{paymentContent}</View>}
    </View>
    {purchaseActions}
  </View></Screen>;
}

function ContinueButton({label,onPress,disabled=false}:{label:string;onPress:()=>void;disabled?:boolean}){const brand=useBrand();return <Pressable accessibilityRole="button" accessibilityState={{disabled}} disabled={disabled} style={[styles.primary,{backgroundColor:brand.primary},disabled&&styles.disabled]} onPress={onPress}><Text style={styles.primaryText}>{label}</Text><Ionicons name="arrow-forward" size={19} color={colors.surface}/></Pressable>;}
function DeliveryStep({authenticated,addressStatus,deliveryStatus,addresses,methods,selectedAddress,selectedMethod,deliverySelected,onAddress,onMethod,onManage,onRetryAddresses,onRetryMethods}:{authenticated:boolean;addressStatus:ResourceStatus;deliveryStatus:ResourceStatus;addresses:CustomerAddress[];methods:DeliveryMethod[];selectedAddress:CustomerAddress|null;selectedMethod:DeliveryMethod|null;deliverySelected:boolean;onAddress:(item:CustomerAddress)=>void;onMethod:(item:DeliveryMethod|null)=>void;onManage:(mode?:'manual'|'current')=>void;onRetryAddresses:()=>void;onRetryMethods:()=>void}){
  const brand=useBrand(),pickup=selectedMethod?.type==='PICKUP',selectedLabel=selectedMethod?.name||(pickup?t('Levantamento em loja', 'Retiro en tienda'):'Método de entrega'),selectedDescription=selectedMethod?.description||(pickup?t('Levanta a compra no estabelecimento selecionado.', 'Retira tu compra en el nodo seleccionado.'):t('Recebe a compra numa morada guardada.', 'Recibe tu compra en una dirección guardada.'));
  if(deliverySelected && selectedMethod && !pickup)return <>
    {([
      ['current','locate-outline',t('A tua localização atual','Tu ubicación actual')],
      ['manual','add-circle-outline',t('Adicionar morada','Agregar dirección')],
    ] as const).map(([mode,icon,label])=><Pressable key={mode} accessibilityRole="button" style={styles.addressCard} onPress={()=>onManage(mode)}>
      <Ionicons name={icon} size={23} color={brand.primary}/><Text style={[styles.addressTitle,styles.flex]}>{label}</Text><Ionicons name="chevron-forward" size={17} color={brand.primary}/>
    </Pressable>)}
    {addressStatus==='loading' && <ResourceNotice icon="time-outline" text={t('A carregar moradas…','Cargando tus direcciones…')}/>}
    {addressStatus==='error' && <ResourceError text={t('Não foi possível carregar as moradas.','No pudimos cargar tus direcciones.')} onRetry={onRetryAddresses}/>}
    {addresses.map(item=><Pressable key={item.id} accessibilityRole="radio" accessibilityState={{checked:selectedAddress?.id===item.id}} style={styles.addressCard} onPress={()=>onAddress(item)}><Ionicons name={selectedAddress?.id===item.id?'radio-button-on':'radio-button-off'} size={21} color={brand.primary}/><View style={styles.flex}><Text style={styles.addressTitle}>{addressOptionTitle(item)}</Text><Text style={styles.addressText}>{item.address}</Text></View></Pressable>)}
    <Pressable accessibilityRole="button" style={styles.backButton} onPress={()=>onMethod(null)}><Text style={styles.backText}>{t('Voltar','Volver')}</Text></Pressable>
  </>;
  return <>
    {deliveryStatus==='loading'?<ResourceNotice icon="time-outline" text={t('A carregar opções de entrega…', 'Cargando opciones de entrega…')}/>:deliveryStatus==='error'?<ResourceError text={t('Não foi possível carregar as opções de entrega.', 'No pudimos cargar las opciones de entrega.')} onRetry={onRetryMethods}/>:!deliverySelected?<>{methods.map(item=><Pressable key={item.id} accessibilityRole="radio" accessibilityState={{checked:false}} style={styles.addressCard} onPress={()=>onMethod(item)}><Ionicons name="radio-button-off" size={21} color={brand.primary}/><View style={styles.flex}><Text style={styles.addressTitle}>{item.name}</Text><Text style={styles.addressText}>{item.description||(item.type==='PICKUP'?t('Levanta a compra no estabelecimento selecionado.', 'Retira tu compra en el nodo seleccionado.'):t('Recebe a compra numa morada guardada.', 'Recibe tu compra en una dirección guardada.'))}</Text></View></Pressable>)}</>:<><View style={[styles.methodSummary,{borderColor:brand.primary,backgroundColor:brand.primarySoft}]}><Ionicons name={pickup?'storefront-outline':'bicycle-outline'} size={22} color={brand.primaryDark}/><View style={styles.flex}><Text style={styles.addressTitle}>{selectedLabel}</Text><Text style={styles.addressText}>{selectedDescription}</Text></View><Pressable onPress={()=>onMethod(null)} accessibilityRole="button"><Text style={[styles.changeText,{color:brand.primaryDark}]}>{t('Alterar', 'Cambiar método')}</Text></Pressable></View>
      {pickup?null:!authenticated?<ResourceNotice icon="lock-closed-outline" text={t('Inicia sessão para consultar as moradas e continuar a compra.', 'Inicia sesión para consultar tus direcciones y continuar la compra.')}/>:addressStatus==='loading'?<ResourceNotice icon="time-outline" text={t('A carregar moradas…', 'Cargando tus direcciones…')}/>:addressStatus==='error'?<ResourceError text={t('Não foi possível carregar as moradas. Tenta novamente.', 'No pudimos cargar tus direcciones. No asumiremos que tu lista está vacía.')} onRetry={onRetryAddresses}/>:<><View style={styles.addressSectionHeading}><View style={styles.flex}><Text style={styles.selectionLabel}>{t('MORADA DE ENTREGA', 'DIRECCIÓN DE ENTREGA')}</Text><Text style={styles.addressSectionHint}>{t('Seleciona onde queres receber o pedido.', 'Selecciona el lugar donde quieres recibir este pedido.')}</Text></View></View>{addresses.map(item=><Pressable key={item.id} accessibilityRole="radio" accessibilityState={{checked:selectedAddress?.id===item.id}} style={[styles.addressCard,selectedAddress?.id===item.id&&{borderColor:brand.primary,backgroundColor:brand.primarySoft}]} onPress={()=>onAddress(item)}><Ionicons name={selectedAddress?.id===item.id?'radio-button-on':'radio-button-off'} size={21} color={brand.primary}/><View style={styles.flex}><Text style={styles.addressTitle}>{addressOptionTitle(item)}</Text><Text style={styles.addressText}>{[item.address,item.unit,item.zone].filter(Boolean).join(', ')}</Text></View></Pressable>)}{!addresses.length?<Text style={styles.error}>{t('Ainda não tens uma morada com localização guardada.', 'Aún no tienes una dirección con ubicación guardada.')}</Text>:null}<Pressable style={styles.backButton} onPress={()=>onManage('manual')}><Ionicons name="location-outline" size={19} color={brand.primaryDark}/><Text style={styles.backText}>{addresses.length?t('Gerir moradas', 'Administrar direcciones'):t('Adicionar morada com localização', 'Agregar dirección con ubicación')}</Text></Pressable></>}</>}</>;
}
function ResourceNotice({icon,text}:{icon:keyof typeof Ionicons.glyphMap;text:string}){return <View style={styles.resourceNotice}><Ionicons name={icon} size={20} color={colors.muted}/><Text style={styles.resourceText}>{text}</Text></View>;}
function ResourceError({text,onRetry}:{text:string;onRetry:()=>void}){const brand=useBrand();return <View style={styles.resourceError}><Text style={styles.resourceErrorText}>{text}</Text><Pressable style={styles.retryButton} onPress={onRetry}><Ionicons name="refresh" size={17} color={brand.primaryDark}/><Text style={[styles.retryText,{color:brand.primaryDark}]}>{t("storefront.585d2dbecff9f65894f1")}</Text></Pressable></View>;}
function Summary({cart,subtotal,deliveryFee,currency,compact=false,initiallyOpen=false}:{cart:ReturnType<typeof useStore>['cart'];subtotal:number;deliveryFee:number|null;currency:string;compact?:boolean;initiallyOpen?:boolean}){const[open,setOpen]=useState(initiallyOpen);const brand=useBrand();const money=(value:number)=>formatStoreMoney(value,currency);const count=cart.reduce((sum,line)=>sum+line.quantity,0),detail=!compact||open;return <View style={[styles.summary,compact&&styles.summaryCompact]}>{compact?<Pressable style={styles.summaryTrigger} onPress={()=>setOpen(value=>!value)} accessibilityRole="button" accessibilityState={{expanded:open}}><View><Text style={styles.summaryCaption}>{count} {count===1?t("storefront.b8cbd641c066a47bb2b4"):t("storefront.1a2c8f9d32f426f7c224")}</Text><Text style={styles.summaryTitleCompact}>{t("storefront.43d97311c980e11531a8")}</Text></View><View style={styles.summaryTriggerTotal}><Text style={[styles.total,{color:brand.primaryDark}]}>{deliveryFee===null ? t('Entrega por calcular','Entrega por calcular') : money(subtotal+deliveryFee)}</Text><Ionicons name={open?'chevron-up':'chevron-down'} size={18} color={colors.muted}/></View></Pressable>:<Text style={styles.summaryTitle}>{t("storefront.43d97311c980e11531a8")}</Text>}{detail?<View style={compact&&styles.summaryDetail}>{cart.map(line=><View key={cartLineKey(line)} style={styles.row}><Text style={styles.item}>{line.quantity} × {line.product.name}{line.variant?` · ${line.variant.label || Object.values(line.variant.values||{}).join(' / ')}`:''}</Text><Text style={styles.itemPrice}>{money(cartLinePrice(line)*line.quantity)}</Text></View>)}<View style={styles.divider}/><View style={styles.row}><Text style={styles.item}>Subtotal</Text><Text style={styles.itemPrice}>{money(subtotal)}</Text></View><View style={styles.row}><Text style={styles.item}>Entrega</Text><Text style={styles.itemPrice}>{deliveryFee==null ? t("storefront.b484d28b39484d58a482") : money(deliveryFee)}</Text></View>{compact?null:<View style={styles.row}><Text style={styles.totalLabel}>Total</Text><Text style={[styles.total,{color:brand.primaryDark}]}>{deliveryFee===null ? t('Entrega por calcular','Entrega por calcular') : money(subtotal+deliveryFee)}</Text></View>}<Text style={styles.deliveryNote}>Los precios se validarán nuevamente al confirmar.</Text></View>:null}</View>;}

const styles=StyleSheet.create({
  desktopPage:{width:'100%',maxWidth:1120,alignSelf:'center',paddingTop:32,paddingBottom:48,gap:16},
  desktopColumns:{flexDirection:'row',alignItems:'flex-start',gap:28},
  desktopMain:{flex:1,minWidth:0,gap:20},
  desktopAside:{width:360,flexShrink:0,gap:16},

  deliveryPanel:{padding:14,borderWidth:1,borderColor:colors.line,borderRadius:18,backgroundColor:colors.surface,gap:12},
  fastPage: { paddingTop: 18, paddingBottom: 24, gap: 14 },
  fastTitle: { fontSize: 23, lineHeight: 29, fontWeight: '800' },
  fastSections: { gap: 12 },
  fastTotal: { gap: 12, padding: 16, borderRadius: 18, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.line },
page:{width:'100%',maxWidth:820,alignSelf:'center',paddingTop:34,paddingBottom:40,gap:spacing.md},eyebrow:{color:colors.primary,fontSize:11,fontWeight:'900',letterSpacing:1.2},pageTitle:{color:colors.ink,fontSize:32,fontWeight:'900'},steps:{flexDirection:'row',justifyContent:'space-between',paddingVertical:spacing.sm},stepWrap:{flex:1,alignItems:'center',gap:6},stepDot:{width:32,height:32,alignItems:'center',justifyContent:'center',borderRadius:16,backgroundColor:colors.line},stepActive:{backgroundColor:colors.primary},stepNumber:{color:colors.muted,fontWeight:'900'},stepNumberActive:{color:colors.surface},stepLabel:{color:colors.muted,fontSize:11},stepLabelActive:{color:colors.ink,fontWeight:'900'},layout:{flexDirection:'row',flexWrap:'wrap',alignItems:'flex-start',gap:spacing.lg},panel:{flex:2,minWidth:290,gap:spacing.md,padding:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},sectionTitle:{color:colors.ink,fontSize:19,fontWeight:'900'},selectionLabel:{marginTop:4,color:colors.muted,fontSize:10,fontWeight:'900',letterSpacing:.8},addressSectionHeading:{marginTop:8,paddingTop:spacing.md,borderTopWidth:1,borderTopColor:colors.line},addressSectionHint:{marginTop:4,color:colors.muted,fontSize:11,lineHeight:17},choiceHint:{color:colors.muted,fontSize:12},subsectionTitle:{marginTop:4,color:colors.ink,fontSize:14,fontWeight:'900'},methodSummary:{flexDirection:'row',alignItems:'flex-start',gap:10,padding:spacing.md,borderWidth:1,borderRadius:radii.md},changeText:{fontSize:12,fontWeight:'900'},hint:{marginTop:-8,color:colors.muted,fontSize:12,lineHeight:18},addressCard:{flexDirection:'row',alignItems:'flex-start',gap:10,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md},addressSelected:{borderColor:colors.primary,backgroundColor:colors.primarySoft},flex:{flex:1},addressTitle:{color:colors.ink,fontSize:13,fontWeight:'900'},addressLabel:{marginTop:4,color:colors.muted,fontSize:10,fontWeight:'700'},addressText:{marginTop:3,color:colors.muted,fontSize:11,lineHeight:17},freeLabel:{fontSize:11,fontWeight:'900'},resourceNotice:{minHeight:64,flexDirection:'row',alignItems:'center',gap:10,padding:spacing.md,borderRadius:radii.md,backgroundColor:colors.canvas},resourceText:{flex:1,color:colors.muted,fontSize:12,lineHeight:18},resourceError:{gap:spacing.sm,padding:spacing.md,borderWidth:1,borderColor:'#fecaca',borderRadius:radii.md,backgroundColor:'#fef2f2'},resourceErrorText:{color:colors.danger,fontSize:12,lineHeight:18,fontWeight:'700'},retryButton:{minHeight:42,alignSelf:'flex-start',flexDirection:'row',alignItems:'center',gap:6},retryText:{fontSize:12,fontWeight:'900'},fieldLabel:{marginTop:spacing.sm,color:colors.text,fontSize:12,fontWeight:'800'},addressInput:{minHeight:100,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.canvas,color:colors.ink,textAlignVertical:'top'},simpleInput:{minHeight:50,paddingHorizontal:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,color:colors.ink},actions:{flexDirection:'row',justifyContent:'flex-end',gap:spacing.sm},primary:{minHeight:52,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8,paddingHorizontal:spacing.lg,borderRadius:radii.md,backgroundColor:colors.primary},primaryText:{color:colors.surface,fontWeight:'900'},backButton:{minHeight:52,alignItems:'center',justifyContent:'center',paddingHorizontal:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.md},backText:{color:colors.ink,fontWeight:'800'},disabled:{opacity:.5},error:{color:colors.danger,fontWeight:'800'},summary:{flex:1,minWidth:270,padding:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},summaryCompact:{width:'100%',minWidth:0,flexGrow:0,padding:0,borderRadius:radii.md},summaryTrigger:{minHeight:68,flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:spacing.md,paddingHorizontal:spacing.md},summaryCaption:{color:colors.muted,fontSize:10},summaryTitleCompact:{marginTop:2,color:colors.ink,fontSize:15,fontWeight:'900'},summaryTriggerTotal:{flexDirection:'row',alignItems:'center',gap:8},summaryDetail:{paddingHorizontal:spacing.md,paddingBottom:spacing.md,borderTopWidth:1,borderTopColor:colors.line,paddingTop:spacing.md},summaryTitle:{marginBottom:spacing.lg,color:colors.ink,fontSize:20,fontWeight:'900'},row:{marginBottom:spacing.md,flexDirection:'row',justifyContent:'space-between',gap:spacing.md},item:{flex:1,color:colors.text,fontSize:12},itemPrice:{color:colors.ink,fontSize:12,fontWeight:'800'},divider:{height:1,marginBottom:spacing.md,backgroundColor:colors.line},totalLabel:{color:colors.ink,fontSize:16,fontWeight:'900'},total:{color:colors.primaryDark,fontSize:18,fontWeight:'900'},deliveryNote:{color:colors.muted,fontSize:10,lineHeight:16},reviewCard:{flexDirection:'row',alignItems:'flex-start',gap:10,padding:spacing.md,borderRadius:radii.md,backgroundColor:colors.primarySoft},reviewProducts:{gap:5,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md},success:{maxWidth:600,width:'100%',alignSelf:'center',alignItems:'center',marginTop:60,padding:48,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},successIcon:{width:82,height:82,alignItems:'center',justifyContent:'center',borderRadius:41,backgroundColor:colors.success},successTitle:{marginTop:spacing.lg,color:colors.ink,fontSize:28,fontWeight:'900',textAlign:'center'},successText:{marginTop:spacing.sm,color:colors.muted,textAlign:'center'},successPrimary:{marginTop:spacing.lg},order:{color:colors.primary,fontWeight:'900'},secondaryLink:{marginTop:spacing.lg,color:colors.primaryDark,fontWeight:'800'}});
