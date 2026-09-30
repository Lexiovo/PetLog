/**
 * 瞬时反馈 Toast：在 App 顶层挂 <ToastProvider>，任意处 useToast() 触发。
 * 顶部滑入的小胶囊，~1.8s 自动消失。纯前端反馈，不落数据。
 */
import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { Animated, Platform, StyleSheet, Text, View } from 'react-native';
import { colors, radius, shadowLg } from '../theme';
import { Icon, IconName } from './Icon';

type ToastCtx = (message: string, icon?: IconName) => void;

const Ctx = createContext<ToastCtx | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toast, setToast] = useState<{ message: string; icon?: IconName } | null>(null);
  const opacity = useRef(new Animated.Value(0)).current;
  const translateY = useRef(new Animated.Value(-16)).current;
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const show = useCallback<ToastCtx>(
    (message, icon) => {
      if (timer.current) clearTimeout(timer.current);
      setToast({ message, icon });
      opacity.setValue(0);
      translateY.setValue(-16);
      Animated.parallel([
        Animated.timing(opacity, { toValue: 1, duration: 180, useNativeDriver: Platform.OS !== 'web' }),
        Animated.timing(translateY, { toValue: 0, duration: 180, useNativeDriver: Platform.OS !== 'web' }),
      ]).start();
      timer.current = setTimeout(() => {
        Animated.parallel([
          Animated.timing(opacity, { toValue: 0, duration: 200, useNativeDriver: Platform.OS !== 'web' }),
          Animated.timing(translateY, { toValue: -16, duration: 200, useNativeDriver: Platform.OS !== 'web' }),
        ]).start(() => setToast(null));
      }, 1800);
    },
    [opacity, translateY],
  );

  useEffect(() => {
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  return (
    <Ctx.Provider value={show}>
      {children}
      {toast ? (
        <View pointerEvents="none" style={styles.wrap}>
          <Animated.View style={[styles.toast, { opacity, transform: [{ translateY }] }]}>
            {toast.icon ? <Icon name={toast.icon} size={16} color="#FFFFFF" strokeWidth={2.4} /> : null}
            <Text style={styles.text}>{toast.message}</Text>
          </Animated.View>
        </View>
      ) : null}
    </Ctx.Provider>
  );
}

export function useToast() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useToast 必须在 ToastProvider 内使用');
  return ctx;
}

const styles = StyleSheet.create({
  wrap: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    alignItems: 'center',
    paddingTop: Platform.OS === 'web' ? 24 : 60,
  },
  toast: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: 'rgba(45,40,34,.94)',
    paddingHorizontal: 16,
    paddingVertical: 11,
    borderRadius: radius.pill,
    maxWidth: '86%',
    ...shadowLg,
  },
  text: { color: '#FFFFFF', fontSize: 14, fontWeight: '600' },
});
