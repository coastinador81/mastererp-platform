import Ionicons from '@expo/vector-icons/Ionicons';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useFocusEffect, usePreventRemove, useRouter } from 'expo-router';
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { createPayPalOrder, createStripeCheckoutSession, loadAddresses, loadCatalog, loadDeliveryMethods, loadDeliveryQuote, loadPaymentMethods, submitCheckout } from '../api';
import { startLogin } from '../auth';
import { PaymentDetailsStep } from '../components/PaymentDetailsStep';
import { PaymentMethods, paymentLabel } from '../components/PaymentMethods';
import { storeCopy as t } from '../storefront-copy';
import { FastCheckoutSection } from '../components/FastCheckoutSection';
import { Screen, useAssistantControls } from '../components/Screen';
import { cleanPayer, needsPayer, needsReference, payerError } from '../payer.mjs';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';
import {cartLineKey,cartLinePrice,cartLineAvailability,type CustomerAddress,type CustomerPaymentMethod,type DeliveryMethod,type PayerDetails,type PaymentMethod,type StoreConfiguration} from '../types';
import { useBrand } from '../brand';
import { isDeliveryQuoteCurrent } from '../checkout-confirmation.mjs';
import {addressOptionTitle} from '../checkoutDelivery.mjs';
import { formatStoreMoney, storeCurrency } from '../money';

