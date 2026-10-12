import { useEffect, useRef, useState } from 'react';
import Hls from 'hls.js';
import { StyleProp, Text, View, ViewStyle } from 'react-native';

type Props = {
  uri: string;
  style: StyleProp<ViewStyle>;
  fit: 'cover' | 'contain';
  controls?: boolean;
  onPlayingChange?: (playing: boolean) => void;
};

export function CameraStream({ uri, style, fit, controls = false, onPlayingChange }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    setError('');
    onPlayingChange?.(false);

    let hls: Hls | undefined;
    if (Hls.isSupported()) {
      hls = new Hls();
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        video.play().catch(() => setError('自动播放未启动，请点击画面开始播放'));
      });
      hls.on(Hls.Events.ERROR, (_event, data) => {
        if (data.fatal) {
          setError('直播加载失败，请检查视频地址或跨域配置');
          onPlayingChange?.(false);
        }
      });
      hls.attachMedia(video);
      hls.loadSource(uri);
    } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
      video.src = uri;
      video.play().catch(() => setError('自动播放未启动，请点击画面开始播放'));
    } else {
      setError('当前浏览器不支持 HLS 视频');
    }

    return () => {
      hls?.destroy();
      video.pause();
      video.removeAttribute('src');
      video.load();
      onPlayingChange?.(false);
    };
  }, [uri, onPlayingChange]);

  return (
    <View style={style}>
      <video
        ref={videoRef}
        data-petlog-camera-stream
        crossOrigin="anonymous"
        autoPlay
        muted
        playsInline
        controls={controls}
        onClick={() => {
          videoRef.current?.play().then(() => setError('')).catch(() => {});
        }}
        onPlaying={() => onPlayingChange?.(true)}
        onWaiting={() => onPlayingChange?.(false)}
        onError={() => {
          setError('直播加载失败，请检查视频地址或网络');
          onPlayingChange?.(false);
        }}
        style={{ width: '100%', height: '100%', objectFit: fit }}
      />
      {error ? <Text style={{ position: 'absolute', bottom: 8, left: 8, color: '#fff' }}>{error}</Text> : null}
    </View>
  );
}
