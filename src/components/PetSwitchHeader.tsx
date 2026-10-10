/**
 * 看护页顶部：品牌行 + 宠物简介 + 通知铃铛。
 * 点宠物区（大头像行 / 右上小胶囊）弹出切换宠物；点铃铛开通知中心 —— 交互保持不变。
 */
import React, { useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { colors, radius, shadow } from '../theme';
import { PetForm } from './PetForm';
import { Sheet } from './Sheet';
import { useToast } from './Toast';
import { api } from '../mock/api';
import { NotificationItem, Pet } from '../mock/types';
import { Icon } from './Icon';
import { Avatar } from './Avatar';
import { CatMark, DoodleCat, EmptyHint } from './Deco';

const TONE_BG: Record<NotificationItem['tone'], string> = {
  brand: colors.brandTint,
  warn: colors.brandSoft,
  accent: colors.brandLine,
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

  const notifList = notifs.data ?? [];
  // 有任一未读消息时显示小红点（read 字段来自后端；本地模式无 read 视为已读）
  const hasUnread = notifList.some((n) => n.read === false);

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
    <View style={[styles.appbar, { paddingTop: insets.top + 10 }]}>
      {/* 品牌行 */}
      <View style={styles.brandRow}>
        <View style={styles.brandLeft}>
          <CatMark size={28} color={colors.ink} />
          <Text style={styles.brandName}>PetLog</Text>
        </View>
        <View style={styles.brandRight}>
          {/* 小宠物胶囊：同样打开切换宠物 */}
          <TouchableOpacity style={styles.petPill} activeOpacity={0.7} onPress={() => setOpen(true)}>
            <View style={styles.pillAva}>
              <Avatar value={currentPet?.avatar} size={28} bg={colors.card} />
            </View>
            <Icon name="chevron-down" size={13} color={colors.ink2} strokeWidth={2} />
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.iconbtn}
            activeOpacity={0.7}
            onPress={() => {
              setNotifOpen(true);
              // 打开通知中心即标记全部已读（真实落库）
              void api.markAllNotificationsRead().then(() => notifs.reload());
            }}
          >
            <Icon name="bell" size={21} color={colors.ink} strokeWidth={1.7} />
            {hasUnread ? <View style={styles.dot} /> : null}
          </TouchableOpacity>
        </View>
      </View>

      {/* 宠物简介行：右侧只留一只小猫涂鸦点缀，不再撑出大块留白 */}
      <View style={styles.petRow}>
        <TouchableOpacity style={styles.petSwitch} activeOpacity={0.7} onPress={() => setOpen(true)}>
          <Avatar value={currentPet?.avatar} size={56} bg={colors.brandSoft} ring={colors.card} style={styles.ava} />
          <View style={{ flex: 1 }}>
            <Text style={styles.name}>{currentPet?.name ?? '—'}</Text>
            <Text style={styles.meta}>
              {currentPet
                ? `${currentPet.breed} · ${currentPet.ageYears}岁 · ${currentPet.sex === 'male' ? '弟弟' : '妹妹'}`
                : '加载中'}
            </Text>
          </View>
        </TouchableOpacity>
        <DoodleCat variant="peek" width={56} height={34} color={colors.ink3} strokeWidth={1.8} />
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
                  style={[styles.petItem, active && styles.petItemActive]}
                  activeOpacity={0.7}
                  onPress={() => {
                    setCurrentPetId(p.id);
                    setOpen(false);
                  }}
                >
                  <View style={[styles.petItemAva, active && styles.petItemAvaOn]}>
                    <Avatar value={p.avatar} size={58} bg={colors.brandSoft} />
                  </View>
                  <Text style={styles.petItemName}>{p.name}</Text>
                  <Text style={styles.petItemMeta}>{p.ageYears}岁 · {p.breed}</Text>
                  {active ? (
                    <View style={styles.checkDot}>
                      <Icon name="check" size={12} color="#FFFFFF" strokeWidth={3} />
                    </View>
                  ) : null}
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
              <View style={styles.petItemAva}>
                <Icon name="plus" size={20} color={colors.ink3} strokeWidth={2} />
              </View>
              <Text style={styles.petItemName}>添加宠物</Text>
              <Text style={styles.petItemMeta}>记录更多陪伴</Text>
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
          <EmptyHint text="暂无通知" width={96} />
        ) : (
          <View style={{ gap: 10 }}>
            {notifList.map((n) => (
              <View key={n.id} style={[styles.notif, { backgroundColor: TONE_BG[n.tone] }]}>
                <Icon name={n.icon} size={20} color={colors.brandDeep} strokeWidth={1.8} />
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
    backgroundColor: colors.bg,
    paddingHorizontal: 20,
    paddingTop: 6,
    paddingBottom: 6,
  },

  brandRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 10,
  },
  brandLeft: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  brandName: { fontSize: 19, fontWeight: '800', color: colors.ink, letterSpacing: -0.3, lineHeight: 22 },
  brandRight: { flexDirection: 'row', alignItems: 'center', gap: 10 },

  petPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: colors.neutralSoft,
    borderRadius: radius.pill,
    paddingVertical: 3,
    paddingLeft: 3,
    paddingRight: 8,
    borderWidth: 1,
    borderColor: colors.line,
  },
  pillAva: { overflow: 'hidden', borderRadius: 14 },

  iconbtn: {
    width: 40,
    height: 40,
    borderRadius: radius.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dot: {
    position: 'absolute',
    top: 8,
    right: 8,
    width: 9,
    height: 9,
    borderRadius: 5,
    backgroundColor: colors.brand,
    borderWidth: 2,
    borderColor: colors.bg,
  },

  petRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  petSwitch: { flexDirection: 'row', alignItems: 'center', gap: 12, flex: 1 },
  ava: {
    borderRadius: 28,
    ...shadow,
  },
  name: { fontSize: 22, fontWeight: '800', color: colors.ink, letterSpacing: -0.4 },
  meta: { fontSize: 12, color: colors.ink2, marginTop: 2 },

  backdrop: { flex: 1, backgroundColor: 'rgba(45,40,34,.38)', justifyContent: 'flex-end' },
  sheet: {
    backgroundColor: colors.card,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    padding: 20,
    paddingBottom: 36,
    gap: 12,
  },
  sheetTitle: { fontSize: 19, fontWeight: '800', color: colors.ink, marginBottom: 6 },
  petItem: {
    alignItems: 'center',
    paddingVertical: 12,
    paddingHorizontal: 10,
    borderRadius: radius.lg,
    backgroundColor: colors.neutralSoft,
  },
  petItemActive: {
    backgroundColor: colors.brandTint,
    borderWidth: 1.5,
    borderColor: colors.brand,
  },
  petItemAva: {
    width: 58,
    height: 58,
    borderRadius: 29,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 8,
  },
  petItemAvaOn: { borderWidth: 2, borderColor: colors.brand },
  petItemName: { fontSize: 14, fontWeight: '800', color: colors.ink },
  petItemMeta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  checkDot: {
    position: 'absolute',
    top: 10,
    right: 10,
    width: 20,
    height: 20,
    borderRadius: 10,
    backgroundColor: colors.brand,
    alignItems: 'center',
    justifyContent: 'center',
  },
  addRow: {
    alignItems: 'center',
    paddingVertical: 12,
    paddingHorizontal: 10,
    borderRadius: radius.lg,
    borderWidth: 1.5,
    borderColor: colors.line,
    borderStyle: 'dashed',
    marginTop: 2,
  },

  notif: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 12,
    padding: 14,
    borderRadius: radius.md,
  },
  notifTitle: { fontSize: 14, fontWeight: '700', color: colors.ink },
  notifDesc: { fontSize: 12, color: colors.ink2, marginTop: 2 },
  notifTime: { fontSize: 11, color: colors.ink3 },
});
