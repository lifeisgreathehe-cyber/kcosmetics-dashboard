@echo off
rem DART collect + GitHub upload in one step (run on a PC in Korea).
rem Usage, in the repo folder:  scripts\dart_all.bat
rem Companies already collected get only this years quarters (--latest).
cd /d "%~dp0.."
echo [1/4] Checking git...
if exist .git\MERGE_HEAD echo Unfinished git merge - see restore steps in README & goto fail
if exist .git\rebase-merge echo Unfinished git rebase - run: git rebase --abort & goto fail
if exist .git\rebase-apply echo Unfinished git rebase - run: git rebase --abort & goto fail
git pull --rebase --autostash
if errorlevel 1 goto fail
if "%DART_API_KEY%"=="" set /p DART_API_KEY=<C:\Users\ceter\Desktop\kiwoom\dart_key.txt
if "%DART_API_KEY%"=="" echo DART key file not found & goto fail
set PYTHONUNBUFFERED=1
echo [2/4] Collecting DART data (takes a while; do not click inside this window)...
for %%I in (cosmetics semi chem battery apparel food logistics auto steel travel) do (
  echo ---- %%I ----
  python -u scripts\update.py --industry %%I --only dart --latest
)
rem later dashboards: listed in config\industries.json, only when that dashboard exists
for /f "delims=" %%L in ('python scripts\industries.py') do set LOOPINDS=%%L
for %%I in (%LOOPINDS:auto steel =%) do (
  if exist config\%%I\companies.json (
    echo ---- %%I ----
    python -u scripts\update.py --industry %%I --only dart --latest
  )
)
echo ---- IR schedule (DART + KIND) ----
python -u scripts\ir\schedule.py --only dart,kind --days 30
echo [3/4] Saving to git...
git add docs raw
git commit -m "DART update %date%"
echo [4/4] Uploading to GitHub...
rem Actions bots push to main often; if push is rejected, pull again and retry (up to 5 times).
set TRY=0
:push
set /a TRY+=1
git pull --rebase -X theirs
if errorlevel 1 goto fail
git push
if not errorlevel 1 goto pushed
if %TRY% geq 5 goto fail
echo Push rejected (someone else pushed first). Retrying %TRY%/5 in 10 seconds...
timeout /t 10 /nobreak >nul
goto push
:pushed
echo.
echo === DONE: GitHub upload complete. Dashboards refresh in 1-2 minutes. ===
goto :eof
:fail
echo.
echo === FAILED: send a screenshot of this window to Claude. ===
