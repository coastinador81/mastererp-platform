import { useEffect } from 'react';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { Platform, StyleSheet, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { StoreProvider, useStore } from '@/store/StoreProvider';
import { StorefrontSkeleton } from '@/components/StorefrontSkeleton';
import { StoreAssistantHost } from '@/components/Screen';
import { colors, contentWidth } from '@/theme';
import '../src/storefront-theme.css';

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <StoreProvider>
        <StatusBar style="dark" />
        <View style={styles.viewport}>
          <View style={styles.appShell}><StorefrontContent /></View>
        </View>
      </StoreProvider>
    </SafeAreaProvider>
  );
}

function StorefrontContent() {
  const { catalog, loading } = useStore();
  const storeName = catalog?.store.name?.trim();
  useEffect(() => {
    if (Platform.OS === 'web' && typeof document !== 'undefined' && storeName) {
      document.title = storeName;
    }
  }, [storeName]);
  if (!catalog && loading) return <StorefrontSkeleton />;
  return <StoreAssistantHost>
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.surface } }}>
      <Stack.Screen name="product/[id]" options={{ presentation: 'transparentModal', animation: 'slide_from_bottom', contentStyle: { backgroundColor: 'transparent' } }} />
    </Stack>
  </StoreAssistantHost>;
}

const styles = StyleSheet.create({
  viewport: {
    flex: 1,
    alignItems: Platform.OS === 'web' ? 'center' : 'stretch',
    backgroundColor: Platform.OS === 'web' ? colors.canvas : colors.surface,
  },
  appShell: {
    flex: 1,
    width: '100%',
    backgroundColor: colors.surface,
    ...Platform.select({
      web: {
        maxWidth: contentWidth,
        shadowColor: '#202124',
        shadowOpacity: 0.12,
        shadowRadius: 18,
        shadowOffset: { width: 0, height: 0 },
      },
      default: {},
    }),
  },
});
