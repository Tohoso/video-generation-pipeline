# 台本から動画への完全自動生成パイプライン設計書

**著者**: Manus AI  
**作成日**: 2025年8月12日  
**バージョン**: 1.0

## 概要

本設計書では、台本ファイルから動画を自動生成するCLIベースのパイプラインにおける音声・字幕・画像の同期問題を解決し、台本テキストを優先した高精度な字幕生成システムを含む包括的なソリューションを提案する。

従来の動画制作パイプラインでは、音声生成後の字幕作成において音声認識の誤字・脱字が問題となり、また音声の長さに基づく画像表示時間の自動調整が困難であった。本システムでは、台本をリファレンスとして優先する革新的なマッチングシステムと、FFmpegベースの高精度同期機能を組み合わせることで、これらの課題を根本的に解決する。

## 1. システムアーキテクチャ

### 1.1 全体構成

本パイプラインは以下の5つの主要コンポーネントから構成される：

1. **台本解析エンジン**: 台本ファイルの構造解析と段落分割
2. **音声解析システム**: 音声ファイルの時間長取得と無音区間検出
3. **台本リファレンス字幕生成器**: Whisper認識結果と台本のマッチング
4. **画像同期制御システム**: 音声長に基づく画像表示時間の自動調整
5. **動画統合エンジン**: FFmpegによる最終動画の生成

### 1.2 データフロー

```
台本ファイル (.md) → 段落分割 → テキストセグメント配列
                                        ↓
音声ファイル群 (.wav) → 音声解析 → 時間長・無音区間データ
                                        ↓
                              Whisper音声認識
                                        ↓
                            台本マッチングシステム
                                        ↓
                        台本優先字幕 + タイムスタンプ
                                        ↓
画像ファイル群 (.png) → 画像同期制御 → 表示時間調整済み画像
                                        ↓
                              FFmpeg統合処理
                                        ↓
                            最終動画ファイル (.mp4)
```

### 1.3 技術スタック

- **音声処理**: FFmpeg, faster-whisper
- **画像処理**: FFmpeg, ImageMagick
- **テキスト処理**: Python標準ライブラリ, difflib
- **動画統合**: FFmpeg
- **プロジェクト管理**: Python, Bash

## 2. 台本解析エンジンの詳細設計

### 2.1 段落分割アルゴリズム

台本ファイルの構造を解析し、意味のある単位で分割することは、後続の音声・画像同期において極めて重要である。本システムでは、以下の多段階アプローチを採用する。

#### 基本分割処理

台本ファイルは通常、空行によって段落が区切られているが、実際の音声生成においては、より細かい制御が必要となる場合がある。基本分割処理では、以下の規則に従って段落を識別する：

1. 連続する空行を段落境界として認識
2. 特定の接続表現（「だがな、」「そこでだ、」「いいか、」等）を新段落の開始として処理
3. 文字数による自動分割（1段落あたり200文字を上限とする）

#### 意味的分割の強化

単純な空行分割だけでは、音声の自然な流れを反映できない場合がある。そのため、以下の意味的分割機能を実装する：

1. **話題転換の検出**: 「ところで」「さて」「次に」等の転換表現を検出
2. **強調表現の分離**: 「重要なのは」「覚えておけ」等の強調表現を独立段落として処理
3. **引用・例示の分離**: 「例えば」「つまり」等で始まる説明部分を分離

### 2.2 メタデータ抽出

各段落について、以下のメタデータを抽出し、後続処理で活用する：

- **推定音声時間**: 文字数と読み上げ速度から算出
- **感情的強度**: 感嘆符や強調表現の密度から算出
- **話題カテゴリ**: キーワード分析による分類
- **画像推奨タイプ**: 内容に基づく画像種別の推定

## 3. 音声解析システムの実装

### 3.1 FFmpegによる音声情報取得

音声ファイルの詳細な分析は、正確な同期制御の基盤となる。FFmpegのsilencedetectフィルタを活用し、以下の情報を取得する：

#### 基本音声情報

```bash
# 音声ファイルの基本情報取得
ffprobe -v quiet -print_format json -show_format -show_streams audio.wav

# 音声の長さを秒単位で取得
ffprobe -v quiet -show_entries format=duration -of csv=p=0 audio.wav
```

#### 無音区間の詳細検出

無音区間の検出は、段落境界の自動識別において重要な役割を果たす。以下のパラメータ調整により、最適な検出精度を実現する：

```bash
# 高精度無音区間検出
ffmpeg -i audio.wav -af silencedetect=n=0.001:d=0.3:m=0 -vn -f null - 2>&1 | grep silence

# JSON形式での詳細出力
ffprobe -v error -f lavfi -i amovie=audio.wav,silencedetect=n=0.001:d=0.3 \
    -select_streams a:0 \
    -show_entries packet_tags=lavfi.silence_start,lavfi.silence_end,lavfi.silence_duration \
    -of json > silence_analysis.json
```

### 3.2 音声セグメント自動分割

検出された無音区間を基に、音声ファイルを段落単位で自動分割する。この処理により、各段落に対応する個別の音声ファイルが生成され、後続の画像同期処理が大幅に簡素化される。

#### 分割処理の最適化

無音区間の検出結果をそのまま分割点として使用すると、不自然な切れ目が生じる場合がある。そのため、以下の最適化処理を実装する：

1. **最小セグメント長の保証**: 3秒未満のセグメントは前後と結合
2. **無音区間の調整**: 0.1秒未満の無音は無視、0.5秒以上の無音は分割点として採用
3. **フェードイン・フェードアウト**: 各セグメントの開始・終了に0.1秒のフェード処理を適用

## 4. 台本リファレンス字幕生成システム

### 4.1 Whisper音声認識の最適化

faster-whisperを使用した音声認識において、日本語の認識精度を最大化するため、以下の設定を採用する：

#### モデル選択と設定

```python
from faster_whisper import WhisperModel

# 最適化されたモデル設定
model = WhisperModel(
    "large-v3",
    device="cpu",  # M3 Mac環境での安定動作を考慮
    compute_type="int8"  # メモリ使用量の最適化
)

# 認識パラメータの最適化
transcribe_options = {
    "beam_size": 5,
    "word_timestamps": True,
    "language": "ja",
    "temperature": 0.0,  # 一貫性を重視
    "compression_ratio_threshold": 2.4,
    "log_prob_threshold": -1.0,
    "no_speech_threshold": 0.6
}
```

#### 認識精度向上のための前処理

音声認識の精度を向上させるため、以下の前処理を実装する：

1. **ノイズ除去**: FFmpegのafftdnフィルタによる背景ノイズの除去
2. **音量正規化**: 一定の音量レベルへの正規化処理
3. **サンプリングレート統一**: 16kHzへの統一（Whisperの最適化に合わせて）

### 4.2 高度なテキストマッチングアルゴリズム

台本テキストとWhisper認識結果のマッチングにおいて、単純な文字列比較では不十分な場合が多い。本システムでは、以下の多層マッチングアプローチを採用する。

#### レベル1: 基本文字列マッチング

```python
def basic_string_matching(script_text, whisper_text):
    """基本的な文字列マッチング"""
    # 正規化処理
    script_normalized = normalize_japanese_text(script_text)
    whisper_normalized = normalize_japanese_text(whisper_text)
    
    # 編集距離による類似度計算
    matcher = difflib.SequenceMatcher(None, script_normalized, whisper_normalized)
    return matcher.ratio()

def normalize_japanese_text(text):
    """日本語テキストの正規化"""
    import re
    
    # 句読点の統一
    text = re.sub(r'[、。，．！？!?]', '', text)
    
    # 空白文字の除去
    text = re.sub(r'\s+', '', text)
    
    # ひらがな・カタカナの統一（オプション）
    # text = convert_katakana_to_hiragana(text)
    
    return text.lower()
```

#### レベル2: 音韻類似度マッチング

日本語の音韻的類似性を考慮したマッチングを実装する。これにより、漢字の読み間違いや同音異義語による認識ミスを補正できる。

```python
def phonetic_matching(script_text, whisper_text):
    """音韻類似度によるマッチング"""
    try:
        import pykakasi
        
        kks = pykakasi.kakasi()
        kks.setMode('J', 'H')  # 漢字をひらがなに
        kks.setMode('K', 'H')  # カタカナをひらがなに
        conv = kks.getConverter()
        
        script_hiragana = conv.do(script_text)
        whisper_hiragana = conv.do(whisper_text)
        
        matcher = difflib.SequenceMatcher(None, script_hiragana, whisper_hiragana)
        return matcher.ratio()
        
    except ImportError:
        # pykakasi が利用できない場合は基本マッチングにフォールバック
        return basic_string_matching(script_text, whisper_text)
```

#### レベル3: 意味的類似度マッチング

文脈や意味的な類似性を考慮したマッチングを実装する。これにより、表現の違いや言い回しの変化に対応できる。

### 4.3 動的プログラミングによる最適マッチング

複数の段落と複数のWhisperセグメントを最適にマッチングするため、動的プログラミングアルゴリズムを実装する。

```python
def optimal_segment_matching(script_segments, whisper_segments):
    """動的プログラミングによる最適セグメントマッチング"""
    n, m = len(script_segments), len(whisper_segments)
    
    # DPテーブルの初期化
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    path = [[None] * (m + 1) for _ in range(n + 1)]
    
    # DPテーブルの構築
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            # マッチングスコアの計算
            match_score = calculate_comprehensive_similarity(
                script_segments[i-1], 
                whisper_segments[j-1]['text']
            )
            
            # 3つの選択肢を比較
            options = [
                (dp[i-1][j-1] + match_score, 'match'),  # マッチ
                (dp[i-1][j] - 0.1, 'skip_script'),      # 台本スキップ
                (dp[i][j-1] - 0.1, 'skip_whisper')      # Whisperスキップ
            ]
            
            best_score, best_action = max(options, key=lambda x: x[0])
            dp[i][j] = best_score
            path[i][j] = best_action
    
    # バックトラッキングによる最適パスの復元
    return backtrack_optimal_path(path, script_segments, whisper_segments)

def calculate_comprehensive_similarity(script_text, whisper_text):
    """包括的類似度計算"""
    # 複数の類似度指標を組み合わせ
    basic_sim = basic_string_matching(script_text, whisper_text)
    phonetic_sim = phonetic_matching(script_text, whisper_text)
    
    # 重み付き平均
    return 0.7 * basic_sim + 0.3 * phonetic_sim
```

## 5. 画像同期制御システム

