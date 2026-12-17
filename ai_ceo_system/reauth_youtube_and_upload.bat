@echo off
chcp 65001 > nul
echo ====================================================
echo YouTube再ログイン＆未公開ショート動画（Day 41-44）一括公開
echo ブラウザが開いたらGoogleアカウントで「続行（許可）」を押してください。
echo ====================================================
node "%~dp0..\VideoCreator\upload_ai_ceo_shorts.js" 41 42 43 44
echo.
echo 完了しました。このウィンドウを閉じて大丈夫です。
pause
