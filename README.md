# 台本から動画への自動生成パイプライン

台本ファイルから音声・字幕・画像を統合した動画を自動生成するCLIベースのパイプラインシステムです。

## 🎯 主な特徴

- **台本リファレンス優先システム**: Whisper音声認識の誤字・脱字を台本テキストで補正
- **高精度同期制御**: FFmpegベースの音声・字幕・画像の完璧な同期
- **CLIベース**: 動画編集ソフト不要の完全コマンドライン操作
- **品質保証**: 自動品質チェックとパフォーマンス監視
- **拡張可能**: プラグインシステムによる機能拡張

## 🚀 クイックスタート

### 1. システム要件

- **OS**: macOS, Linux, Windows
- **Python**: 3.8以上
- **FFmpeg**: 最新版
- **メモリ**: 4GB以上推奨

### 2. インストール

```bash
# リポジトリのクローン
git clone https://github.com/your-repo/video-generation-pipeline.git
cd video-generation-pipeline

# システム依存関係のインストール
# macOS
brew install ffmpeg imagemagick

# Ubuntu/Debian
sudo apt-get install ffmpeg imagemagick

# Python依存関係のインストール
pip install -r requirements.txt
```

### 3. 基本的な使用方法

```bash
# サンプルパイプラインの実行
python3 sample_pipeline.py \
  --script 台本.md \
  --audio 音声1.wav 音声2.wav 音声3.wav \
  --images 画像1.png 画像2.png 画像3.png \
  --output 出力動画.mp4
```

## 📁 ファイル構成

```
video-generation-pipeline/
├── sample_pipeline.py          # サンプル実装
├── complete_pipeline_design.md # 完全設計書
├── requirements.txt            # Python依存関係
├── config.yaml                # 設定ファイル
├── README.md                  # このファイル
├── tests/                     # テストスイート
├── docs/                      # ドキュメント
└── examples/                  # 使用例
```

## 🎬 使用例

### 基本的なワークフロー

1. **台本の準備**: Markdown形式で台本を作成
2. **音声生成**: kamuicodeのMCPなどで音声ファイルを生成
3. **画像準備**: 各段落に対応する画像を用意
4. **動画生成**: パイプラインを実行して動画を生成

### 台本ファイルの形式

```markdown
# タイトル: 中村天風の教え

Transcript:

いいか、君。今から話すことをよく聞いてくれ。わしが今日話すことは、君の人生を根本から変えてしまう力を持っているのだ。

わしは中村天風だ。かつて肺結核で死の淵をさまよい、医者から見放された男だ。だがな、今こうして君の前で話している。

君は今、何か悩みを抱えているだろう。病気かもしれない、お金の問題かもしれない、人間関係かもしれない。
```

### 実行例

```bash
# 基本実行
python3 sample_pipeline.py \
  --script examples/中村天風.md \
  --audio audio/segment1.wav audio/segment2.wav audio/segment3.wav \
  --images images/image1.png images/image2.png images/image3.png \
  --output output/天風の教え.mp4

# 一時ファイルを保持して実行
python3 sample_pipeline.py \
  --script examples/中村天風.md \
  --audio audio/segment1.wav audio/segment2.wav audio/segment3.wav \
  --images images/image1.png images/image2.png images/image3.png \
  --output output/天風の教え.mp4 \
  --keep-temp

# カスタム一時ディレクトリを指定
python3 sample_pipeline.py \
  --script examples/中村天風.md \
  --audio audio/segment1.wav audio/segment2.wav audio/segment3.wav \
  --images images/image1.png images/image2.png images/image3.png \
  --output output/天風の教え.mp4 \
  --temp-dir /tmp/video_generation
```

## ⚙️ 設定

`config.yaml`ファイルで詳細な設定をカスタマイズできます：

```yaml
audio:
  whisper:
    model: "large-v3"  # Whisperモデル
    language: "ja"     # 言語設定
    
video:
  resolution: "1920x1080"  # 動画解像度
  framerate: 30           # フレームレート
  
subtitles:
  font_size: 24          # フォントサイズ
  font_color: "white"    # フォント色
  
matching:
  similarity_threshold: 0.6  # 類似度閾値
```

