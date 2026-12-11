import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useState } from 'react';
import { LayoutAnimation, Platform, Pressable, StyleSheet, Switch, Text, View } from 'react-native';
import { loadPaymentMethods } from '../api';
import { signOut, startLogin } from '../auth';
import { AccountPage as Page } from '../components/AccountPage';
import { storeCopy as t } from '../storefront-copy';
import { storefrontScope } from '../config';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';
import type { CustomerPaymentMethod } from '../types';
import { useReducedMotion } from '../components/useReducedMotion';
import { useBrand } from '../brand';

type NoticePreferences = { orders: boolean; offers: boolean; account: boolean };
const noticeKey = () => `mastererp.storefront.notifications:${storefrontScope()}`;
const initialNotices = (): NoticePreferences => {
  if (typeof localStorage === 'undefined') return { orders: true, offers: false, account: true };
  try { return { orders: true, offers: false, account: true, ...JSON.parse(localStorage.getItem(noticeKey()) || '{}') }; }
  catch { return { orders: true, offers: false, account: true }; }
};

export function PaymentMethodsPage() {
  const brand=useBrand();
  const { authenticated, sessionLoading } = useStore();
  const [methods, setMethods] = useState<CustomerPaymentMethod[]>([]);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  useEffect(() => {
    if (!authenticated) return;
    let active = true;
    loadPaymentMethods()
      .then(items => { if (active) { setMethods(items); setStatus('ready'); } })
      .catch(() => { if (active) setStatus('error'); });
    return () => { active = false; };
  }, [authenticated]);
  return <Page title={t('Métodos de pagamento', 'Métodos de pago')} subtitle={t('Os seus dados de pagamento guardados nesta loja', 'Tus datos de pago guardados en esta tienda')}>
    {sessionLoading ? <InfoCard icon="time-outline" title={t('A recuperar a sua sessão…', 'Recuperando tu sesión…')} body={t('A preparar os seus métodos de pagamento.', 'Estamos preparando tus métodos de pago.')} />
      : !authenticated ? <LoginGate body={t('Inicie sessão para consultar os métodos associados à sua conta.', 'Inicia sesión para consultar los métodos asociados a tu cuenta.')} />
      : status === 'loading' ? <InfoCard icon="time-outline" title={t('A carregar os métodos de pagamento…', 'Cargando métodos de pago…')} body={t('A consultar os seus dados guardados.', 'Consultando tus datos guardados.')} />
      : status === 'error' ? <InfoCard icon="alert-circle-outline" title={t('Não foi possível carregar os métodos de pagamento', 'No pudimos cargar tus métodos de pago')} body={t('Tente novamente dentro de alguns minutos.', 'Inténtalo nuevamente en unos minutos.')} />
      : methods.length ? methods.map(item => <View key={item.method} style={styles.card}><View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name={item.method === 'mobile' ? 'phone-portrait-outline' : 'business-outline'} size={22} color={brand.primaryDark} /></View><View style={styles.copy}><Text style={styles.cardTitle}>{item.method === 'mobile' ? 'Pago móvil' : 'Transferencia bancaria'}</Text><View style={[styles.details,{backgroundColor:colors.canvas}]}><Text style={styles.detail}>Banco: {item.bankCode}</Text><Text style={styles.detail}>Documento: {item.document}</Text>{item.phone ? <Text style={styles.detail}>Teléfono: {item.phone}</Text> : null}{item.holder ? <Text style={styles.detail}>Titular: {item.holder}</Text> : null}</View></View></View>)
      : <InfoCard icon="card-outline" title={t('Ainda não tem métodos guardados', 'Aún no tienes métodos guardados')} body={t('Ao pagar com pagamento móvel ou transferência, guardaremos os seus dados para a próxima compra.', 'Cuando pagues con Pago móvil o Transferencia, guardaremos tus datos para tu próxima compra.')} />}
    {authenticated && status === 'ready' && methods.length ? <Text style={styles.note}>Los usamos para completar tu próxima compra más rápido.</Text> : null}
  </Page>;
}