### 5.1 画像表示時間の自動計算

各段落に対応する画像の表示時間は、対応する音声セグメントの長さに基づいて自動計算される。ただし、単純に音声長と同じにするだけでは、視覚的に不自然な結果となる場合がある。

#### 表示時間最適化アルゴリズム

```python
def calculate_optimal_image_duration(audio_duration, text_length, image_complexity):
    """最適な画像表示時間の計算"""
    
    # 基本表示時間（音声長ベース）
    base_duration = audio_duration
    
    # テキスト長による調整
    text_factor = min(1.2, max(0.8, text_length / 100))
    
    # 画像の複雑さによる調整
    complexity_factor = {
        'simple': 0.9,      # シンプルな画像は短めに
        'moderate': 1.0,    # 標準的な画像
        'complex': 1.1      # 複雑な画像は長めに
    }.get(image_complexity, 1.0)
    
    # 最小・最大表示時間の制限
    optimal_duration = base_duration * text_factor * complexity_factor
    return max(2.0, min(15.0, optimal_duration))
```

### 5.2 画像切り替え効果の実装

単純な画像切り替えではなく、自然な視覚効果を実現するため、FFmpegの高度なフィルタを活用する。

#### クロスフェード効果

```bash
# 2つの画像間のクロスフェード
ffmpeg -loop 1 -t 10 -i image1.png -loop 1 -t 10 -i image2.png \
    -filter_complex "[0:v][1:v]xfade=transition=fade:duration=1:offset=9" \
    -t 19 crossfade_output.mp4
```

#### ズーム・パン効果

```bash
# Ken Burns効果（ズーム・パン）
ffmpeg -loop 1 -t 10 -i image.png \
    -vf "scale=1920x1080,zoompan=z='min(zoom+0.0015,1.5)':d=250:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'" \
    kenburns_output.mp4
```

## 6. 動画統合エンジンの実装

### 6.1 セグメント別動画生成

各段落について、画像・音声・字幕を統合した個別動画を生成する。この段階的アプローチにより、問題の特定と修正が容易になる。

```bash
#!/bin/bash
# セグメント別動画生成スクリプト

generate_segment_video() {
    local segment_id=$1
    local image_file=$2
    local audio_file=$3
    local subtitle_file=$4
    local output_file=$5
    
    # 音声の長さを取得
    duration=$(ffprobe -v quiet -show_entries format=duration -of csv=p=0 "$audio_file")
    
    # 画像・音声・字幕を統合
    ffmpeg -loop 1 -t "$duration" -i "$image_file" \
           -i "$audio_file" \
           -vf "subtitles=$subtitle_file:force_style='FontSize=24,PrimaryColour=&Hffffff,OutlineColour=&H000000,Outline=2'" \
           -c:v libx264 -c:a aac -pix_fmt yuv420p \
           -shortest "$output_file"
}
```

### 6.2 最終動画の結合

個別セグメント動画を結合して最終的な動画を生成する。この際、セグメント間の自然な流れを保つため、適切な結合処理を実装する。

```bash
# 動画結合処理
combine_segment_videos() {
    local segment_dir=$1
    local output_file=$2
    
    # 結合リストファイルの生成
    find "$segment_dir" -name "segment_*.mp4" | sort -V | \
        sed "s/^/file '/" | sed "s/$/'/" > concat_list.txt
    
    # 動画結合
    ffmpeg -f concat -safe 0 -i concat_list.txt \
           -c copy "$output_file"
    
    # 一時ファイルの削除
    rm concat_list.txt
}
```

## 7. エラーハンドリングと品質保証

### 7.1 包括的エラーハンドリング

実際の運用において、様々なエラー状況に対応できる堅牢なシステムを構築する必要がある。

#### ファイル関連エラー

```python
def safe_file_operation(operation, filepath, *args, **kwargs):
    """安全なファイル操作"""
    try:
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"ファイルが見つかりません: {filepath}")
        
        if not os.access(filepath, os.R_OK):
            raise PermissionError(f"ファイルの読み取り権限がありません: {filepath}")
        
        return operation(filepath, *args, **kwargs)
        
    except Exception as e:
        logger.error(f"ファイル操作エラー: {filepath}, エラー: {str(e)}")
        raise
```

#### 音声処理エラー

```python
def robust_audio_processing(audio_file, max_retries=3):
    """堅牢な音声処理"""
    for attempt in range(max_retries):
        try:
            # 音声ファイルの検証
            validate_audio_file(audio_file)
            
            # 音声処理の実行
            result = process_audio(audio_file)
            return result
            
        except Exception as e:
            logger.warning(f"音声処理失敗 (試行 {attempt + 1}/{max_retries}): {str(e)}")
            if attempt == max_retries - 1:
                raise
            time.sleep(1)  # リトライ前の待機
```

### 7.2 品質保証機能

#### 自動品質チェック

```python
def quality_assurance_check(video_file, expected_duration, subtitle_file):
    """動画品質の自動チェック"""
    issues = []
    
    # 動画長の確認
    actual_duration = get_video_duration(video_file)
    if abs(actual_duration - expected_duration) > 1.0:
        issues.append(f"動画長の不一致: 期待値{expected_duration}秒, 実際{actual_duration}秒")
    
    # 字幕同期の確認
    sync_issues = check_subtitle_sync(video_file, subtitle_file)
    issues.extend(sync_issues)
    
    # 音声品質の確認
    audio_issues = check_audio_quality(video_file)
    issues.extend(audio_issues)
    
    return issues
```

#### パフォーマンス監視

```python
import time
import psutil
from functools import wraps

def monitor_performance(func):
    """パフォーマンス監視デコレータ"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        start_memory = psutil.Process().memory_info().rss
        
        try:
            result = func(*args, **kwargs)
            
            end_time = time.time()
            end_memory = psutil.Process().memory_info().rss
            
            execution_time = end_time - start_time
            memory_usage = (end_memory - start_memory) / 1024 / 1024  # MB
            
            logger.info(f"{func.__name__}: 実行時間 {execution_time:.2f}秒, "
                       f"メモリ使用量 {memory_usage:.2f}MB")
            
            return result
            
        except Exception as e:
            logger.error(f"{func.__name__} でエラーが発生: {str(e)}")
            raise
    
    return wrapper
```

## 8. 設定管理とカスタマイズ

### 8.1 設定ファイルシステム

ユーザーが容易にシステムをカスタマイズできるよう、YAML形式の設定ファイルシステムを実装する。

```yaml
# config.yaml
audio:
  silence_detection:
    noise_threshold: 0.001
    min_duration: 0.3
    mono_analysis: false
  
  whisper:
    model: "large-v3"
    language: "ja"
    beam_size: 5
    temperature: 0.0

video:
  resolution: "1920x1080"
  framerate: 30
  codec: "libx264"
  quality: "high"

subtitles:
  font_size: 24
  font_color: "white"
  outline_color: "black"
  outline_width: 2
  position: "bottom"

matching:
  similarity_threshold: 0.6
  phonetic_weight: 0.3
  basic_weight: 0.7

output:
  temp_directory: "./temp"
  keep_intermediate_files: false
  log_level: "INFO"
```

### 8.2 プラグインシステム

将来的な拡張性を考慮し、プラグインシステムを設計する。

```python
class PluginManager:
    """プラグイン管理システム"""
    
    def __init__(self):
        self.plugins = {}
        self.hooks = {
            'pre_audio_processing': [],
            'post_audio_processing': [],
            'pre_video_generation': [],
            'post_video_generation': []
        }
    
    def register_plugin(self, name, plugin_class):
        """プラグインの登録"""
        self.plugins[name] = plugin_class()
        
        # フックの登録
        for hook_name in self.hooks:
            if hasattr(self.plugins[name], hook_name):
                self.hooks[hook_name].append(getattr(self.plugins[name], hook_name))
    
    def execute_hook(self, hook_name, *args, **kwargs):
        """フックの実行"""
        results = []
        for hook_func in self.hooks.get(hook_name, []):
            try:
                result = hook_func(*args, **kwargs)
                results.append(result)
            except Exception as e:
                logger.error(f"プラグインフック実行エラー ({hook_name}): {str(e)}")
        
        return results
```

この設計により、ユーザーは独自の音声処理アルゴリズムや画像効果を容易に追加できるようになる。



## 9. 完全実装例

### 9.1 メインパイプラインクラス

以下に、全機能を統合したメインパイプラインクラスの完全実装を示す。

