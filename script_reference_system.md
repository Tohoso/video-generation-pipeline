# 台本リファレンス優先システムの設計

## 1. 要件の明確化

### 問題点
- Whisperの音声認識結果には誤字・脱字が含まれる可能性がある
- 台本の正確なテキストを字幕として使用したい
- 音声のタイミング情報は必要

### 解決方針
- **テキスト内容**: 台本を優先
- **タイミング情報**: Whisperの音声認識結果を活用
- **照合システム**: 台本とWhisper結果を自動マッチング

## 2. システム設計

### 2.1 基本アーキテクチャ
```
台本ファイル → 段落分割 → テキストセグメント
                              ↓
音声ファイル → Whisper認識 → タイムスタンプ付きセグメント
                              ↓
                        テキストマッチング
                              ↓
                    台本テキスト + タイムスタンプ
                              ↓
                        SRT字幕ファイル生成
```

### 2.2 テキストマッチングアルゴリズム

#### 段落レベルマッチング
1. 台本を段落単位で分割
2. Whisper結果をセグメント単位で取得
3. 類似度計算による対応付け
4. 台本テキストにWhisperのタイムスタンプを適用

#### 文レベルマッチング
1. 段落内の文単位での詳細マッチング
2. 編集距離（レーベンシュタイン距離）による類似度計算
3. 閾値を超える場合は台本テキストを採用

## 3. 実装方式

### 3.1 段落分割処理
```python
def split_script_into_segments(script_content):
    """台本を段落単位で分割"""
    paragraphs = []
    lines = script_content.strip().split('\n')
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
```

### 3.2 Whisper認識とタイムスタンプ取得
```python
from faster_whisper import WhisperModel
import difflib

def transcribe_with_timestamps(audio_file):
    """音声認識とタイムスタンプ取得"""
    model = WhisperModel("large-v3")
    
    segments, info = model.transcribe(
        audio_file,
        beam_size=5,
        word_timestamps=True,
        language="ja"
    )
    
    transcribed_segments = []
    for segment in segments:
        transcribed_segments.append({
            'text': segment.text.strip(),
            'start': segment.start,
            'end': segment.end,
            'words': [
                {
                    'word': word.word,
                    'start': word.start,
                    'end': word.end
                }
                for word in segment.words
            ]
        })
    
    return transcribed_segments
```

### 3.3 テキストマッチングシステム
```python
def match_script_with_whisper(script_segments, whisper_segments):
    """台本とWhisper結果のマッチング"""
    matched_segments = []
    
    for i, script_text in enumerate(script_segments):
        best_match = None
        best_similarity = 0
        
        # 近隣のWhisperセグメントと比較
        search_range = range(max(0, i-2), min(len(whisper_segments), i+3))
        
        for j in search_range:
            whisper_text = whisper_segments[j]['text']
            similarity = calculate_similarity(script_text, whisper_text)
            
            if similarity > best_similarity:
                best_similarity = similarity
                best_match = whisper_segments[j]
        
        if best_match and best_similarity > 0.6:  # 閾値60%
            matched_segments.append({
                'text': script_text,  # 台本テキストを優先
                'start': best_match['start'],
                'end': best_match['end'],
                'similarity': best_similarity
            })
        else:
            # マッチしない場合は推定タイミングを使用
            estimated_timing = estimate_timing(i, len(script_segments), whisper_segments)
            matched_segments.append({
                'text': script_text,
                'start': estimated_timing['start'],
                'end': estimated_timing['end'],
                'similarity': 0
            })
    
    return matched_segments

def calculate_similarity(text1, text2):
    """テキスト類似度計算"""
    # 正規化処理
    text1_normalized = normalize_text(text1)
    text2_normalized = normalize_text(text2)
    
    # 編集距離による類似度計算
    matcher = difflib.SequenceMatcher(None, text1_normalized, text2_normalized)
    return matcher.ratio()

def normalize_text(text):
    """テキスト正規化"""
    import re
    # 句読点、空白の統一
    text = re.sub(r'[、。，．]', '', text)
    text = re.sub(r'\s+', '', text)
    return text.lower()
```

### 3.4 タイミング推定システム
```python
def estimate_timing(segment_index, total_segments, whisper_segments):
    """マッチしないセグメントのタイミング推定"""
    if not whisper_segments:
        return {'start': 0, 'end': 1}
    
    total_duration = whisper_segments[-1]['end']
    segment_duration = total_duration / total_segments
    
    start_time = segment_index * segment_duration
    end_time = (segment_index + 1) * segment_duration
    
    return {
        'start': start_time,
        'end': end_time
    }
```

## 4. 高度なマッチング手法

