/**
 * 看护页顶部：宠物切换 + 通知铃铛，对应原型的 .appbar.brandbar 的 pet-switch。
 * 点击宠物区可在多只宠物间切换（Mock：循环切换）。
 */
import React, { useState } from 'react';
import {
  Modal,
  Pressable,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { colors, radius, shadow } from '../theme';
import { PetForm } from './PetForm';
import { Sheet } from './Sheet';
import { useToast } from './Toast';
import { api } from '../mock/api';
import { NotificationItem, Pet } from '../mock/types';

const TONE_BG: Record<NotificationItem['tone'], string> = {
  brand: colors.brandSoft,
  warn: colors.warnSoft,
  accent: colors.accentSoft,
};

export function PetSwitchHeader() {
  const { pets, currentPet, setCurrentPetId, refresh, dataVersion } = usePet();
  const insets = useSafeAreaInsets();
  const toast = useToast();
  const notifs = useAsync(() => api.getNotifications(), [dataVersion]);
  const [open, setOpen] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [read, setRead] = useState(false);

  const notifList = notifs.data ?? [];
  const hasUnread = !read && notifList.length > 0;

  async function onAddPet(draft: Omit<Pet, 'id'>) {
    setAdding(true);
    const pet = await api.addPet(draft);
    setAdding(false);
    setAddOpen(false);
    refresh();
    setCurrentPetId(pet.id);
    toast('已添加宠物', 'check');
  }

  return (
    <View style={[styles.appbar, { paddingTop: insets.top + 8 }]}>
      <View style={styles.row}>
        <TouchableOpacity
          style={styles.petSwitch}
          activeOpacity={0.7}
          onPress={() => setOpen(true)}
        >
          <View style={styles.ava}>
            <Text style={styles.avaText}>{currentPet?.avatar ?? '🐾'}</Text>
          </View>
          <View>
            <Text style={styles.name}>{currentPet?.name ?? '—'}</Text>
            <Text style={styles.meta}>
              {currentPet ? `${currentPet.breed} · ${currentPet.ageYears}岁` : '加载中'}
            </Text>
          </View>
          <Text style={styles.chev}>▾</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.iconbtn}
          activeOpacity={0.7}
          onPress={() => {
            setNotifOpen(true);
            setRead(true);
          }}
        >
          <Text style={styles.iconbtnText}>🔔</Text>
          {hasUnread ? <View style={styles.dot} /> : null}
        </TouchableOpacity>
      </View>

      <Modal transparent visible={open} animationType="fade" onRequestClose={() => setOpen(false)}>
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)}>
          <View style={styles.sheet}>
            <Text style={styles.sheetTitle}>切换宠物</Text>
            {pets.map((p) => {
              const active = p.id === currentPet?.id;
              return (
                <TouchableOpacity
                  key={p.id}
                  style={[styles.petRow, active && styles.petRowActive]}
                  activeOpacity={0.7}
                  onPress={() => {
                    setCurrentPetId(p.id);
                    setOpen(false);
                  }}
                >
                  <Text style={styles.petRowAva}>{p.avatar}</Text>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.petRowName}>{p.name}</Text>
                    <Text style={styles.petRowMeta}>
                      {p.breed} · {p.ageYears}岁
                    </Text>
                  </View>
                  {active ? <Text style={styles.check}>✓</Text> : null}
                </TouchableOpacity>
              );
            })}
            <TouchableOpacity
              style={styles.addRow}
              activeOpacity={0.7}
              onPress={() => {
                setOpen(false);
                setAddOpen(true);
              }}
            >
              <Text style={styles.addPlus}>＋</Text>
              <Text style={styles.addText}>添加宠物</Text>
            </TouchableOpacity>
          </View>
        </Pressable>
      </Modal>

      <PetForm
        visible={addOpen}
        onClose={() => setAddOpen(false)}
        onSubmit={onAddPet}
        submitting={adding}
      />

      <Sheet visible={notifOpen} onClose={() => setNotifOpen(false)} title="通知中心" tall>
        {notifList.length === 0 ? (
          <Text style={styles.notifEmpty}>暂无通知 🐾</Text>
        ) : (
          <View style={{ gap: 10 }}>
            {notifList.map((n) => (
              <View key={n.id} style={[styles.notif, { backgroundColor: TONE_BG[n.tone] }]}>
                <Text style={styles.notifIc}>{n.icon}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={styles.notifTitle}>{n.title}</Text>
                  <Text style={styles.notifDesc}>{n.desc}</Text>
                </View>
                <Text style={styles.notifTime}>{n.time}</Text>
              </View>
            ))}
          </View>
        )}
      </Sheet>
    </View>
  );
}

const styles = StyleSheet.create({
  appbar: {
    backgroundColor: colors.brandSoft,
    paddingHorizontal: 18,
    paddingTop: 6,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: colors.line,
  },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  petSwitch: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  ava: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: '#FFE3D2',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: '#fff',
    ...shadow,
  },
  avaText: { fontSize: 22 },
  name: { fontSize: 16, fontWeight: '700', color: colors.ink },
  meta: { fontSize: 11, color: colors.ink3 },
  chev: { color: colors.ink3, fontSize: 12 },
  iconbtn: {
    width: 38,
    height: 38,
    borderRadius: 12,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconbtnText: { fontSize: 18 },
  dot: {
    position: 'absolute',
    top: 8,
    right: 9,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.danger,
    borderWidth: 2,
    borderColor: colors.card,
  },
  backdrop: { flex: 1, backgroundColor: 'rgba(16,19,26,.35)', justifyContent: 'flex-end' },
  sheet: {
    backgroundColor: colors.card,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: 18,
    paddingBottom: 34,
    gap: 8,
  },
  sheetTitle: { fontSize: 16, fontWeight: '800', color: colors.ink, marginBottom: 6 },
  petRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 12,
    borderRadius: radius.md,
    backgroundColor: colors.bg,
  },
  petRowActive: { backgroundColor: colors.brandSoft },
  petRowAva: { fontSize: 28 },
  petRowName: { fontSize: 15, fontWeight: '700', color: colors.ink },
  petRowMeta: { fontSize: 12, color: colors.ink3, marginTop: 2 },
  check: { color: colors.brandDeep, fontSize: 18, fontWeight: '800' },
  addRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    padding: 12,
    marginTop: 2,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.line,
    borderStyle: 'dashed',
  },
  addPlus: { fontSize: 18, color: colors.brandDeep, fontWeight: '700' },
  addText: { fontSize: 14, fontWeight: '700', color: colors.brandDeep },

  notifEmpty: { fontSize: 13, color: colors.ink3, textAlign: 'center', paddingVertical: 24 },
  notif: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 12,
    padding: 14,
    borderRadius: radius.md,
  },
  notifIc: { fontSize: 20 },
  notifTitle: { fontSize: 14, fontWeight: '700', color: colors.ink },
  notifDesc: { fontSize: 12, color: colors.ink2, marginTop: 2 },
  notifTime: { fontSize: 11, color: colors.ink3 },
});
