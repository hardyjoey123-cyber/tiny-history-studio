# Moves the Tiny History studio to GitHub (free), so it makes and posts episodes with this computer off.
# Run it once: right-click -> Run with PowerShell (or double-click "Set up cloud studio.bat").
# You will sign in twice in your browser (GitHub, then Claude). Keys are copied straight from ..\clipper\.env into
# GitHub's encrypted secrets; they are never shown on screen.
$ErrorActionPreference = "Continue"     # gh and git write normal messages to stderr; checks use $LASTEXITCODE
Set-Location $PSScriptRoot
function Say($t) { Write-Host ""; Write-Host "== $t" -ForegroundColor Yellow }

Say "1/6 The GitHub command (gh)"
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
gh --version | Select-Object -First 1

Say "2/6 Sign in to GitHub (a browser window opens)"
gh auth status 2>$null
if ($LASTEXITCODE -ne 0) { gh auth login --web --git-protocol https --scopes "repo,workflow" }

Say "3/6 The private repository 'tiny-history-studio'"
$login = gh api user --jq .login
if (-not (Test-Path .git)) { git init -q -b main }
git config user.name $login
git config user.email "$login@users.noreply.github.com"
gh auth setup-git
git add -A
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { git commit -q -m "Tiny History studio" }
gh repo view tiny-history-studio 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    gh repo create tiny-history-studio --private --source . --remote origin --push
} else {
    git push -q origin main
}

Say "4/6 Buffer and Cloudinary keys -> GitHub secrets (copied from ..\clipper\.env, not shown)"
$envFile = Join-Path $PSScriptRoot "..\clipper\.env"
$want = "BUFFER_API_KEY", "CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Z_]+)\s*=\s*"?(.*?)"?\s*$' -and $want -contains $Matches[1]) {
        $Matches[2] | gh secret set $Matches[1] --repo "$(gh api user --jq .login)/tiny-history-studio"
        Write-Host "  saved $($Matches[1])"
    }
}

Say "5/6 Let GitHub use your Claude plan (a browser window opens; then copy the long token it prints)"
claude setup-token
Write-Host ""
Write-Host "Paste the token (it starts with sk-ant-oat) and press Enter. It is not shown while you paste." -ForegroundColor Cyan
gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo "$(gh api user --jq .login)/tiny-history-studio"

Say "6/6 Hand the work to GitHub and start the first shift"
$cfgText = (Get-Content config.toml) -replace '^producer = "pc"', 'producer = "github"'
[IO.File]::WriteAllLines((Join-Path $PSScriptRoot "config.toml"), $cfgText, (New-Object Text.UTF8Encoding $false))   # no BOM
git add config.toml
git commit -q -m "GitHub makes and posts the episodes now"
git push -q origin main
& "$PSScriptRoot\Stop Cartoon Studio.bat"
& "$PSScriptRoot\Start Cartoon Studio.bat"
gh workflow run studio.yml
Write-Host ""
Write-Host "Done. GitHub now makes the cartoons at 9:00 and checks again at 17:30, even with this computer off." -ForegroundColor Green
Write-Host "The first shift has started; watch it here:" -ForegroundColor Green
Start-Process "https://github.com/$(gh api user --jq .login)/tiny-history-studio/actions"
Read-Host "Press Enter to close"
