import Ionicons from '@expo/vector-icons/Ionicons';
import { createElement, useEffect, useState } from 'react';
import { Animated, Platform, StyleSheet } from 'react-native';
import { motion } from '../theme';
import { useReducedMotion } from './useReducedMotion';

/** Mount only after a server-confirmed result. Renders never restart the animation. */
export function AnimatedCheck() {
  const reduced = useReducedMotion();
  const [progress] = useState(() => new Animated.Value(0));
  useEffect(() => {
    const animation = Animated.timing(progress, { toValue: 1, duration: reduced ? 0 : motion.confirmation, useNativeDriver: Platform.OS !== 'web' });
    animation.start(); return () => animation.stop();
  }, [progress, reduced]);
  if (Platform.OS === 'web') return createElement('svg', { width: 96, height: 96, viewBox: '0 0 96 96', 'aria-hidden': true, focusable: false },
    createElement('circle', { cx: 48, cy: 48, r: 43, fill: '#EAF5E6' }),
    createElement('circle', { cx: 48, cy: 48, r: 32, fill: '#247A23' }),
    createElement('path', { className: 'storefront-confirmation-check', d: 'M33 48l10 10 21-23', fill: 'none', stroke: '#fff', strokeWidth: 5, strokeLinecap: 'round', strokeLinejoin: 'round' }));
  return <Animated.View style={[styles.check, { opacity: progress, transform: [{ scale: reduced ? 1 : progress.interpolate({ inputRange: [0, 1], outputRange: [.9, 1] }) }] }]}><Ionicons name="checkmark" size={44} color="#fff" /></Animated.View>;
}
const styles = StyleSheet.create({ check: { width: 80, height: 80, borderRadius: 40, alignItems: 'center', justifyContent: 'center', backgroundColor: '#247A23' } });
