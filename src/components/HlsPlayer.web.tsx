import Hls from 'hls.js';
import { useEffect, useRef } from 'react';

type Props = {
  src: string | null;
  style?: any;
};

// Web 端用 hls.js 播放 HLS（Chrome/Edge/Firefox 原生不支持 HLS）
export default function HlsPlayer({ src, style }: Props) {
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !src) return;

    let hls: Hls | undefined;

    if (Hls.isSupported()) {
      hls = new Hls();
      hls.loadSource(src);
      hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        video.play().catch(() => {});
      });
    } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
      // Safari 原生支持 HLS
      video.src = src;
      video.addEventListener('loadedmetadata', () => video.play().catch(() => {}));
    }

    return () => {
      hls?.destroy();
    };
  }, [src]);

  return (
    <video
      ref={videoRef}
      style={{ ...style, objectFit: 'cover' }}
      muted
      autoPlay
      playsInline
      controls={false}
    />
  );
}
