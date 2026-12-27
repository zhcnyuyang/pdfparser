@echo off
setlocal EnableExtensions EnableDelayedExpansion
rem Explorer opens a temporary cmd /c window. Keep the final message visible.
set "SHIP_PAUSE="
set "SHIP_LAUNCH=!cmdcmdline!"
if not "!SHIP_LAUNCH: /c =!"=="!SHIP_LAUNCH!" if not defined CI set "SHIP_PAUSE=1"
setlocal DisableDelayedExpansion
if "%~1"=="--run" goto :ship
rem The temporary --run copy inherits the mode from this launcher.
set "SHIP_MERGE_ONLY="
if /i "%~1"=="--merge-only" (
    set "SHIP_MERGE_ONLY=1"
    shift /1
)
if /i "%~1"=="--no-pause" set "SHIP_PAUSE="

pushd "%~dp0.." || goto :startup_failed
set "SHIP_GIT_DIR="
for /f "delims=" %%D in ('git rev-parse --absolute-git-dir') do set "SHIP_GIT_DIR=%%D"
if not defined SHIP_GIT_DIR (
    >&2 echo Could not find the Git repository. Check that Git is installed and available on PATH.
    popd
    goto :startup_failed
)

rem Keep the running batch file available when Git replaces the working tree.
set "SHIP_DIR=%SHIP_GIT_DIR%\pdfparser-ship"
set "SHIP_RUNNER=%SHIP_DIR%\ship.bat"
mkdir "%SHIP_DIR%" 2>nul
if errorlevel 1 (
    >&2 echo Could not create the ship directory. Check whether another ship is running: "%SHIP_DIR%"
    popd
    goto :startup_failed
)

set "SHIP_RESULT=0"
(
    copy /y "%~f0" "%SHIP_RUNNER%" >nul && call "%%SHIP_RUNNER%%" --run
    if errorlevel 1 set "SHIP_RESULT=1"
    if exist "%SHIP_RUNNER%" del "%SHIP_RUNNER%"
    rd "%SHIP_DIR%"
    popd
    setlocal EnableDelayedExpansion
    if defined SHIP_PAUSE pause
    exit /b !SHIP_RESULT!
)

:startup_failed
if defined SHIP_PAUSE pause
exit /b 1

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

git show-ref --verify --quiet refs/heads/main
if errorlevel 1 (
    >&2 echo The local main branch is required.
    exit /b 1
)

set "MAIN_REMOTE=origin"
for /f "delims=" %%R in ('git config --get branch.main.remote') do set "MAIN_REMOTE=%%R"
set "SOURCE_REMOTE=%MAIN_REMOTE%"
for /f "delims=" %%R in ('git for-each-ref --format="%%(if:equals=*)%%(HEAD)%%(then)%%(upstream:remotename)%%(end)" refs/heads') do set "SOURCE_REMOTE=%%R"

setlocal EnableDelayedExpansion
if "!SOURCE_BRANCH!"=="main" (
    call :sync_main || goto :failed
)
if defined SHIP_MERGE_ONLY goto :sync_branches
set "STEP=checking the main remote"
set "RELEASE_REPO="
for /f "delims=" %%R in ('git remote get-url --push -- "!MAIN_REMOTE!"') do set "RELEASE_REPO=%%R"
if not defined RELEASE_REPO goto :failed

set "STEP=checking GitHub CLI"
where gh.exe >nul 2>&1
if errorlevel 1 (
    >&2 echo Install GitHub CLI and sign in with gh auth login before running ship.bat.
    goto :failed
)
set "GH_PROMPT_DISABLED=1"

set "STEP=checking Windows build tools"
for %%T in (uv.exe node.exe npm.cmd) do (
    where.exe %%T >nul 2>&1
    if errorlevel 1 (
        >&2 echo Could not find %%T on PATH. Install uv and Node.js before running ship.bat.
        goto :failed
    )
)
if not exist "frontend\node_modules" (
    set "STEP=installing the frontend dependencies"
    call npm.cmd ci --prefix frontend || goto :failed
)

rem Build once on the source branch so git add includes the exact frontend to ship.
set "STEP=building the frontend on !SOURCE_BRANCH!"
pushd "frontend" || goto :failed
call npm.cmd run build
if errorlevel 1 (
    popd
    goto :failed
)
popd
if not exist "frontpage\index.html" (
    >&2 echo The frontend build did not produce frontpage\index.html.
    goto :failed
)

:sync_branches
call :commit_source || goto :failed
if "!SOURCE_BRANCH!"=="main" goto :publish_main

echo Merging !SOURCE_BRANCH! into main.
call :push_source || goto :failed

set "STEP=switching to main"
git switch --no-guess main || goto :failed
call :sync_main || goto :failed
call :merge_source || goto :failed

:publish_main
set "STEP=reading the main commit"
set "RELEASE_TARGET="
for /f "delims=" %%C in ('git rev-parse --verify refs/heads/main') do set "RELEASE_TARGET=%%C"
if not defined RELEASE_TARGET goto :failed
if not defined SHIP_MERGE_ONLY (
    call :prepare_release || goto :failed
)
set "STEP=pushing main"
git push --no-follow-tags --recurse-submodules=no -- "!MAIN_REMOTE!" "!RELEASE_TARGET!:refs/heads/main" || goto :failed
call :sync_source "!RELEASE_TARGET!" || goto :failed

