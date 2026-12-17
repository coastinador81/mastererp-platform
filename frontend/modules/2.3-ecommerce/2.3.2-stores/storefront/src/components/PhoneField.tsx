import Ionicons from '@expo/vector-icons/Ionicons';
import { useMemo, useState } from 'react';
import { FlatList, Modal, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useBrand } from '../brand';
import { isPortugueseStore, storeCopy as t, storeLocale } from '../storefront-copy';
import { colors, radii } from '../theme';
import type { PhoneCountry } from '../types';
import { PHONE_COUNTRIES, phoneCountryFlag } from '../../../../../../shared/phone/phone-countries.mjs';
import { useReducedMotion } from './useReducedMotion';

type Props = { disabled?: boolean; value: string; country: string;
  onChangeText: (value: string) => void; onCountryChange: (country: string) => void };

const searchKey = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase().trim();
const countryName = (item: PhoneCountry) => isPortugueseStore ? item.namePt : item.nameEs;

export function PhoneField({ value, country, onChangeText, onCountryChange, disabled = false }: Props) {
  const countries = PHONE_COUNTRIES;
  const locale = storeLocale();
  const brand = useBrand();
  const reducedMotion = useReducedMotion();
  const [open, setOpen] = useState(false), [query, setQuery] = useState('');
  const selected = countries.find(item => item.country === country);
  const digits = value.replace(/[\s().-]/g, '');
  const national = selected && digits.startsWith('+' + selected.callingCode) ? digits.slice(selected.callingCode.length + 1) : value;
  const matches = useMemo(() => countries.filter(item => searchKey(`${countryName(item)} ${item.country} +${item.callingCode}`).includes(searchKey(query)))
    .sort((a, b) => countryName(a).localeCompare(countryName(b), locale)), [countries, query, locale]);
  const wrongPrefix = Boolean(selected && digits.startsWith('+') && !digits.startsWith('+' + selected.callingCode));
  const hint = wrongPrefix ? t("storefront.b299b10b20a7f92669db")
    : t("storefront.895ff3d120b204f0daf4");
  return <View style={styles.field}>
    <Text style={styles.label}>{t("storefront.b8090ca4090389ab8483")}</Text>
    <View style={styles.row}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${t("storefront.ed4fe3ec39ebe1d9d5e6")}: ${selected ? countryName(selected) : country}`}
        disabled={disabled} accessibilityState={{ expanded: open, disabled }} style={styles.prefix}
        onPress={() => { setQuery(''); setOpen(true); }}>
        {selected && <Text accessible={false} style={styles.flag}>{phoneCountryFlag(selected.country)}</Text>}
        <Text style={styles.prefixText}>{selected ? `${selected.country} +${selected.callingCode}` : t("storefront.7cea5a3e9131bbacff26")}</Text>
        <Ionicons name="chevron-down" size={15} color={brand.primaryDark} />
      </Pressable>
      <TextInput editable={!disabled} accessibilityLabel={t("storefront.2e70b8393b01037665ed")} keyboardType="phone-pad" autoComplete="tel-national"
        value={national} onChangeText={onChangeText} maxLength={40} placeholder={t("storefront.6c0105c0fe11c41c75b0")} style={styles.input} />
    </View>
    <Text accessibilityLiveRegion="polite" style={[styles.hint, wrongPrefix && { color: colors.danger }]}>{hint}</Text>

    <Modal visible={open} transparent animationType={reducedMotion ? 'none' : 'fade'} onRequestClose={() => setOpen(false)}>
      <View style={styles.backdrop}><View accessibilityViewIsModal style={styles.dialog}>
        <View style={styles.heading}><Text accessibilityRole="header" style={styles.title}>{t("storefront.a375a466133d5acb0930")}</Text><Pressable accessibilityRole="button" accessibilityLabel={t("storefront.0df099fe9b9c8c8b0fad")} style={styles.close} onPress={() => setOpen(false)}><Ionicons name="close" size={22} color={brand.primaryDark} /></Pressable></View>
        <TextInput autoFocus accessibilityLabel={t("storefront.e4fa45b63b7de6780002")} placeholder={t("storefront.f3c081546fe9157b7078")} value={query} onChangeText={setQuery} style={styles.search} />
        <FlatList style={styles.options} data={matches} keyExtractor={item => item.country} keyboardShouldPersistTaps="handled"
          ListEmptyComponent={<Text style={styles.hint}>{t("storefront.2c2fc6cf8f00b56c4268")}</Text>}
          renderItem={({ item }) => <Pressable accessibilityRole="button" accessibilityLabel={`${countryName(item)}, ${item.country}, +${item.callingCode}`} accessibilityState={{ selected: item.country === country }} style={styles.option}
            onPress={() => { onChangeText(national); onCountryChange(item.country); setOpen(false); }}>
            <Text accessible={false} style={styles.flag}>{phoneCountryFlag(item.country)}</Text><Text style={styles.name}>{countryName(item)} <Text style={styles.countryCode}>{item.country}</Text></Text><Text style={styles.prefixText}>+{item.callingCode}</Text>
            {item.country === country && <Ionicons name="checkmark" size={18} color={brand.primaryDark} />}
          </Pressable>} />
      </View></View>
    </Modal>
  </View>;
}

const styles = StyleSheet.create({
  flag: { fontSize: 21, lineHeight: 26 }, countryCode: { color: colors.muted, fontSize: 11 },
  field: { gap: 6 }, label: { color: colors.text, fontSize: 12, fontWeight: '800' },
  row: { flexDirection: 'row', gap: 8 }, prefix: { minHeight: 50, paddingHorizontal: 10, flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, backgroundColor: colors.canvas },
  prefixText: { color: colors.ink, fontSize: 14 }, input: { flex: 1, minWidth: 0, minHeight: 50, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, paddingHorizontal: 12, color: colors.ink, backgroundColor: colors.canvas },
  hint: { color: colors.muted, fontSize: 12, lineHeight: 18 }, backdrop: { flex: 1, backgroundColor: '#00000066', alignItems: 'center', justifyContent: 'center', padding: 16 },
  dialog: { width: '100%', maxWidth: 420, height: '80%', backgroundColor: colors.surface, borderRadius: 20, padding: 16, gap: 12 },
  options: { flex: 1, minHeight: 0 },
  heading: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, title: { color: colors.ink, fontSize: 19, fontWeight: '700' }, close: { width: 44, height: 44, justifyContent: 'center', alignItems: 'center' },
  search: { minHeight: 48, paddingHorizontal: 12, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, color: colors.ink },
  option: { minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 12, borderBottomWidth: 1, borderBottomColor: colors.line, paddingVertical: 10 }, name: { flex: 1, color: colors.ink, fontSize: 14 },
});
