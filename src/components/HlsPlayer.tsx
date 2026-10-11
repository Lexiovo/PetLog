import { useVideoPlayer, VideoView } from 'expo-video';

type Props = {
  src: string | null;
  style?: any;
};

// 原生端（iOS/Android）用 expo-video 原生播放器播放 HLS
export default function HlsPlayer({ src, style }: Props) {
  const player = useVideoPlayer(src, (p) => {
    p.loop = true;
    p.muted = true;
    p.play();
  });

  return <VideoView player={player} style={style} contentFit="cover" nativeControls={false} />;
}
