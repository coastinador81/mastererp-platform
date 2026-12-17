import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useState } from 'react';
import { Animated, Pressable, StyleSheet, type StyleProp, type ViewStyle } from 'react-native';
import { useReducedMotion } from './useReducedMotion';

type Props = { selected: boolean; label: string; color: string; onPress: () => void; style?: StyleProp<ViewStyle> };

export function FavoriteButton({ selected, label, color, onPress, style }: Props) {
  const [scale] = useState(() => new Animated.Value(1));
  const reducedMotion = useReducedMotion();
  useEffect(() => () => { scale.stopAnimation(); }, [scale]);
  const press = () => {
    onPress();
    scale.stopAnimation(); scale.setValue(1);
    if (!reducedMotion) Animated.sequence([
      Animated.timing(scale, { toValue: 1.18, duration: 120, useNativeDriver: true }),
      Animated.spring(scale, { toValue: 1, friction: 5, useNativeDriver: true }),
    ]).start();
  };
  return <Animated.View style={[styles.shell, style, { transform: [{ scale }] }]}>
    <Pressable style={styles.button} accessibilityRole="button" accessibilityLabel={label}
      accessibilityState={{ selected }} onPress={press}>
      <Ionicons name={selected ? 'heart' : 'heart-outline'} size={26} color={selected ? '#c92d32' : color} />
    </Pressable>
  </Animated.View>;
}

const styles = StyleSheet.create({
  shell: { width: 44, height: 44, justifyContent: 'center', alignItems: 'center' },
  button: { width: '100%', height: '100%', justifyContent: 'center', alignItems: 'center' },
});
