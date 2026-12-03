param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Remaining)
$py = 'C:\Users\wap27\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$root = Split-Path $PSScriptRoot -Parent
$o = Join-Path $env:TEMP ('py_' + [guid]::NewGuid().ToString('N') + '.out')
$p = Start-Process -FilePath $py -ArgumentList $Remaining -WorkingDirectory $root -RedirectStandardOutput $o -RedirectStandardError "$o.err" -NoNewWindow -Wait -PassThru
Get-Content $o -Raw -ErrorAction SilentlyContinue
if (Test-Path "$o.err") { Get-Content "$o.err" -Raw -ErrorAction SilentlyContinue }
Remove-Item $o, "$o.err" -Force -ErrorAction SilentlyContinue
exit $p.ExitCode