```python
#!/usr/bin/env python3
"""
台本から動画への完全自動生成パイプライン
メインパイプラインクラスの実装
"""

import os
import json
import yaml
import logging
import subprocess
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import tempfile
import shutil

@dataclass
class ProcessingResult:
    """処理結果を格納するデータクラス"""
    success: bool
    message: str
    data: Optional[Dict] = None
    execution_time: Optional[float] = None

class VideoGenerationPipeline:
    """台本から動画への完全自動生成パイプライン"""
    
    def __init__(self, config_file: str = "config.yaml"):
        """パイプラインの初期化"""
        self.config = self._load_config(config_file)
        self.logger = self._setup_logging()
        self.temp_dir = Path(self.config['output']['temp_directory'])
        self.temp_dir.mkdir(exist_ok=True)
        
        # コンポーネントの初期化
        self.script_analyzer = ScriptAnalyzer(self.config)
        self.audio_processor = AudioProcessor(self.config)
        self.subtitle_generator = SubtitleGenerator(self.config)
        self.image_controller = ImageController(self.config)
        self.video_integrator = VideoIntegrator(self.config)
        
        self.logger.info("動画生成パイプラインを初期化しました")
    
    def _load_config(self, config_file: str) -> Dict:
        """設定ファイルの読み込み"""
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            # デフォルト設定を返す
            return self._get_default_config()
    
    def _get_default_config(self) -> Dict:
        """デフォルト設定の取得"""
        return {
            'audio': {
                'silence_detection': {
                    'noise_threshold': 0.001,
                    'min_duration': 0.3,
                    'mono_analysis': False
                },
                'whisper': {
                    'model': 'large-v3',
                    'language': 'ja',
                    'beam_size': 5,
                    'temperature': 0.0
                }
            },
            'video': {
                'resolution': '1920x1080',
                'framerate': 30,
                'codec': 'libx264',
                'quality': 'high'
            },
            'subtitles': {
                'font_size': 24,
                'font_color': 'white',
                'outline_color': 'black',
                'outline_width': 2,
                'position': 'bottom'
            },
            'matching': {
                'similarity_threshold': 0.6,
                'phonetic_weight': 0.3,
                'basic_weight': 0.7
            },
            'output': {
                'temp_directory': './temp',
                'keep_intermediate_files': False,
                'log_level': 'INFO'
            }
        }
    
    def _setup_logging(self) -> logging.Logger:
        """ログシステムの設定"""
        logger = logging.getLogger('VideoGenerationPipeline')
        logger.setLevel(getattr(logging, self.config['output']['log_level']))
        
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
        
        return logger
    
    @monitor_performance
    def generate_video(self, script_file: str, audio_files: List[str], 
                      image_files: List[str], output_file: str) -> ProcessingResult:
        """メイン動画生成処理"""
        try:
            self.logger.info(f"動画生成を開始: {output_file}")
            
            # ステップ1: 台本解析
            script_result = self.script_analyzer.analyze_script(script_file)
            if not script_result.success:
                return ProcessingResult(False, f"台本解析エラー: {script_result.message}")
            
            script_segments = script_result.data['segments']
            self.logger.info(f"台本を{len(script_segments)}個のセグメントに分割しました")
            
            # ステップ2: 音声解析
            audio_result = self.audio_processor.analyze_audio_files(audio_files)
            if not audio_result.success:
                return ProcessingResult(False, f"音声解析エラー: {audio_result.message}")
            
            audio_segments = audio_result.data['segments']
            self.logger.info(f"{len(audio_segments)}個の音声セグメントを解析しました")
            
            # ステップ3: 字幕生成（台本リファレンス優先）
            subtitle_result = self.subtitle_generator.generate_subtitles(
                script_segments, audio_segments
            )
            if not subtitle_result.success:
                return ProcessingResult(False, f"字幕生成エラー: {subtitle_result.message}")
            
            subtitles = subtitle_result.data['subtitles']
            quality_score = subtitle_result.data['quality_score']
            self.logger.info(f"字幕生成完了 (品質スコア: {quality_score:.2f})")
            
            # ステップ4: 画像同期制御
            image_result = self.image_controller.sync_images(
                image_files, audio_segments, script_segments
            )
            if not image_result.success:
                return ProcessingResult(False, f"画像同期エラー: {image_result.message}")
            
            synced_images = image_result.data['synced_images']
            self.logger.info(f"{len(synced_images)}個の画像を同期しました")
            
            # ステップ5: 動画統合
            integration_result = self.video_integrator.integrate_video(
                audio_segments, synced_images, subtitles, output_file
            )
            if not integration_result.success:
                return ProcessingResult(False, f"動画統合エラー: {integration_result.message}")
            
            # ステップ6: 品質チェック
            quality_issues = self._quality_check(output_file, subtitles)
            if quality_issues:
                self.logger.warning(f"品質チェックで{len(quality_issues)}個の問題を検出")
                for issue in quality_issues:
                    self.logger.warning(f"  - {issue}")
            
            # 一時ファイルのクリーンアップ
            if not self.config['output']['keep_intermediate_files']:
                self._cleanup_temp_files()
            
            self.logger.info(f"動画生成が完了しました: {output_file}")
            
            return ProcessingResult(
                True, 
                "動画生成が正常に完了しました",
                {
                    'output_file': output_file,
                    'quality_score': quality_score,
                    'quality_issues': quality_issues,
                    'segments_count': len(script_segments)
                }
            )
            
        except Exception as e:
            self.logger.error(f"動画生成中にエラーが発生: {str(e)}")
            return ProcessingResult(False, f"予期しないエラー: {str(e)}")
    
    def _quality_check(self, video_file: str, subtitles: List[Dict]) -> List[str]:
        """動画品質の自動チェック"""
        issues = []
        
        try:
            # 動画ファイルの存在確認
            if not os.path.exists(video_file):
                issues.append("出力動画ファイルが見つかりません")
                return issues
            
            # 動画の基本情報取得
            video_info = self._get_video_info(video_file)
            
            # 動画長の確認
            expected_duration = sum(sub['end'] - sub['start'] for sub in subtitles)
            actual_duration = video_info.get('duration', 0)
            
            if abs(actual_duration - expected_duration) > 2.0:
                issues.append(f"動画長の不一致: 期待値{expected_duration:.1f}秒, 実際{actual_duration:.1f}秒")
            
            # 解像度の確認
            expected_resolution = self.config['video']['resolution']
            actual_resolution = f"{video_info.get('width', 0)}x{video_info.get('height', 0)}"
            
            if actual_resolution != expected_resolution:
                issues.append(f"解像度の不一致: 期待値{expected_resolution}, 実際{actual_resolution}")
            
            # ファイルサイズの確認
            file_size = os.path.getsize(video_file) / (1024 * 1024)  # MB
            if file_size < 1.0:
                issues.append(f"ファイルサイズが小さすぎます: {file_size:.1f}MB")
            
        except Exception as e:
            issues.append(f"品質チェック中にエラー: {str(e)}")
        
        return issues
    
    def _get_video_info(self, video_file: str) -> Dict:
        """動画ファイルの情報取得"""
        try:
            cmd = [
                'ffprobe', '-v', 'quiet', '-print_format', 'json',
                '-show_format', '-show_streams', video_file
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            info = json.loads(result.stdout)
            
            video_stream = next(
                (stream for stream in info['streams'] if stream['codec_type'] == 'video'),
                {}
            )
            
            return {
                'duration': float(info['format'].get('duration', 0)),
                'width': int(video_stream.get('width', 0)),
                'height': int(video_stream.get('height', 0)),
                'codec': video_stream.get('codec_name', 'unknown')
            }
            
        except Exception as e:
            self.logger.error(f"動画情報取得エラー: {str(e)}")
            return {}
    
    def _cleanup_temp_files(self):
        """一時ファイルのクリーンアップ"""
        try:
            if self.temp_dir.exists():
                shutil.rmtree(self.temp_dir)
                self.temp_dir.mkdir(exist_ok=True)
                self.logger.info("一時ファイルをクリーンアップしました")
        except Exception as e:
            self.logger.warning(f"一時ファイルクリーンアップエラー: {str(e)}")

class ScriptAnalyzer:
    """台本解析クラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.logger = logging.getLogger('ScriptAnalyzer')
    
    def analyze_script(self, script_file: str) -> ProcessingResult:
        """台本ファイルの解析"""
        try:
            with open(script_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # タイトル行の除去
            lines = content.split('\n')
            content_start = 0
            for i, line in enumerate(lines):
                if 'Transcript:' in line:
                    content_start = i + 1
                    break
            
            if content_start > 0:
                content = '\n'.join(lines[content_start:])
            
            # 段落分割
            segments = self._split_into_segments(content)
            
            # メタデータ抽出
            for i, segment in enumerate(segments):
                segments[i] = {
                    'id': i,
                    'text': segment,
                    'estimated_duration': self._estimate_duration(segment),
                    'emotion_intensity': self._analyze_emotion(segment),
                    'topic_category': self._categorize_topic(segment)
                }
            
            return ProcessingResult(
                True,
                f"{len(segments)}個のセグメントに分割しました",
                {'segments': segments}
            )
            
        except Exception as e:
            return ProcessingResult(False, f"台本解析エラー: {str(e)}")
    
    def _split_into_segments(self, content: str) -> List[str]:
        """台本の段落分割"""
        paragraphs = []
        lines = content.strip().split('\n')
        current_paragraph = []
        
        for line in lines:
            line = line.strip()
            if line:
                current_paragraph.append(line)
            else:
                if current_paragraph:
                    paragraphs.append(' '.join(current_paragraph))
                    current_paragraph = []
        
        if current_paragraph:
            paragraphs.append(' '.join(current_paragraph))
        
        return paragraphs
    
    def _estimate_duration(self, text: str) -> float:
        """推定音声時間の計算"""
        # 日本語の平均読み上げ速度: 約300文字/分
        chars_per_minute = 300
        char_count = len(text)
        return (char_count / chars_per_minute) * 60
    
    def _analyze_emotion(self, text: str) -> float:
        """感情的強度の分析"""
        emotion_markers = ['！', '？', '馬鹿者', '断言', '確信', '驚く', '奇跡']
        intensity = sum(text.count(marker) for marker in emotion_markers)
        return min(1.0, intensity / 10.0)
    
    def _categorize_topic(self, text: str) -> str:
        """話題カテゴリの分類"""
        categories = {
            'introduction': ['わしは', '今から話す', '君に教えよう'],
            'experience': ['わしが', '体験', '経験', '実践'],
            'teaching': ['いいか', 'だがな', '覚えておけ', '重要'],
            'conclusion': ['最後に', 'さあ', '行け', '成功を確信']
        }
        
        for category, keywords in categories.items():
            if any(keyword in text for keyword in keywords):
                return category
        
        return 'general'

class AudioProcessor:
    """音声処理クラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.logger = logging.getLogger('AudioProcessor')
    
    def analyze_audio_files(self, audio_files: List[str]) -> ProcessingResult:
        """音声ファイル群の解析"""
        try:
            segments = []
            
            for i, audio_file in enumerate(audio_files):
                # 音声情報の取得
                duration = self._get_audio_duration(audio_file)
                silence_data = self._detect_silence(audio_file)
                
                segments.append({
                    'id': i,
                    'file': audio_file,
                    'duration': duration,
                    'silence_regions': silence_data,
                    'start_time': sum(seg['duration'] for seg in segments),
                    'end_time': sum(seg['duration'] for seg in segments) + duration
                })
            
            return ProcessingResult(
                True,
                f"{len(segments)}個の音声セグメントを解析しました",
                {'segments': segments}
            )
            
        except Exception as e:
            return ProcessingResult(False, f"音声解析エラー: {str(e)}")
    
    def _get_audio_duration(self, audio_file: str) -> float:
        """音声ファイルの長さ取得"""
        try:
            cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', 
                   '-of', 'csv=p=0', audio_file]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return float(result.stdout.strip())
        except Exception as e:
            self.logger.error(f"音声長取得エラー: {str(e)}")
            return 0.0
    
    def _detect_silence(self, audio_file: str) -> List[Dict]:
        """無音区間の検出"""
        try:
            silence_config = self.config['audio']['silence_detection']
            
            cmd = [
                'ffmpeg', '-i', audio_file,
                '-af', f"silencedetect=n={silence_config['noise_threshold']}:"
                       f"d={silence_config['min_duration']}:"
                       f"m={int(silence_config['mono_analysis'])}",
                '-vn', '-f', 'null', '-'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            # 無音区間の解析
            silence_regions = []
            for line in result.stderr.split('\n'):
                if 'silence_start:' in line:
                    start = float(line.split('silence_start: ')[1])
                elif 'silence_end:' in line and 'silence_duration:' in line:
                    parts = line.split('|')
                    end = float(parts[0].split('silence_end: ')[1])
                    duration = float(parts[1].split('silence_duration: ')[1])
                    
                    silence_regions.append({
                        'start': start,
                        'end': end,
                        'duration': duration
                    })
            
            return silence_regions
            
        except Exception as e:
            self.logger.error(f"無音検出エラー: {str(e)}")
            return []

class SubtitleGenerator:
    """字幕生成クラス（台本リファレンス優先）"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.logger = logging.getLogger('SubtitleGenerator')
        self.matcher = ScriptReferenceMatcher(
            self.config['matching']['similarity_threshold']
        )
    
    def generate_subtitles(self, script_segments: List[Dict], 
                          audio_segments: List[Dict]) -> ProcessingResult:
        """台本リファレンス優先の字幕生成"""
        try:
            # Whisper音声認識の実行
            whisper_results = self._run_whisper_recognition(audio_segments)
            
            # 台本とWhisper結果のマッチング
            script_texts = [seg['text'] for seg in script_segments]
            matched_segments = self.matcher.match_script_with_whisper(
                script_texts, whisper_results
            )
            
            # 品質評価
            quality_report = self.matcher.evaluate_matching_quality(matched_segments)
            
            # SRT形式の字幕生成
            srt_content = self._generate_srt_content(matched_segments)
            
            return ProcessingResult(
                True,
                f"{len(matched_segments)}個の字幕セグメントを生成しました",
                {
                    'subtitles': matched_segments,
                    'srt_content': srt_content,
                    'quality_score': quality_report['quality_score'],
                    'quality_report': quality_report
                }
            )
            
        except Exception as e:
            return ProcessingResult(False, f"字幕生成エラー: {str(e)}")
    
    def _run_whisper_recognition(self, audio_segments: List[Dict]) -> List[Dict]:
        """Whisper音声認識の実行"""
        try:
            from faster_whisper import WhisperModel
            
            whisper_config = self.config['audio']['whisper']
            model = WhisperModel(
                whisper_config['model'],
                device="cpu",
                compute_type="int8"
            )
            
            all_segments = []
            current_time = 0
            
            for audio_segment in audio_segments:
                segments, info = model.transcribe(
                    audio_segment['file'],
                    beam_size=whisper_config['beam_size'],
                    word_timestamps=True,
                    language=whisper_config['language'],
                    temperature=whisper_config['temperature']
                )
                
                for segment in segments:
                    all_segments.append({
                        'text': segment.text.strip(),
                        'start': current_time + segment.start,
                        'end': current_time + segment.end
                    })
                
                current_time += audio_segment['duration']
            
            return all_segments
            
        except ImportError:
            self.logger.error("faster-whisperがインストールされていません")
            # モックデータを返す（開発・テスト用）
            return self._generate_mock_whisper_data(audio_segments)
        except Exception as e:
            self.logger.error(f"Whisper認識エラー: {str(e)}")
            return []
    
    def _generate_mock_whisper_data(self, audio_segments: List[Dict]) -> List[Dict]:
        """モックWhisperデータの生成（テスト用）"""
        mock_segments = []
        current_time = 0
        
        for audio_segment in audio_segments:
            # 簡単なモックテキスト生成
            mock_text = f"音声セグメント{audio_segment['id']}の内容"
            
            mock_segments.append({
                'text': mock_text,
                'start': current_time,
                'end': current_time + audio_segment['duration']
            })
            
            current_time += audio_segment['duration']
        
        return mock_segments
    
    def _generate_srt_content(self, matched_segments: List[Dict]) -> str:
        """SRT形式の字幕コンテンツ生成"""
        srt_lines = []
        
        for i, segment in enumerate(matched_segments, 1):
            start_time = self._format_srt_timestamp(segment['start'])
            end_time = self._format_srt_timestamp(segment['end'])
            
            srt_lines.extend([
                str(i),
                f"{start_time} --> {end_time}",
                segment['text'],
                ""
            ])
        
        return '\n'.join(srt_lines)
    
    def _format_srt_timestamp(self, seconds: float) -> str:
        """SRT形式のタイムスタンプフォーマット"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millisecs = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"

class ImageController:
    """画像同期制御クラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.logger = logging.getLogger('ImageController')
    
    def sync_images(self, image_files: List[str], audio_segments: List[Dict], 
                   script_segments: List[Dict]) -> ProcessingResult:
        """画像の同期制御"""
        try:
            synced_images = []
            
            for i, (image_file, audio_segment, script_segment) in enumerate(
                zip(image_files, audio_segments, script_segments)
            ):
                # 最適な表示時間の計算
                optimal_duration = self._calculate_optimal_duration(
                    audio_segment['duration'],
                    len(script_segment['text']),
                    self._analyze_image_complexity(image_file)
                )
                
                synced_images.append({
                    'id': i,
                    'file': image_file,
                    'duration': optimal_duration,
                    'start_time': audio_segment['start_time'],
                    'end_time': audio_segment['end_time'],
                    'effects': self._determine_effects(script_segment)
                })
            
            return ProcessingResult(
                True,
                f"{len(synced_images)}個の画像を同期しました",
                {'synced_images': synced_images}
            )
            
        except Exception as e:
            return ProcessingResult(False, f"画像同期エラー: {str(e)}")
    
    def _calculate_optimal_duration(self, audio_duration: float, 
                                   text_length: int, complexity: str) -> float:
        """最適な画像表示時間の計算"""
        base_duration = audio_duration
        
        # テキスト長による調整
        text_factor = min(1.2, max(0.8, text_length / 100))
        
        # 画像複雑さによる調整
        complexity_factors = {
            'simple': 0.9,
            'moderate': 1.0,
            'complex': 1.1
        }
        complexity_factor = complexity_factors.get(complexity, 1.0)
        
        optimal_duration = base_duration * text_factor * complexity_factor
        return max(2.0, min(15.0, optimal_duration))
    
    def _analyze_image_complexity(self, image_file: str) -> str:
        """画像の複雑さ分析"""
        # 実際の実装では画像解析ライブラリを使用
        # ここでは簡単な推定を行う
        try:
            file_size = os.path.getsize(image_file) / (1024 * 1024)  # MB
            
            if file_size < 0.5:
                return 'simple'
            elif file_size < 2.0:
                return 'moderate'
            else:
                return 'complex'
                
        except Exception:
            return 'moderate'
    
    def _determine_effects(self, script_segment: Dict) -> List[str]:
        """スクリプト内容に基づく視覚効果の決定"""
        effects = []
        
        emotion_intensity = script_segment.get('emotion_intensity', 0)
        topic_category = script_segment.get('topic_category', 'general')
        
        if emotion_intensity > 0.5:
            effects.append('zoom_in')
        
        if topic_category == 'introduction':
            effects.append('fade_in')
        elif topic_category == 'conclusion':
            effects.append('fade_out')
        
        return effects

class VideoIntegrator:
    """動画統合クラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.logger = logging.getLogger('VideoIntegrator')
    
    def integrate_video(self, audio_segments: List[Dict], 
                       synced_images: List[Dict], subtitles: List[Dict], 
                       output_file: str) -> ProcessingResult:
        """動画の統合処理"""
        try:
            temp_segments = []
            
            # セグメント別動画の生成
            for i, (audio_seg, image_seg, subtitle_seg) in enumerate(
                zip(audio_segments, synced_images, subtitles)
            ):
                segment_file = f"temp_segment_{i:03d}.mp4"
                segment_path = Path(self.config['output']['temp_directory']) / segment_file
                
                result = self._create_segment_video(
                    audio_seg, image_seg, subtitle_seg, str(segment_path)
                )
                
                if result.success:
                    temp_segments.append(str(segment_path))
                else:
                    return ProcessingResult(False, f"セグメント{i}の生成に失敗: {result.message}")
            
            # セグメント動画の結合
            concat_result = self._concatenate_segments(temp_segments, output_file)
            if not concat_result.success:
                return concat_result
            
            return ProcessingResult(
                True,
                f"動画統合が完了しました: {output_file}",
                {'output_file': output_file, 'segments_count': len(temp_segments)}
            )
            
        except Exception as e:
            return ProcessingResult(False, f"動画統合エラー: {str(e)}")
    
    def _create_segment_video(self, audio_segment: Dict, image_segment: Dict, 
                             subtitle_segment: Dict, output_file: str) -> ProcessingResult:
        """個別セグメント動画の生成"""
        try:
            video_config = self.config['video']
            subtitle_config = self.config['subtitles']
            
            # 一時字幕ファイルの作成
            temp_srt = output_file.replace('.mp4', '.srt')
            with open(temp_srt, 'w', encoding='utf-8') as f:
                f.write("1\n")
                f.write("00:00:00,000 --> ")
                f.write(self._format_srt_timestamp(audio_segment['duration']))
                f.write("\n")
                f.write(subtitle_segment['text'])
                f.write("\n")
            
            # FFmpegコマンドの構築
            cmd = [
                'ffmpeg', '-y',
                '-loop', '1', '-t', str(audio_segment['duration']),
                '-i', image_segment['file'],
                '-i', audio_segment['file'],
                '-vf', self._build_video_filters(image_segment, subtitle_config, temp_srt),
                '-c:v', video_config['codec'],
                '-c:a', 'aac',
                '-pix_fmt', 'yuv420p',
                '-r', str(video_config['framerate']),
                '-shortest',
                output_file
            ]
            
            # FFmpeg実行
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            # 一時字幕ファイルの削除
            if os.path.exists(temp_srt):
                os.remove(temp_srt)
            
            if result.returncode != 0:
                return ProcessingResult(False, f"FFmpegエラー: {result.stderr}")
            
            return ProcessingResult(True, f"セグメント動画を生成しました: {output_file}")
            
        except Exception as e:
            return ProcessingResult(False, f"セグメント動画生成エラー: {str(e)}")
    
    def _build_video_filters(self, image_segment: Dict, subtitle_config: Dict, 
                            srt_file: str) -> str:
        """動画フィルタの構築"""
        filters = []
        
        # 解像度調整
        resolution = self.config['video']['resolution']
        filters.append(f"scale={resolution}")
        
        # 視覚効果の適用
        effects = image_segment.get('effects', [])
        if 'zoom_in' in effects:
            filters.append("zoompan=z='min(zoom+0.001,1.2)':d=125")
        
        # 字幕の追加
        subtitle_style = (
            f"FontSize={subtitle_config['font_size']},"
            f"PrimaryColour=&H{subtitle_config['font_color'].replace('#', '')},"
            f"OutlineColour=&H{subtitle_config['outline_color'].replace('#', '')},"
            f"Outline={subtitle_config['outline_width']}"
        )
        
        filters.append(f"subtitles={srt_file}:force_style='{subtitle_style}'")
        
        return ','.join(filters)
    
    def _concatenate_segments(self, segment_files: List[str], 
                             output_file: str) -> ProcessingResult:
        """セグメント動画の結合"""
        try:
            # 結合リストファイルの作成
            concat_list = Path(self.config['output']['temp_directory']) / 'concat_list.txt'
            
            with open(concat_list, 'w', encoding='utf-8') as f:
                for segment_file in segment_files:
                    f.write(f"file '{segment_file}'\n")
            
            # FFmpegによる結合
            cmd = [
                'ffmpeg', '-y',
                '-f', 'concat',
                '-safe', '0',
                '-i', str(concat_list),
                '-c', 'copy',
                output_file
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            # 一時ファイルの削除
            if concat_list.exists():
                concat_list.unlink()
            
            if result.returncode != 0:
                return ProcessingResult(False, f"動画結合エラー: {result.stderr}")
            
            return ProcessingResult(True, f"動画結合が完了しました: {output_file}")
            
        except Exception as e:
            return ProcessingResult(False, f"動画結合エラー: {str(e)}")
    
    def _format_srt_timestamp(self, seconds: float) -> str:
        """SRT形式のタイムスタンプフォーマット"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millisecs = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"

# メイン実行部分
def main():
    """メイン実行関数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='台本から動画への自動生成パイプライン')
    parser.add_argument('--script', required=True, help='台本ファイルのパス')
    parser.add_argument('--audio', required=True, nargs='+', help='音声ファイルのパス（複数可）')
    parser.add_argument('--images', required=True, nargs='+', help='画像ファイルのパス（複数可）')
    parser.add_argument('--output', required=True, help='出力動画ファイルのパス')
    parser.add_argument('--config', default='config.yaml', help='設定ファイルのパス')
    
    args = parser.parse_args()
    
    # パイプラインの実行
    pipeline = VideoGenerationPipeline(args.config)
    result = pipeline.generate_video(args.script, args.audio, args.images, args.output)
    
    if result.success:
        print(f"✅ {result.message}")
        if result.data:
            print(f"   品質スコア: {result.data.get('quality_score', 'N/A')}")
            print(f"   セグメント数: {result.data.get('segments_count', 'N/A')}")
            
            quality_issues = result.data.get('quality_issues', [])
            if quality_issues:
                print("⚠️  品質に関する注意事項:")
                for issue in quality_issues:
                    print(f"   - {issue}")
    else:
        print(f"❌ {result.message}")
        exit(1)

if __name__ == "__main__":
    main()
```

