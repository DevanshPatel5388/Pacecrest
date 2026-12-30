# Install the Store package on the build server, signed with a passing certificate, and let it test itself.
$ErrorActionPreference = 'Stop'
$publisher = ([xml](Get-Content msix\AppxManifest.xml)).Package.Identity.Publisher
$kit = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\signtool.exe" | Sort-Object FullName | Select-Object -Last 1
Copy-Item dist\Pacecrest.msix "$env:RUNNER_TEMP\test.msix"
$cert = New-SelfSignedCertificate -Type Custom -Subject $publisher -KeyUsage DigitalSignature -CertStoreLocation Cert:\CurrentUser\My -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}')
Export-Certificate -Cert $cert -FilePath "$env:RUNNER_TEMP\test.cer" | Out-Null
Import-Certificate -FilePath "$env:RUNNER_TEMP\test.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
& $kit.FullName sign /fd SHA256 /sha1 $cert.Thumbprint "$env:RUNNER_TEMP\test.msix"
if ($LASTEXITCODE) { throw 'Could not sign the test copy' }
Add-AppxPackage "$env:RUNNER_TEMP\test.msix"
$package = Get-AppxPackage DevanshPatel.Pacecrest
$report = "$env:RUNNER_TEMP\store-check.txt"
Invoke-CommandInDesktopPackage -PackageFamilyName $package.PackageFamilyName -AppId Pacecrest -Command "$($package.InstallLocation)\Pacecrest.exe" -Args "--self-check $report"
$end = (Get-Date).AddMinutes(3)
while (-not (Test-Path $report) -and (Get-Date) -lt $end) { Start-Sleep 2 }
Start-Sleep 2
$said = if (Test-Path $report) { Get-Content $report -Raw } else { 'no report' }
"Store package self-check: $said"
Remove-AppxPackage $package.PackageFullName
if (-not $said.StartsWith('ok packaged')) { throw 'The Store package does not work' }
