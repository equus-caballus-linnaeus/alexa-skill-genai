#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
会話履歴の永続化機能のテスト

実行方法:
  cd lambda
  python -m pytest test_conversation_history.py -v
  または
  python test_conversation_history.py
"""

import unittest
from unittest.mock import MagicMock, patch, call
import json
import time
from typing import Dict, Any


class MockHandlerInput:
    """Alexaハンドラー入力のモック"""
    def __init__(self, user_id="test-user-123"):
        self.request_envelope = MagicMock()
        self.request_envelope.context.system.user.user_id = user_id
        self.attributes_manager = MagicMock()
        self.attributes_manager.session_attributes = {}


class TestConversationHistory(unittest.TestCase):
    """会話履歴機能のテスト"""

    @patch('rag_store_s3.s3')
    @patch('rag_store_s3.S3_BUCKET', 'test-bucket')
    @patch('rag_store_s3.S3_PREFIX', 'Media')
    def test_save_conversation_history_with_6_messages(self, mock_s3):
        """6メッセージ以上の場合、S3に保存される"""
        from rag_store_s3 import save_conversation_history

        handler_input = MockHandlerInput()
        history = [
            {"role": "user", "text": "こんにちは"},
            {"role": "assistant", "text": "やっほー"},
            {"role": "user", "text": "AIについて教えて"},
            {"role": "assistant", "text": "AIはね..."},
            {"role": "user", "text": "もっと詳しく"},
            {"role": "assistant", "text": "具体的には..."},
        ]

        save_conversation_history(handler_input, history)

        # S3への保存が呼ばれたか確認
        mock_s3.put_object.assert_called_once()
        
        # 保存されたデータを確認
        call_kwargs = mock_s3.put_object.call_args[1]
        saved_data = json.loads(call_kwargs['Body'])
        
        self.assertEqual(len(saved_data['history']), 6)
        self.assertIn('last_updated', saved_data)
        self.assertEqual(saved_data['version'], '1.0')
        print("✅ Test 1: 6メッセージ以上で保存される - PASSED")

    @patch('rag_store_s3.s3')
    @patch('rag_store_s3.S3_BUCKET', 'test-bucket')
    @patch('rag_store_s3.S3_PREFIX', 'Media')
    def test_save_conversation_history_with_less_than_6_messages(self, mock_s3):
        """6メッセージ未満の場合、S3に保存されない"""
        from rag_store_s3 import save_conversation_history

        handler_input = MockHandlerInput()
        history = [
            {"role": "user", "text": "こんにちは"},
            {"role": "assistant", "text": "やっほー"},
        ]

        save_conversation_history(handler_input, history)

        # S3への保存が呼ばれていないことを確認
        mock_s3.put_object.assert_not_called()
        print("✅ Test 2: 6メッセージ未満で保存されない - PASSED")

    @patch('rag_store_s3.s3')
    @patch('rag_store_s3.S3_BUCKET', 'test-bucket')
    @patch('rag_store_s3.S3_PREFIX', 'Media')
    def test_load_conversation_history_within_14_days(self, mock_s3):
        """2週間以内の履歴は正常にロードされる"""
        from rag_store_s3 import load_conversation_history

        handler_input = MockHandlerInput()
        
        # 1週間前のデータを作成
        one_week_ago = int(time.time()) - (7 * 24 * 3600)
        mock_data = {
            "history": [
                {"role": "user", "text": "テスト", "ts": one_week_ago},
                {"role": "assistant", "text": "応答", "ts": one_week_ago},
            ],
            "last_updated": one_week_ago,
            "version": "1.0"
        }
        
        # S3のget_objectをモック
        mock_s3.get_object.return_value = {
            "Body": MagicMock(read=lambda: json.dumps(mock_data).encode('utf-8'))
        }

        result = load_conversation_history(handler_input)

        # 履歴がロードされたことを確認
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['text'], 'テスト')
        
        # 削除されていないことを確認
        mock_s3.delete_object.assert_not_called()
        print("✅ Test 3: 2週間以内の履歴はロードされる - PASSED")

    @patch('rag_store_s3.s3')
    @patch('rag_store_s3.S3_BUCKET', 'test-bucket')
    @patch('rag_store_s3.S3_PREFIX', 'Media')
    def test_load_conversation_history_older_than_14_days(self, mock_s3):
        """2週間以上古い履歴は削除される"""
        from rag_store_s3 import load_conversation_history

        handler_input = MockHandlerInput()
        
        # 15日前のデータを作成
        fifteen_days_ago = int(time.time()) - (15 * 24 * 3600)
        mock_data = {
            "history": [
                {"role": "user", "text": "古いデータ", "ts": fifteen_days_ago},
            ],
            "last_updated": fifteen_days_ago,
            "version": "1.0"
        }
        
        # S3のget_objectをモック
        mock_s3.get_object.return_value = {
            "Body": MagicMock(read=lambda: json.dumps(mock_data).encode('utf-8'))
        }

        result = load_conversation_history(handler_input)

        # 空の履歴が返されることを確認
        self.assertEqual(len(result), 0)
        
        # S3から削除されたことを確認
        mock_s3.delete_object.assert_called_once()
        print("✅ Test 4: 2週間以上古い履歴は削除される - PASSED")

    @patch('rag_store_s3.s3')
    @patch('rag_store_s3.S3_BUCKET', 'test-bucket')
    @patch('rag_store_s3.S3_PREFIX', 'Media')
    def test_load_conversation_history_not_found(self, mock_s3):
        """履歴が存在しない場合、空リストを返す"""
        from rag_store_s3 import load_conversation_history

        handler_input = MockHandlerInput()

        # NoSuchKey例外クラスを作成
        class NoSuchKey(Exception):
            pass

        # mock_s3.exceptionsにNoSuchKeyを追加
        mock_s3.exceptions = MagicMock()
        mock_s3.exceptions.NoSuchKey = NoSuchKey

        # get_objectがNoSuchKeyを発生させるように設定
        mock_s3.get_object.side_effect = NoSuchKey()

        result = load_conversation_history(handler_input)

        # 空の履歴が返されることを確認
        self.assertEqual(len(result), 0)
        print("✅ Test 5: 履歴が存在しない場合は空リストを返す - PASSED")

    @patch('rag_store_s3.s3')
    @patch('rag_store_s3.S3_BUCKET', 'test-bucket')
    @patch('rag_store_s3.S3_PREFIX', 'Media')
    def test_conversation_flow(self, mock_s3):
        """会話の全体フローをテスト"""
        from rag_store_s3 import save_conversation_history, load_conversation_history

        handler_input = MockHandlerInput()
        
        # ステップ1: 会話を保存
        history = [
            {"role": "user", "text": "質問1"},
            {"role": "assistant", "text": "応答1"},
            {"role": "user", "text": "質問2"},
            {"role": "assistant", "text": "応答2"},
            {"role": "user", "text": "質問3"},
            {"role": "assistant", "text": "応答3"},
        ]
        
        save_conversation_history(handler_input, history)
        
        # 保存されたデータを取得
        saved_call = mock_s3.put_object.call_args[1]
        saved_data = json.loads(saved_call['Body'])
        
        # ステップ2: 保存されたデータを使ってロードをモック
        mock_s3.get_object.return_value = {
            "Body": MagicMock(read=lambda: json.dumps(saved_data).encode('utf-8'))
        }
        
        # ステップ3: ロード
        loaded_history = load_conversation_history(handler_input)
        
        # 検証
        self.assertEqual(len(loaded_history), 6)
        self.assertEqual(loaded_history[0]['text'], '質問1')
        self.assertEqual(loaded_history[-1]['text'], '応答3')
        print("✅ Test 6: 会話の全体フロー - PASSED")


def run_tests():
    """テストを実行"""
    print("=" * 60)
    print("会話履歴永続化機能のテスト開始")
    print("=" * 60)
    print()
    
    suite = unittest.TestLoader().loadTestsFromTestCase(TestConversationHistory)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print()
    print("=" * 60)
    if result.wasSuccessful():
        print("✅ すべてのテストが成功しました！")
    else:
        print("❌ 一部のテストが失敗しました")
    print("=" * 60)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    import sys
    success = run_tests()
    sys.exit(0 if success else 1)
