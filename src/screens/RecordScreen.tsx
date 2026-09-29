import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Card, Chip, SectionTitle } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { PetForm } from '../components/PetForm';
import { AiInsightCard } from '../components/AiInsightCard';
import { AiWeeklyReportCard } from '../components/AiWeeklyReportCard';
import { HealthTrendCard } from '../components/HealthTrendCard';
import { EmptyPetGuide } from '../components/EmptyPetGuide';
import { ModuleSheet } from '../components/ModuleSheet';
import { Field, PrimaryButton, GhostButton, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { HealthModule, Pet } from '../mock/types';

/** 自定义模块可选图标。 */
const MODULE_EMOJIS = ['📁', '🧴', '🛁', '💊', '🦷', '🐾', '📏', '🎓', '✂️', '🩹'];

export function RecordScreen() {
  const { currentPet, currentPetId, dataVersion, refresh, pets, petsLoaded } = usePet();
  const toast = useToast();
  const health = useAsync(() => api.getHealthProfile(currentPetId!), [currentPetId, dataVersion], !!currentPetId);

  const [editPet, setEditPet] = useState(false);
  const [savingPet, setSavingPet] = useState(false);
  const [activeModule, setActiveModule] = useState<HealthModule | null>(null);
  const [newModuleOpen, setNewModuleOpen] = useState(false);

  const sexLabel = currentPet?.sex === 'male' ? '♂' : '♀';

  async function onSavePet(draft: Omit<Pet, 'id'>) {
    if (!currentPetId) return;
    setSavingPet(true);
    await api.updatePet(currentPetId, draft);
    setSavingPet(false);
    setEditPet(false);
    refresh();
    toast('资料已保存', 'check');
  }

  const [exporting, setExporting] = useState(false);

  async function onExportPdf() {
    if (!currentPetId || exporting) return;
    setExporting(true);
    try {
      await api.exportHealthPdf(currentPetId);
      toast('健康档案 PDF 已导出', 'share');
    } catch (e) {
      toast(e instanceof Error ? e.message : '导出失败，请稍后重试');
    } finally {
      setExporting(false);
    }
  }

  function onModulePress(m: HealthModule) {
    if (m.id === 'export') {
      void onExportPdf();
      return;
    }
    setActiveModule(m);
  }

  if (petsLoaded && pets.length === 0) {
    return <EmptyPetGuide onAdded={refresh} />;
  }

  return (
    <>
      <TitleHeader
        title="健康档案"
        sub={`${currentPet?.name ?? ''}的一生数据资产`}
        action="⬆️"
        onAction={onExportPdf}
      />
      <ScreenBody>
        {/* 宠物基础信息 */}
        <TouchableOpacity activeOpacity={0.8} onPress={() => setEditPet(true)}>
          <Card style={styles.profileCard}>
            <View style={styles.ava}>
              <Text style={styles.avaText}>{currentPet?.avatar ?? '🐾'}</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.profileName}>{currentPet?.name ?? '—'}</Text>
              <View style={styles.chipRow}>
                {currentPet ? (
                  <>
                    <Chip label={currentPet.breed} />
                    <Chip label={`${sexLabel} ${currentPet.ageYears}岁`} />
                    <Chip label={`${currentPet.weightKg}kg`} />
                    {currentPet.neutered === true ? <Chip label="已绝育" /> : null}
                  </>
                ) : null}
              </View>
            </View>
            <Text style={styles.editHint}>编辑 ›</Text>
          </Card>
        </TouchableOpacity>

        {/* AI 分析提示 */}
        <AiInsightCard
          insight={health.data?.insight ?? null}
          petId={currentPetId}
          loading={health.loading && !health.data}
          onRegenerated={refresh}
        />

        {/* AI 健康周报 */}
        <AiWeeklyReportCard petId={currentPetId} />

        {/* 健康趋势（体重 / 体温 / 排便） */}
        <SectionTitle title="健康趋势" more="记录体重" onMore={() => {
          const weightMod = health.data?.modules.find((m) => m.id === 'weight');
          if (weightMod) setActiveModule(weightMod);
        }} />
        <HealthTrendCard profile={health.data ?? null} loading={health.loading && !health.data} />

        {/* 档案模块 */}
        <SectionTitle title="档案模块" more="自定义模块" onMore={() => setNewModuleOpen(true)} />
        <View style={styles.recGrid}>
          {(health.data?.modules ?? []).map((m) => (
            <TouchableOpacity
              key={m.id}
              style={styles.recCard}
              activeOpacity={0.75}
              onPress={() => onModulePress(m)}
            >
              <Text style={styles.recEm}>{m.emoji}</Text>
              <Text style={styles.recTitle}>{m.title}</Text>
              <Text style={styles.recDetail}>{m.detail}</Text>
            </TouchableOpacity>
          ))}
          <TouchableOpacity
            style={[styles.recCard, styles.recAdd]}
            activeOpacity={0.7}
            onPress={() => setNewModuleOpen(true)}
          >
            <Text style={styles.recAddEm}>＋</Text>
            <Text style={styles.recAddText}>自定义模块</Text>
          </TouchableOpacity>
        </View>
      </ScreenBody>

      {/* 编辑资料 */}
      <PetForm
        visible={editPet}
        onClose={() => setEditPet(false)}
        pet={currentPet}
        onSubmit={onSavePet}
        submitting={savingPet}
      />

      {/* 模块记录 CRUD（体重 / 体温 / 排便 / 疫苗 / 驱虫 / 饮食 …） */}
      <ModuleSheet
        module={activeModule}
        petId={currentPetId}
        profile={health.data ?? null}
        onClose={() => setActiveModule(null)}
        onChanged={refresh}
      />

      {/* 自定义模块 */}
      <NewModuleSheet
        visible={newModuleOpen}
        onClose={() => setNewModuleOpen(false)}
        onSubmit={async (input) => {
          if (!currentPetId) return;
          await api.addHealthModule(currentPetId, input);
          setNewModuleOpen(false);
          refresh();
          toast('已添加档案模块', 'check');
        }}
      />
    </>
  );
}

