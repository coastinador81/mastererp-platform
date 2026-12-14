import Ionicons from '@expo/vector-icons/Ionicons';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';

type SmartSearchProps = {
  value: string;
  onChangeText: (value: string) => void;
  onSearch?: () => void;
  placeholder?: string;
  presentation?: 'home' | 'catalog' | 'compact-outline';
  grocery?: boolean;
};

export function SmartSearch({ value, onChangeText, onSearch, placeholder = 'Buscar productos o marcas', presentation = 'catalog', grocery = false }: SmartSearchProps) {
  const home = presentation === 'home';
  const outline = presentation === 'compact-outline';
  const brand = useBrand();
  return <View style={[styles.shell, home && styles.homeShell, home && { backgroundColor: brand.primarySoft, borderColor: brand.primary }]}>
    {home ? <><Text style={[styles.title, { color: brand.primaryInk }]}>¿Qué necesitas hoy?</Text><View style={styles.label}><View style={[styles.dot, { backgroundColor: brand.secondary }]} /><Text style={[styles.hint, { color: brand.primaryDark }]}>{grocery ? 'Busca un producto o cuéntanos qué quieres preparar.' : 'Busca por producto, marca o categoría.'}</Text></View></> : null}
    <View style={[styles.inputRow, home && styles.homeInputRow, outline && [styles.outlineRow,{borderColor:brand.onPrimary}]]}>
      {outline ? <Pressable accessibilityRole="button" accessibilityLabel="Pesquisar" onPress={onSearch}>
        <Ionicons name="search-outline" size={14} color={brand.onPrimary} />
      </Pressable> : <Ionicons name="search-outline" size={home ? 18 : 20} color={home ? brand.primaryDark : '#69726e'} />}
      <TextInput value={value} onChangeText={onChangeText} onSubmitEditing={onSearch} returnKeyType="search" placeholder={placeholder} placeholderTextColor={outline ? brand.onPrimary : '#6B7280'} style={[styles.input, home && styles.homeInput, outline && [styles.outlineInput,{color:brand.onPrimary}]]} accessibilityLabel={outline ? placeholder : t('Pesquisar produtos ou marcas', 'Buscar productos o ingredientes')} />
      {outline && value.length > 0 ? <Pressable accessibilityRole="button"
        accessibilityLabel={t('Limpar pesquisa', 'Limpiar búsqueda')} hitSlop={8}
        onPress={() => onChangeText('')}>
        <Ionicons name="close" size={14} color={brand.onPrimary} />
      </Pressable> : null}
      {home ? <Pressable style={[styles.voiceButton, { backgroundColor: brand.primarySoft }]} onPress={() => onChangeText('')} accessibilityLabel="Limpiar búsqueda"><Ionicons name="mic-outline" size={17} color={brand.primaryDark} /></Pressable> : null}
      {home && onSearch ? <Pressable style={[styles.searchButton, { backgroundColor: brand.primary }]} onPress={onSearch} accessibilityLabel="Buscar"><Text style={[styles.searchButtonText,{color:brand.onPrimary}]}>Buscar</Text></Pressable> : null}
    </View>
    {home ? <Text style={[styles.support, { color: brand.primaryDark }]}><Text style={[styles.supportStrong, { color: brand.primaryInk }]}>Tip:</Text> {grocery ? 'también puedes pedir tu mercado semanal o buscar los ingredientes de un plato.' : 'usa palabras relacionadas con lo que necesitas para ampliar los resultados.'}</Text> : null}
  </View>;
}

const styles = StyleSheet.create({
  shell: { flex: 1 },
  homeShell: { padding: 12, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 18, backgroundColor: '#F7F8FA', boxShadow: '0 12px 28px rgba(0,59,113,.08)' },
  title: { color: '#003B71', fontSize: 17, fontWeight: '900', letterSpacing: -.5 },
  label: { marginTop: 3, flexDirection: 'row', alignItems: 'center', gap: 7 },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: '#FFC928' },
  hint: { color: '#6B7280', fontSize: 11, fontWeight: '600' },
  inputRow: { minHeight: 50, paddingHorizontal: 14, borderRadius: 16, backgroundColor: '#F7F8FA', flexDirection: 'row', alignItems: 'center', gap: 8 },
  homeInputRow: { minHeight: 45, marginTop: 9, paddingLeft: 10, paddingRight: 4, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 13, backgroundColor: '#fff', gap: 7 },
  input: { flex: 1, minWidth: 0, color: '#202124', fontSize: 14, outlineStyle: 'none' } as never,
  homeInput: { color: '#003B71', fontSize: 12 },
  outlineRow: { minHeight: 25, paddingHorizontal: 8, borderWidth: 1, borderColor: '#e8edf9', borderRadius: 20, backgroundColor: 'transparent', gap: 5 },
  outlineInput: { color: '#fff', fontSize: 10, paddingVertical: 0, minHeight: 23 },
  voiceButton: { width: 35, height: 35, borderRadius: 11, backgroundColor: '#F7F8FA', alignItems: 'center', justifyContent: 'center' },
  searchButton: { minWidth: 58, height: 35, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 10, borderRadius: 10, backgroundColor: '#003B71' },
  searchButtonText: { color: '#fff', fontSize: 11, fontWeight: '900' },
  support: { marginTop: 8, color: '#6B7280', fontSize: 10 },
  supportStrong: { color: '#003B71', fontWeight: '900' },
});