## 10. テストシステムの実装

### 10.1 単体テストの設計

各コンポーネントの動作を検証するための包括的な単体テストシステムを実装する。

```python
#!/usr/bin/env python3
"""
動画生成パイプラインの単体テストスイート
"""

import unittest
import tempfile
import os
import json
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

class TestScriptAnalyzer(unittest.TestCase):
    """台本解析クラスのテスト"""
    
    def setUp(self):
        """テスト前の準備"""
        self.config = {
            'output': {'temp_directory': './temp', 'log_level': 'INFO'}
        }
        self.analyzer = ScriptAnalyzer(self.config)
        
        # テスト用台本ファイルの作成
        self.test_script = """
タイトル: テスト台本

Transcript:

いいか、君。今から話すことをよく聞いてくれ。

わしは中村天風だ。かつて肺結核で死の淵をさまよった男だ。

君は今、何か悩みを抱えているだろう。病気かもしれない。
        """
        
        self.temp_file = tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.md')
        self.temp_file.write(self.test_script)
        self.temp_file.close()
    
    def tearDown(self):
        """テスト後のクリーンアップ"""
        if os.path.exists(self.temp_file.name):
            os.unlink(self.temp_file.name)
    
    def test_script_analysis_success(self):
        """台本解析の成功ケース"""
        result = self.analyzer.analyze_script(self.temp_file.name)
        
        self.assertTrue(result.success)
        self.assertIn('segments', result.data)
        self.assertEqual(len(result.data['segments']), 3)
        
        # 各セグメントの構造確認
        for segment in result.data['segments']:
            self.assertIn('id', segment)
            self.assertIn('text', segment)
            self.assertIn('estimated_duration', segment)
            self.assertIn('emotion_intensity', segment)
            self.assertIn('topic_category', segment)
    
    def test_script_analysis_file_not_found(self):
        """存在しないファイルのテスト"""
        result = self.analyzer.analyze_script('nonexistent_file.md')
        
        self.assertFalse(result.success)
        self.assertIn('台本解析エラー', result.message)
    
    def test_segment_splitting(self):
        """段落分割のテスト"""
        content = "段落1の内容です。\n\n段落2の内容です。\n\n段落3の内容です。"
        segments = self.analyzer._split_into_segments(content)
        
        self.assertEqual(len(segments), 3)
        self.assertEqual(segments[0], "段落1の内容です。")
        self.assertEqual(segments[1], "段落2の内容です。")
        self.assertEqual(segments[2], "段落3の内容です。")
    
    def test_duration_estimation(self):
        """音声時間推定のテスト"""
        short_text = "短いテキスト"
        long_text = "これは非常に長いテキストです。" * 20
        
        short_duration = self.analyzer._estimate_duration(short_text)
        long_duration = self.analyzer._estimate_duration(long_text)
        
        self.assertGreater(long_duration, short_duration)
        self.assertGreater(short_duration, 0)
    
    def test_emotion_analysis(self):
        """感情分析のテスト"""
        neutral_text = "普通の文章です。"
        emotional_text = "馬鹿者め！断言する！驚くべき奇跡だ！"
        
        neutral_intensity = self.analyzer._analyze_emotion(neutral_text)
        emotional_intensity = self.analyzer._analyze_emotion(emotional_text)
        
        self.assertGreater(emotional_intensity, neutral_intensity)
        self.assertLessEqual(emotional_intensity, 1.0)
        self.assertGreaterEqual(neutral_intensity, 0.0)

class TestAudioProcessor(unittest.TestCase):
    """音声処理クラスのテスト"""
    
    def setUp(self):
        """テスト前の準備"""
        self.config = {
            'audio': {
                'silence_detection': {
                    'noise_threshold': 0.001,
                    'min_duration': 0.3,
                    'mono_analysis': False
                }
            },
            'output': {'temp_directory': './temp', 'log_level': 'INFO'}
        }
        self.processor = AudioProcessor(self.config)
    
    @patch('subprocess.run')
    def test_audio_duration_extraction(self, mock_run):
        """音声長取得のテスト"""
        # ffprobeの出力をモック
        mock_run.return_value.stdout = "10.5"
        mock_run.return_value.returncode = 0
        
        duration = self.processor._get_audio_duration('test.wav')
        
        self.assertEqual(duration, 10.5)
        mock_run.assert_called_once()
    
    @patch('subprocess.run')
    def test_silence_detection(self, mock_run):
        """無音検出のテスト"""
        # ffmpegの出力をモック
        mock_stderr = """
        [silencedetect @ 0x123] silence_start: 5.0
        [silencedetect @ 0x123] silence_end: 6.5 | silence_duration: 1.5
        [silencedetect @ 0x123] silence_start: 10.0
        [silencedetect @ 0x123] silence_end: 11.0 | silence_duration: 1.0
        """
        mock_run.return_value.stderr = mock_stderr
        mock_run.return_value.returncode = 0
        
        silence_data = self.processor._detect_silence('test.wav')
        
        self.assertEqual(len(silence_data), 2)
        self.assertEqual(silence_data[0]['start'], 5.0)
        self.assertEqual(silence_data[0]['end'], 6.5)
        self.assertEqual(silence_data[0]['duration'], 1.5)

class TestScriptReferenceMatcher(unittest.TestCase):
    """台本リファレンスマッチャーのテスト"""
    
    def setUp(self):
        """テスト前の準備"""
        self.matcher = ScriptReferenceMatcher(similarity_threshold=0.6)
    
    def test_text_normalization(self):
        """テキスト正規化のテスト"""
        original = "こんにちは、世界！？"
        normalized = self.matcher.normalize_text(original)
        
        self.assertEqual(normalized, "こんにちは世界")
    
    def test_similarity_calculation(self):
        """類似度計算のテスト"""
        text1 = "これはテストです。"
        text2 = "これはテストです。"
        text3 = "全く違う内容です。"
        
        similarity_identical = self.matcher.calculate_similarity(text1, text2)
        similarity_different = self.matcher.calculate_similarity(text1, text3)
        
        self.assertEqual(similarity_identical, 1.0)
        self.assertLess(similarity_different, 0.5)
    
    def test_script_whisper_matching(self):
        """台本とWhisper結果のマッチングテスト"""
        script_segments = [
            "最初の段落です。",
            "二番目の段落です。",
            "最後の段落です。"
        ]
        
        whisper_segments = [
            {'text': "最初の段落です。", 'start': 0.0, 'end': 3.0},
            {'text': "二番目の段落です。", 'start': 3.5, 'end': 6.0},
            {'text': "最後の段落です。", 'start': 6.5, 'end': 9.0}
        ]
        
        matched = self.matcher.match_script_with_whisper(script_segments, whisper_segments)
        
        self.assertEqual(len(matched), 3)
        for i, match in enumerate(matched):
            self.assertEqual(match['text'], script_segments[i])
            self.assertGreater(match['similarity'], 0.9)
    
    def test_quality_evaluation(self):
        """品質評価のテスト"""
        matched_segments = [
            {'similarity': 0.9},
            {'similarity': 0.7},
            {'similarity': 0.5},
            {'similarity': 0.3}
        ]
        
        quality_report = self.matcher.evaluate_matching_quality(matched_segments)
        
        self.assertEqual(quality_report['total_segments'], 4)
        self.assertEqual(quality_report['high_quality'], 1)
        self.assertEqual(quality_report['medium_quality'], 1)
        self.assertEqual(quality_report['low_quality'], 2)

class TestVideoGenerationPipeline(unittest.TestCase):
    """メインパイプラインのテスト"""
    
    def setUp(self):
        """テスト前の準備"""
        self.temp_dir = tempfile.mkdtemp()
        self.config_file = os.path.join(self.temp_dir, 'test_config.yaml')
        
        # テスト用設定ファイルの作成
        test_config = {
            'audio': {
                'silence_detection': {
                    'noise_threshold': 0.001,
                    'min_duration': 0.3,
                    'mono_analysis': False
                },
                'whisper': {
                    'model': 'base',
                    'language': 'ja',
                    'beam_size': 5,
                    'temperature': 0.0
                }
            },
            'video': {
                'resolution': '1920x1080',
                'framerate': 30,
                'codec': 'libx264',
                'quality': 'high'
            },
            'subtitles': {
                'font_size': 24,
                'font_color': 'white',
                'outline_color': 'black',
                'outline_width': 2,
                'position': 'bottom'
            },
            'matching': {
                'similarity_threshold': 0.6,
                'phonetic_weight': 0.3,
                'basic_weight': 0.7
            },
            'output': {
                'temp_directory': self.temp_dir,
                'keep_intermediate_files': True,
                'log_level': 'INFO'
            }
        }
        
        with open(self.config_file, 'w', encoding='utf-8') as f:
            yaml.dump(test_config, f, default_flow_style=False, allow_unicode=True)
    
    def tearDown(self):
        """テスト後のクリーンアップ"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
    
    def test_pipeline_initialization(self):
        """パイプライン初期化のテスト"""
        pipeline = VideoGenerationPipeline(self.config_file)
        
        self.assertIsNotNone(pipeline.config)
        self.assertIsNotNone(pipeline.logger)
        self.assertIsNotNone(pipeline.script_analyzer)
        self.assertIsNotNone(pipeline.audio_processor)
        self.assertIsNotNone(pipeline.subtitle_generator)
        self.assertIsNotNone(pipeline.image_controller)
        self.assertIsNotNone(pipeline.video_integrator)
    
    def test_config_loading(self):
        """設定ファイル読み込みのテスト"""
        pipeline = VideoGenerationPipeline(self.config_file)
        
        self.assertEqual(pipeline.config['video']['resolution'], '1920x1080')
        self.assertEqual(pipeline.config['audio']['whisper']['language'], 'ja')
    
    def test_default_config_fallback(self):
        """デフォルト設定フォールバックのテスト"""
        pipeline = VideoGenerationPipeline('nonexistent_config.yaml')
        
        # デフォルト設定が読み込まれることを確認
        self.assertIsNotNone(pipeline.config)
        self.assertIn('audio', pipeline.config)
        self.assertIn('video', pipeline.config)

class TestIntegration(unittest.TestCase):
    """統合テスト"""
    
    def setUp(self):
        """テスト前の準備"""
        self.temp_dir = tempfile.mkdtemp()
        
        # テスト用ファイルの作成
        self.script_file = os.path.join(self.temp_dir, 'test_script.md')
        with open(self.script_file, 'w', encoding='utf-8') as f:
            f.write("""
タイトル: テスト台本

Transcript:

テスト用の最初の段落です。

テスト用の二番目の段落です。

テスト用の最後の段落です。
            """)
        
        # ダミー音声ファイル（実際のテストでは実ファイルを使用）
        self.audio_files = [
            os.path.join(self.temp_dir, 'audio1.wav'),
            os.path.join(self.temp_dir, 'audio2.wav'),
            os.path.join(self.temp_dir, 'audio3.wav')
        ]
        
        # ダミー画像ファイル
        self.image_files = [
            os.path.join(self.temp_dir, 'image1.png'),
            os.path.join(self.temp_dir, 'image2.png'),
            os.path.join(self.temp_dir, 'image3.png')
        ]
        
        # ダミーファイルの作成
        for file_path in self.audio_files + self.image_files:
            Path(file_path).touch()
    
    def tearDown(self):
        """テスト後のクリーンアップ"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
    
    @patch('subprocess.run')
    def test_end_to_end_pipeline(self, mock_run):
        """エンドツーエンドパイプラインのテスト"""
        # subprocess.runの戻り値をモック
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "5.0"
        mock_run.return_value.stderr = ""
        
        config_file = os.path.join(self.temp_dir, 'config.yaml')
        output_file = os.path.join(self.temp_dir, 'output.mp4')
        
        # 設定ファイルの作成
        config = {
            'output': {
                'temp_directory': self.temp_dir,
                'keep_intermediate_files': True,
                'log_level': 'INFO'
            }
        }
        
        with open(config_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f)
        
        # パイプラインの実行（モック環境）
        pipeline = VideoGenerationPipeline(config_file)
        
        # 各コンポーネントをモック
        with patch.object(pipeline.script_analyzer, 'analyze_script') as mock_script, \
             patch.object(pipeline.audio_processor, 'analyze_audio_files') as mock_audio, \
             patch.object(pipeline.subtitle_generator, 'generate_subtitles') as mock_subtitle, \
             patch.object(pipeline.image_controller, 'sync_images') as mock_image, \
             patch.object(pipeline.video_integrator, 'integrate_video') as mock_video:
            
            # モックの戻り値設定
            mock_script.return_value = ProcessingResult(True, "Success", {'segments': [{'text': 'test'}]})
            mock_audio.return_value = ProcessingResult(True, "Success", {'segments': [{'duration': 5.0}]})
            mock_subtitle.return_value = ProcessingResult(True, "Success", {
                'subtitles': [{'text': 'test', 'start': 0, 'end': 5}],
                'quality_score': 0.9
            })
            mock_image.return_value = ProcessingResult(True, "Success", {'synced_images': [{'file': 'test.png'}]})
            mock_video.return_value = ProcessingResult(True, "Success", {'output_file': output_file})
            
            result = pipeline.generate_video(
                self.script_file, self.audio_files, self.image_files, output_file
            )
            
            self.assertTrue(result.success)
            self.assertIn('動画生成が正常に完了', result.message)

def run_tests():
    """テストスイートの実行"""
    # テストスイートの作成
    test_suite = unittest.TestSuite()
    
    # 各テストクラスの追加
    test_classes = [
        TestScriptAnalyzer,
        TestAudioProcessor,
        TestScriptReferenceMatcher,
        TestVideoGenerationPipeline,
        TestIntegration
    ]
    
    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        test_suite.addTests(tests)
    
    # テストの実行
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(test_suite)
    
    # 結果の出力
    print(f"\n{'='*50}")
    print(f"テスト結果: {result.testsRun}件実行")
    print(f"成功: {result.testsRun - len(result.failures) - len(result.errors)}件")
    print(f"失敗: {len(result.failures)}件")
    print(f"エラー: {len(result.errors)}件")
    
    if result.failures:
        print(f"\n失敗したテスト:")
        for test, traceback in result.failures:
            print(f"  - {test}: {traceback.split('AssertionError: ')[-1].split('\n')[0]}")
    
    if result.errors:
        print(f"\nエラーが発生したテスト:")
        for test, traceback in result.errors:
            print(f"  - {test}: {traceback.split('\n')[-2]}")
    
    return result.wasSuccessful()

if __name__ == "__main__":
    success = run_tests()
    exit(0 if success else 1)
```

