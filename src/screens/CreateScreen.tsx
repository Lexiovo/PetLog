import React, { useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Card, SectionTitle, Skeleton } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { ConfirmSheet } from '../components/ConfirmSheet';
import { PrimaryButton, GhostButton, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { Artwork, ArtStyle, CreateAbility, Material } from '../mock/types';

const TONE: Record<CreateAbility['tone'], [string, string]> = {
  brand: [colors.brand, colors.brandLight],
  indigo: [colors.indigo, '#8A93F5'],
  accent: [colors.accent, colors.accentLight],
};

const KIND_ICON: Record<Artwork['kind'], string> = {
  avatar: '🎨',
  sticker: '😹',
  wallpaper: '🖼️',
};

const KIND_LABEL: Record<Artwork['kind'], string> = {
  avatar: '宠物头像',
  sticker: '表情包',
  wallpaper: '定制壁纸',
};

/** 上传物料的占位图标池（模拟不同照片）。 */
const UPLOAD_EMOJIS = ['🖼️', '📸', '🐾', '🐱', '🐶'];

export function CreateScreen() {
  const { dataVersion, refresh } = usePet();
  const toast = useToast();

  const abilities = useAsync(() => api.getCreateAbilities(), []);
  const styleList = useAsync(() => api.getArtStyles(), []);
  const works = useAsync(() => api.getArtworks(), [dataVersion]);
  const materials = useAsync(() => api.getMaterials(), [dataVersion]);

  const [styleId, setStyleId] = useState<string | null>(null);
  const [genKind, setGenKind] = useState<Artwork['kind'] | null>(null); // 生成弹窗（含目标类型）
  const [allOpen, setAllOpen] = useState(false);
  const [preview, setPreview] = useState<Artwork | null>(null);
  const [confirmDel, setConfirmDel] = useState<Artwork | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelMat, setConfirmDelMat] = useState<Material | null>(null);

  const styles_ = styleList.data ?? [];
  const activeStyle = styleId ?? styles_[0]?.id ?? null;
  const workList = works.data ?? [];
  const matList = materials.data ?? [];

  async function onUploadMaterial() {
    const icon = UPLOAD_EMOJIS[matList.length % UPLOAD_EMOJIS.length];
    await api.addMaterial({ source: 'upload', icon, label: '上传照片' });
    refresh();
    toast('已上传物料', 'check');
  }

  async function onDeleteMaterial() {
    if (!confirmDelMat) return;
    await api.deleteMaterial(confirmDelMat.id);
    setConfirmDelMat(null);
    refresh();
    toast('已删除物料', 'trash');
  }

  async function onGenerated(kind: Artwork['kind'], style: ArtStyle, material: Material) {
    await api.addArtwork({ kind, style: style.label, icon: KIND_ICON[kind], materialId: material.id });
    refresh();
    toast(`已生成${KIND_LABEL[kind]}`, 'sparkles');
  }

  async function onDelete() {
    if (!confirmDel) return;
    setDeleting(true);
    await api.deleteArtwork(confirmDel.id);
    setDeleting(false);
    setConfirmDel(null);
    setPreview(null);
    refresh();
    toast('已删除作品', 'trash');
  }

  return (
    <>
      <TitleHeader title="AI 创作坊" sub="把毛孩变成艺术品" action="🖼️" onAction={() => setAllOpen(true)} />
      <ScreenBody>
        <SectionTitle title="创作能力" priority="P1" />
        <View style={styles.grid}>
          {abilities.loading || !abilities.data ? (
            <Skeleton height={118} style={{ flex: 1 }} />
          ) : (
            abilities.data.map((a) => {
              const [c1] = TONE[a.tone];
              return (
                <TouchableOpacity
                  key={a.id}
                  activeOpacity={0.85}
                  style={[styles.abilityCard, { backgroundColor: c1 }, a.wide && styles.abilityWide]}
                  onPress={() => setGenKind(a.id as Artwork['kind'])}
                >
                  <Text style={styles.abilityEm}>{a.emoji}</Text>
                  <View style={a.wide ? { marginLeft: 14, flex: 1 } : undefined}>
                    <Text style={styles.abilityTitle}>{a.title}</Text>
                    <Text style={styles.abilitySub}>{a.subtitle}</Text>
                  </View>
                </TouchableOpacity>
              );
            })
          )}
        </View>

        <SectionTitle title="风格选择" style={{ marginTop: 16 }} />
        <Card>
          <View style={styles.styleRow}>
            {styles_.map((s) => {
              const on = s.id === activeStyle;
              return (
                <TouchableOpacity
                  key={s.id}
                  style={styles.styleItem}
                  activeOpacity={0.75}
                  onPress={() => setStyleId(s.id)}
                >
                  <View style={[styles.styleBox, on && styles.styleBoxOn]}>
                    <Text style={styles.styleEm}>{s.emoji}</Text>
                  </View>
                  <Text style={[styles.styleLabel, on && styles.styleLabelOn]}>{s.label}</Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </Card>

        <SectionTitle title="创作物料" style={{ marginTop: 16 }} more="上传" onMore={onUploadMaterial} />
        <Card>
          <Text style={styles.matHint}>头像 / 表情包 / 壁纸都需要照片素材，可上传或使用看护页的抓拍 📸</Text>
          <View style={styles.matGrid}>
            {materials.loading && !materials.data ? (
              <Skeleton height={78} style={{ flex: 1 }} />
            ) : (
              <>
                {matList.map((m) => (
                  <TouchableOpacity
                    key={m.id}
                    style={styles.mat}
                    activeOpacity={0.7}
                    onLongPress={() => setConfirmDelMat(m)}
                    onPress={() => setGenKind('avatar')}
                  >
                    <Text style={styles.matEm}>{m.icon}</Text>
                    <Text style={styles.matLabel} numberOfLines={1}>
                      {m.label}
                    </Text>
                    <View style={[styles.matBadge, m.source === 'snapshot' && styles.matBadgeSnap]}>
                      <Text style={styles.matBadgeText}>{m.source === 'snapshot' ? '抓拍' : '上传'}</Text>
                    </View>
                  </TouchableOpacity>
                ))}
                <TouchableOpacity
                  style={[styles.mat, styles.matAdd]}
                  activeOpacity={0.7}
                  onPress={onUploadMaterial}
                >
                  <Text style={styles.matAddEm}>＋</Text>
                  <Text style={styles.matAddText}>上传</Text>
                </TouchableOpacity>
              </>
            )}
          </View>
        </Card>

        <SectionTitle
          title="我的作品"
          more={workList.length ? `全部 ${workList.length}` : undefined}
          onMore={() => setAllOpen(true)}
        />
        <Card>
          <View style={styles.workGrid}>
            {works.loading && !works.data ? (
              <Skeleton height={90} style={{ flex: 1 }} />
            ) : (
              <>
                {workList.slice(0, 5).map((w) => (
                  <TouchableOpacity
                    key={w.id}
                    style={styles.work}
                    activeOpacity={0.7}
                    onPress={() => setPreview(w)}
                  >
                    <Text style={styles.workEm}>{w.icon}</Text>
                  </TouchableOpacity>
                ))}
                <TouchableOpacity
                  style={[styles.work, styles.workAdd]}
                  activeOpacity={0.7}
                  onPress={() => setGenKind('avatar')}
                >
                  <Text style={styles.workAddEm}>＋</Text>
                </TouchableOpacity>
              </>
            )}
          </View>
        </Card>
      </ScreenBody>

      {/* 生成流程 */}
      <GenerateSheet
        kind={genKind}
        styles={styles_}
        materials={matList}
        initialStyleId={activeStyle}
        onUploadMaterial={onUploadMaterial}
        onClose={() => setGenKind(null)}
        onGenerate={onGenerated}
      />

      {/* 全部作品 */}
      <Sheet visible={allOpen} onClose={() => setAllOpen(false)} title={`全部作品 · ${workList.length}`} tall>
        {workList.length === 0 ? (
          <Text style={styles.empty}>还没有作品，去生成一个吧 ✨</Text>
        ) : (
          <View style={styles.allGrid}>
            {workList.map((w) => (
              <TouchableOpacity
                key={w.id}
                style={styles.allCell}
                activeOpacity={0.7}
                onPress={() => {
                  setAllOpen(false);
                  setPreview(w);
                }}
              >
                <View style={styles.allThumb}>
                  <Text style={styles.allEm}>{w.icon}</Text>
                </View>
                <Text style={styles.allMeta}>
                  {KIND_LABEL[w.kind]} · {w.style}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        )}
      </Sheet>

      {/* 作品预览 */}
      <Sheet visible={!!preview} onClose={() => setPreview(null)} title="作品预览">
        {preview ? (
          <View style={styles.previewWrap}>
            <View style={styles.previewBox}>
              <Text style={styles.previewEm}>{preview.icon}</Text>
            </View>
            <Text style={styles.previewTitle}>{KIND_LABEL[preview.kind]}</Text>
            <Text style={styles.previewSub}>
              风格 {preview.style} · {preview.createdAt.slice(0, 10)}
            </Text>
            <SheetActions>
              <GhostButton label="删除" tone="danger" onPress={() => setConfirmDel(preview)} />
              <PrimaryButton
                label="保存到相册"
                onPress={() => {
                  setPreview(null);
                  toast('已保存到相册', 'check');
                }}
              />
            </SheetActions>
          </View>
        ) : null}
      </Sheet>

      {/* 删除确认 */}
      <ConfirmSheet
        visible={!!confirmDel}
        onClose={() => setConfirmDel(null)}
        onConfirm={onDelete}
        loading={deleting}
        title="删除作品"
        message="删除后不可恢复，确定删除这个作品吗？"
      />

      {/* 删除物料确认 */}
      <ConfirmSheet
        visible={!!confirmDelMat}
        onClose={() => setConfirmDelMat(null)}
        onConfirm={onDeleteMaterial}
        title="删除物料"
        message={confirmDelMat ? `确定删除物料「${confirmDelMat.label}」吗？` : undefined}
      />
    </>
  );
}

function GenerateSheet({
  kind,
  styles: styleOpts,
  materials,
  initialStyleId,
  onUploadMaterial,
  onClose,
  onGenerate,
}: {
  kind: Artwork['kind'] | null;
  styles: ArtStyle[];
  materials: Material[];
  initialStyleId: string | null;
  onUploadMaterial: () => void;
  onClose: () => void;
  onGenerate: (kind: Artwork['kind'], style: ArtStyle, material: Material) => Promise<void>;
}) {
  const [pick, setPick] = useState<string | null>(null);
  const [matPick, setMatPick] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [seeded, setSeeded] = useState(false);

  const visible = kind !== null;
  if (visible && !seeded) {
    setPick(initialStyleId);
    setMatPick(materials[0]?.id ?? null);
    setBusy(false);
    setSeeded(true);
  }
  if (!visible && seeded) setSeeded(false);

  const activeId = pick ?? initialStyleId ?? styleOpts[0]?.id ?? null;
  const activeMatId = matPick ?? materials[0]?.id ?? null;

  async function run() {
    const style = styleOpts.find((s) => s.id === activeId);
    const material = materials.find((m) => m.id === activeMatId);
    if (!kind || !style || !material) return;
    setBusy(true);
    // mock 生成进度
    await new Promise((r) => setTimeout(r, 1200));
    await onGenerate(kind, style, material);
    setBusy(false);
    onClose();
  }

  return (
    <Sheet visible={visible} onClose={busy ? () => {} : onClose} title={kind ? `生成${KIND_LABEL[kind]}` : ''} tall>
      {busy ? (
        <View style={styles.genBusy}>
          <ActivityIndicator color={colors.brand} size="large" />
          <Text style={styles.genBusyText}>AI 正在生成…</Text>
        </View>
      ) : (
        <>
          <Text style={styles.genLabel}>选择物料（照片 / 抓拍）</Text>
          {materials.length === 0 ? (
            <TouchableOpacity style={styles.genUpload} activeOpacity={0.7} onPress={onUploadMaterial}>
              <Text style={styles.genUploadEm}>＋</Text>
              <Text style={styles.genUploadText}>先上传一张照片作为素材</Text>
            </TouchableOpacity>
          ) : (
            <View style={styles.genMatRow}>
              {materials.map((m) => {
                const on = m.id === activeMatId;
                return (
                  <TouchableOpacity
                    key={m.id}
                    style={styles.styleItem}
                    activeOpacity={0.75}
                    onPress={() => setMatPick(m.id)}
                  >
                    <View style={[styles.styleBox, on && styles.styleBoxOn]}>
                      <Text style={styles.styleEm}>{m.icon}</Text>
                    </View>
                    <Text style={[styles.styleLabel, on && styles.styleLabelOn]} numberOfLines={1}>
                      {m.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
              <TouchableOpacity style={styles.styleItem} activeOpacity={0.75} onPress={onUploadMaterial}>
                <View style={[styles.styleBox, styles.genMatAdd]}>
                  <Text style={styles.matAddEm}>＋</Text>
                </View>
                <Text style={styles.styleLabel}>上传</Text>
              </TouchableOpacity>
            </View>
          )}

          <Text style={[styles.genLabel, { marginTop: 16 }]}>选择风格</Text>
          <View style={styles.genStyleRow}>
            {styleOpts.map((s) => {
              const on = s.id === activeId;
              return (
                <TouchableOpacity
                  key={s.id}
                  style={styles.styleItem}
                  activeOpacity={0.75}
                  onPress={() => setPick(s.id)}
                >
                  <View style={[styles.styleBox, on && styles.styleBoxOn]}>
                    <Text style={styles.styleEm}>{s.emoji}</Text>
                  </View>
                  <Text style={[styles.styleLabel, on && styles.styleLabelOn]}>{s.label}</Text>
                </TouchableOpacity>
              );
            })}
          </View>
          <SheetActions>
            <GhostButton label="取消" onPress={onClose} />
            <PrimaryButton label="生成" onPress={run} disabled={!activeId || !activeMatId} />
          </SheetActions>
        </>
      )}
    </Sheet>
  );
}

const styles = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  abilityCard: {
    width: '47%',
    flexGrow: 1,
    minHeight: 118,
    borderRadius: radius.lg,
    padding: 16,
    justifyContent: 'space-between',
    ...shadow,
  },
  abilityWide: { width: '100%', flexDirection: 'row', alignItems: 'center', minHeight: 0 },
  abilityEm: { fontSize: 30 },
  abilityTitle: { fontSize: 15, fontWeight: '700', color: '#fff' },
  abilitySub: { fontSize: 11, color: '#fff', opacity: 0.9, marginTop: 2 },

  styleRow: { flexDirection: 'row', gap: 8 },
  styleItem: { alignItems: 'center' },
  styleBox: {
    width: 64,
    height: 64,
    borderRadius: 14,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 5,
    borderWidth: 2,
    borderColor: 'transparent',
  },
  styleBoxOn: { borderColor: colors.brand, backgroundColor: colors.brandSoft },
  styleEm: { fontSize: 24 },
  styleLabel: { fontSize: 11, color: colors.ink2 },
  styleLabelOn: { color: colors.brandDeep, fontWeight: '700' },

  workGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  work: {
    width: '31.5%',
    aspectRatio: 1,
    borderRadius: 12,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  workEm: { fontSize: 22 },
  workAdd: { borderWidth: 1.5, borderColor: colors.line, borderStyle: 'dashed', backgroundColor: colors.card },
  workAddEm: { fontSize: 26, color: colors.brandDeep, fontWeight: '700' },

  matHint: { fontSize: 12, color: colors.ink3, marginBottom: 12, lineHeight: 17 },
  matGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  mat: {
    width: '22%',
    flexGrow: 1,
    minWidth: 68,
    borderRadius: 12,
    backgroundColor: colors.bg,
    alignItems: 'center',
    paddingVertical: 10,
    paddingHorizontal: 4,
    gap: 3,
  },
  matEm: { fontSize: 26 },
  matLabel: { fontSize: 10, color: colors.ink2, maxWidth: '100%' },
  matBadge: { borderRadius: 5, paddingHorizontal: 5, paddingVertical: 1, backgroundColor: colors.accentSoft },
  matBadgeSnap: { backgroundColor: colors.brandSoft },
  matBadgeText: { fontSize: 9, fontWeight: '700', color: colors.ink2 },
  matAdd: {
    justifyContent: 'center',
    borderWidth: 1.5,
    borderColor: colors.line,
    borderStyle: 'dashed',
    backgroundColor: colors.card,
  },
  matAddEm: { fontSize: 24, color: colors.brandDeep, fontWeight: '700' },
  matAddText: { fontSize: 10, color: colors.brandDeep, fontWeight: '700' },

  empty: { fontSize: 13, color: colors.ink3, textAlign: 'center', paddingVertical: 20 },
  allGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  allCell: { width: '30%', flexGrow: 1, alignItems: 'center' },
  allThumb: {
    width: '100%',
    aspectRatio: 1,
    borderRadius: 12,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  allEm: { fontSize: 30 },
  allMeta: { fontSize: 10, color: colors.ink3, marginTop: 4, textAlign: 'center' },

  previewWrap: { gap: 6 },
  previewBox: {
    height: 180,
    borderRadius: radius.lg,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 6,
  },
  previewEm: { fontSize: 72 },
  previewTitle: { fontSize: 16, fontWeight: '800', color: colors.ink, textAlign: 'center' },
  previewSub: { fontSize: 12, color: colors.ink3, textAlign: 'center', marginBottom: 6 },

  genBusy: { alignItems: 'center', paddingVertical: 30, gap: 14 },
  genBusyText: { fontSize: 14, color: colors.ink2, fontWeight: '600' },
  genLabel: { fontSize: 12, fontWeight: '600', color: colors.ink2, marginBottom: 8 },
  genStyleRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 4 },
  genMatRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  genMatAdd: { borderWidth: 1.5, borderColor: colors.line, borderStyle: 'dashed', backgroundColor: colors.card },
  genUpload: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 20,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.line,
    borderStyle: 'dashed',
  },
  genUploadEm: { fontSize: 20, color: colors.brandDeep, fontWeight: '700' },
  genUploadText: { fontSize: 13, color: colors.ink2, fontWeight: '600' },
});
