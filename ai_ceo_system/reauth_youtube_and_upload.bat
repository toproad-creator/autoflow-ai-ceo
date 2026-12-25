@echo off
chcp 65001 > nul
title YouTube再ログイン＆未公開ショート動画の一括公開
echo ====================================================
echo YouTube再ログイン＆未公開ショート動画の自動検出・一括公開
echo ブラウザが開いたらGoogleアカウントで「続行（許可）」を押してください。
echo ====================================================
node "%~dp0..\VideoCreator\upload_ai_ceo_shorts.js" --pending
echo.
echo 完了しました。このウィンドウを閉じて大丈夫です。
pause