### 10.2 パフォーマンステスト

システムのパフォーマンスを測定し、最適化ポイントを特定するためのテストスイートを実装する。

```python
#!/usr/bin/env python3
"""
動画生成パイプラインのパフォーマンステスト
"""

import time
import psutil
import memory_profiler
from typing import Dict, List
import matplotlib.pyplot as plt
import json

class PerformanceProfiler:
    """パフォーマンス測定クラス"""
    
    def __init__(self):
        self.metrics = {}
        self.start_time = None
        self.start_memory = None
    
    def start_profiling(self, operation_name: str):
        """プロファイリング開始"""
        self.start_time = time.time()
        self.start_memory = psutil.Process().memory_info().rss / 1024 / 1024  # MB
        print(f"🔍 プロファイリング開始: {operation_name}")
    
    def end_profiling(self, operation_name: str):
        """プロファイリング終了"""
        end_time = time.time()
        end_memory = psutil.Process().memory_info().rss / 1024 / 1024  # MB
        
        execution_time = end_time - self.start_time
        memory_usage = end_memory - self.start_memory
        peak_memory = end_memory
        
        self.metrics[operation_name] = {
            'execution_time': execution_time,
            'memory_usage': memory_usage,
            'peak_memory': peak_memory,
            'cpu_percent': psutil.cpu_percent()
        }
        
        print(f"✅ プロファイリング完了: {operation_name}")
        print(f"   実行時間: {execution_time:.2f}秒")
        print(f"   メモリ使用量: {memory_usage:.2f}MB")
        print(f"   ピークメモリ: {peak_memory:.2f}MB")
        print(f"   CPU使用率: {psutil.cpu_percent()}%")
    
    def generate_report(self, output_file: str = "performance_report.json"):
        """パフォーマンスレポートの生成"""
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(self.metrics, f, indent=2, ensure_ascii=False)
        
        print(f"📊 パフォーマンスレポートを生成しました: {output_file}")
    
    def visualize_metrics(self, output_dir: str = "./performance_charts"):
        """メトリクスの可視化"""
        import os
        os.makedirs(output_dir, exist_ok=True)
        
        operations = list(self.metrics.keys())
        execution_times = [self.metrics[op]['execution_time'] for op in operations]
        memory_usages = [self.metrics[op]['memory_usage'] for op in operations]
        
        # 実行時間のグラフ
        plt.figure(figsize=(12, 6))
        plt.subplot(1, 2, 1)
        plt.bar(operations, execution_times)
        plt.title('実行時間比較')
        plt.ylabel('時間 (秒)')
        plt.xticks(rotation=45)
        
        # メモリ使用量のグラフ
        plt.subplot(1, 2, 2)
        plt.bar(operations, memory_usages)
        plt.title('メモリ使用量比較')
        plt.ylabel('メモリ (MB)')
        plt.xticks(rotation=45)
        
        plt.tight_layout()
        plt.savefig(f"{output_dir}/performance_comparison.png", dpi=300, bbox_inches='tight')
        plt.close()
        
        print(f"📈 パフォーマンスグラフを生成しました: {output_dir}/performance_comparison.png")

def benchmark_script_analysis(profiler: PerformanceProfiler, script_sizes: List[int]):
    """台本解析のベンチマーク"""
    from script_analyzer import ScriptAnalyzer
    
    config = {'output': {'temp_directory': './temp', 'log_level': 'ERROR'}}
    analyzer = ScriptAnalyzer(config)
    
    for size in script_sizes:
        # テスト用台本の生成
        test_script = "テスト段落です。" * size
        temp_file = f"temp_script_{size}.md"
        
        with open(temp_file, 'w', encoding='utf-8') as f:
            f.write(f"Transcript:\n\n{test_script}")
        
        profiler.start_profiling(f"script_analysis_{size}_chars")
        
        try:
            result = analyzer.analyze_script(temp_file)
            assert result.success
        finally:
            profiler.end_profiling(f"script_analysis_{size}_chars")
            os.remove(temp_file)

def benchmark_audio_processing(profiler: PerformanceProfiler, audio_durations: List[int]):
    """音声処理のベンチマーク"""
    from audio_processor import AudioProcessor
    
    config = {
        'audio': {
            'silence_detection': {
                'noise_threshold': 0.001,
                'min_duration': 0.3,
                'mono_analysis': False
            }
        },
        'output': {'temp_directory': './temp', 'log_level': 'ERROR'}
    }
    processor = AudioProcessor(config)
    
    for duration in audio_durations:
        # テスト用音声ファイルの生成（FFmpegを使用）
        temp_audio = f"temp_audio_{duration}s.wav"
        
        subprocess.run([
            'ffmpeg', '-f', 'lavfi', '-i', f'sine=frequency=440:duration={duration}',
            '-y', temp_audio
        ], capture_output=True)
        
        profiler.start_profiling(f"audio_processing_{duration}s")
        
        try:
            result = processor.analyze_audio_files([temp_audio])
            assert result.success
        finally:
            profiler.end_profiling(f"audio_processing_{duration}s")
            if os.path.exists(temp_audio):
                os.remove(temp_audio)

def benchmark_subtitle_generation(profiler: PerformanceProfiler, segment_counts: List[int]):
    """字幕生成のベンチマーク"""
    from subtitle_generator import SubtitleGenerator
    
    config = {
        'audio': {'whisper': {'model': 'base', 'language': 'ja'}},
        'matching': {'similarity_threshold': 0.6},
        'output': {'temp_directory': './temp', 'log_level': 'ERROR'}
    }
    generator = SubtitleGenerator(config)
    
    for count in segment_counts:
        # テストデータの生成
        script_segments = [
            {'text': f"テストセグメント{i}の内容です。", 'id': i}
            for i in range(count)
        ]
        
        audio_segments = [
            {'file': f'audio_{i}.wav', 'duration': 5.0, 'id': i}
            for i in range(count)
        ]
        
        profiler.start_profiling(f"subtitle_generation_{count}_segments")
        
        try:
            # モック環境での実行
            with patch.object(generator, '_run_whisper_recognition') as mock_whisper:
                mock_whisper.return_value = [
                    {'text': f"認識結果{i}", 'start': i*5, 'end': (i+1)*5}
                    for i in range(count)
                ]
                
                result = generator.generate_subtitles(script_segments, audio_segments)
                assert result.success
        finally:
            profiler.end_profiling(f"subtitle_generation_{count}_segments")

def run_performance_tests():
    """パフォーマンステストの実行"""
    profiler = PerformanceProfiler()
    
    print("🚀 パフォーマンステストを開始します")
    
    # 台本解析のベンチマーク
    print("\n📝 台本解析のベンチマーク")
    script_sizes = [100, 500, 1000, 5000, 10000]  # 文字数
    benchmark_script_analysis(profiler, script_sizes)
    
    # 音声処理のベンチマーク
    print("\n🎵 音声処理のベンチマーク")
    audio_durations = [10, 30, 60, 180, 300]  # 秒
    benchmark_audio_processing(profiler, audio_durations)
    
    # 字幕生成のベンチマーク
    print("\n💬 字幕生成のベンチマーク")
    segment_counts = [5, 10, 25, 50, 100]  # セグメント数
    benchmark_subtitle_generation(profiler, segment_counts)
    
    # レポート生成
    profiler.generate_report()
    profiler.visualize_metrics()
    
    print("\n✅ パフォーマンステストが完了しました")

if __name__ == "__main__":
    run_performance_tests()
```