export function NotificationsPage() {
  const { authenticated, sessionLoading } = useStore();
  const [preferences, setPreferences] = useState(initialNotices);
  const change = (key: keyof NoticePreferences, value: boolean) => {
    const next = { ...preferences, [key]: value }; setPreferences(next);
    if (typeof localStorage !== 'undefined') localStorage.setItem(noticeKey(), JSON.stringify(next));
  };
  return <Page title={t('Notificações', 'Notificaciones')} subtitle={t('Escolha os avisos desta loja', 'Controla los avisos de esta tienda')}>
    {sessionLoading ? <InfoCard icon="time-outline" title={t('A recuperar a sua sessão…', 'Recuperando tu sesión…')} body={t('A preparar as suas preferências.', 'Estamos preparando tus preferencias.')} /> : !authenticated ? <LoginGate body={t('Inicie sessão para gerir as suas preferências de notificações.', 'Inicia sesión para administrar tus preferencias de notificaciones.')} /> : <><Toggle label={t('Estado das minhas compras', 'Estado de mis compras')} detail={t('Atualizações importantes sobre as suas encomendas.', 'Cambios importantes relacionados con tus pedidos.')} value={preferences.orders} onChange={value => change('orders', value)} />
    <Toggle label={t('Ofertas e novidades', 'Ofertas y novedades')} detail={t('Promoções publicadas pela loja.', 'Promociones publicadas por la tienda.')} value={preferences.offers} onChange={value => change('offers', value)} />
    <Toggle label={t('Segurança da conta', 'Seguridad de la cuenta')} detail={t('Avisos sobre o acesso à sua conta.', 'Avisos relacionados con tu acceso.')} value={preferences.account} onChange={value => change('account', value)} />
    <Text style={styles.note}>Estas preferencias se conservan en este dispositivo. El envío desde backend se habilitará cuando exista su contrato de notificaciones.</Text></>}
  </Page>;
}

export function SecurityPage() {
  const { authenticated, sessionLoading } = useStore();
  const brand=useBrand();
  return <Page title={t('Segurança', 'Seguridad')} subtitle={t('Controle o acesso à sua conta', 'Controla el acceso a tu cuenta')}>
    {sessionLoading ? <InfoCard icon="time-outline" title={t('A recuperar a sua sessão…', 'Recuperando tu sesión…')} body={t('A verificar o acesso à sua conta.', 'Estamos verificando el acceso de tu cuenta.')} /> : <><InfoCard icon="shield-checkmark-outline" title={authenticated ? t('Sessão ativa', 'Sesión activa') : t('Sessão não iniciada', 'Sesión no iniciada')} body={t('A sua palavra-passe e os fornecedores de acesso são geridos pelo Cognito; a loja não guarda a sua palavra-passe.', 'Tu contraseña y los proveedores de acceso son administrados por Cognito; la tienda no almacena tu contraseña.')} />
    {authenticated ? <Pressable style={styles.dangerButton} onPress={signOut}><Ionicons name="log-out-outline" size={20} color={colors.danger} /><Text style={styles.dangerText}>{t('Terminar sessão neste dispositivo', 'Cerrar sesión en este dispositivo')}</Text></Pressable> : <Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => void startLogin()}><Text style={[styles.primaryText,{color:brand.onPrimary}]}>{t('Iniciar sessão', 'Iniciar sesión')}</Text></Pressable>}</>}
  </Page>;
}