if defined SHIP_MERGE_ONLY (
    echo Synchronization complete. Current branch: !SOURCE_BRANCH!
    exit /b 0
)

call :check_frontpage || goto :failed
set "STEP=building the Windows release"
"%SHIP_PYTHON%" build.py --windows --skipbuildfront || goto :failed
if not exist "!INSTALLER!" (
    >&2 echo The build did not produce "!INSTALLER!".
    goto :failed
)
call :check_frontpage || goto :failed
call :check_release_tag || goto :failed
set "STEP=publishing GitHub Release !RELEASE_TAG!"
gh.exe release create "!RELEASE_TAG!" "!INSTALLER!" --repo "!RELEASE_REPO!" --target "!RELEASE_TARGET!" ^
    --title "!RELEASE_TAG!" --notes-file "!RELEASE_NOTES!" --latest || goto :failed

echo Windows release complete. Current branch: !SOURCE_BRANCH!
exit /b 0

:prepare_release
rem Prepare Python dependencies from the merged commit in a dedicated environment.
set "VIRTUAL_ENV="
set "PYTHONHOME="
set "PYTHONPATH="
set "UV_PROJECT_ENVIRONMENT=build\.venv-ship"
set "SHIP_PYTHON=%UV_PROJECT_ENVIRONMENT%\Scripts\python.exe"
set "STEP=preparing the Windows build environment"
uv.exe sync --locked --group build || exit /b 1
set "STEP=reading the release inputs"
set "RELEASE_NOTES=ship\release.md"
if not exist "!RELEASE_NOTES!" (
    >&2 echo Missing release notes file "!RELEASE_NOTES!".
    exit /b 1
)
set "RELEASE_TAG="
set "INSTALLER="
for /f "tokens=1,2" %%V in ('%SHIP_PYTHON% -B -c "from release import read_release_metadata; metadata = read_release_metadata(); print(metadata.version, metadata.windows_basename)"') do (
    set "RELEASE_TAG=v%%V"
    set "INSTALLER=setup\%%W.exe"
)
if not defined RELEASE_TAG exit /b 1
call :check_release_tag
exit /b !errorlevel!

:check_frontpage
set "STEP=verifying frontpage against !RELEASE_TARGET!"
git diff --quiet "!RELEASE_TARGET!" -- frontpage/ || exit /b 1
for /f "delims=" %%F in ('git ls-files --others -- frontpage/') do (
    >&2 echo Uncommitted frontend file: "%%F"
    exit /b 1
)
exit /b 0

:check_release_tag
set "STEP=checking GitHub tag !RELEASE_TAG!"
git ls-remote --exit-code --refs -- "!RELEASE_REPO!" "refs/tags/!RELEASE_TAG!" >nul
if not errorlevel 1 (
    >&2 echo GitHub tag !RELEASE_TAG! already exists.
    exit /b 1
)
if errorlevel 3 exit /b 1
if not errorlevel 2 exit /b 1
exit /b 0

:sync_main
set "STEP=fast-forwarding main from its remote"
git fetch --no-tags --no-recurse-submodules --refmap= -- "!MAIN_REMOTE!" refs/heads/main || exit /b 1
git merge --ff-only --no-autostash FETCH_HEAD || exit /b 1
exit /b 0

:sync_source
if "!SOURCE_BRANCH!"=="main" exit /b 0
set "STEP=returning to the source branch"
git switch --no-guess -- "!SOURCE_BRANCH!" || exit /b 1
set "STEP=fast-forwarding !SOURCE_BRANCH! to main"
git merge --ff-only --no-autostash "%~1" || exit /b 1
call :push_source || exit /b 1
exit /b 0

:merge_source
set "STEP=merging !SOURCE_BRANCH! into main"
git merge --no-ff --no-commit --no-autostash -- "refs/heads/!SOURCE_BRANCH!"
if errorlevel 1 (
    if not exist "!SHIP_GIT_DIR!\MERGE_HEAD" exit /b 1
    rem Take the incoming version only for scripts that actually conflicted.
    for %%F in (ship/ship.bat ship/merge.bat) do (
        git diff --quiet --diff-filter=U -- %%F
        if errorlevel 2 exit /b 1
        if errorlevel 1 (
            git restore --source="refs/heads/!SOURCE_BRANCH!" --staged --worktree -- %%F || exit /b 1
        )
    )
    git diff --quiet --diff-filter=U -- || exit /b 1
)
if not exist "!SHIP_GIT_DIR!\MERGE_HEAD" exit /b 0
set "STEP=committing the merge on main"
git commit -m "Merge !SOURCE_BRANCH! into main" || exit /b 1
exit /b 0

:push_source
set "STEP=pushing !SOURCE_BRANCH!"
git push --no-follow-tags --recurse-submodules=no -- "!SOURCE_REMOTE!" "refs/heads/!SOURCE_BRANCH!:refs/heads/!SOURCE_BRANCH!" || exit /b 1
exit /b 0

:commit_source
set "STEP=committing source changes"
git add -A || exit /b 1
git diff --cached --quiet --ignore-submodules=none
if errorlevel 2 exit /b 1
if errorlevel 1 (
    if defined SHIP_MERGE_ONLY (
        git commit -m "Save changes on !SOURCE_BRANCH! before synchronization" || exit /b 1
    ) else (
        git commit -m "Save changes before Windows build" || exit /b 1
    )
)
exit /b 0

:failed
>&2 echo Failed while !STEP!. Current branch:
git branch --show-current >&2
exit /b 1
