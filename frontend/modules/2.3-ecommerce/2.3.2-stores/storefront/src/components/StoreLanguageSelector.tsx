import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useState } from 'react';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';
import { LOCALES } from '../../../../../../shared/i18n/locales.mjs';

export function StoreLanguageSelector() {
  const { locale, enabledLocales, selectLocale } = useStore();
  const brand = useBrand();
  const [open, setOpen] = useState(false);
  if (enabledLocales.length < 2) return null;
  const label = t("storefront.3539c07eee7d69ef55ea");
  return <View style={styles.container}>
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ expanded: open }}
      style={styles.trigger} onPress={() => setOpen(value => !value)}>
      <Text style={{ color: brand.primary }}>{locale.split('-')[0].toUpperCase()}</Text>
    </Pressable>
    {open && <View style={styles.options}>
      {LOCALES.filter(item => enabledLocales.includes(item.code)).map(item => <Pressable key={item.code}
        accessibilityRole="button" accessibilityState={{ selected: item.code === locale }}
        onPress={() => { selectLocale(item.code); setOpen(false); }} style={styles.option}>
        <Text style={{ color: brand.primary, fontWeight: item.code === locale ? '700' : '400' }}>{item.name}</Text>
      </Pressable>)}
    </View>}
  </View>;
}

const styles = StyleSheet.create({
  container: { position: 'relative', zIndex: 40 },
  trigger: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  options: { position: 'absolute', top: 44, right: 0, width: 220, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#D8E2F0' },
  option: { minHeight: 44, padding: 12, justifyContent: 'center' },
});
