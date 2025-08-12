#!/usr/bin/env python3
"""
台本から動画への自動生成パイプライン - サンプル実装
台本リファレンス優先システムを含む完全なパイプライン

使用方法:
python3 sample_pipeline.py --script 台本.md --audio 音声1.wav 音声2.wav --images 画像1.png 画像2.png --output 出力.mp4
"""

import os
import sys
import json
import argparse
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import difflib
import re
import logging
from dataclasses import dataclass
import time

@dataclass
class ProcessingResult:
    """処理結果を格納するデータクラス"""
    success: bool
    message: str
    data: Optional[Dict] = None
    execution_time: Optional[float] = None

class ScriptReferenceMatcher:
    """台本リファレンス優先マッチングシステム"""
    
    def __init__(self, similarity_threshold: float = 0.6):
        self.similarity_threshold = similarity_threshold
        self.logger = logging.getLogger('ScriptReferenceMatcher')
    
    def normalize_text(self, text: str) -> str:
        """日本語テキストの正規化"""
        # 句読点の除去
        text = re.sub(r'[、。，．！？!?]', '', text)
        # 空白文字の除去
        text = re.sub(r'\s+', '', text)
        return text.lower()
    
    def calculate_similarity(self, text1: str, text2: str) -> float:
        """テキスト間の類似度計算"""
        normalized1 = self.normalize_text(text1)
        normalized2 = self.normalize_text(text2)
        
        matcher = difflib.SequenceMatcher(None, normalized1, normalized2)
        return matcher.ratio()
    
    def match_script_with_whisper(self, script_segments: List[str], 
                                 whisper_segments: List[Dict]) -> List[Dict]:
        """台本とWhisper結果の最適マッチング"""
        matched_segments = []
        
        # 簡単な1対1マッチング（実際の実装では動的プログラミングを使用）
        for i, script_text in enumerate(script_segments):
            if i < len(whisper_segments):
                whisper_segment = whisper_segments[i]
                similarity = self.calculate_similarity(script_text, whisper_segment['text'])
                
                matched_segments.append({
                    'text': script_text,  # 台本テキストを優先
                    'start': whisper_segment['start'],
                    'end': whisper_segment['end'],
                    'similarity': similarity,
                    'whisper_text': whisper_segment['text']
                })
            else:
                # Whisperセグメントが不足している場合
                estimated_start = matched_segments[-1]['end'] + 0.5 if matched_segments else 0.0
                estimated_duration = len(script_text) / 300 * 60  # 300文字/分の読み上げ速度
                
                matched_segments.append({
                    'text': script_text,
                    'start': estimated_start,
                    'end': estimated_start + estimated_duration,
                    'similarity': 0.0,  # 推定値
                    'whisper_text': ''
                })
        
        return matched_segments
    
    def evaluate_matching_quality(self, matched_segments: List[Dict]) -> Dict:
        """マッチング品質の評価"""
        if not matched_segments:
            return {'quality_score': 0.0, 'total_segments': 0}
        
        similarities = [seg['similarity'] for seg in matched_segments]
        avg_similarity = sum(similarities) / len(similarities)
        
        high_quality = sum(1 for sim in similarities if sim >= 0.8)
        medium_quality = sum(1 for sim in similarities if 0.6 <= sim < 0.8)
        low_quality = sum(1 for sim in similarities if sim < 0.6)
        
        return {
            'quality_score': avg_similarity,
            'total_segments': len(matched_segments),
            'high_quality': high_quality,
            'medium_quality': medium_quality,
            'low_quality': low_quality
        }

