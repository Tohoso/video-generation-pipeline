# 動画制作CLIツール調査結果

## 1. FFmpeg - 動画編集の中核ツール

### 基本機能
- 動画・音声・画像の変換、編集、統合
- コマンドライン操作による自動化
- 豊富なコーデックとフォーマット対応

### 紙芝居動画作成の手法
参考: https://qiita.com/7shi/items/9a4f2220cfde4fbbdce7

#### 基本ワークフロー
1. **個別動画作成**: 画像 + 音声 → 個別AVIファイル
2. **動画結合**: 複数AVIファイル → 最終MP4ファイル

#### 具体的コマンド例
```bash
# 画像と音声から個別動画作成
ffmpeg -loop 1 -i image.png -i audio.wav -vcodec mpeg4 -acodec pcm_s16le -shortest output.avi

# 動画結合用リスト作成
for avi in test-*.avi; do echo file $avi; done > list.txt

# 動画結合
ffmpeg -f concat -i list.txt -vcodec libx264 -acodec aac -pix_fmt yuv420p final.mp4
```

### 同期制御オプション
- `-shortest`: 短い方の長さに合わせる
- `-itsoffset`: ストリームの開始時間をずらす
- `-ss`: 開始時間指定
- `-t`: 長さ指定

## 2. Whisper - 音声認識・字幕生成

### 基本機能
- OpenAIの高精度音声認識モデル
- 多言語対応（日本語含む）
- SRT/VTT形式の字幕ファイル出力

### faster-whisperの活用
参考: https://zenn.dev/mossan_hoshi/articles/20241011_faster_whisper_srt

#### 主要機能
- 高速な音声認識処理
- 単語レベルのタイムスタンプ取得
- 用語辞書による認識精度向上
- フィラーワード除去

#### 実装例
```python
from faster_whisper import WhisperModel

def transcribe_audio(model, audio_file_path, language=None):
    transcribe_args = {
        "audio": audio_file_path,
        "beam_size": 5,
        "word_timestamps": True,
    }
    if language:
        transcribe_args["language"] = language
    
    segments, info = model.transcribe(**transcribe_args)
    return [
        Word(word=word.word, start=word.start, end=word.end)
        for segment in segments
        for word in segment.words
    ]
```

### SRT字幕ファイル生成
- 時間指定形式: `00:00:01,000 --> 00:00:03,500`
- 自動的な文章区切り
- 読みやすい文字数制限

## 3. 音声解析ツール

### FFprobeによる音声情報取得
```bash
# 音声ファイルの長さ取得
ffprobe -v quiet -show_entries format=duration -of csv=p=0 audio.wav

# 詳細な音声情報取得
ffprobe -v quiet -print_format json -show_format -show_streams audio.wav
```

### 音声セグメント分割
```bash
# 指定時間で音声分割
ffmpeg -i input.wav -ss 00:00:10 -t 00:00:05 -c copy segment.wav
```

## 4. ImageMagick - 画像・字幕生成

### テキストから画像生成
```bash
# 字幕画像生成
convert -size 640x480 -font font.ttf caption:"テキスト内容" subtitle.png

# 背景色・文字色指定
convert -size 640x480 -background black -fill white -font font.ttf caption:"テキスト" subtitle.png
```

## 5. 統合ワークフローの課題

### 現在の問題点
1. **音声長の不定性**: 段落ごとの音声時間が予測困難
2. **字幕タイミング**: 音声に合わせた適切な表示時間の算出
3. **画像切り替え**: 段落変わり目での自然な切り替え

### 技術的制約
- 音声生成後でないと正確な時間長が分からない
- 字幕の表示時間は音声の内容と長さに依存
- 画像の表示時間も音声長に合わせる必要がある

## 6. 解決すべき技術要素

### 必要な機能
1. **音声時間長の自動取得**
2. **段落ごとの音声セグメント分割**
3. **SRT字幕ファイルの自動生成**
4. **画像表示時間の自動調整**
5. **FFmpegでの統合処理**

### 同期精度の要件
- 音声と字幕の同期精度: ±0.1秒以内
- 画像切り替えタイミング: 段落境界で正確に
- 全体の再生時間: 音声総時間と一致