export function PrivacyPage() {
  return <Page title={t('Privacidade', 'Privacidad')} subtitle={t('Saiba como são utilizados os seus dados', 'Información sobre tus datos en la tienda')}>
    <InfoCard icon="person-outline" title={t('Conta', 'Cuenta')} body={t('A sua identidade é associada ao identificador da conta no Cognito, não à coincidência do email.', 'Tu identidad se vincula por el emisor y el identificador de Cognito, no por coincidencia de correo.')} />
    <InfoCard icon="location-outline" title={t('Moradas', 'Direcciones')} body={t('As suas moradas de entrega pertencem à sua conta nesta loja. Ao utilizar o mapa, o OpenStreetMap e o Nominatim processam a localização selecionada.', 'Tus lugares de entrega pertenecen a tu cuenta dentro de esta tienda. Al usar el mapa, OpenStreetMap y Nominatim procesan la ubicación seleccionada.')} />
    <InfoCard icon="bag-handle-outline" title={t('Compras', 'Compras')} body={t('As encomendas conservam os dados necessários para cobrar, preparar e entregar a compra.', 'Los pedidos conservan los datos necesarios para cobrar, preparar y entregar la compra.')} />
    <InfoCard icon="card-outline" title={t('Métodos de pagamento', 'Métodos de pago')} body={t('Se pagar com pagamento móvel ou transferência, guardamos na sua conta desta loja o banco, o documento, o telefone e o titular indicados para a próxima compra. Não guardamos palavras-passe nem números de cartão.', 'Si pagas con Pago móvil o Transferencia, guardamos en tu cuenta de esta tienda el banco, la cédula o RIF, el teléfono y el titular que indicaste, para tu próxima compra. No guardamos claves ni números de tarjeta.')} />
    <Text style={styles.note}>Esta pantalla describe el comportamiento actual; no sustituye los términos legales que publique el responsable de la tienda.</Text>
  </Page>;
}

export function HelpPage() {
  const brand = useBrand();
  return <Page title={t('Ajuda', 'Ayuda')} subtitle={t('Encontre respostas para continuar a comprar com confiança.', 'Encuentra respuestas para seguir comprando con confianza.')}>
    <View style={styles.card}><View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name="headset-outline" size={23} color={brand.primary}/></View><View style={styles.copy}><Text style={styles.cardTitle}>{t('Como podemos ajudar?', '¿Cómo podemos ayudarte?')}</Text><Text style={styles.body}>{t('Selecione uma pergunta para consultar a resposta.', 'Selecciona una pregunta para consultar la respuesta.')}</Text></View></View>
    <Faq icon="cart-outline" title={t('Como concluir uma compra?', '¿Cómo completo una compra?')} body={t('Adicione produtos ao carrinho e escolha uma opção de entrega ou levantamento e um método de pagamento disponível na loja.', 'Agrega productos al carrito y elige una opción de entrega o retiro y un método de pago disponible en la tienda.')}/>
    <Faq icon="receipt-outline" title={t('Onde posso consultar a encomenda?', '¿Dónde veo mi pedido?')} body={t('Em A minha conta → As minhas compras pode consultar o estado, pagamento, entrega e detalhe de cada encomenda.', 'En Mi cuenta → Mis compras puedes consultar el estado, pago, entrega y detalle de cada pedido.')}/>
    <Faq icon="location-outline" title={t('Como alterar uma morada?', '¿Cómo cambio la dirección?')} body={t('Abra A minha conta → Moradas, selecione uma morada guardada e ajuste os dados e o ponto no mapa.', 'Abre Mi cuenta → Direcciones, selecciona una dirección guardada y ajusta los datos y el punto en el mapa.')}/>
    <Text style={styles.note}>{t('Para ajuda sobre uma encomenda, consulte o respetivo detalhe. O contacto aparece quando a loja o disponibiliza.', 'Para recibir ayuda con un pedido, abre su detalle. El contacto aparece cuando la tienda lo tiene disponible.')}</Text>
  </Page>;
}