type ResourceStatus='idle'|'loading'|'ready'|'error';
const EMPTY_PAYER:PayerDetails={bankCode:'',document:'',phone:'',holder:''};
const savedPayer=(saved:CustomerPaymentMethod[],method:PaymentMethod):PayerDetails=>{const match=saved.find(item=>item.method===method);return match?{bankCode:match.bankCode,document:match.document,phone:match.phone||'',holder:match.holder||''}:EMPTY_PAYER;};
export function CheckoutExperience(){
  const router=useRouter(),{cart,catalog,authenticated,clearCart,selectedNode}=useStore();
  const { setCheckoutBusy } = useAssistantControls();
  const submitLock = useRef(false);
  const providerRedirect = useRef(false);
  const [deliveryOpen, setDeliveryOpen] = useState(true);
  const [paymentOpen, setPaymentOpen] = useState(true);
  const currency=storeCurrency(catalog);
  const brand=useBrand();
  const[addresses,setAddresses]=useState<CustomerAddress[]>([]),[selected,setSelected]=useState<CustomerAddress|null>(null),[deliverySelected,setDeliverySelected]=useState(false);
  const[deliveryMethods,setDeliveryMethods]=useState<DeliveryMethod[]>([]),[selectedDelivery,setSelectedDelivery]=useState<DeliveryMethod|null>(null);
  const[method,setMethod]=useState<PaymentMethod>('cash'),[paymentChosen,setPaymentChosen]=useState(false),[reference,setReference]=useState(''),[error,setError]=useState(''),[submitting,setSubmitting]=useState(false),[orderNumber,setOrderNumber]=useState('');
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
  const refreshDeliveryMethods=useCallback(async()=>{if(!selectedNode)return;setDeliveryStatus('loading');try{const items=await loadDeliveryMethods(selectedNode);setDeliveryMethods(items);setSelectedDelivery(current=>items.find(item=>item.id===current?.id)||null);setDeliverySelected(false);setDeliveryStatus('ready');}catch{setDeliveryStatus('error');}},[selectedNode]);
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
          ? t('A morada está fora da cobertura. Escolhe outra morada ou opção de entrega.', 'La dirección está fuera de cobertura. Elige otra dirección u opción de entrega.')
          : message.includes('Geocoded delivery locations')
            ? t('Esta opção ainda não tem uma localização válida. Escolhe outra opção de entrega.', 'Este método todavía no tiene una ubicación operativa válida. Elige otra opción de entrega.')
            : t('Não foi possível calcular a tarifa. Tenta novamente ou altera a entrega.', 'No pudimos calcular la tarifa. Reintenta o cambia tu opción de entrega.'));
        setQuoteStatus('error');
      }
    });
    return () => { active = false; };
  }, [authenticated, selectedNode, selectedDelivery, selected, subtotal, quoteAttempt, quoteFingerprint]);

  const chooseMethod=(value:PaymentMethod)=>{setMethod(value);setPaymentChosen(true);setReference('');setPayer(savedPayer(savedMethods,value));setError('');};
  const quoteReady = isDeliveryQuoteCurrent(quoteStatus, quoteFor, quoteFingerprint, quotedFee);
  const validAddress = selectedDelivery?.type === 'PICKUP' || Boolean(selected?.address?.trim() && Number.isFinite(selected.latitude) && Number.isFinite(selected.longitude));
  const deliveryReady = Boolean(authenticated && selectedNode && deliverySelected && selectedDelivery && deliveryStatus === 'ready' && validAddress && quoteReady);
  const referenceError = needsReference(method) && !/^[0-9]{4,40}$/.test(reference.trim()) ? t('Indica uma referência de pagamento válida.', 'Indica una referencia de pago válida.') : '';
  const paymentError = referenceError || payerError(method, cleanPayer(method, payer));
  const paymentReady = paymentChosen && !paymentError;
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
    if (!authenticated) return startLogin();
    if (!deliveryReady) {
      setDeliveryOpen(true);
      return setError(t('Revê a entrega e aguarda uma cotação válida.', 'Revisa la entrega y espera una cotización válida.'));
    }
    if (!paymentReady) { setPaymentOpen(true); return setError(paymentError || t('Seleciona um método de pagamento.', 'Selecciona un método de pago.')); }
    submitLock.current = true;
    providerRedirect.current = false;
    setCheckoutBusy(true);
    setSubmitting(true); setError('');
    try {
      const current = await loadCatalog(selectedNode);
      const invalid = cart.find(line => !Number.isInteger(line.quantity) || line.quantity < 1 || cartLineAvailability(current, line) < line.quantity);
      if (invalid) return setError(t('A disponibilidade mudou. Revê os produtos no carrinho.', 'La disponibilidad cambió. Revisa los productos en el carrito.'));
      const order = await submitCheckout(cart, selected, method, reference.trim(), cleanPayer(method, payer), selectedNode, selectedDelivery);
      if (!order || typeof order.id !== 'string' || !order.id.trim() || typeof order.number !== 'string' || !order.number.trim()) throw new Error('invalid_order_response');
      if (method === 'paypal' || method === 'stripe') {
        const url = method === 'paypal' ? await createPayPalOrder(order.id) : await createStripeCheckoutSession(order.id);
        // Preserve the checkout idempotency key until the existing provider-return flow resolves it.
        providerRedirect.current = true;
        disableRemovalPrevention();
        window.location.assign(url);
        return;
      }
      clearCart(); setOrderNumber(order.number);
    } catch (reason) {
      const status = typeof reason === 'object' && reason && 'status' in reason ? Number(reason.status) : 0;
      const code = typeof reason === 'object' && reason && 'code' in reason ? String(reason.code) : '';
      setError(code === 'duplicate_payment_reference'
        ? t('Esta referência já foi utilizada. Verifica-a antes de tentar novamente.', 'Esta referencia ya fue utilizada. Verifícala antes de reintentar.')
        : status === 409 ? t('A entrega ou a disponibilidade mudou. Revê a compra.', 'La entrega o disponibilidad cambió. Revisa la compra.')
        : t('Não foi possível criar o pedido ou iniciar o pagamento. Tenta novamente.', 'No se pudo crear el pedido o iniciar el pago. Intenta nuevamente.'));
    } finally {
      if (!providerRedirect.current) {
        submitLock.current = false; setSubmitting(false); setCheckoutBusy(false);
      }
    }
  };

  const deliveryContent = <>
