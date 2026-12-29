/**
 * 头像：既支持图片（上传后的取流地址 / data URI / 远程 URL / 本地 file URI），
 * 也兼容历史数据里的线性图标名与 emoji 字形。
 *
 * 判定规则：`avatar` 以 http(s) / data:image / file: / content: / blob: / /api/files/ 开头
 * → 当图片渲染，否则走 Icon（图标名 → 线性图标，emoji → 中性占位）。
 * `/api/files/...` 是后端私有存储的取流地址，渲染前由 authedMediaUri 拼上登录凭据。
 */
import React from 'react';
import * as ImagePicker from 'expo-image-picker';
import { Image, StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { authedMediaUri } from '../api/client';
import { colors } from '../theme';
import { Icon, IconName } from './Icon';

/** 字符串是否指向一张位图（而非图标名 / emoji）。 */
export function isImageSource(value?: string | null): boolean {
  if (!value) return false;
  return /^(https?:\/\/|data:image\/|file:|content:|blob:|\/api\/files\/)/i.test(value);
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
        <Image source={{ uri: authedMediaUri(value!) }} style={StyleSheet.absoluteFill} resizeMode="cover" />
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

/** 从相册挑出来的一张图：上传要 uri/mimeType/fileName，mock 模式另需 base64。 */
export type PickedAvatar = {
  uri: string;
  mimeType: string;
  fileName: string;
  base64?: string;
};

/**
 * 从相册挑一张图。取消返回 null；失败抛出的 message 已是可直接展示的中文。
 * 返回的是「待上传的图」而不是成品：由 api.uploadAvatar 传给文件存储（mock 模式
 * 回落成 data URI 塞进 avatar 字段）。
 */
export async function pickAvatarImage(): Promise<PickedAvatar | null> {
  const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!perm.granted) {
    throw new Error('需要相册权限才能设置头像，请在系统设置里开启');
  }
  const picked = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ['images'],
    // base64 留着给 mock 模式拼 data URI（接后端时用不到，但取一份不贵）
    base64: true,
    quality: 0.7,
    // 方形头像：系统裁剪框比手动缩放更好用
    allowsEditing: true,
    aspect: [1, 1],
  });
  if (picked.canceled) return null;
  const asset = picked.assets[0];
  if (!asset?.uri) {
    throw new Error('图片读取失败，请换一张再试');
  }
  // iOS 会把 HEIC 转码成 JPEG 但 mimeType 仍写 heic，故统一标 jpeg（与 AiVisionCard 同口径）
  const rawMime = (asset.mimeType || '').toLowerCase();
  const mimeType = rawMime && !/hei[cf]/.test(rawMime) ? asset.mimeType! : 'image/jpeg';
  return {
    uri: asset.uri,
    mimeType,
    fileName: asset.fileName || `avatar.${mimeType.split('/')[1] || 'jpg'}`,
    base64: asset.base64 ?? undefined,
  };
}

