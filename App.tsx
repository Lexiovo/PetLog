import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { NavigationContainer } from '@react-navigation/native';
import {
  BottomTabBarProps,
  createBottomTabNavigator,
} from '@react-navigation/bottom-tabs';
import {
  SafeAreaProvider,
  useSafeAreaInsets,
} from 'react-native-safe-area-context';

import { PetProvider } from './src/context/PetContext';
import { AuthProvider } from './src/context/AuthContext';
import { AuthGate } from './src/components/AuthGate';
import { ToastProvider } from './src/components/Toast';
import { colors } from './src/theme';
import { Icon, IconName } from './src/components/Icon';
import { CareScreen } from './src/screens/CareScreen';
import { VlogScreen } from './src/screens/VlogScreen';
import { RecordScreen } from './src/screens/RecordScreen';
import { MeScreen } from './src/screens/MeScreen';

type TabDef = { name: string; label: string; icon: IconName };

const TABS: TabDef[] = [
  { name: 'Care', label: '看护', icon: 'home' },
  { name: 'Vlog', label: 'Vlog', icon: 'film' },
  { name: 'Record', label: '档案', icon: 'clipboard' },
  { name: 'Me', label: '我的', icon: 'user' },
];

const Tab = createBottomTabNavigator();

/** 自定义底部导航。 */
function TabBar({ state, navigation }: BottomTabBarProps) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.tabbar, { paddingBottom: Math.max(insets.bottom, 10) }]}>
      {state.routes.map((route, index) => {
        const def = TABS.find((t) => t.name === route.name)!;
        const focused = state.index === index;
        const onPress = () => {
          const event = navigation.emit({
            type: 'tabPress',
            target: route.key,
            canPreventDefault: true,
          });
          if (!focused && !event.defaultPrevented) navigation.navigate(route.name);
        };

        return (
          <TouchableOpacity key={route.key} style={styles.tab} activeOpacity={0.7} onPress={onPress}>
            <Icon
              name={def.icon}
              size={22}
              color={focused ? colors.brandDeep : colors.ink3}
              strokeWidth={focused ? 2.4 : 2}
            />
            <Text style={[styles.tabLabel, focused && styles.tabLabelActive]}>{def.label}</Text>
          </TouchableOpacity>
        );
      })}
    </View>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <AuthProvider>
        <AuthGate>
        <PetProvider>
          <ToastProvider>
            <NavigationContainer>
              <StatusBar style="dark" />
              <Tab.Navigator
                tabBar={(props) => <TabBar {...props} />}
                screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: colors.bg } }}
              >
                <Tab.Screen name="Care" component={CareScreen} />
                <Tab.Screen name="Vlog" component={VlogScreen} />
                <Tab.Screen name="Record" component={RecordScreen} />
                <Tab.Screen name="Me" component={MeScreen} />
              </Tab.Navigator>
            </NavigationContainer>
          </ToastProvider>
        </PetProvider>
        </AuthGate>
      </AuthProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  tabbar: {
    flexDirection: 'row',
    backgroundColor: 'rgba(255,255,255,.98)',
    borderTopWidth: 1,
    borderTopColor: colors.line,
    paddingTop: 8,
    paddingHorizontal: 6,
  },
  tab: { flex: 1, alignItems: 'center', justifyContent: 'flex-end', gap: 4, paddingVertical: 6 },
  tabLabel: { fontSize: 10, fontWeight: '600', color: colors.ink3 },
  tabLabelActive: { color: colors.brandDeep },
});