## 🧪 テスト

```bash
# 単体テストの実行
python3 -m pytest tests/ -v

# パフォーマンステストの実行
python3 performance_tests.py

# 統合テストの実行
python3 integration_tests.py
```

## 📊 品質保証

### 自動品質チェック

- 動画長の検証
- 解像度の確認
- ファイルサイズの妥当性チェック
- 字幕同期の検証

### パフォーマンス監視

- 実行時間の測定
- メモリ使用量の監視
- CPU使用率の追跡
- 品質スコアの算出

## 🔧 トラブルシューティング

### よくある問題

#### FFmpegが見つからない

```bash
# macOS
brew install ffmpeg

# Ubuntu
sudo apt-get install ffmpeg

# 確認
ffmpeg -version
```

#### Whisperモデルのダウンロードエラー

```bash
# 手動でモデルをダウンロード
python3 -c "from faster_whisper import WhisperModel; WhisperModel('base')"
```

#### メモリ不足エラー

```yaml
# config.yamlでモデルサイズを調整
audio:
  whisper:
    model: "base"  # large-v3 → base に変更
```

### ログの確認

```bash
# ログファイルの場所
tail -f logs/pipeline.log      # メインログ
tail -f logs/performance.log   # パフォーマンスログ
tail -f logs/error.log         # エラーログ
```

## 🚀 高度な使用方法

### カスタムプラグインの作成

```python
class CustomImageProcessor:
    def pre_video_generation(self, image_path, metadata):
        # カスタム画像処理
        return processed_image_path
```

### バッチ処理

```bash
# 複数の台本を一括処理
for script in scripts/*.md; do
    python3 sample_pipeline.py \
      --script "$script" \
      --audio "audio/$(basename "$script" .md)"*.wav \
      --images "images/$(basename "$script" .md)"*.png \
      --output "output/$(basename "$script" .md).mp4"
done
```

### 並列処理

```bash
# GNU parallelを使用した並列処理
parallel -j 4 python3 sample_pipeline.py \
  --script {} \
  --audio audio/{/.}*.wav \
  --images images/{/.}*.png \
  --output output/{/.}.mp4 \
  ::: scripts/*.md
```

## 📈 パフォーマンス最適化

### 推奨設定

- **CPU**: 4コア以上
- **メモリ**: 8GB以上
- **ストレージ**: SSD推奨
- **Whisperモデル**: 用途に応じて選択
  - `base`: 高速、低精度
  - `large-v3`: 低速、高精度

### 最適化のヒント

1. **並列処理**: 複数の動画を同時生成
2. **モデル選択**: 精度と速度のバランス
3. **一時ディレクトリ**: SSDに配置
4. **メモリ管理**: 大きなファイルは分割処理

## 🤝 コントリビューション

1. Forkしてください
2. フィーチャーブランチを作成してください (`git checkout -b feature/AmazingFeature`)
3. 変更をコミットしてください (`git commit -m 'Add some AmazingFeature'`)
4. ブランチにプッシュしてください (`git push origin feature/AmazingFeature`)
5. プルリクエストを開いてください

## 📄 ライセンス

このプロジェクトはMITライセンスの下で公開されています。詳細は`LICENSE`ファイルを参照してください。

## 🙏 謝辞

- [faster-whisper](https://github.com/guillaumekln/faster-whisper) - 高速音声認識
- [FFmpeg](https://ffmpeg.org/) - 動画処理エンジン
- [kamuicode MCP](https://github.com/kamuicode) - 音声生成システム

## 📞 サポート

- **Issues**: [GitHub Issues](https://github.com/your-repo/video-generation-pipeline/issues)
- **Discussions**: [GitHub Discussions](https://github.com/your-repo/video-generation-pipeline/discussions)
- **Email**: support@example.com

---

**作成者**: Manus AI  
**最終更新**: 2025年8月12日