### 4.1 動的プログラミングによる最適マッチング
```python
def optimal_matching(script_segments, whisper_segments):
    """動的プログラミングによる最適マッチング"""
    n, m = len(script_segments), len(whisper_segments)
    
    # DPテーブル初期化
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    match_table = [[None] * (m + 1) for _ in range(n + 1)]
    
    # DPテーブル構築
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            similarity = calculate_similarity(
                script_segments[i-1], 
                whisper_segments[j-1]['text']
            )
            
            # マッチする場合
            match_score = dp[i-1][j-1] + similarity
            
            # スキップする場合
            skip_script = dp[i-1][j]
            skip_whisper = dp[i][j-1]
            
            if match_score >= skip_script and match_score >= skip_whisper:
                dp[i][j] = match_score
                match_table[i][j] = 'match'
            elif skip_script >= skip_whisper:
                dp[i][j] = skip_script
                match_table[i][j] = 'skip_script'
            else:
                dp[i][j] = skip_whisper
                match_table[i][j] = 'skip_whisper'
    
    # バックトラッキングでマッチング結果を取得
    return backtrack_matches(match_table, script_segments, whisper_segments)
```

### 4.2 音韻類似度による補完
```python
def phonetic_similarity(text1, text2):
    """音韻類似度による補完マッチング"""
    # ひらがな変換による音韻マッチング
    import pykakasi
    
    kks = pykakasi.kakasi()
    kks.setMode('J', 'H')  # 漢字をひらがなに
    kks.setMode('K', 'H')  # カタカナをひらがなに
    conv = kks.getConverter()
    
    hiragana1 = conv.do(text1)
    hiragana2 = conv.do(text2)
    
    matcher = difflib.SequenceMatcher(None, hiragana1, hiragana2)
    return matcher.ratio()
```

## 5. 品質保証機能

### 5.1 マッチング品質の評価
```python
def evaluate_matching_quality(matched_segments):
    """マッチング品質の評価"""
    total_segments = len(matched_segments)
    high_quality_matches = sum(1 for seg in matched_segments if seg['similarity'] > 0.8)
    medium_quality_matches = sum(1 for seg in matched_segments if 0.6 <= seg['similarity'] <= 0.8)
    low_quality_matches = sum(1 for seg in matched_segments if seg['similarity'] < 0.6)
    
    quality_report = {
        'total_segments': total_segments,
        'high_quality': high_quality_matches,
        'medium_quality': medium_quality_matches,
        'low_quality': low_quality_matches,
        'quality_score': (high_quality_matches * 1.0 + medium_quality_matches * 0.7) / total_segments
    }
    
    return quality_report
```

### 5.2 手動調整インターフェース
```python
def generate_review_file(matched_segments, output_file):
    """レビュー用ファイル生成"""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("# 字幕マッチング結果レビュー\n\n")
        
        for i, segment in enumerate(matched_segments):
            f.write(f"## セグメント {i+1}\n")
            f.write(f"**類似度**: {segment['similarity']:.2f}\n")
            f.write(f"**開始時間**: {segment['start']:.2f}秒\n")
            f.write(f"**終了時間**: {segment['end']:.2f}秒\n")
            f.write(f"**テキスト**: {segment['text']}\n\n")
            
            if segment['similarity'] < 0.6:
                f.write("⚠️ **要確認**: 類似度が低いため手動調整が必要です\n\n")
```

## 6. SRT字幕ファイル生成

### 6.1 最終的なSRT生成
```python
def generate_srt_with_script_priority(matched_segments, output_file):
    """台本優先のSRT字幕ファイル生成"""
    
    def format_timestamp(seconds):
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millisecs = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        for i, segment in enumerate(matched_segments, 1):
            start_time = format_timestamp(segment['start'])
            end_time = format_timestamp(segment['end'])
            
            f.write(f"{i}\n")
            f.write(f"{start_time} --> {end_time}\n")
            f.write(f"{segment['text']}\n\n")
```

## 7. 統合ワークフロー

### 7.1 完全自動化パイプライン
```python
def create_subtitles_with_script_reference(script_file, audio_file, output_srt):
    """台本リファレンス付き字幕生成パイプライン"""
    
    # 1. 台本読み込みと分割
    with open(script_file, 'r', encoding='utf-8') as f:
        script_content = f.read()
    script_segments = split_script_into_segments(script_content)
    
    # 2. 音声認識とタイムスタンプ取得
    whisper_segments = transcribe_with_timestamps(audio_file)
    
    # 3. テキストマッチング
    matched_segments = match_script_with_whisper(script_segments, whisper_segments)
    
    # 4. 品質評価
    quality_report = evaluate_matching_quality(matched_segments)
    print(f"マッチング品質スコア: {quality_report['quality_score']:.2f}")
    
    # 5. SRT字幕ファイル生成
    generate_srt_with_script_priority(matched_segments, output_srt)
    
    # 6. レビューファイル生成
    review_file = output_srt.replace('.srt', '_review.md')
    generate_review_file(matched_segments, review_file)
    
    return quality_report
```

## 8. 利点と効果

### 8.1 精度向上
- 台本の正確なテキストを使用することで誤字・脱字を排除
- 音韻類似度による補完で認識ミスをカバー
- 動的プログラミングによる最適マッチング

### 8.2 効率性
- 自動マッチングによる作業時間短縮
- 品質評価による問題箇所の特定
- レビューファイルによる効率的な確認作業

### 8.3 拡張性
- 多言語対応の容易さ
- カスタムマッチングルールの追加
- 他の音声認識エンジンとの組み合わせ

