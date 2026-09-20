$o = "ruff-output.txt"
$x = {ruff check --unsafe-fixes --select ALL --fix --output-file $o}

& $x

Set-Content -Path $o -Value ($x.ToString() + "`n`n" + (Get-Content -Path $o -Raw))
