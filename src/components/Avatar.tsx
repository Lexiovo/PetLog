/**
 * 头像：既支持图片（上传后的 data URI / 远程 URL / 本地 file URI），
 * 也兼容历史数据里的线性图标名与 emoji 字形。
 *
 * 判定规则：`avatar` 以 http(s) / data:image / file: / content: / blob: 开头 → 当图片渲染，
 * 否则走 Icon（图标名 → 线性图标，emoji → 中性占位）。与 mock/types.ts 里
 * 「历史字段名保留，后端为头像 URL」的约定一致。
 */
import React from 'react';
import * as ImagePicker from 'expo-image-picker';
import { Image, StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { colors } from '../theme';
import { Icon, IconName } from './Icon';

/** 字符串是否指向一张位图（而非图标名 / emoji）。 */
export function isImageSource(value?: string | null): boolean {
  if (!value) return false;
  return /^(https?:\/\/|data:image\/|file:|content:|blob:)/i.test(value);
}

export function Avatar({
  value,
  size = 48,
  color = colors.brandDeep,
  strokeWidth = 1.8,
  style,
  /** 外层圆形容器底色；传 'transparent' 可去掉底。 */
  bg = colors.brandSoft,
  rounded,
  /** 描边颜色（画在头像内侧，不会把图片挤出圆外）。 */
  ring,
}: {
  value?: string | null;
  size?: number;
  color?: string;
  strokeWidth?: number;
  style?: StyleProp<ViewStyle>;
  bg?: string;
  /** 圆角半径；缺省 = 正圆（size/2）。 */
  rounded?: number;
  ring?: string;
}) {
  const radius = rounded ?? size / 2;
  const ringW = ring ? 2 : 0;
  const wrap: ViewStyle = {
    width: size,
    height: size,
    borderRadius: radius,
    backgroundColor: bg,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    borderWidth: ringW,
    borderColor: ring,
  };

  if (isImageSource(value)) {
    return (
      <View style={[wrap, style]}>
        {/* absoluteFill：图片铺满整个头像圆，不因外层 border 内缩而露底 */}
        <Image source={{ uri: value! }} style={StyleSheet.absoluteFill} resizeMode="cover" />
      </View>
    );
  }

  return (
    <View style={[wrap, style]}>
      <Icon
        name={(value as IconName) ?? 'paw'}
        size={Math.round(size * 0.5)}
        color={color}
        strokeWidth={strokeWidth}
      />
    </View>
  );
}

/**
 * 从相册挑一张图，返回可直接塞进 `avatar` 字段的 data URI。
 * 取消返回 null；失败抛出的 message 已是可直接展示的中文。
 */
export async function pickAvatarImage(): Promise<string | null> {
  const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!perm.granted) {
    throw new Error('需要相册权限才能设置头像，请在系统设置里开启');
  }
  const picked = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ['images'],
    // 头像要落盘持久化：取 base64 转 data URI，避免 picker 临时 file:// 被系统回收
    base64: true,
    quality: 0.7,
    // 方形头像：系统裁剪框比手动缩放更好用
    allowsEditing: true,
    aspect: [1, 1],
  });
  if (picked.canceled) return null;
  const asset = picked.assets[0];
  if (!asset?.base64) {
    throw new Error('图片读取失败，请换一张再试');
  }
  // iOS 会把 HEIC 转码成 JPEG 但 mimeType 仍写 heic，故统一标 jpeg（与 AiVisionCard 同口径）
  const rawMime = (asset.mimeType || '').toLowerCase();
  const mime = rawMime && !/hei[cf]/.test(rawMime) ? asset.mimeType! : 'image/jpeg';
  return `data:${mime};base64,${asset.base64}`;
}
