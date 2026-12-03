param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Remaining)
$g = 'C:\Program Files\Git\bin\git.exe'
$root = Split-Path $PSScriptRoot -Parent
$o = Join-Path $env:TEMP ('git_' + [guid]::NewGuid().ToString('N') + '.out')
$p = Start-Process -FilePath $g -ArgumentList $Remaining -WorkingDirectory $root -RedirectStandardOutput $o -RedirectStandardError "$o.err" -NoNewWindow -Wait -PassThru
Get-Content $o -Raw -ErrorAction SilentlyContinue
if (Test-Path "$o.err") { Get-Content "$o.err" -Raw -ErrorAction SilentlyContinue }
Remove-Item $o, "$o.err" -Force -ErrorAction SilentlyContinue
exit $p.ExitCode
