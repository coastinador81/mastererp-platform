import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { assistantConfigured, sendAssistantMessage } from '../api';
import { colors, spacing } from '../theme';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';

export function ShoppingAssistant() {
  const router = useRouter();
  const { catalog, selectedNode } = useStore();
  const brand = useBrand();
  const [query, setQuery] = useState('');
  const [conversationId, setConversationId] = useState<string>();
  const [reply, setReply] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const search = (value = query) => {
    const normalized = value.trim();
    router.push({ pathname: '/catalog', params: normalized ? { q: normalized } : undefined });
  };
  const send = async (value = query) => {
    const normalized = value.trim();
    if (!normalized || sending) return;
    if (!assistantConfigured) return search(normalized);
    setSending(true); setError(''); setReply('');
    try {
      const result = await sendAssistantMessage(normalized, conversationId, selectedNode || undefined);
      setConversationId(result.conversation_id);
      setReply(result.message);
      setQuery('');
    } catch {
      setError('El asistente no está disponible en este momento. Puedes buscar directamente en el catálogo.');
    } finally { setSending(false); }
  };
  return <View style={[styles.root,{borderColor:brand.primarySoft,shadowColor:brand.primaryDark}]} accessibilityLabel="Asistente de compra">
    <View style={styles.heading}><View style={styles.icon}><Ionicons name="sparkles" size={20} color={brand.primaryDark} /></View><View style={styles.headingCopy}><Text style={[styles.eyebrow,{color:brand.primaryDark}]}>ASISTENTE CON IA</Text><Text style={styles.title}>¿Qué necesitas resolver hoy?</Text></View></View>
    <Text style={styles.description}>Cuéntame qué quieres cocinar, tu presupuesto o para cuántas personas compras.</Text>
    <View style={styles.composer}>
      <TextInput value={query} onChangeText={setQuery} onSubmitEditing={() => void send()} editable={!sending} placeholder="Ej. “Cena saludable para 4”" placeholderTextColor="#7a847e" style={styles.input} returnKeyType="send" />
      <Pressable disabled={!query.trim() || sending} style={[styles.send,{backgroundColor:brand.primary},(!query.trim() || sending) && styles.sendDisabled]} onPress={() => void send()} accessibilityLabel={assistantConfigured ? 'Enviar al asistente' : 'Buscar en el catálogo'}><Ionicons name={sending ? 'hourglass-outline' : 'send'} size={17} color={brand.primaryDark} /></Pressable>
    </View>
    {reply ? <View style={styles.reply}><Ionicons name="sparkles" size={15} color={brand.primaryDark} /><Text style={styles.replyText}>{reply}</Text></View> : null}
    {error ? <View style={styles.reply}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => search(query)}><Text style={[styles.searchLink,{color:brand.primaryDark}]}>Buscar</Text></Pressable></View> : null}
    {!assistantConfigured ? <Text style={styles.pending}>La búsqueda inteligente se habilitará cuando el servicio esté configurado.</Text> : null}
    <View style={styles.suggestions}>{catalog?.categories.slice(0, 2).map(category => <Pressable key={category.slug} style={styles.suggestion} onPress={() => void send(category.name)}><Ionicons name="basket-outline" size={15} color={brand.primaryDark} /><Text style={styles.suggestionText}>{category.name}</Text></Pressable>)}</View>
  </View>;
}

const styles = StyleSheet.create({
  root: { marginTop: spacing.md, padding: 18, borderWidth: 1, borderRadius: 18, backgroundColor: '#ffffff', shadowColor: '#acc70d', shadowOpacity: 0.06, shadowRadius: 14, shadowOffset: { width: 0, height: 5 } },
  heading: { flexDirection: 'row', alignItems: 'flex-start', gap: 12 }, icon: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 12, backgroundColor: '#f2f6df' }, headingCopy: { flex: 1 }, eyebrow: { color: '#1c7032', fontSize: 10, fontWeight: '800', letterSpacing: 1.2 }, title: { marginTop: 2, color: '#1c7032', fontSize: 20, lineHeight: 24, fontWeight: '800' },
  description: { marginTop: 10, color: '#58665b', fontSize: 12, lineHeight: 19 }, composer: { minHeight: 48, marginTop: 13, flexDirection: 'row', alignItems: 'center', gap: 8, paddingLeft: 14, paddingRight: 7, borderRadius: 12, backgroundColor: '#f6f8f3' }, input: { flex: 1, color: '#17201b', fontSize: 12, outlineStyle: 'none' } as never, send: { width: 42, height: 42, alignItems: 'center', justifyContent: 'center', borderRadius: 12, backgroundColor: '#acc70d' }, sendDisabled: { opacity: .45 }, reply: { marginTop: 12, flexDirection: 'row', alignItems: 'flex-start', gap: 8, padding: 12, borderRadius: 12, backgroundColor: '#f2f6df' }, replyText: { flex: 1, color: '#34483a', fontSize: 11, lineHeight: 17 }, errorText: { flex: 1, color: '#8f322c', fontSize: 10, lineHeight: 16 }, searchLink: { color: '#1c7032', fontSize: 10, fontWeight: '900' }, pending: { marginTop: 9, color: '#718077', fontSize: 9, lineHeight: 14 }, suggestions: { marginTop: 10, flexDirection: 'row', gap: 8 }, suggestion: { minHeight: 34, flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, borderWidth: 1, borderColor: '#dfe8d4', borderRadius: 999, backgroundColor: '#fbfcf8' }, suggestionText: { color: '#425748', fontSize: 10 },
});
