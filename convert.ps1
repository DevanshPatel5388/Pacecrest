# Converts one file with the installed Microsoft Office. Reads {app, source, target} as JSON.
# Macros are off, nothing is shown, and programs the person has open are left alone.
$ErrorActionPreference = 'Stop'
$order = [Console]::In.ReadToEnd() | ConvertFrom-Json
$names = @{ Word = 'WINWORD'; Excel = 'EXCEL'; PowerPoint = 'POWERPNT' }
$name = $names[$order.app]
$before = @(Get-Process $name -ErrorAction SilentlyContinue | ForEach-Object Id)
$program = New-Object -ComObject "$($order.app).Application"
$own = @(Get-Process $name -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id })
if ($own.Count -eq 1) { [Console]::Out.WriteLine("pid:$($own[0].Id)"); [Console]::Out.Flush() }
$file = $null
$key = $null
try {
    $program.AutomationSecurity = 3   # msoAutomationSecurityForceDisable
    if ($order.app -eq 'Word') {
        $program.Visible = $false
        $program.DisplayAlerts = 0
        if ($order.source -like '*.pdf') {
            # Word asks before it converts a PDF, even when hidden. Turn that off for this one file.
            $key = "HKCU:\Software\Microsoft\Office\$($program.Version)\Word\Options"
            $old = (Get-ItemProperty $key -Name DisableConvertPdfWarning -ErrorAction SilentlyContinue).DisableConvertPdfWarning
            if (-not (Test-Path $key)) { New-Item $key -Force | Out-Null }
            Set-ItemProperty $key DisableConvertPdfWarning 1 -Type DWord
        }
        # A wrong password makes a locked file fail instead of asking for one.
        $file = $program.Documents.Open($order.source, $false, $true, $false, 'none')
        if ($order.source -like '*.pdf') { $file.SaveAs2($order.target, 16) } else { $file.ExportAsFixedFormat($order.target, 17) }
        $file.Close($false)
    }
    elseif ($order.app -eq 'Excel') {
        $program.Visible = $false
        $program.DisplayAlerts = $false
        $file = $program.Workbooks.Open($order.source, 0, $true, [Type]::Missing, 'none')
        $file.ExportAsFixedFormat(0, $order.target)
        $file.Close($false)
    }
    else {
        $file = $program.Presentations.Open($order.source, -1, 0, 0)
        $file.SaveAs($order.target, 32)
        $file.Close()
    }
}
finally {
    if ($key) {
        if ($null -eq $old) { Remove-ItemProperty $key DisableConvertPdfWarning -ErrorAction SilentlyContinue }
        else { Set-ItemProperty $key DisableConvertPdfWarning $old -Type DWord }
    }
    # PowerPoint runs only once, so it may be the person's own.
    if ($order.app -ne 'PowerPoint' -or $before.Count -eq 0) { $program.Quit() }
}
