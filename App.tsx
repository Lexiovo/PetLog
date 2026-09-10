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
import { ToastProvider } from './src/components/Toast';
import { colors } from './src/theme';
import { Icon, IconName } from './src/components/Icon';
import { CareScreen } from './src/screens/CareScreen';
import { VlogScreen } from './src/screens/VlogScreen';
import { CreateScreen } from './src/screens/CreateScreen';
import { RecordScreen } from './src/screens/RecordScreen';
import { MeScreen } from './src/screens/MeScreen';

type TabDef = { name: string; label: string; icon: IconName; center?: boolean };

const TABS: TabDef[] = [
  { name: 'Care', label: '看护', icon: 'home' },
  { name: 'Vlog', label: 'Vlog', icon: 'film' },
  { name: 'Create', label: '创作', icon: 'sparkles', center: true },
  { name: 'Record', label: '档案', icon: 'clipboard' },
  { name: 'Me', label: '我的', icon: 'user' },
];

const Tab = createBottomTabNavigator();

/** 自定义底部导航，还原原型：中间「创作」为凸起的橘色渐变按钮。 */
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

        if (def.center) {
          return (
            <TouchableOpacity key={route.key} style={styles.tab} activeOpacity={0.8} onPress={onPress}>
              <View style={styles.centerBtn}>
                <Icon name={def.icon} size={24} color="#fff" strokeWidth={2.2} />
              </View>
              <Text style={[styles.tabLabel, focused && styles.tabLabelActive]}>{def.label}</Text>
            </TouchableOpacity>
          );
        }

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
              <Tab.Screen name="Create" component={CreateScreen} />
              <Tab.Screen name="Record" component={RecordScreen} />
              <Tab.Screen name="Me" component={MeScreen} />
            </Tab.Navigator>
          </NavigationContainer>
        </ToastProvider>
      </PetProvider>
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
  centerBtn: {
    width: 46,
    height: 46,
    borderRadius: 16,
    marginTop: -14,
    backgroundColor: colors.brand,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: colors.brand,
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.4,
    shadowRadius: 16,
    elevation: 8,
  },
});
