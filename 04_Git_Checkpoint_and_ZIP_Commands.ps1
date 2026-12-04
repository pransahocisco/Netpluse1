param([switch]$CreateCheckpoint)

$ErrorActionPreference = 'Stop'
$tag = 'netpulse-hands-on-07'
$sourcePaths = @('.gitignore', 'README.md', 'requirements.txt', 'app', 'examples', 'frontend', 'scripts', 'tests', '04_Git_Checkpoint_and_ZIP_Commands.ps1')

function Invoke-Git {
    & git @args
    if ($LASTEXITCODE -ne 0) { throw "Git command failed: $args" }
}

$root = Invoke-Git rev-parse --show-toplevel
Push-Location $root
try {
    if ($CreateCheckpoint) {
        if (Invoke-Git tag --list $tag) { throw "Tag $tag already exists; omit -CreateCheckpoint to export it." }
        Invoke-Git diff --check
        Invoke-Git diff --stat
        # Review the working-tree diff before invoking with -CreateCheckpoint.
        Invoke-Git add -- @sourcePaths NetPulse-Screenshots-Labeled.pdf
        Invoke-Git diff --cached --check
        Invoke-Git commit -m 'Complete Hands-on 7 SQLite analytics capstone' -m 'Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>'
        Invoke-Git tag -a $tag -m 'NetPulse Hands-on 7 validated source checkpoint'
    }
    $files = Invoke-Git ls-tree -r --name-only $tag -- @sourcePaths
    if ($files | Where-Object { $_ -match '(^|/)(node_modules|dist|venv|backups)(/|$)|(^|/)\.env($|\.)|\.db($|-)' }) {
        throw 'Excluded local data or generated files found in the tracked source selection.'
    }
    Invoke-Git archive --format=zip --output=NetPulse_HandsOn07_Source.zip $tag -- @sourcePaths
    Invoke-Git log -1 --oneline $tag
    Invoke-Git status --short
    Write-Output 'Created NetPulse_HandsOn07_Source.zip from the reviewed tagged source only.'
} finally {
    Pop-Location
}
