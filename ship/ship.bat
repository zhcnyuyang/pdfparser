@echo off
setlocal EnableExtensions DisableDelayedExpansion
if "%~1"=="--run" goto :ship

pushd "%~dp0.." || exit /b 1
set "SHIP_GIT_DIR="
for /f "delims=" %%D in ('git rev-parse --absolute-git-dir') do set "SHIP_GIT_DIR=%%D"
if not defined SHIP_GIT_DIR (
    popd
    exit /b 1
)

rem Keep the running batch file available when Git replaces the working tree.
set "SHIP_DIR=%SHIP_GIT_DIR%\pdfparser-ship"
set "SHIP_RUNNER=%SHIP_DIR%\ship.bat"
mkdir "%SHIP_DIR%" 2>nul
if errorlevel 1 (
    >&2 echo Could not create the ship directory. Check whether another ship is running: "%SHIP_DIR%"
    popd
    exit /b 1
)

set "SHIP_RESULT=0"
(
    copy /y "%~f0" "%SHIP_RUNNER%" >nul && call "%%SHIP_RUNNER%%" --run
    if errorlevel 1 set "SHIP_RESULT=1"
    if exist "%SHIP_RUNNER%" del "%SHIP_RUNNER%"
    rd "%SHIP_DIR%"
    popd
    setlocal EnableDelayedExpansion
    exit /b !SHIP_RESULT!
)

:ship
set "SOURCE_BRANCH="
for /f "delims=" %%B in ('git branch --show-current') do set "SOURCE_BRANCH=%%B"
if not defined SOURCE_BRANCH (
    >&2 echo Check out a branch before running ship.bat.
    exit /b 1
)

for %%S in (MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD rebase-merge rebase-apply sequencer) do (
    if exist "%SHIP_GIT_DIR%\%%S" (
        >&2 echo Finish the current Git operation before running ship.bat.
        exit /b 1
    )
)

git show-ref --verify --quiet refs/heads/master
if errorlevel 1 (
    >&2 echo The local master branch is required.
    exit /b 1
)

set "MASTER_REMOTE=origin"
for /f "delims=" %%R in ('git config --get branch.master.remote') do set "MASTER_REMOTE=%%R"
set "SOURCE_REMOTE=%MASTER_REMOTE%"
for /f "delims=" %%R in ('git for-each-ref --format="%%(if:equals=*)%%(HEAD)%%(then)%%(upstream:remotename)%%(end)" refs/heads') do set "SOURCE_REMOTE=%%R"

setlocal EnableDelayedExpansion
set "STEP=checking the master remote"
git remote get-url -- "!MASTER_REMOTE!" >nul || goto :failed

if "!SOURCE_BRANCH!"=="master" (
    call :sync_master || goto :failed
    call :commit_source || goto :failed
    goto :publish_master
)

echo Shipping !SOURCE_BRANCH! to master.
call :commit_source || goto :failed
set "STEP=pushing the source branch"
git push --no-follow-tags --recurse-submodules=no -- "!SOURCE_REMOTE!" "refs/heads/!SOURCE_BRANCH!:refs/heads/!SOURCE_BRANCH!" || goto :failed

set "STEP=switching to master"
git switch --no-guess master || goto :failed
call :sync_master || goto :failed
set "STEP=merging the source branch into master"
git merge --ff --commit --no-edit --no-autostash -- "refs/heads/!SOURCE_BRANCH!" || goto :failed

:publish_master
set "STEP=pushing master before the build"
git push --no-follow-tags --recurse-submodules=no -- "!MASTER_REMOTE!" refs/heads/master:refs/heads/master || goto :failed

set "STEP=building the Windows release"
python build.py --windows || goto :failed
set "STEP=committing the build on master"
git add -A || goto :failed
git commit --allow-empty -m "Build Windows release" || goto :failed
set "STEP=pushing the build commit on master"
git push --no-follow-tags --recurse-submodules=no -- "!MASTER_REMOTE!" refs/heads/master:refs/heads/master || goto :failed

if not "!SOURCE_BRANCH!"=="master" (
    set "STEP=returning to the source branch"
    git switch --no-guess -- "!SOURCE_BRANCH!" || goto :failed
)
echo Windows release complete. Current branch: !SOURCE_BRANCH!
exit /b 0

:sync_master
set "STEP=fast-forwarding master from its remote"
git fetch --no-tags --no-recurse-submodules --refmap= -- "!MASTER_REMOTE!" refs/heads/master || exit /b 1
git merge --ff-only --no-autostash FETCH_HEAD || exit /b 1
exit /b 0

:commit_source
set "STEP=committing source changes"
git add -A || exit /b 1
git diff --cached --quiet --ignore-submodules=none
if errorlevel 2 exit /b 1
if errorlevel 1 git commit -m "Save changes before Windows build" || exit /b 1
exit /b 0

:failed
>&2 echo Ship failed while !STEP!. Current branch:
git branch --show-current >&2
exit /b 1
