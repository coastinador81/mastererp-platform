import Ionicons from '@expo/vector-icons/Ionicons';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useBrand } from '../brand';

type SmartSearchProps = {
  value: string;
  onChangeText: (value: string) => void;
  onSearch?: () => void;
  placeholder?: string;
  presentation?: 'home' | 'catalog';
  grocery?: boolean;
};

export function SmartSearch({ value, onChangeText, onSearch, placeholder = 'Buscar productos o marcas', presentation = 'catalog', grocery = false }: SmartSearchProps) {
  const home = presentation === 'home';
  const brand = useBrand();
  return <View style={[styles.shell, home && styles.homeShell, home && { backgroundColor: brand.primarySoft, borderColor: brand.primary }]}>
    {home ? <><Text style={[styles.title, { color: brand.primaryInk }]}>Buscar productos</Text><Text style={[styles.hint, { color: brand.primaryDark }]}>{grocery ? 'Busca un producto, marca o categoría.' : 'Busca por producto, marca o categoría.'}</Text></> : null}
    <View style={[styles.inputRow, home && styles.homeInputRow]}>
      <Ionicons name="search-outline" size={home ? 18 : 20} color={home ? brand.primaryDark : '#69726e'} />
      <TextInput value={value} onChangeText={onChangeText} onSubmitEditing={onSearch} returnKeyType="search" placeholder={placeholder} placeholderTextColor="#87938c" style={[styles.input, home && styles.homeInput]} accessibilityLabel="Buscar productos o ingredientes" />
      {home && value ? <Pressable style={styles.clearButton} onPress={() => onChangeText('')} accessibilityLabel="Limpiar búsqueda"><Ionicons name="close-circle" size={19} color="#738078" /></Pressable> : null}
      {home && onSearch ? <Pressable style={[styles.searchButton, { backgroundColor: brand.primary }]} onPress={onSearch} accessibilityLabel="Buscar"><Text style={[styles.searchButtonText, { color: brand.primaryDark }]}>Buscar</Text></Pressable> : null}
    </View>
  </View>;
}

const styles = StyleSheet.create({
  shell: { flex: 1 },
  homeShell: { padding: 13, borderWidth: 1, borderColor: '#dce7d4', borderRadius: 18, backgroundColor: '#fff' },
  title: { color: '#1c7032', fontSize: 15, fontWeight: '900', letterSpacing: -.3 },
  hint: { color: '#477560', fontSize: 11, fontWeight: '600' },
  inputRow: { minHeight: 50, paddingHorizontal: 14, borderRadius: 16, backgroundColor: '#f4f6f4', flexDirection: 'row', alignItems: 'center', gap: 8 },
  homeInputRow: { minHeight: 48, marginTop: 9, paddingLeft: 12, paddingRight: 5, borderWidth: 1, borderColor: '#dceadd', borderRadius: 13, backgroundColor: '#fff', gap: 8 },
  input: { flex: 1, minWidth: 0, color: '#18201e', fontSize: 14, outlineStyle: 'none' } as never,
  homeInput: { color: '#12362b', fontSize: 12 },
  clearButton: { width: 32, height: 38, alignItems: 'center', justifyContent: 'center' },
  searchButton: { minWidth: 66, minHeight: 38, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 12, borderRadius: 10, backgroundColor: '#acc70d' },
  searchButtonText: { color: '#1c7032', fontSize: 11, fontWeight: '900' },
});
