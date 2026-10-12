import { useEffect, useState } from 'react';
import { useVideoPlayer, VideoView } from 'expo-video';
import { StyleProp, Text, View, ViewStyle } from 'react-native';

type Props = {
  uri: string;
  style: StyleProp<ViewStyle>;
  fit: 'cover' | 'contain';
  controls?: boolean;
  onPlayingChange?: (playing: boolean) => void;
};

export function CameraStream({ uri, style, fit, controls = false, onPlayingChange }: Props) {
  const [error, setError] = useState('');
  const player = useVideoPlayer({ uri, contentType: 'hls' }, (video) => {
    video.muted = true;
    video.play();
  });

  useEffect(() => {
    onPlayingChange?.(player.playing);
    const playing = player.addListener('playingChange', ({ isPlaying }) => {
      onPlayingChange?.(isPlaying);
    });
    const status = player.addListener('statusChange', ({ error: playerError }) => {
      if (playerError) {
        setError('直播加载失败，请检查视频流和网络');
        onPlayingChange?.(false);
      }
    });
    return () => {
      playing.remove();
      status.remove();
      onPlayingChange?.(false);
    };
  }, [player, onPlayingChange]);

  return (
    <View style={style}>
      <VideoView
        player={player}
        style={{ width: '100%', height: '100%' }}
        contentFit={fit}
        nativeControls={controls}
        surfaceType="textureView"
      />
      {error ? <Text style={{ position: 'absolute', bottom: 8, left: 8, color: '#fff' }}>{error}</Text> : null}
    </View>
  );
}