## 11. デプロイメントとメンテナンス

### 11.1 インストールスクリプト

ユーザーが容易にシステムをセットアップできるよう、自動インストールスクリプトを提供する。

```bash
#!/bin/bash
# install.sh - 動画生成パイプラインの自動インストールスクリプト

set -e

echo "🚀 動画生成パイプラインのインストールを開始します"

# システム情報の取得
OS=$(uname -s)
ARCH=$(uname -m)

echo "システム情報:"
echo "  OS: $OS"
echo "  アーキテクチャ: $ARCH"

# 必要なシステムパッケージの確認とインストール
install_system_dependencies() {
    echo "📦 システム依存関係のインストール"
    
    case "$OS" in
        "Darwin")
            # macOS
            if ! command -v brew &> /dev/null; then
                echo "❌ Homebrewがインストールされていません"
                echo "   以下のコマンドでHomebrewをインストールしてください:"
                echo "   /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
                exit 1
            fi
            
            brew install ffmpeg imagemagick python3
            ;;
        "Linux")
            # Linux
            if command -v apt-get &> /dev/null; then
                sudo apt-get update
                sudo apt-get install -y ffmpeg imagemagick python3 python3-pip
            elif command -v yum &> /dev/null; then
                sudo yum install -y ffmpeg imagemagick python3 python3-pip
            else
                echo "❌ サポートされていないLinuxディストリビューションです"
                exit 1
            fi
            ;;
        *)
            echo "❌ サポートされていないOSです: $OS"
            exit 1
            ;;
    esac
}

# Python依存関係のインストール
install_python_dependencies() {
    echo "🐍 Python依存関係のインストール"
    
    # 仮想環境の作成
    python3 -m venv venv
    source venv/bin/activate
    
    # 依存関係のインストール
    pip install --upgrade pip
    pip install -r requirements.txt
    
    echo "✅ Python依存関係のインストールが完了しました"
}

# 設定ファイルの作成
create_config_files() {
    echo "⚙️  設定ファイルの作成"
    
    if [ ! -f "config.yaml" ]; then
        cat > config.yaml << EOF
# 動画生成パイプライン設定ファイル
audio:
  silence_detection:
    noise_threshold: 0.001
    min_duration: 0.3
    mono_analysis: false
  
  whisper:
    model: "large-v3"
    language: "ja"
    beam_size: 5
    temperature: 0.0

video:
  resolution: "1920x1080"
  framerate: 30
  codec: "libx264"
  quality: "high"

subtitles:
  font_size: 24
  font_color: "white"
  outline_color: "black"
  outline_width: 2
  position: "bottom"

matching:
  similarity_threshold: 0.6
  phonetic_weight: 0.3
  basic_weight: 0.7

output:
  temp_directory: "./temp"
  keep_intermediate_files: false
  log_level: "INFO"
EOF
        echo "✅ config.yamlを作成しました"
    else
        echo "ℹ️  config.yamlは既に存在します"
    fi
}

# 実行スクリプトの作成
create_run_script() {
    echo "📝 実行スクリプトの作成"
    
    cat > run_pipeline.sh << 'EOF'
#!/bin/bash
# 動画生成パイプライン実行スクリプト

# 仮想環境の有効化
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# パイプラインの実行
python3 video_generation_pipeline.py "$@"
EOF
    
    chmod +x run_pipeline.sh
    echo "✅ run_pipeline.shを作成しました"
}

# テストの実行
run_tests() {
    echo "🧪 テストの実行"
    
    source venv/bin/activate
    python3 -m pytest tests/ -v
    
    if [ $? -eq 0 ]; then
        echo "✅ すべてのテストが成功しました"
    else
        echo "⚠️  一部のテストが失敗しました"
    fi
}

# メイン処理
main() {
    install_system_dependencies
    install_python_dependencies
    create_config_files
    create_run_script
    
    echo ""
    echo "🎉 インストールが完了しました！"
    echo ""
    echo "使用方法:"
    echo "  ./run_pipeline.sh --script 台本.md --audio 音声1.wav 音声2.wav --images 画像1.png 画像2.png --output 出力.mp4"
    echo ""
    echo "設定の変更:"
    echo "  config.yamlファイルを編集してください"
    echo ""
    echo "テストの実行:"
    echo "  source venv/bin/activate && python3 test_suite.py"
}

# スクリプトの実行
main "$@"
```