<DeliveryStep authenticated={authenticated} addressStatus={addressStatus} deliveryStatus={deliveryStatus} addresses={addresses} methods={deliveryMethods} selectedAddress={selected} selectedMethod={selectedDelivery} deliverySelected={deliverySelected} onAddress={value=>{setSelected(value);setQuotedFee(null);setQuoteError('');setQuoteStatus('idle');}} onMethod={value=>{setDeliverySelected(Boolean(value));setSelectedDelivery(value);setQuotedFee(null);setQuoteError('');setQuoteStatus('idle');}} onManage={()=>router.push('/addresses')} onRetryAddresses={()=>void refreshAddresses()} onRetryMethods={()=>{lastDeliveryLoadKey.current='';void refreshDeliveryMethods();}}/>
    {deliverySelected && <View accessibilityLiveRegion="polite">
      {quoteStatus === 'loading' && <ResourceNotice icon="time-outline" text={t('A calcular a tarifa…', 'Calculando la tarifa…')}/>}
      {quoteStatus === 'ready' && quotedFee !== null && <ResourceNotice icon="checkmark-circle-outline" text={quotedFee === 0 ? t('Tarifa calculada: sem custo.', 'Tarifa calculada: sin costo.') : t('Tarifa calculada: ', 'Tarifa calculada: ') + formatStoreMoney(quotedFee, currency)}/>}
      {quoteStatus === 'error' && <ResourceError text={quoteError} onRetry={() => { setError(''); setQuoteStatus('loading'); setQuoteAttempt(value => value + 1); }}/>}
    </View>}
  </>;
  const paymentContent = <>
    {paymentStatus === 'loading' && <ResourceNotice icon="time-outline" text={t('A carregar métodos guardados…', 'Cargando métodos guardados…')} />}
    {paymentStatus === 'error' && <ResourceError text={t('Não foi possível carregar os métodos guardados. Podes escolher um método e preencher os dados.', 'No se pudieron cargar los métodos guardados. Puedes elegir un método e ingresar los datos.')} onRetry={() => void refreshPaymentMethods()} />}
    <PaymentMethods configuration={catalog?.store.configuration} method={paymentChosen ? method : undefined} onMethod={chooseMethod} />
    {paymentChosen && needsPayer(method) && <>
      <PaymentDetailsStep configuration={catalog?.store.configuration} method={method} phase="instructions" reference={reference} payer={payer} total={total} onReference={setReference} onPayer={setPayer} />
      <PaymentDetailsStep configuration={catalog?.store.configuration} method={method} phase="report" reference={reference} payer={payer} total={total} onReference={setReference} onPayer={setPayer} />
    </>}
    {paymentChosen && needsReference(method) && !needsPayer(method) && <CustomPaymentStep method={method} configuration={catalog?.store.configuration} reference={reference} onReference={setReference} />}
    {paymentChosen && paymentError && <Text accessibilityRole="alert" style={styles.error}>{paymentError}</Text>}
  </>;
  if(orderNumber)return <Screen><View style={styles.success}><View style={styles.successIcon}><Ionicons name="checkmark" size={42} color={colors.surface}/></View><Text style={styles.successTitle}>{t('Pedido recebido!', '¡Compra recibida!')}</Text><Text style={styles.successText}>Pedido <Text style={[styles.order,{color:brand.primary}]}>{orderNumber}</Text>. {needsReference(method)?t('O pagamento aguarda validação. Podes acompanhar em As minhas compras.', 'Tu pago está en espera de validación por Finanzas. Te mostraremos el resultado en Mis compras.'):t('Podes acompanhar em As minhas compras.', 'Puedes seguirlo desde Mis compras.')}</Text><Pressable style={[styles.primary,styles.successPrimary,{backgroundColor:brand.primary}]} onPress={()=>router.replace('/orders')}><Text style={styles.primaryText}>{t('Ver o meu pedido', 'Ver mi pedido')}</Text></Pressable><Pressable onPress={()=>router.replace('/')}><Text style={[styles.secondaryLink,{color:brand.primaryDark}]}>{t('Voltar ao início', 'Volver al inicio')}</Text></Pressable></View></Screen>;
  if(!cart.length)return <Screen><View style={styles.success}><Ionicons name="cart-outline" size={52} color={brand.primary}/><Text style={styles.successTitle}>{t('O teu carrinho está vazio', 'Tu carrito está vacío')}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={()=>router.replace('/catalog')}><Text style={styles.primaryText}>{t('Ver produtos', 'Ver productos')}</Text></Pressable></View></Screen>;
  return <Screen><View style={styles.fastPage}>
    <Text accessibilityRole="header" style={[styles.fastTitle, { color: brand.primaryDark }]}>{t('Finalizar compra', 'Finalizar compra')}</Text>
    <View pointerEvents={submitting ? 'none' : 'auto'} style={styles.fastSections}>
      <FastCheckoutSection title={t('Entrega', 'Entrega')} icon="storefront-outline" open={deliveryOpen} complete={deliveryReady}
        summary={[selectedDelivery?.name, selectedDelivery?.type === 'PICKUP' ? catalog?.store.nodes.find(node => node.id === selectedNode)?.name : selected?.address].filter(Boolean).join(' · ') || t('Seleciona como receber a compra', 'Selecciona cómo recibir tu compra')}
        onToggle={() => setDeliveryOpen(open => !open)}>
        {deliveryContent}
      </FastCheckoutSection>
      <FastCheckoutSection title={t('Pagamento', 'Pago')} icon="card-outline" open={paymentOpen} complete={paymentReady}
        summary={paymentChosen ? paymentLabel(method, catalog?.store.configuration) : t('Seleciona um método de pagamento', 'Selecciona un método de pago')}
        onToggle={() => setPaymentOpen(open => !open)}>{paymentContent}</FastCheckoutSection>
      <Summary cart={cart} subtotal={subtotal} deliveryFee={quoteReady ? deliveryFee : null} currency={currency} compact initiallyOpen />
    </View>
    <View style={styles.fastTotal}>
      <View style={styles.row}><Text style={styles.totalLabel}>{t('Total estimado', 'Total estimado')}</Text><Text accessibilityLiveRegion="polite" style={[styles.total, { color: brand.primaryDark }]}>{quoteReady ? formatStoreMoney(total, currency) : t('A calcular', 'Calculando')}</Text></View>
      <Text style={styles.deliveryNote}>{t('Os preços e a disponibilidade são verificados pelo servidor ao confirmar.', 'El servidor verifica precios y disponibilidad al confirmar.')} {method === 'stripe' || method === 'paypal' ? t('O pagamento continua no serviço seguro selecionado.', 'El pago continúa en el servicio seguro seleccionado.') : ''}</Text>
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      {!authenticated ? <ContinueButton label={t('Iniciar sessão para continuar', 'Iniciar sesión para continuar')} onPress={() => void startLogin()} /> :
        <Pressable accessibilityRole="button" accessibilityState={{ disabled: submitting || !deliveryReady || !paymentReady, busy: submitting }}
          disabled={submitting || !deliveryReady || !paymentReady} style={[styles.primary, { backgroundColor: brand.primary }, (submitting || !deliveryReady || !paymentReady) && styles.disabled]}
          onPress={() => void confirm()}><Ionicons name="lock-closed-outline" size={18} color={brand.onPrimary} />
          <Text style={[styles.primaryText, { color: brand.onPrimary }]}>{submitting ? t('A preparar o pedido…', 'Preparando el pedido…') : method === 'stripe' || method === 'paypal' ? t('Confirmar e continuar para pagamento', 'Confirmar y continuar al pago') : 'Confirmar pedido'}</Text></Pressable>}
    </View>
  </View></Screen>;
}

