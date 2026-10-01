/**
 * AI 视觉识别主体（MiMo 多模态）：上传一张图，模型自己判别是便便 / 食物 / 体况再评估。
 * 不带卡片外壳，由 AiHealthAssistantCard 组合。
 * 界面刻意不提供类别选择——分类是模型该做的事，提示语只说明「可以拍什么」。
 * 示例图折叠在「没有照片？」后面，只是现场拍不到时的演示兜底，不占主界面。
 */
import * as ImagePicker from 'expo-image-picker';
import React, { useState } from 'react';
import { Image, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { isRemote } from '../api/client';
import { api } from '../mock/api';
import { AiVisionResult } from '../mock/types';
import { colors, radius } from '../theme';
import { PrimaryButton } from './Form';
import { Icon } from './Icon';
import { useToast } from './Toast';

/** 演示兜底示例图（Unsplash 真实宠物图，后端代理下载转 base64 后送 MiMo）。 */
const SAMPLE_IMAGES: { url: string; label: string }[] = [
  {
    url: 'https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?w=400',
    label: '猫 · 体况',
  },
  {
    url: 'https://images.unsplash.com/photo-1574158622682-e40e69881006?w=400',
    label: '猫 · 特写',
  },
  {
    url: 'https://images.unsplash.com/photo-1543466835-00a7907e9de1?w=400',
    label: '狗 · 体况',
  },
];

export function AiVisionBody({
  petId,
  onRecordPoop,
}: {
  petId: string | null;
  /** 模型判定为便便且给了分之后，一键写入排便档案（score → 排便记录）。 */
  onRecordPoop?: (score: number) => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AiVisionResult | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [showSamples, setShowSamples] = useState(false);

  async function recognize(imageUrl: string) {
    if (!petId || busy || !imageUrl) return;
    setBusy(true);
    setError(null);
    setResult(null);
    setPreview(imageUrl);
    try {
      setResult(await api.aiVision(petId, { imageUrl }));
    } catch (e) {
      setError(e instanceof Error ? e.message : '识别失败，请稍后重试');
    } finally {
      setBusy(false);
    }
  }

  /** 选图 → base64 data URI。后端 image_url 直接收 data URI，无需先上传到图床。 */
  async function pickImage() {
    if (busy) return;
    try {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm.granted) {
        setError('需要相册权限才能选图，请在系统设置里开启');
        return;
      }
      const picked = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ['images'],
        base64: true,
        quality: 0.6,
        allowsEditing: false,
      });
      if (picked.canceled) return;
      const asset = picked.assets[0];
      if (!asset?.base64) {
        setError('图片读取失败，请换一张再试');
        return;
      }
      // web 上 mimeType 与文件字节一致；iOS 会把 HEIC 转码成 JPEG 但 mimeType 仍写 heic，故统一标 jpeg
      const rawMime = (asset.mimeType || '').toLowerCase();
      const mime = rawMime && !/hei[cf]/.test(rawMime) ? asset.mimeType! : 'image/jpeg';
      await recognize(`data:${mime};base64,${asset.base64}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : '选图失败，请重试');
    }
  }

  return (
    <View>
      <Text style={styles.hint}>可以拍便便、食物或体况，AI 会自动识别并给出建议</Text>

      <TouchableOpacity
        activeOpacity={0.85}
        style={[styles.drop, busy && { opacity: 0.55 }]}
        disabled={busy}
        onPress={pickImage}
      >
        <Icon name="camera" size={26} color={colors.brandDeep} strokeWidth={1.7} />
        <Text style={styles.dropText}>{busy ? '识别中…' : '上传图片'}</Text>
        <Text style={styles.dropSub}>相册选一张，自动识别</Text>
      </TouchableOpacity>

      {preview ? (
        <Image source={{ uri: preview }} style={styles.preview} resizeMode="cover" />
      ) : null}

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <TouchableOpacity
        hitSlop={8}
        style={styles.sampleToggle}
        onPress={() => setShowSamples((v) => !v)}
      >
        <Text style={styles.sampleToggleText}>
          {showSamples ? '收起示例图 ▾' : '没有照片？用示例图 ›'}
        </Text>
      </TouchableOpacity>
      {showSamples ? (
        <View style={styles.sampleRow}>
          {SAMPLE_IMAGES.map((s) => (
            <TouchableOpacity
              key={s.url}
              activeOpacity={0.8}
              style={[styles.sampleCell, preview === s.url && styles.sampleCellOn]}
              onPress={() => recognize(s.url)}
            >
              <Image source={{ uri: s.url }} style={styles.sampleImg} />
              <Text style={styles.sampleText}>{s.label}</Text>
            </TouchableOpacity>
          ))}
        </View>
      ) : null}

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
          {result.advice ? <Text style={styles.advice}>{result.advice}</Text> : null}
          <Text style={styles.srcLine}>{isRemote() ? '由 MiMo 多模态识别' : '本地演示数据（未接 AI 服务）'}</Text>
          {result.mode === 'poop' && result.score != null && onRecordPoop ? (
            <PrimaryButton
              label="一键记录到排便档案"
              onPress={() => {
                onRecordPoop(result.score!);
                toast('已记录排便', 'check');
              }}
              style={{ marginTop: 10 }}
            />
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  srcLine: { fontSize: 9, color: colors.ink3, marginTop: 6, fontStyle: 'italic' },
  hint: { fontSize: 11, color: colors.ink3, lineHeight: 17, marginBottom: 10 },
  drop: {
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: colors.line,
    borderRadius: radius.md,
    paddingVertical: 22,
    alignItems: 'center',
    backgroundColor: colors.bg,
  },
  dropText: { fontSize: 14, fontWeight: '800', color: colors.brandDeep, marginTop: 6 },
  dropSub: { fontSize: 11, color: colors.ink3, marginTop: 3 },
  preview: {
    width: '100%',
    height: 150,
    borderRadius: radius.md,
    marginTop: 10,
    backgroundColor: colors.bg,
  },
  error: { color: colors.danger, fontSize: 12, marginTop: 8 },
  sampleToggle: { marginTop: 12, alignSelf: 'flex-start' },
  sampleToggleText: { fontSize: 12, color: colors.brandDeep, fontWeight: '700' },
  sampleRow: { flexDirection: 'row', gap: 10, marginTop: 8 },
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
  result: {
    marginTop: 12,
    backgroundColor: colors.brandTint,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: colors.brandSoft,
  },
  verdict: { fontSize: 14, fontWeight: '800', color: colors.ink },
  scoreRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6 },
  scoreText: { fontSize: 11, color: colors.ink2 },
  scoreBadge: { backgroundColor: colors.brand, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 2 },
  scoreNum: { fontSize: 11, fontWeight: '800', color: '#FFFFFF' },
  detail: { fontSize: 11, color: colors.ink2, marginTop: 6, lineHeight: 16 },
  advice: { fontSize: 12, color: colors.ink, marginTop: 6, lineHeight: 18 },
});
