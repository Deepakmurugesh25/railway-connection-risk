$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = (Get-Command python.exe -CommandType Application -ErrorAction Stop).Source
if (-not (Test-Path -LiteralPath $python)) { throw 'Python 3.13 is unavailable on PATH.' }

$form = New-Object System.Windows.Forms.Form
$form.Text = 'DB API Marketplace — Railway Research Live API 2026 — one read-only test'
$form.StartPosition = 'CenterScreen'
$form.Size = New-Object System.Drawing.Size(560, 245)
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.TopMost = $true
$form.ShowInTaskbar = $true

$label = New-Object System.Windows.Forms.Label
$label.Text = 'Enter the matching Client ID and API Key from the separate Railway Research Live API 2026 credential. Used in memory for one OpenBoards read-only request and not saved.'
$label.Location = New-Object System.Drawing.Point(18, 18)
$label.Size = New-Object System.Drawing.Size(510, 38)
$form.Controls.Add($label)

$clientLabel = New-Object System.Windows.Forms.Label
$clientLabel.Text = 'Client ID'
$clientLabel.Location = New-Object System.Drawing.Point(18, 70)
$clientLabel.Size = New-Object System.Drawing.Size(95, 22)
$form.Controls.Add($clientLabel)
$clientBox = New-Object System.Windows.Forms.TextBox
$clientBox.UseSystemPasswordChar = $true
$clientBox.Location = New-Object System.Drawing.Point(120, 67)
$clientBox.Size = New-Object System.Drawing.Size(400, 24)
$form.Controls.Add($clientBox)

$keyLabel = New-Object System.Windows.Forms.Label
$keyLabel.Text = 'API Key'
$keyLabel.Location = New-Object System.Drawing.Point(18, 108)
$keyLabel.Size = New-Object System.Drawing.Size(95, 22)
$form.Controls.Add($keyLabel)
$keyBox = New-Object System.Windows.Forms.TextBox
$keyBox.Location = New-Object System.Drawing.Point(120, 105)
$keyBox.Size = New-Object System.Drawing.Size(400, 24)
$keyBox.UseSystemPasswordChar = $true
$form.Controls.Add($keyBox)

$submit = New-Object System.Windows.Forms.Button
$submit.Text = 'Send one request'
$submit.Location = New-Object System.Drawing.Point(305, 155)
$submit.Size = New-Object System.Drawing.Size(140, 30)
$submit.Enabled = $false
$submit.DialogResult = [System.Windows.Forms.DialogResult]::OK
$form.Controls.Add($submit)
$cancel = New-Object System.Windows.Forms.Button
$cancel.Text = 'Cancel'
$cancel.Location = New-Object System.Drawing.Point(450, 155)
$cancel.Size = New-Object System.Drawing.Size(70, 30)
$cancel.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
$form.Controls.Add($cancel)
$refreshSubmit = { $submit.Enabled = (-not [string]::IsNullOrWhiteSpace($clientBox.Text)) -and ($keyBox.TextLength -gt 0) }.GetNewClosure()
$clientBox.add_TextChanged($refreshSubmit)
$keyBox.add_TextChanged($refreshSubmit)
$form.AcceptButton = $submit
$form.CancelButton = $cancel

$result = $form.ShowDialog()
if ($result -ne [System.Windows.Forms.DialogResult]::OK) {
    $clientBox.Clear(); $keyBox.Clear(); $form.Dispose()
    Write-Output 'Cancelled; no API request was sent.'
    exit 2
}

$clientId = $clientBox.Text.Trim()
$plainKey = $keyBox.Text
$clientBox.Clear(); $keyBox.Clear(); $form.Dispose()
if ([string]::IsNullOrWhiteSpace($clientId) -or [string]::IsNullOrEmpty($plainKey)) {
    $plainKey = $null; $clientId = $null
    Write-Output 'Both credential fields are required; no API request was sent.'
    exit 2
}

$secureKey = ConvertTo-SecureString -String $plainKey -AsPlainText -Force
$plainKey = $null
$pointer = [IntPtr]::Zero
$exitCode = 1
try {
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
    $env:DB_CLIENT_ID = $clientId
    $env:DB_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    & $python (Join-Path $scriptDir '04_openboards_snapshot.py') --eva 8000152
    $exitCode = $LASTEXITCODE
}
finally {
    Remove-Item Env:\DB_CLIENT_ID -ErrorAction SilentlyContinue
    Remove-Item Env:\DB_API_KEY -ErrorAction SilentlyContinue
    if ($pointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
    $secureKey.Dispose()
    $secureKey = $null; $clientId = $null
}
exit $exitCode