class SimpleVideoGenerator:
    """シンプルな動画生成システム"""
    
    def __init__(self, temp_dir: str = None):
        self.temp_dir = Path(temp_dir) if temp_dir else Path(tempfile.mkdtemp())
        self.temp_dir.mkdir(exist_ok=True)
        self.logger = logging.getLogger('SimpleVideoGenerator')
        self.matcher = ScriptReferenceMatcher()
    
    def setup_logging(self):
        """ログシステムの設定"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
    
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
            
            self.logger.info(f"台本を{len(paragraphs)}個のセグメントに分割しました")
            
            return ProcessingResult(
                True,
                f"{len(paragraphs)}個のセグメントに分割しました",
                {'segments': paragraphs}
            )
            
        except Exception as e:
            return ProcessingResult(False, f"台本解析エラー: {str(e)}")
    
    def get_audio_duration(self, audio_file: str) -> float:
        """音声ファイルの長さ取得"""
        try:
            cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', 
                   '-of', 'csv=p=0', audio_file]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return float(result.stdout.strip())
        except Exception as e:
            self.logger.error(f"音声長取得エラー: {str(e)}")
            return 0.0
    
    def generate_mock_whisper_data(self, audio_files: List[str]) -> List[Dict]:
        """モックWhisperデータの生成（テスト用）"""
        mock_segments = []
        current_time = 0
        
        for i, audio_file in enumerate(audio_files):
            duration = self.get_audio_duration(audio_file)
            
            # 簡単なモックテキスト生成
            mock_text = f"音声セグメント{i+1}の認識結果テキスト"
            
            mock_segments.append({
                'text': mock_text,
                'start': current_time,
                'end': current_time + duration
            })
            
            current_time += duration
        
        return mock_segments
    
    def generate_subtitles(self, script_segments: List[str], 
                          audio_files: List[str]) -> ProcessingResult:
        """台本リファレンス優先の字幕生成"""
        try:
            # Whisper音声認識の実行（実際の環境ではfaster-whisperを使用）
            try:
                # faster-whisperを試行
                from faster_whisper import WhisperModel
                
                model = WhisperModel("base", device="cpu", compute_type="int8")
                whisper_segments = []
                current_time = 0
                
                for audio_file in audio_files:
                    segments, info = model.transcribe(
                        audio_file,
                        beam_size=5,
                        word_timestamps=True,
                        language="ja",
                        temperature=0.0
                    )
                    
                    for segment in segments:
                        whisper_segments.append({
                            'text': segment.text.strip(),
                            'start': current_time + segment.start,
                            'end': current_time + segment.end
                        })
                    
                    current_time += self.get_audio_duration(audio_file)
                
                self.logger.info("Whisper音声認識を実行しました")
                
            except ImportError:
                self.logger.warning("faster-whisperが利用できません。モックデータを使用します")
                whisper_segments = self.generate_mock_whisper_data(audio_files)
            
            # 台本とWhisper結果のマッチング
            matched_segments = self.matcher.match_script_with_whisper(
                script_segments, whisper_segments
            )
            
            # 品質評価
            quality_report = self.matcher.evaluate_matching_quality(matched_segments)
            
            # SRT形式の字幕生成
            srt_content = self.generate_srt_content(matched_segments)
            
            # SRTファイルの保存
            srt_file = self.temp_dir / 'subtitles.srt'
            with open(srt_file, 'w', encoding='utf-8') as f:
                f.write(srt_content)
            
            self.logger.info(f"字幕生成完了 (品質スコア: {quality_report['quality_score']:.2f})")
            
            return ProcessingResult(
                True,
                f"{len(matched_segments)}個の字幕セグメントを生成しました",
                {
                    'subtitles': matched_segments,
                    'srt_file': str(srt_file),
                    'quality_score': quality_report['quality_score'],
                    'quality_report': quality_report
                }
            )
            
        except Exception as e:
            return ProcessingResult(False, f"字幕生成エラー: {str(e)}")
    
    def generate_srt_content(self, matched_segments: List[Dict]) -> str:
        """SRT形式の字幕コンテンツ生成"""
        srt_lines = []
        
        for i, segment in enumerate(matched_segments, 1):
            start_time = self.format_srt_timestamp(segment['start'])
            end_time = self.format_srt_timestamp(segment['end'])
            
            srt_lines.extend([
                str(i),
                f"{start_time} --> {end_time}",
                segment['text'],
                ""
            ])
        
        return '\n'.join(srt_lines)
    
    def format_srt_timestamp(self, seconds: float) -> str:
        """SRT形式のタイムスタンプフォーマット"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millisecs = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"
    
    def create_segment_video(self, image_file: str, audio_file: str, 
                           subtitle_text: str, start_time: float, 
                           end_time: float, output_file: str) -> ProcessingResult:
        """個別セグメント動画の生成"""
        try:
            duration = end_time - start_time
            
            # 一時字幕ファイルの作成
            temp_srt = self.temp_dir / f"temp_{Path(output_file).stem}.srt"
            with open(temp_srt, 'w', encoding='utf-8') as f:
                f.write("1\n")
                f.write("00:00:00,000 --> ")
                f.write(self.format_srt_timestamp(duration))
                f.write("\n")
                f.write(subtitle_text)
                f.write("\n")
            
            # FFmpegコマンドの構築
            cmd = [
                'ffmpeg', '-y',
                '-loop', '1', '-t', str(duration),
                '-i', image_file,
                '-i', audio_file,
                '-vf', f"scale=1920:1080,subtitles={temp_srt}:force_style='FontSize=24,PrimaryColour=&Hffffff,OutlineColour=&H000000,Outline=2'",
                '-c:v', 'libx264',
                '-c:a', 'aac',
                '-pix_fmt', 'yuv420p',
                '-r', '30',
                '-shortest',
                output_file
            ]
            
            # FFmpeg実行
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                return ProcessingResult(False, f"FFmpegエラー: {result.stderr}")
            
            return ProcessingResult(True, f"セグメント動画を生成しました: {output_file}")
            
        except Exception as e:
            return ProcessingResult(False, f"セグメント動画生成エラー: {str(e)}")
    
    def concatenate_videos(self, video_files: List[str], output_file: str) -> ProcessingResult:
        """動画ファイルの結合"""
        try:
            # 結合リストファイルの作成
            concat_list = self.temp_dir / 'concat_list.txt'
            
            with open(concat_list, 'w', encoding='utf-8') as f:
                for video_file in video_files:
                    f.write(f"file '{video_file}'\n")
            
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
            
            if result.returncode != 0:
                return ProcessingResult(False, f"動画結合エラー: {result.stderr}")
            
            return ProcessingResult(True, f"動画結合が完了しました: {output_file}")
            
        except Exception as e:
            return ProcessingResult(False, f"動画結合エラー: {str(e)}")
    
    def generate_video(self, script_file: str, audio_files: List[str], 
                      image_files: List[str], output_file: str) -> ProcessingResult:
        """メイン動画生成処理"""
        try:
            start_time = time.time()
            self.logger.info(f"動画生成を開始: {output_file}")
            
            # ステップ1: 台本解析
            script_result = self.analyze_script(script_file)
            if not script_result.success:
                return ProcessingResult(False, f"台本解析エラー: {script_result.message}")
            
            script_segments = script_result.data['segments']
            self.logger.info(f"台本を{len(script_segments)}個のセグメントに分割しました")
            
            # ファイル数の確認
            if len(audio_files) != len(script_segments):
                return ProcessingResult(False, f"音声ファイル数({len(audio_files)})と台本セグメント数({len(script_segments)})が一致しません")
            
            if len(image_files) != len(script_segments):
                return ProcessingResult(False, f"画像ファイル数({len(image_files)})と台本セグメント数({len(script_segments)})が一致しません")
            
            # ステップ2: 字幕生成
            subtitle_result = self.generate_subtitles(script_segments, audio_files)
            if not subtitle_result.success:
                return ProcessingResult(False, f"字幕生成エラー: {subtitle_result.message}")
            
            subtitles = subtitle_result.data['subtitles']
            quality_score = subtitle_result.data['quality_score']
            self.logger.info(f"字幕生成完了 (品質スコア: {quality_score:.2f})")
            
            # ステップ3: セグメント別動画生成
            segment_videos = []
            
            for i, (script_seg, audio_file, image_file, subtitle) in enumerate(
                zip(script_segments, audio_files, image_files, subtitles)
            ):
                segment_file = self.temp_dir / f"segment_{i:03d}.mp4"
                
                result = self.create_segment_video(
                    image_file, audio_file, subtitle['text'],
                    subtitle['start'], subtitle['end'], str(segment_file)
                )
                
                if not result.success:
                    return ProcessingResult(False, f"セグメント{i}の生成に失敗: {result.message}")
                
                segment_videos.append(str(segment_file))
                self.logger.info(f"セグメント{i+1}/{len(script_segments)}を生成しました")
            
            # ステップ4: 動画結合
            concat_result = self.concatenate_videos(segment_videos, output_file)
            if not concat_result.success:
                return concat_result
            
            # 実行時間の計算
            execution_time = time.time() - start_time
            
            self.logger.info(f"動画生成が完了しました: {output_file} (実行時間: {execution_time:.2f}秒)")
            
            return ProcessingResult(
                True,
                "動画生成が正常に完了しました",
                {
                    'output_file': output_file,
                    'quality_score': quality_score,
                    'segments_count': len(script_segments),
                    'execution_time': execution_time
                }
            )
            
        except Exception as e:
            self.logger.error(f"動画生成中にエラーが発生: {str(e)}")
            return ProcessingResult(False, f"予期しないエラー: {str(e)}")
    
    def cleanup(self):
        """一時ファイルのクリーンアップ"""
        try:
            if self.temp_dir.exists():
                shutil.rmtree(self.temp_dir)
                self.logger.info("一時ファイルをクリーンアップしました")
        except Exception as e:
            self.logger.warning(f"一時ファイルクリーンアップエラー: {str(e)}")