function NewModuleSheet({
  visible,
  onClose,
  onSubmit,
}: {
  visible: boolean;
  onClose: () => void;
  onSubmit: (input: { emoji: string; title: string }) => void;
}) {
  const [emoji, setEmoji] = useState(MODULE_EMOJIS[0]);
  const [title, setTitle] = useState('');
  const [seeded, setSeeded] = useState(false);

  if (visible && !seeded) {
    setEmoji(MODULE_EMOJIS[0]);
    setTitle('');
    setSeeded(true);
  }
  if (!visible && seeded) setSeeded(false);

  const valid = title.trim().length > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="自定义模块">
      <Text style={styles.pickLabel}>选择图标</Text>
      <View style={styles.emojiGrid}>
        {MODULE_EMOJIS.map((e) => (
          <TouchableOpacity
            key={e}
            style={[styles.emojiCell, e === emoji && styles.emojiCellOn]}
            activeOpacity={0.7}
            onPress={() => setEmoji(e)}
          >
            <Text style={styles.emojiCellText}>{e}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <Field label="模块名称" value={title} onChangeText={setTitle} placeholder="如 洗护记录 / 训练打卡" autoFocus />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label="添加"
          disabled={!valid}
          onPress={() => onSubmit({ emoji, title: title.trim() })}
        />
      </SheetActions>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  profileCard: { flexDirection: 'row', gap: 14, alignItems: 'center', backgroundColor: '#FFF7F2' },
  ava: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#FFE3D2',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 3,
    borderColor: '#fff',
    ...shadow,
  },
  avaText: { fontSize: 30 },
  profileName: { fontSize: 17, fontWeight: '800', color: colors.ink },
  chipRow: { flexDirection: 'row', gap: 8, marginTop: 6, flexWrap: 'wrap' },
  editHint: { fontSize: 12, color: colors.brandDeep, fontWeight: '600' },

  recGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  recCard: {
    width: '47%',
    flexGrow: 1,
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: 14,
    ...shadow,
  },
  recEm: { fontSize: 22 },
  recTitle: { fontSize: 13, fontWeight: '700', color: colors.ink, marginTop: 6 },
  recDetail: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  recAdd: {
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'transparent',
    borderWidth: 1.5,
    borderColor: colors.line,
    borderStyle: 'dashed',
    shadowOpacity: 0,
    elevation: 0,
  },
  recAddEm: { fontSize: 22, color: colors.brandDeep, fontWeight: '700' },
  recAddText: { fontSize: 13, fontWeight: '700', color: colors.brandDeep, marginTop: 4 },

  pickLabel: { fontSize: 13, fontWeight: '700', color: colors.ink2, marginBottom: 8 },
  emojiGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 16 },
  emojiCell: {
    width: 46,
    height: 46,
    borderRadius: radius.md,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: 'transparent',
  },
  emojiCellOn: { borderColor: colors.brandDeep, backgroundColor: colors.brandSoft },
  emojiCellText: { fontSize: 24 },
});