function ContinueButton({label,onPress,disabled=false}:{label:string;onPress:()=>void;disabled?:boolean}){const brand=useBrand();return <Pressable accessibilityRole="button" accessibilityState={{disabled}} disabled={disabled} style={[styles.primary,{backgroundColor:brand.primary},disabled&&styles.disabled]} onPress={onPress}><Text style={styles.primaryText}>{label}</Text><Ionicons name="arrow-forward" size={19} color={colors.surface}/></Pressable>;}
function DeliveryStep({authenticated,addressStatus,deliveryStatus,addresses,methods,selectedAddress,selectedMethod,deliverySelected,onAddress,onMethod,onManage,onRetryAddresses,onRetryMethods}:{authenticated:boolean;addressStatus:ResourceStatus;deliveryStatus:ResourceStatus;addresses:CustomerAddress[];methods:DeliveryMethod[];selectedAddress:CustomerAddress|null;selectedMethod:DeliveryMethod|null;deliverySelected:boolean;onAddress:(item:CustomerAddress)=>void;onMethod:(item:DeliveryMethod|null)=>void;onManage:()=>void;onRetryAddresses:()=>void;onRetryMethods:()=>void}){
  const brand=useBrand(),pickup=selectedMethod?.type==='PICKUP',selectedLabel=selectedMethod?.name||(pickup?t('Levantamento em loja', 'Retiro en tienda'):'Método de entrega'),selectedDescription=selectedMethod?.description||(pickup?t('Levanta a compra no estabelecimento selecionado.', 'Retira tu compra en el nodo seleccionado.'):t('Recebe a compra numa morada guardada.', 'Recibe tu compra en una dirección guardada.'));
  return <><Text style={styles.sectionTitle}>{t('Como queres receber a compra?', '¿Cómo quieres recibir tu compra?')}</Text><Text style={styles.hint}>{t('Escolhe a entrega e, se necessário, uma morada.', 'Primero elige el método de entrega. Después, si corresponde, selecciona una dirección.')}</Text>
    <Text style={styles.selectionLabel}>MÉTODO DE ENTREGA</Text>
    {deliveryStatus==='loading'?<ResourceNotice icon="time-outline" text={t('A carregar opções de entrega…', 'Cargando opciones de entrega…')}/>:deliveryStatus==='error'?<ResourceError text={t('Não foi possível carregar as opções de entrega.', 'No pudimos cargar las opciones de entrega.')} onRetry={onRetryMethods}/>:!deliverySelected?<><Text style={styles.choiceHint}>Elige una opción para continuar.</Text>{methods.map(item=><Pressable key={item.id} accessibilityRole="radio" accessibilityState={{checked:false}} style={styles.addressCard} onPress={()=>onMethod(item)}><Ionicons name="radio-button-off" size={21} color={brand.primary}/><View style={styles.flex}><Text style={styles.addressTitle}>{item.name}</Text><Text style={styles.addressText}>{item.description||(item.type==='PICKUP'?t('Levanta a compra no estabelecimento selecionado.', 'Retira tu compra en el nodo seleccionado.'):t('Recebe a compra numa morada guardada.', 'Recibe tu compra en una dirección guardada.'))}</Text></View></Pressable>)}</>:<><View style={[styles.methodSummary,{borderColor:brand.primary,backgroundColor:brand.primarySoft}]}><Ionicons name={pickup?'storefront-outline':'bicycle-outline'} size={22} color={brand.primaryDark}/><View style={styles.flex}><Text style={styles.addressTitle}>{selectedLabel}</Text><Text style={styles.addressText}>{selectedDescription}</Text></View><Pressable onPress={()=>onMethod(null)} accessibilityRole="button"><Text style={[styles.changeText,{color:brand.primaryDark}]}>{t('Alterar', 'Cambiar método')}</Text></Pressable></View>
      {pickup?null:!authenticated?<ResourceNotice icon="lock-closed-outline" text={t('Inicia sessão para consultar as moradas e continuar a compra.', 'Inicia sesión para consultar tus direcciones y continuar la compra.')}/>:addressStatus==='loading'?<ResourceNotice icon="time-outline" text={t('A carregar moradas…', 'Cargando tus direcciones…')}/>:addressStatus==='error'?<ResourceError text={t('Não foi possível carregar as moradas. Tenta novamente.', 'No pudimos cargar tus direcciones. No asumiremos que tu lista está vacía.')} onRetry={onRetryAddresses}/>:<><View style={styles.addressSectionHeading}><View style={styles.flex}><Text style={styles.selectionLabel}>{t('MORADA DE ENTREGA', 'DIRECCIÓN DE ENTREGA')}</Text><Text style={styles.addressSectionHint}>{t('Seleciona onde queres receber o pedido.', 'Selecciona el lugar donde quieres recibir este pedido.')}</Text></View></View>{addresses.map(item=><Pressable key={item.id} accessibilityRole="radio" accessibilityState={{checked:selectedAddress?.id===item.id}} style={[styles.addressCard,selectedAddress?.id===item.id&&{borderColor:brand.primary,backgroundColor:brand.primarySoft}]} onPress={()=>onAddress(item)}><Ionicons name={selectedAddress?.id===item.id?'radio-button-on':'radio-button-off'} size={21} color={brand.primary}/><View style={styles.flex}><Text style={styles.addressTitle}>{addressOptionTitle(item)}</Text><Text style={styles.addressText}>{[item.address,item.unit,item.zone].filter(Boolean).join(', ')}</Text></View></Pressable>)}{!addresses.length?<Text style={styles.error}>{t('Ainda não tens uma morada com localização guardada.', 'Aún no tienes una dirección con ubicación guardada.')}</Text>:null}<Pressable style={styles.backButton} onPress={onManage}><Ionicons name="location-outline" size={19} color={brand.primaryDark}/><Text style={styles.backText}>{addresses.length?t('Gerir moradas', 'Administrar direcciones'):t('Adicionar morada com localização', 'Agregar dirección con ubicación')}</Text></Pressable></>}</>}</>;
}
function ResourceNotice({icon,text}:{icon:keyof typeof Ionicons.glyphMap;text:string}){return <View style={styles.resourceNotice}><Ionicons name={icon} size={20} color={colors.muted}/><Text style={styles.resourceText}>{text}</Text></View>;}
function ResourceError({text,onRetry}:{text:string;onRetry:()=>void}){const brand=useBrand();return <View style={styles.resourceError}><Text style={styles.resourceErrorText}>{text}</Text><Pressable style={styles.retryButton} onPress={onRetry}><Ionicons name="refresh" size={17} color={brand.primaryDark}/><Text style={[styles.retryText,{color:brand.primaryDark}]}>{t('Tentar novamente', 'Reintentar')}</Text></Pressable></View>;}
function CustomPaymentStep({method,configuration,reference,onReference}:{method:PaymentMethod;configuration?:StoreConfiguration;reference:string;onReference:(value:string)=>void}){const custom=configuration?.paymentDetails?.customMethods?.find(item=>method===`custom:${item.id}`);return <><Text style={styles.sectionTitle}>{custom?.name||t('Dados de pagamento', 'Datos de pago')}</Text><Text style={styles.hint}>{custom?.instructions||t('Segue as instruções da loja e indica a referência.', 'Sigue las instrucciones de la tienda y registra la referencia.')}</Text><Text style={styles.fieldLabel}>{t('Número de referência', 'Número de referencia')}</Text><TextInput value={reference} onChangeText={value=>onReference(value.replace(/\D/g,''))} inputMode="numeric" maxLength={40} placeholder="Ej. 12345678" placeholderTextColor={colors.muted} style={styles.simpleInput}/></>;}
function Summary({cart,subtotal,deliveryFee,currency,compact=false,initiallyOpen=false}:{cart:ReturnType<typeof useStore>['cart'];subtotal:number;deliveryFee:number|null;currency:string;compact?:boolean;initiallyOpen?:boolean}){const[open,setOpen]=useState(initiallyOpen);const brand=useBrand();const money=(value:number)=>formatStoreMoney(value,currency);const count=cart.reduce((sum,line)=>sum+line.quantity,0),detail=!compact||open;return <View style={[styles.summary,compact&&styles.summaryCompact]}>{compact?<Pressable style={styles.summaryTrigger} onPress={()=>setOpen(value=>!value)} accessibilityRole="button" accessibilityState={{expanded:open}}><View><Text style={styles.summaryCaption}>{count} {count===1?t('produto', 'producto'):t('produtos', 'productos')}</Text><Text style={styles.summaryTitleCompact}>{t('O seu pedido', 'Tu compra')}</Text></View><View style={styles.summaryTriggerTotal}><Text style={[styles.total,{color:brand.primaryDark}]}>{money(subtotal+(deliveryFee ?? 0))}</Text><Ionicons name={open?'chevron-up':'chevron-down'} size={18} color={colors.muted}/></View></Pressable>:<Text style={styles.summaryTitle}>{t('O seu pedido', 'Tu compra')}</Text>}{detail?<View style={compact&&styles.summaryDetail}>{cart.map(line=><View key={cartLineKey(line)} style={styles.row}><Text style={styles.item}>{line.quantity} × {line.product.name}{line.variant?` · ${line.variant.label || Object.values(line.variant.values||{}).join(' / ')}`:''}</Text><Text style={styles.itemPrice}>{money(cartLinePrice(line)*line.quantity)}</Text></View>)}<View style={styles.divider}/><View style={styles.row}><Text style={styles.item}>Subtotal</Text><Text style={styles.itemPrice}>{money(subtotal)}</Text></View><View style={styles.row}><Text style={styles.item}>Entrega</Text><Text style={styles.itemPrice}>{deliveryFee==null ? t('Seleciona um método', 'Selecciona un método') : money(deliveryFee)}</Text></View>{compact?null:<View style={styles.row}><Text style={styles.totalLabel}>Total</Text><Text style={[styles.total,{color:brand.primaryDark}]}>{money(subtotal+(deliveryFee ?? 0))}</Text></View>}<Text style={styles.deliveryNote}>Los precios se validarán nuevamente al confirmar.</Text></View>:null}</View>;}