### 11.2 継続的インテグレーション設定

GitHub Actionsを使用したCI/CDパイプラインの設定例を示す。

```yaml
# .github/workflows/ci.yml
name: CI/CD Pipeline

on:
  push:
    branches: [ main, develop ]
  pull_request:
    branches: [ main ]

jobs:
  test:
    runs-on: ${{ matrix.os }}
    strategy:
      matrix:
        os: [ubuntu-latest, macos-latest]
        python-version: [3.8, 3.9, '3.10', '3.11']

    steps:
    - uses: actions/checkout@v3

    - name: Set up Python ${{ matrix.python-version }}
      uses: actions/setup-python@v4
      with:
        python-version: ${{ matrix.python-version }}

    - name: Install system dependencies (Ubuntu)
      if: matrix.os == 'ubuntu-latest'
      run: |
        sudo apt-get update
        sudo apt-get install -y ffmpeg imagemagick

    - name: Install system dependencies (macOS)
      if: matrix.os == 'macos-latest'
      run: |
        brew install ffmpeg imagemagick

    - name: Install Python dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r requirements.txt
        pip install pytest pytest-cov

    - name: Run tests
      run: |
        pytest tests/ -v --cov=src --cov-report=xml

    - name: Upload coverage to Codecov
      uses: codecov/codecov-action@v3
      with:
        file: ./coverage.xml
        flags: unittests
        name: codecov-umbrella

  performance-test:
    runs-on: ubuntu-latest
    needs: test

    steps:
    - uses: actions/checkout@v3

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'

    - name: Install dependencies
      run: |
        sudo apt-get update
        sudo apt-get install -y ffmpeg imagemagick
        python -m pip install --upgrade pip
        pip install -r requirements.txt

    - name: Run performance tests
      run: |
        python performance_tests.py

    - name: Upload performance results
      uses: actions/upload-artifact@v3
      with:
        name: performance-results
        path: |
          performance_report.json
          performance_charts/

  security-scan:
    runs-on: ubuntu-latest
    needs: test

    steps:
    - uses: actions/checkout@v3

    - name: Run security scan
      uses: pypa/gh-action-pip-audit@v1.0.8
      with:
        inputs: requirements.txt

  build-docs:
    runs-on: ubuntu-latest
    needs: test

    steps:
    - uses: actions/checkout@v3

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'

    - name: Install documentation dependencies
      run: |
        pip install sphinx sphinx-rtd-theme

    - name: Build documentation
      run: |
        cd docs
        make html

    - name: Deploy to GitHub Pages
      if: github.ref == 'refs/heads/main'
      uses: peaceiris/actions-gh-pages@v3
      with:
        github_token: ${{ secrets.GITHUB_TOKEN }}
        publish_dir: ./docs/_build/html
```