def check_dependencies():
    """必要な依存関係の確認"""
    dependencies = ['ffmpeg', 'ffprobe']
    missing = []
    
    for dep in dependencies:
        try:
            subprocess.run([dep, '-version'], capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            missing.append(dep)
    
    if missing:
        print(f"❌ 以下の依存関係が見つかりません: {', '.join(missing)}")
        print("FFmpegをインストールしてください:")
        print("  macOS: brew install ffmpeg")
        print("  Ubuntu: sudo apt-get install ffmpeg")
        return False
    
    return True

def main():
    """メイン実行関数"""
    parser = argparse.ArgumentParser(description='台本から動画への自動生成パイプライン')
    parser.add_argument('--script', required=True, help='台本ファイルのパス')
    parser.add_argument('--audio', required=True, nargs='+', help='音声ファイルのパス（複数可）')
    parser.add_argument('--images', required=True, nargs='+', help='画像ファイルのパス（複数可）')
    parser.add_argument('--output', required=True, help='出力動画ファイルのパス')
    parser.add_argument('--temp-dir', help='一時ディレクトリのパス')
    parser.add_argument('--keep-temp', action='store_true', help='一時ファイルを保持する')
    
    args = parser.parse_args()
    
    # 依存関係の確認
    if not check_dependencies():
        sys.exit(1)
    
    # ファイルの存在確認
    if not os.path.exists(args.script):
        print(f"❌ 台本ファイルが見つかりません: {args.script}")
        sys.exit(1)
    
    for audio_file in args.audio:
        if not os.path.exists(audio_file):
            print(f"❌ 音声ファイルが見つかりません: {audio_file}")
            sys.exit(1)
    
    for image_file in args.images:
        if not os.path.exists(image_file):
            print(f"❌ 画像ファイルが見つかりません: {image_file}")
            sys.exit(1)
    
    # パイプラインの実行
    generator = SimpleVideoGenerator(args.temp_dir)
    generator.setup_logging()
    
    try:
        result = generator.generate_video(args.script, args.audio, args.images, args.output)
        
        if result.success:
            print(f"✅ {result.message}")
            if result.data:
                print(f"   品質スコア: {result.data.get('quality_score', 'N/A'):.2f}")
                print(f"   セグメント数: {result.data.get('segments_count', 'N/A')}")
                print(f"   実行時間: {result.data.get('execution_time', 'N/A'):.2f}秒")
                print(f"   出力ファイル: {result.data.get('output_file', 'N/A')}")
        else:
            print(f"❌ {result.message}")
            sys.exit(1)
    
    finally:
        if not args.keep_temp:
            generator.cleanup()

if __name__ == "__main__":
    main()

