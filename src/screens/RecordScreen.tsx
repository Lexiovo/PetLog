import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Card, Chip, SectionTitle } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { PetForm } from '../components/PetForm';
import { AiInsightCard } from '../components/AiInsightCard';
import { AiHealthAssistantCard } from '../components/AiHealthAssistantCard';
import { AnalysisHistorySheet } from '../components/AnalysisHistorySheet';
import { HealthTrendCard } from '../components/HealthTrendCard';
import { EmptyPetGuide } from '../components/EmptyPetGuide';
import { ModuleSheet } from '../components/ModuleSheet';
import { Field, PrimaryButton, GhostButton, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { Avatar } from '../components/Avatar';
import { Icon } from '../components/Icon';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { HealthModule, Pet } from '../mock/types';

/** 自定义模块可选图标（线性图标名）。 */
const MODULE_ICONS = ['folder', 'droplet', 'bowl', 'pill', 'heart', 'paw', 'scale', 'stethoscope', 'scissors', 'shield'];

export function RecordScreen() {
  const { currentPet, currentPetId, dataVersion, refresh, pets, petsLoaded } = usePet();
  const toast = useToast();
  const health = useAsync(() => api.getHealthProfile(currentPetId!), [currentPetId, dataVersion], !!currentPetId);

  const [editPet, setEditPet] = useState(false);
  const [savingPet, setSavingPet] = useState(false);
  const [activeModule, setActiveModule] = useState<HealthModule | null>(null);
  const [newModuleOpen, setNewModuleOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);

  // 「较上次 ±x.x」：取历史里第二条 analysis 的评分（最新在前）
  const insightHistory = (health.data?.history ?? []).filter((h) => h.kind === 'insight');
  const prevScore = insightHistory.length >= 2 ? insightHistory[1].payload.score : null;

  /** AI 识别便便后一键写入排便档案。 */
  function onRecordPoop(score: number) {
    if (!currentPetId) return;
    api
      .addHealthRecord(currentPetId, {
        moduleId: 'poop',
        kind: 'poop',
        title: 'AI 识别排便',
        date: new Date().toISOString().slice(0, 10),
        stoolScore: Math.min(5, Math.max(1, Math.round(score))) as 1 | 2 | 3 | 4 | 5,
      })
      .then(() => refresh());
  }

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
        action="export"
        actionLabel="一键导出"
        onAction={onExportPdf}
        mark="bar"
        serif
      />
      <ScreenBody>
        {/* 宠物基础信息 */}
        <TouchableOpacity activeOpacity={0.8} onPress={() => setEditPet(true)}>
          <Card style={styles.profileCard}>
            <View style={styles.avaWrap}>
              {/* 头像描边交给 Avatar 自己画，外层不再用 border 内缩裁图 */}
              <View style={styles.ava}>
                <Avatar
                  value={currentPet?.avatar}
                  size={80}
                  rounded={radius.lg}
                  bg={colors.brandSoft}
                  ring={colors.card}
                />
              </View>
              <View style={styles.avaDot} />
            </View>
            <View style={{ flex: 1 }}>
              <View style={styles.nameRow}>
                <Text style={styles.profileName}>{currentPet?.name ?? '—'}</Text>
                <Text style={styles.editHint}>编辑资料 ›</Text>
              </View>
              {currentPet ? <Text style={styles.breedLine}>{currentPet.breed}</Text> : null}
              <View style={styles.chipRow}>
                {currentPet ? (
                  <>
                    <Chip label={`${currentPet.ageYears}岁`} />
                    <Chip label={`${currentPet.weightKg}kg`} />
                    <Chip label={currentPet.sex === 'male' ? '弟弟' : '妹妹'} />
                    {currentPet.neutered === true ? <Chip label="已绝育" /> : null}
                  </>
                ) : null}
              </View>
            </View>
          </Card>
        </TouchableOpacity>

        {/* ② AI 解读：结论优先——「查一眼」先知道好不好，再往下看证据 */}
        <SectionTitle
          title="健康解读"
          more="历史分析"
          onMore={() => setHistoryOpen(true)}
          style={{ marginTop: 8 }}
          doodle
        />
        <AiInsightCard
          insight={health.data?.insight ?? null}
          petId={currentPetId}
          loading={health.loading && !health.data}
          prevScore={prevScore}
          onRegenerated={refresh}
        />

        {/* ③ 健康数据：体重趋势 + 档案底账 */}
        <SectionTitle title="体重趋势" more="记录体重" doodle onMore={() => {
          const weightMod = health.data?.modules.find((m) => m.id === 'weight');
          if (weightMod) setActiveModule(weightMod);
        }} />
        <HealthTrendCard profile={health.data ?? null} loading={health.loading && !health.data} />

        {/* 档案记录：唯一「自定义模块」入口在宫格末尾的 ＋ */}
        <SectionTitle title="档案记录" doodle />
        <View style={styles.recGrid}>
          {(health.data?.modules ?? []).map((m) => (
            <TouchableOpacity
              key={m.id}
              style={styles.recCard}
              activeOpacity={0.75}
              onPress={() => onModulePress(m)}
            >
              <Icon name={m.emoji} size={22} color={colors.brandDeep} strokeWidth={1.8} />
              <Text style={styles.recTitle}>{m.title}</Text>
              <Text style={styles.recDetail}>{m.detail}</Text>
            </TouchableOpacity>
          ))}
          <TouchableOpacity
            style={[styles.recCard, styles.recAdd]}
            activeOpacity={0.7}
            onPress={() => setNewModuleOpen(true)}
          >
            <View style={styles.recAddIcon}>
              <Icon name="plus" size={20} color={colors.brandDeep} strokeWidth={2.2} />
            </View>
            <Text style={styles.recAddText}>自定义模块</Text>
          </TouchableOpacity>
        </View>

        {/* ④ AI 求助：看完证据再决定要不要发起问诊/识别（卡自带标题，不再套 SectionTitle） */}
        <View style={{ marginTop: 8 }}>
          <AiHealthAssistantCard petId={currentPetId} onRecordPoop={onRecordPoop} />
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

      {/* 分析历史 / 对比 / 周报 */}
      <AnalysisHistorySheet
        visible={historyOpen}
        petId={currentPetId}
        history={health.data?.history ?? []}
        onClose={() => setHistoryOpen(false)}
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
  const [emoji, setEmoji] = useState(MODULE_ICONS[0]);
  const [title, setTitle] = useState('');
  const [seeded, setSeeded] = useState(false);

  if (visible && !seeded) {
    setEmoji(MODULE_ICONS[0]);
    setTitle('');
    setSeeded(true);
  }
  if (!visible && seeded) setSeeded(false);

  const valid = title.trim().length > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="自定义模块">
      <Text style={styles.pickLabel}>选择图标</Text>
      <View style={styles.emojiGrid}>
        {MODULE_ICONS.map((e) => (
          <TouchableOpacity
            key={e}
            style={[styles.emojiCell, e === emoji && styles.emojiCellOn]}
            activeOpacity={0.7}
            onPress={() => setEmoji(e)}
          >
            <Icon name={e} size={24} color={e === emoji ? colors.brandDeep : colors.ink2} strokeWidth={1.8} />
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
  profileCard: {
    flexDirection: 'row',
    gap: 14,
    alignItems: 'flex-start',
    backgroundColor: colors.card,
    borderRadius: radius.xl,
  },
  avaWrap: { position: 'relative' },
  // 只负责投影；圆角/描边/裁切由 Avatar 自己做，否则 border 内缩会把图片裁小
  ava: { ...shadow },
  avaDot: {
    position: 'absolute',
    right: -2,
    bottom: -2,
    width: 16,
    height: 16,
    borderRadius: 8,
    backgroundColor: colors.brand,
    borderWidth: 3,
    borderColor: colors.card,
  },
  nameRow: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  profileName: { fontSize: 20, fontWeight: '800', color: colors.ink, letterSpacing: -0.3 },
  breedLine: { fontSize: 12, color: colors.ink2, marginTop: 3 },
  chipRow: { flexDirection: 'row', gap: 8, marginTop: 8, flexWrap: 'wrap' },
  editHint: { fontSize: 12, color: colors.brandDeep, fontWeight: '700' },

  recGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  recCard: {
    width: '47%',
    flexGrow: 1,
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: 14,
    ...shadow,
  },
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
  recAddIcon: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: colors.brandSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  recAddText: { fontSize: 13, fontWeight: '700', color: colors.brandDeep, marginTop: 6 },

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
});
