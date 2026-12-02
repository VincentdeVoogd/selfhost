# Maakt de secrets en de eerste gebruiker voor Authelia aan in authelia\secrets\.
# Bestaande bestanden worden NIET overschreven, dus je kan dit veilig opnieuw draaien.
# Gebruik:  powershell -ExecutionPolicy Bypass -File authelia\maak-secrets.ps1
$ErrorActionPreference = 'Stop'
$dir = Join-Path $PSScriptRoot 'secrets'
New-Item -ItemType Directory -Force $dir | Out-Null

function New-Secret {
    $bytes = New-Object byte[] 48
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return [Convert]::ToBase64String($bytes)
}

foreach ($naam in 'session_secret', 'storage_encryption_key', 'jwt_secret') {
    $pad = Join-Path $dir $naam
    if (Test-Path $pad) { Write-Host "Bestaat al: $naam" ; continue }
    [IO.File]::WriteAllText($pad, (New-Secret))
    Write-Host "Aangemaakt: $naam"
}

$users = Join-Path $dir 'users_database.yml'
if (Test-Path $users) {
    Write-Host 'Bestaat al: users_database.yml'
} else {
    $gebruiker = Read-Host 'Gebruikersnaam (bv. vincent)'
    $naam      = Read-Host 'Volledige naam'
    $mail      = Read-Host 'E-mailadres'
    $veilig    = Read-Host 'Wachtwoord' -AsSecureString
    $wachtwoord = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($veilig))

    Write-Host 'Wachtwoord hashen met Authelia (argon2id)...'
    $uit = docker run --rm authelia/authelia:4.39.28 authelia crypto hash generate argon2 --password $wachtwoord
    $hash = ($uit | Select-String '^Digest: ').Line -replace '^Digest: ', ''
    if (-not $hash) { throw "Hashen mislukt: $uit" }

    $inhoud = @"
users:
  ${gebruiker}:
    disabled: false
    displayname: '$naam'
    password: '$hash'
    email: '$mail'
    groups:
      - admins
"@
    [IO.File]::WriteAllText($users, $inhoud)
    Write-Host "Aangemaakt: users_database.yml (gebruiker $gebruiker)"
}