### 11.3 監視とログシステム

本番環境での運用を考慮した監視とログシステムの実装例を示す。

```python
#!/usr/bin/env python3
"""
動画生成パイプラインの監視・ログシステム
"""

import logging
import logging.handlers
import json
import time
from datetime import datetime
from typing import Dict, Any
import psutil
import threading
from pathlib import Path

class AdvancedLogger:
    """高度なログシステム"""
    
    def __init__(self, log_dir: str = "./logs", max_bytes: int = 10*1024*1024, backup_count: int = 5):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        # メインログの設定
        self.main_logger = self._setup_logger(
            'main', 
            self.log_dir / 'pipeline.log',
            max_bytes, 
            backup_count
        )
        
        # パフォーマンスログの設定
        self.perf_logger = self._setup_logger(
            'performance',
            self.log_dir / 'performance.log',
            max_bytes,
            backup_count
        )
        
        # エラーログの設定
        self.error_logger = self._setup_logger(
            'error',
            self.log_dir / 'error.log',
            max_bytes,
            backup_count,
            level=logging.ERROR
        )
        
        # システム監視の開始
        self.monitoring_active = True
        self.monitor_thread = threading.Thread(target=self._system_monitor, daemon=True)
        self.monitor_thread.start()
    
    def _setup_logger(self, name: str, log_file: Path, max_bytes: int, 
                     backup_count: int, level: int = logging.INFO) -> logging.Logger:
        """ログ設定の初期化"""
        logger = logging.getLogger(name)
        logger.setLevel(level)
        
        # ローテーティングファイルハンドラー
        handler = logging.handlers.RotatingFileHandler(
            log_file, maxBytes=max_bytes, backupCount=backup_count, encoding='utf-8'
        )
        
        # JSON形式のフォーマッター
        formatter = JsonFormatter()
        handler.setFormatter(formatter)
        
        logger.addHandler(handler)
        return logger
    
    def _system_monitor(self):
        """システムリソースの監視"""
        while self.monitoring_active:
            try:
                cpu_percent = psutil.cpu_percent(interval=1)
                memory = psutil.virtual_memory()
                disk = psutil.disk_usage('/')
                
                system_metrics = {
                    'timestamp': datetime.now().isoformat(),
                    'cpu_percent': cpu_percent,
                    'memory_percent': memory.percent,
                    'memory_available_gb': memory.available / (1024**3),
                    'disk_percent': disk.percent,
                    'disk_free_gb': disk.free / (1024**3)
                }
                
                self.perf_logger.info("system_metrics", extra=system_metrics)
                
                # アラート条件のチェック
                if cpu_percent > 90:
                    self.error_logger.warning("high_cpu_usage", extra={'cpu_percent': cpu_percent})
                
                if memory.percent > 90:
                    self.error_logger.warning("high_memory_usage", extra={'memory_percent': memory.percent})
                
                if disk.percent > 90:
                    self.error_logger.warning("low_disk_space", extra={'disk_percent': disk.percent})
                
                time.sleep(60)  # 1分間隔で監視
                
            except Exception as e:
                self.error_logger.error("monitoring_error", extra={'error': str(e)})
                time.sleep(60)
    
    def log_operation_start(self, operation: str, **kwargs):
        """操作開始のログ"""
        self.main_logger.info("operation_start", extra={
            'operation': operation,
            'timestamp': datetime.now().isoformat(),
            **kwargs
        })
    
    def log_operation_end(self, operation: str, success: bool, duration: float, **kwargs):
        """操作終了のログ"""
        self.main_logger.info("operation_end", extra={
            'operation': operation,
            'success': success,
            'duration_seconds': duration,
            'timestamp': datetime.now().isoformat(),
            **kwargs
        })
    
    def log_error(self, operation: str, error: Exception, **kwargs):
        """エラーログ"""
        self.error_logger.error("operation_error", extra={
            'operation': operation,
            'error_type': type(error).__name__,
            'error_message': str(error),
            'timestamp': datetime.now().isoformat(),
            **kwargs
        })
    
    def log_performance_metrics(self, operation: str, metrics: Dict[str, Any]):
        """パフォーマンスメトリクスのログ"""
        self.perf_logger.info("performance_metrics", extra={
            'operation': operation,
            'timestamp': datetime.now().isoformat(),
            **metrics
        })
    
    def shutdown(self):
        """ログシステムの終了"""
        self.monitoring_active = False
        if self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=5)

class JsonFormatter(logging.Formatter):
    """JSON形式のログフォーマッター"""
    
    def format(self, record):
        log_entry = {
            'timestamp': datetime.fromtimestamp(record.created).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
        }
        
        # 追加の属性を含める
        if hasattr(record, '__dict__'):
            for key, value in record.__dict__.items():
                if key not in ['name', 'msg', 'args', 'levelname', 'levelno', 'pathname', 
                              'filename', 'module', 'lineno', 'funcName', 'created', 
                              'msecs', 'relativeCreated', 'thread', 'threadName', 
                              'processName', 'process', 'getMessage', 'exc_info', 
                              'exc_text', 'stack_info']:
                    log_entry[key] = value
        
        return json.dumps(log_entry, ensure_ascii=False)

class AlertManager:
    """アラート管理システム"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.alert_history = []
    
    def send_alert(self, alert_type: str, message: str, severity: str = "warning"):
        """アラートの送信"""
        alert = {
            'timestamp': datetime.now().isoformat(),
            'type': alert_type,
            'message': message,
            'severity': severity
        }
        
        self.alert_history.append(alert)
        
        # 設定に応じてアラートを送信
        if self.config.get('email_alerts', {}).get('enabled', False):
            self._send_email_alert(alert)
        
        if self.config.get('slack_alerts', {}).get('enabled', False):
            self._send_slack_alert(alert)
        
        if self.config.get('webhook_alerts', {}).get('enabled', False):
            self._send_webhook_alert(alert)
    
    def _send_email_alert(self, alert: Dict[str, Any]):
        """メールアラートの送信"""
        # 実装例（実際の環境に応じて調整）
        try:
            import smtplib
            from email.mime.text import MIMEText
            
            config = self.config['email_alerts']
            
            msg = MIMEText(f"アラート: {alert['message']}")
            msg['Subject'] = f"動画生成パイプライン アラート [{alert['severity']}]"
            msg['From'] = config['from_email']
            msg['To'] = config['to_email']
            
            with smtplib.SMTP(config['smtp_server'], config['smtp_port']) as server:
                if config.get('use_tls', True):
                    server.starttls()
                if config.get('username') and config.get('password'):
                    server.login(config['username'], config['password'])
                server.send_message(msg)
                
        except Exception as e:
            print(f"メールアラート送信エラー: {e}")
    
    def _send_slack_alert(self, alert: Dict[str, Any]):
        """Slackアラートの送信"""
        try:
            import requests
            
            config = self.config['slack_alerts']
            webhook_url = config['webhook_url']
            
            payload = {
                'text': f"🚨 動画生成パイプライン アラート",
                'attachments': [{
                    'color': 'danger' if alert['severity'] == 'error' else 'warning',
                    'fields': [
                        {'title': 'タイプ', 'value': alert['type'], 'short': True},
                        {'title': '重要度', 'value': alert['severity'], 'short': True},
                        {'title': 'メッセージ', 'value': alert['message'], 'short': False},
                        {'title': '時刻', 'value': alert['timestamp'], 'short': True}
                    ]
                }]
            }
            
            response = requests.post(webhook_url, json=payload)
            response.raise_for_status()
            
        except Exception as e:
            print(f"Slackアラート送信エラー: {e}")
    
    def _send_webhook_alert(self, alert: Dict[str, Any]):
        """Webhookアラートの送信"""
        try:
            import requests
            
            config = self.config['webhook_alerts']
            webhook_url = config['url']
            
            response = requests.post(webhook_url, json=alert, timeout=10)
            response.raise_for_status()
            
        except Exception as e:
            print(f"Webhookアラート送信エラー: {e}")

# 使用例
def setup_monitoring_system():
    """監視システムのセットアップ"""
    
    # ログシステムの初期化
    logger = AdvancedLogger()
    
    # アラートマネージャーの設定
    alert_config = {
        'email_alerts': {
            'enabled': False,  # 実際の環境では適切に設定
            'smtp_server': 'smtp.gmail.com',
            'smtp_port': 587,
            'from_email': 'alerts@example.com',
            'to_email': 'admin@example.com',
            'username': 'your_username',
            'password': 'your_password',
            'use_tls': True
        },
        'slack_alerts': {
            'enabled': False,  # 実際の環境では適切に設定
            'webhook_url': 'https://hooks.slack.com/services/YOUR/SLACK/WEBHOOK'
        },
        'webhook_alerts': {
            'enabled': False,  # 実際の環境では適切に設定
            'url': 'https://your-monitoring-system.com/webhook'
        }
    }
    
    alert_manager = AlertManager(alert_config)
    
    return logger, alert_manager

if __name__ == "__main__":
    # 監視システムのテスト
    logger, alert_manager = setup_monitoring_system()
    
    # テストログの出力
    logger.log_operation_start("test_operation", input_file="test.md")
    time.sleep(2)
    logger.log_operation_end("test_operation", True, 2.0, output_file="test.mp4")
    
    # テストアラートの送信
    alert_manager.send_alert("test_alert", "これはテストアラートです", "info")
    
    print("監視システムのテストが完了しました")
    print("ログファイルを確認してください: ./logs/")
    
    # システムの終了
    logger.shutdown()
```

この包括的な設計書により、台本から動画への完全自動生成パイプラインが実現可能となる。台本リファレンス優先システムにより、音声認識の誤字・脱字問題を解決し、高精度な字幕生成を実現できる。また、FFmpegベースの同期制御により、音声・字幕・画像の完璧な同期を達成できる。

