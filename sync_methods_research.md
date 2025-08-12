# 音声・字幕・画像同期手法の研究結果

## 1. 同期問題の根本原因

### 現在の課題
1. **音声長の不定性**: 台本の段落ごとに音声生成した際の時間長が予測困難
2. **字幕タイミングのずれ**: 音声に対する字幕表示の開始・終了タイミングが不適切
3. **画像切り替えの不自然さ**: 段落境界での画像切り替えが音声と同期しない

### 技術的制約
- 音声生成は事前に完了している必要がある
- 字幕のタイミングは音声の実際の長さに依存
- 画像表示時間も音声長に合わせる必要がある

## 2. 音声解析による自動同期手法

### 2.1 FFmpegのsilencedetectフィルタ活用
参考: https://nico-lab.net/silencedetect_with_ffmpeg/

#### 基本機能
- 音声ファイル内の無音区間を自動検出
- 検出精度の調整が可能
- 検出結果をテキストファイルに出力

#### 実装例
```bash
# 無音区間検出（基本）
ffmpeg -i input.wav -af silencedetect=n=0.001:d=0.5:m=0 -vn -f null -

# 検出結果をテキストファイルに出力
ffmpeg -i input.wav -af silencedetect=n=0.001:d=0.5:m=0,ametadata=mode=print:key=lavfi.silence_duration:file=silence.txt -vn -f null -

# JSON形式で詳細情報を出力
ffprobe -v error -f lavfi -i amovie=input.wav,silencedetect -select_streams a:0 -show_entries packet_tags=lavfi.silence_start,lavfi.silence_end,lavfi.silence_duration -of json > silence.json
```

#### パラメータ調整
- `n=0.001`: ノイズ許容値（0-1の範囲）
- `d=0.5`: 検出する最小無音時間（秒）
- `m=0`: モノラル解析の有無

### 2.2 音声セグメント自動分割
無音区間の検出結果を基に、音声ファイルを段落ごとに自動分割

```bash
# 検出された無音区間で音声分割
ffmpeg -i input.wav -ss 00:00:00 -t 00:00:10 -c copy segment1.wav
ffmpeg -i input.wav -ss 00:00:10 -t 00:00:08 -c copy segment2.wav
```

## 3. Whisperによる高精度字幕生成

### 3.1 faster-whisperの活用
参考: https://zenn.dev/mossan_hoshi/articles/20241011_faster_whisper_srt

#### 主要機能
- 単語レベルのタイムスタンプ取得
- 高精度な音声認識（95%以上）
- SRT形式での字幕ファイル出力

#### 実装例
```python
from faster_whisper import WhisperModel

def generate_subtitles(audio_file, language="ja"):
    model = WhisperModel("large-v3")
    
    segments, info = model.transcribe(
        audio_file,
        beam_size=5,
        word_timestamps=True,
        language=language
    )
    
    # SRTファイル生成
    srt_content = []
    for i, segment in enumerate(segments):
        start_time = format_timestamp(segment.start)
        end_time = format_timestamp(segment.end)
        text = segment.text.strip()
        
        srt_content.append(f"{i+1}")
        srt_content.append(f"{start_time} --> {end_time}")
        srt_content.append(text)
        srt_content.append("")
    
    return "\n".join(srt_content)
```

### 3.2 字幕タイミングの自動調整
- 音声認識結果のタイムスタンプを基準とした精密な同期
- 読みやすさを考慮した文字数制限（1行30-40文字）
- 段落境界での適切な区切り

## 4. 画像切り替えの最適化

### 4.1 音声長に基づく画像表示時間制御
```bash
# 音声ファイルの長さ取得
duration=$(ffprobe -v quiet -show_entries format=duration -of csv=p=0 audio.wav)

# 画像と音声を組み合わせて動画作成
ffmpeg -loop 1 -i image.png -i audio.wav -vcodec libx264 -acodec aac -shortest -t $duration output.mp4
```

### 4.2 スムーズな画像切り替え効果
```bash
# クロスフェード効果付きの画像切り替え
ffmpeg -i image1.png -i image2.png -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=9.5" -t 10 transition.mp4
```

## 5. 統合ワークフローの設計

### 5.1 段階的処理フロー
1. **音声解析**: silencedetectによる無音区間検出
2. **セグメント分割**: 無音区間を基準とした音声分割
3. **字幕生成**: Whisperによる高精度字幕作成
4. **画像同期**: 音声長に基づく画像表示時間調整
5. **動画統合**: FFmpegによる最終動画作成

### 5.2 自動化スクリプトの構成
```bash
#!/bin/bash

# 1. 音声解析
analyze_audio() {
    ffprobe -v error -f lavfi -i amovie=$1,silencedetect=d=0.5 \
        -select_streams a:0 \
        -show_entries packet_tags=lavfi.silence_start,lavfi.silence_end \
        -of json > silence_data.json
}

# 2. セグメント分割
split_audio() {
    # silence_data.jsonを解析して音声分割
    python3 split_audio_segments.py $1 silence_data.json
}

# 3. 字幕生成
generate_subtitles() {
    python3 whisper_subtitle_generator.py $1
}

# 4. 動画統合
create_video() {
    python3 video_integrator.py segments/ images/ subtitles/
}
```

## 6. 同期精度の向上策

### 6.1 タイムスタンプの精密制御
- ミリ秒単位での時間指定
- 音声認識結果との照合による精度向上
- 手動調整機能の提供

### 6.2 品質保証機能
- 同期ずれの自動検出
- 視覚的な確認機能
- エラー修正の自動化

## 7. 実装上の考慮事項

### 7.1 パフォーマンス最適化
- 並列処理による高速化
- メモリ使用量の最適化
- 大容量ファイルへの対応

### 7.2 エラーハンドリング
- 音声認識失敗時の対処
- ファイル破損への対応
- 処理中断からの復旧

### 7.3 ユーザビリティ
- 進行状況の表示
- 設定の簡素化
- 結果の品質確認機能

## 8. 期待される効果

### 8.1 同期精度の向上
- 音声と字幕の同期精度: ±0.1秒以内
- 画像切り替えタイミング: 段落境界で正確
- 全体の再生時間: 音声総時間と完全一致

### 8.2 作業効率の改善
- 手動調整作業の大幅削減
- 処理時間の短縮
- 品質の安定化

### 8.3 拡張性
- 多言語対応
- 様々な音声形式への対応
- カスタマイズ機能の提供

