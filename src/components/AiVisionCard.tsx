/**
 * AI 视觉识别卡（MiMo 多模态）：便便评分 / 食物热量 / 体况评估。
 * 示例图一键演示 + 支持贴图片 URL；便便模式识别后可一键写入排便记录。
 */
import React, { useState } from 'react';
import { Image, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { api } from '../mock/api';
import { AiVisionResult } from '../mock/types';
import { colors, radius } from '../theme';
import { Field, PrimaryButton, Segmented } from './Form';
import { useToast } from './Toast';
import { Card } from './ui';

type Mode = 'poop' | 'food' | 'body';

const MODE_OPTS: { value: Mode; label: string }[] = [
  { value: 'poop', label: '💩 便便' },
  { value: 'food', label: '🥣 食物' },
  { value: 'body', label: '🐱 体况' },
];

/** 内置示例图（Unsplash 真实宠物图，后端代理下载转 base64 后送 MiMo）。 */
const SAMPLE_IMAGES: { url: string; label: string }[] = [
  {
    url: 'https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?w=400',
    label: '🐱 猫 · 体况',
  },
  {
    url: 'https://images.unsplash.com/photo-1574158622682-e40e69881006?w=400',
    label: '🐱 猫 · 特写',
  },
  {
    url: 'https://images.unsplash.com/photo-1543466835-00a7907e9de1?w=400',
    label: '🐶 狗 · 体况',
  },
];

export function AiVisionCard({
  petId,
  onRecordPoop,
}: {
  petId: string | null;
  /** 便便识别后一键记录回调（score → 排便记录） */
  onRecordPoop?: (score: number) => void;
}) {
  const toast = useToast();
  const [mode, setMode] = useState<Mode>('poop');
  const [imageUrl, setImageUrl] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AiVisionResult | null>(null);

  async function recognize(url: string) {
    if (!petId || busy || !url) return;
    setBusy(true);
    setError(null);
    setImageUrl(url);
    try {
      setResult(await api.aiVision(petId, { mode, imageUrl: url }));
    } catch (e) {
      setError(e instanceof Error ? e.message : '识别失败，请稍后重试');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <View style={styles.headRow}>
        <Text style={styles.headEm}>📸</Text>
        <Text style={styles.headTitle}>AI 视觉识别</Text>
        <Text style={styles.headSub}>MiMo 多模态</Text>
      </View>

      <Segmented value={mode} options={MODE_OPTS} onChange={setMode} />

      <Text style={styles.pickLabel}>选示例图</Text>
      <View style={styles.sampleRow}>
        {SAMPLE_IMAGES.map((s) => (
          <TouchableOpacity
            key={s.url}
            activeOpacity={0.8}
            style={[styles.sampleCell, imageUrl === s.url && styles.sampleCellOn]}
            onPress={() => recognize(s.url)}
          >
            <Image source={{ uri: s.url }} style={styles.sampleImg} />
            <Text style={styles.sampleText}>{s.label}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <View style={styles.urlRow}>
        <View style={{ flex: 1 }}>
          <Field label="或贴图片 URL" value={imageUrl} onChangeText={setImageUrl} placeholder="https://… 或 data:image/…" />
        </View>
        <TouchableOpacity
          activeOpacity={0.8}
          style={[styles.goBtn, busy && { opacity: 0.5 }]}
          disabled={busy}
          onPress={() => recognize(imageUrl.trim())}
        >
          <Text style={styles.goBtnText}>{busy ? '识别中…' : '识别'}</Text>
        </TouchableOpacity>
      </View>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      {result ? (
        <View style={styles.result}>
          <Text style={styles.verdict}>{result.verdict}</Text>
          {result.score != null ? (
            <View style={styles.scoreRow}>
              <Text style={styles.scoreText}>Bristol 评分</Text>
              <View style={styles.scoreBadge}>
                <Text style={styles.scoreNum}>{result.score}/5</Text>
              </View>
            </View>
          ) : null}
          {result.detail ? <Text style={styles.detail}>{result.detail}</Text> : null}
          {result.advice ? <Text style={styles.advice}>💡 {result.advice}</Text> : null}
          {result.mode === 'poop' && result.score != null && onRecordPoop ? (
            <PrimaryButton
              label="✅ 一键记录到排便档案"
              onPress={() => {
                onRecordPoop(result.score!);
                toast('已记录排便', 'check');
              }}
              style={{ marginTop: 10 }}
            />
          ) : null}
        </View>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  headRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 12 },
  headEm: { fontSize: 20 },
  headTitle: { fontSize: 15, fontWeight: '800', color: colors.ink },
  headSub: { fontSize: 10, color: colors.indigo, fontWeight: '700', marginLeft: 'auto' },
  pickLabel: { fontSize: 12, fontWeight: '700', color: colors.ink2, marginTop: 12, marginBottom: 8 },
  sampleRow: { flexDirection: 'row', gap: 10 },
  sampleCell: {
    flex: 1,
    borderRadius: radius.md,
    overflow: 'hidden',
    borderWidth: 2,
    borderColor: 'transparent',
  },
  sampleCellOn: { borderColor: colors.brandDeep },
  sampleImg: { width: '100%', height: 80, backgroundColor: colors.bg },
  sampleText: { fontSize: 10, color: colors.ink3, textAlign: 'center', paddingVertical: 4 },
  urlRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-end', marginTop: 10 },
  goBtn: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  goBtnText: { fontSize: 12, fontWeight: '700', color: colors.brandDeep },
  error: { color: colors.danger, fontSize: 12, marginTop: 8 },
  result: {
    marginTop: 12,
    backgroundColor: colors.accentSoft,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: '#CDEDE7',
  },
  verdict: { fontSize: 14, fontWeight: '800', color: colors.ink },
  scoreRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6 },
  scoreText: { fontSize: 11, color: colors.ink2 },
  scoreBadge: { backgroundColor: colors.accent, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 2 },
  scoreNum: { fontSize: 11, fontWeight: '800', color: '#fff' },
  detail: { fontSize: 11, color: colors.ink2, marginTop: 6, lineHeight: 16 },
  advice: { fontSize: 12, color: colors.ink, marginTop: 6, lineHeight: 18 },
});