function Toggle({ label, detail, value, onChange }: { label: string; detail: string; value: boolean; onChange: (value: boolean) => void }) { const brand=useBrand();return <View style={styles.card}><View style={styles.copy}><Text style={styles.cardTitle}>{label}</Text><Text style={styles.body}>{detail}</Text></View><Switch accessibilityLabel={label} value={value} onValueChange={onChange} trackColor={{ false: colors.line, true: brand.primary }} thumbColor={colors.surface} /></View>; }
function InfoCard({ icon, title, body }: { icon: keyof typeof Ionicons.glyphMap; title: string; body: string }) { const brand=useBrand();return <View style={styles.card}><View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name={icon} size={22} color={brand.primaryDark} /></View><View style={styles.copy}><Text style={styles.cardTitle}>{title}</Text><Text style={styles.body}>{body}</Text></View></View>; }
function LoginGate({ body }: { body: string }) { const brand=useBrand();return <View style={styles.gate}><View style={[styles.gateIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name="lock-closed-outline" size={25} color={brand.primaryDark} /></View><Text style={styles.gateTitle}>{t('Os seus dados estão protegidos', 'Tu información está protegida')}</Text><Text style={styles.gateBody}>{body}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => void startLogin()}><Text style={[styles.primaryText,{color:brand.onPrimary}]}>{t('Iniciar sessão', 'Iniciar sesión')}</Text></Pressable></View>; }
function Faq({ icon, title, body }: { icon: keyof typeof Ionicons.glyphMap; title: string; body: string }) {
  const [open, setOpen] = useState(false);
  const brand = useBrand();
  const reducedMotion = useReducedMotion();
  return <View style={styles.faq}>
    <Pressable nativeID={`storefront-help-question-${icon}`} style={styles.faqHead} accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => {
      if (Platform.OS !== 'web' && !reducedMotion) LayoutAnimation.configureNext({ duration: 220, update: { type: 'easeInEaseOut' } });
      setOpen(value => !value);
    }}>
      <View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name={icon} size={21} color={brand.primary}/></View>
      <Text style={[styles.faqTitle,{color:brand.primary}]}>{title}</Text>
      <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={18} color={brand.primary}/>
    </Pressable>
    <View nativeID={`storefront-help-answer-${icon}-${open ? 'open' : 'closed'}`} accessibilityElementsHidden={!open} importantForAccessibility={open ? 'auto' : 'no-hide-descendants'} style={Platform.OS !== 'web' && !open ? { display: 'none' } : undefined}>
      <View style={styles.faqClip}><Text style={styles.faqBody}>{body}</Text></View>
    </View>
  </View>;
}

const styles = StyleSheet.create({
  card: { minHeight: 80, flexDirection: 'row', alignItems: 'flex-start', gap: 12, padding: 16, borderRadius: 18, backgroundColor: colors.surface }, icon: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 14, backgroundColor: colors.primarySoft }, copy: { flex: 1, minWidth: 0 }, cardTitle: { color: colors.ink, fontSize: 14, lineHeight: 20, fontWeight: '700' }, body: { marginTop: 4, color: colors.muted, fontSize: 13, lineHeight: 20 }, details: { gap: 3, marginTop: spacing.sm, padding: spacing.sm, borderRadius: radii.sm, backgroundColor: colors.primarySoft }, detail: { color: colors.text, fontSize: 12, lineHeight: 19 }, note: { color: colors.muted, fontSize: 13, lineHeight: 20, textAlign: 'left', paddingHorizontal: 4 }, primary: { minHeight: 50, alignItems: 'center', justifyContent: 'center', borderRadius: radii.md, backgroundColor: colors.primary }, primaryText: { color: colors.surface, fontWeight: '900' }, dangerButton: { minHeight: 50, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, backgroundColor: colors.surface }, dangerText: { color: colors.danger, fontWeight: '900' }, gate: { alignItems: 'center', padding: spacing.xl, borderRadius: radii.lg, backgroundColor: colors.surface }, gateIcon: { width: 58, height: 58, alignItems: 'center', justifyContent: 'center', borderRadius: 18, backgroundColor: colors.primarySoft }, gateTitle: { marginTop: spacing.md, color: colors.ink, fontSize: 19, fontWeight: '900', textAlign: 'center' }, gateBody: { marginTop: spacing.sm, color: colors.muted, fontSize: 12, lineHeight: 19, textAlign: 'center' }, faq: { padding: spacing.md, borderRadius: 18, backgroundColor: colors.surface }, faqHead: { minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: spacing.md }, faqTitle: { flex: 1, color: colors.ink, fontSize: 14, lineHeight: 20, fontWeight: '700' }, faqClip: { minHeight: 0, overflow: 'hidden' }, faqBody: { paddingTop: 12, paddingLeft: 4, paddingRight: 4, color: colors.muted, fontSize: 13, lineHeight: 21 },
});