const styles=StyleSheet.create({
  fastPage: { paddingTop: 18, paddingBottom: 24, gap: 14 },
  fastTitle: { fontSize: 23, lineHeight: 29, fontWeight: '800' },
  fastSections: { gap: 12 },
  fastTotal: { gap: 12, padding: 16, borderRadius: 18, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.line },
page:{width:'100%',maxWidth:820,alignSelf:'center',paddingTop:34,paddingBottom:40,gap:spacing.md},eyebrow:{color:colors.primary,fontSize:11,fontWeight:'900',letterSpacing:1.2},pageTitle:{color:colors.ink,fontSize:32,fontWeight:'900'},steps:{flexDirection:'row',justifyContent:'space-between',paddingVertical:spacing.sm},stepWrap:{flex:1,alignItems:'center',gap:6},stepDot:{width:32,height:32,alignItems:'center',justifyContent:'center',borderRadius:16,backgroundColor:colors.line},stepActive:{backgroundColor:colors.primary},stepNumber:{color:colors.muted,fontWeight:'900'},stepNumberActive:{color:colors.surface},stepLabel:{color:colors.muted,fontSize:11},stepLabelActive:{color:colors.ink,fontWeight:'900'},layout:{flexDirection:'row',flexWrap:'wrap',alignItems:'flex-start',gap:spacing.lg},panel:{flex:2,minWidth:290,gap:spacing.md,padding:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},sectionTitle:{color:colors.ink,fontSize:19,fontWeight:'900'},selectionLabel:{marginTop:4,color:colors.muted,fontSize:10,fontWeight:'900',letterSpacing:.8},addressSectionHeading:{marginTop:8,paddingTop:spacing.md,borderTopWidth:1,borderTopColor:colors.line},addressSectionHint:{marginTop:4,color:colors.muted,fontSize:11,lineHeight:17},choiceHint:{color:colors.muted,fontSize:12},subsectionTitle:{marginTop:4,color:colors.ink,fontSize:14,fontWeight:'900'},methodSummary:{flexDirection:'row',alignItems:'flex-start',gap:10,padding:spacing.md,borderWidth:1,borderRadius:radii.md},changeText:{fontSize:12,fontWeight:'900'},hint:{marginTop:-8,color:colors.muted,fontSize:12,lineHeight:18},addressCard:{flexDirection:'row',alignItems:'flex-start',gap:10,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md},addressSelected:{borderColor:colors.primary,backgroundColor:colors.primarySoft},flex:{flex:1},addressTitle:{color:colors.ink,fontSize:13,fontWeight:'900'},addressLabel:{marginTop:4,color:colors.muted,fontSize:10,fontWeight:'700'},addressText:{marginTop:3,color:colors.muted,fontSize:11,lineHeight:17},freeLabel:{fontSize:11,fontWeight:'900'},resourceNotice:{minHeight:64,flexDirection:'row',alignItems:'center',gap:10,padding:spacing.md,borderRadius:radii.md,backgroundColor:colors.canvas},resourceText:{flex:1,color:colors.muted,fontSize:12,lineHeight:18},resourceError:{gap:spacing.sm,padding:spacing.md,borderWidth:1,borderColor:'#fecaca',borderRadius:radii.md,backgroundColor:'#fef2f2'},resourceErrorText:{color:colors.danger,fontSize:12,lineHeight:18,fontWeight:'700'},retryButton:{minHeight:42,alignSelf:'flex-start',flexDirection:'row',alignItems:'center',gap:6},retryText:{fontSize:12,fontWeight:'900'},fieldLabel:{marginTop:spacing.sm,color:colors.text,fontSize:12,fontWeight:'800'},addressInput:{minHeight:100,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.canvas,color:colors.ink,textAlignVertical:'top'},simpleInput:{minHeight:50,paddingHorizontal:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,color:colors.ink},actions:{flexDirection:'row',justifyContent:'flex-end',gap:spacing.sm},primary:{minHeight:52,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:8,paddingHorizontal:spacing.lg,borderRadius:radii.md,backgroundColor:colors.primary},primaryText:{color:colors.surface,fontWeight:'900'},backButton:{minHeight:52,alignItems:'center',justifyContent:'center',paddingHorizontal:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.md},backText:{color:colors.ink,fontWeight:'800'},disabled:{opacity:.5},error:{color:colors.danger,fontWeight:'800'},summary:{flex:1,minWidth:270,padding:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},summaryCompact:{width:'100%',minWidth:0,flexGrow:0,padding:0,borderRadius:radii.md},summaryTrigger:{minHeight:68,flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:spacing.md,paddingHorizontal:spacing.md},summaryCaption:{color:colors.muted,fontSize:10},summaryTitleCompact:{marginTop:2,color:colors.ink,fontSize:15,fontWeight:'900'},summaryTriggerTotal:{flexDirection:'row',alignItems:'center',gap:8},summaryDetail:{paddingHorizontal:spacing.md,paddingBottom:spacing.md,borderTopWidth:1,borderTopColor:colors.line,paddingTop:spacing.md},summaryTitle:{marginBottom:spacing.lg,color:colors.ink,fontSize:20,fontWeight:'900'},row:{marginBottom:spacing.md,flexDirection:'row',justifyContent:'space-between',gap:spacing.md},item:{flex:1,color:colors.text,fontSize:12},itemPrice:{color:colors.ink,fontSize:12,fontWeight:'800'},divider:{height:1,marginBottom:spacing.md,backgroundColor:colors.line},totalLabel:{color:colors.ink,fontSize:16,fontWeight:'900'},total:{color:colors.primaryDark,fontSize:18,fontWeight:'900'},deliveryNote:{color:colors.muted,fontSize:10,lineHeight:16},reviewCard:{flexDirection:'row',alignItems:'flex-start',gap:10,padding:spacing.md,borderRadius:radii.md,backgroundColor:colors.primarySoft},reviewProducts:{gap:5,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.md},success:{maxWidth:600,width:'100%',alignSelf:'center',alignItems:'center',marginTop:60,padding:48,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},successIcon:{width:82,height:82,alignItems:'center',justifyContent:'center',borderRadius:41,backgroundColor:colors.success},successTitle:{marginTop:spacing.lg,color:colors.ink,fontSize:28,fontWeight:'900',textAlign:'center'},successText:{marginTop:spacing.sm,color:colors.muted,textAlign:'center'},successPrimary:{marginTop:spacing.lg},order:{color:colors.primary,fontWeight:'900'},secondaryLink:{marginTop:spacing.lg,color:colors.primaryDark,fontWeight:'800'}});
