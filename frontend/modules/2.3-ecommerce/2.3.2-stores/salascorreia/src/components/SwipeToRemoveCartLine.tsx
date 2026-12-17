import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useRef, useState, type PropsWithChildren } from 'react';
import { Animated, Platform, StyleSheet, View, type ViewStyle } from 'react-native';
import { usePanResponder } from './usePanResponder';
import { useReducedMotion } from './useReducedMotion';
import { shouldRemoveCartLine } from '../cart-remove-gesture.mjs';

/** Only horizontal gestures claim the row; vertical movement belongs to page scroll. */
export function SwipeToRemoveCartLine({children,onRemove}:PropsWithChildren<{onRemove:()=>void}>) {
  const [x]=useState(()=>new Animated.Value(0));
  const width=useRef(320), busy=useRef(false), skip=useRef(false), mounted=useRef(true);
  const reduced=useReducedMotion();
  useEffect(()=>{mounted.current=true;return ()=>{mounted.current=false;x.stopAnimation();};},[x]);
  const reset=()=>Animated.timing(x,{toValue:0,duration:reduced?0:180,useNativeDriver:true}).start();
  const responder=usePanResponder({
    onStartShouldSetPanResponder:event=>{
      skip.current=Platform.OS==='web' && event.target instanceof Element && Boolean(event.target.closest('button,[role="button"],a,input'));
      return false;
    },
    onMoveShouldSetPanResponder:(_,g)=>!busy.current && !skip.current && g.dx < -12 && Math.abs(g.dx)>Math.abs(g.dy)*1.4,
    onPanResponderMove:(_,g)=>{if(!busy.current)x.setValue(Math.min(0,g.dx));},
    onPanResponderTerminationRequest:()=>false,
    onPanResponderTerminate:reset,
    onPanResponderRelease:(_,g)=>{
      if(busy.current)return;
      if(!shouldRemoveCartLine(g.dx,g.dy,g.vx,width.current)){reset();return;}
      busy.current=true;
      Animated.timing(x,{toValue:-width.current,duration:reduced?0:200,useNativeDriver:true}).start(({finished})=>{
        if(!finished || !mounted.current)return;
        try{onRemove();}catch{busy.current=false;reset();}
      });
    },
  });
  return <View style={styles.root} onLayout={event=>{width.current=event.nativeEvent.layout.width;}}>
    <View pointerEvents="none" accessibilityElementsHidden style={styles.reveal}><Ionicons name="trash-outline" size={22} color="#fff" /></View>
    <Animated.View {...responder.panHandlers} style={[styles.row,{transform:[{translateX:x}]}]}>{children}</Animated.View>
  </View>;
}
const styles=StyleSheet.create({
  root:{overflow:'hidden',borderRadius:18,backgroundColor:'#E00000'},
  reveal:{...StyleSheet.absoluteFill,alignItems:'flex-end',justifyContent:'center',paddingRight:22},
  row:{width:'100%',...(Platform.OS==='web'?{touchAction:'pan-y'}:{})} as ViewStyle,
});
