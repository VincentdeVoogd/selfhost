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

foreach ($naam in 'session_secret', 'storage_encryption_key', 'jwt_secret', 'oidc_hmac_secret') {
    $pad = Join-Path $dir $naam
    if (Test-Path $pad) { Write-Host "Bestaat al: $naam" ; continue }
    [IO.File]::WriteAllText($pad, (New-Secret))
    Write-Host "Aangemaakt: $naam"
}

$image = 'authelia/authelia:4.39.28'

# RSA-sleutel waarmee Authelia de OIDC-tokens ondertekent (via een tijdelijke Alpine-container)
$jwks = Join-Path $dir 'oidc_jwks.key'
if (Test-Path $jwks) { Write-Host 'Bestaat al: oidc_jwks.key' } else {
    $pem = docker run --rm alpine:3.22 sh -c "apk add -q openssl >/dev/null && openssl genrsa 2048 2>/dev/null"
    if (-not ($pem -match 'BEGIN')) { throw 'Aanmaken van de RSA-sleutel mislukt' }
    [IO.File]::WriteAllText($jwks, (($pem -join "`n") + "`n"))
    Write-Host 'Aangemaakt: oidc_jwks.key'
}

# Client secret voor Mealie: platte tekst in .env, hash voor Authelia
$envfile = Join-Path (Split-Path $PSScriptRoot -Parent) '.env'
$digest = Join-Path $dir 'oidc_mealie_secret.digest'
if (Test-Path $envfile) {
    $regel = Get-Content $envfile | Where-Object { $_ -match '^MEALIE_OIDC_CLIENT_SECRET=.+' } | Select-Object -Last 1
    if ($regel) { $plain = $regel -replace '^MEALIE_OIDC_CLIENT_SECRET=', '' } else {
        $plain = -join ((New-Secret).ToCharArray() | Where-Object { $_ -match '[A-Za-z0-9]' })
        $rest = Get-Content $envfile | Where-Object { $_ -notmatch '^MEALIE_OIDC_CLIENT_SECRET=' }
        [IO.File]::WriteAllLines($envfile, @($rest + "MEALIE_OIDC_CLIENT_SECRET=$plain"))
        if (Test-Path $digest) { Remove-Item $digest }
        Write-Host 'Aangemaakt: MEALIE_OIDC_CLIENT_SECRET in .env'
    }
    if (Test-Path $digest) { Write-Host 'Bestaat al: oidc_mealie_secret.digest' } else {
        $uit = docker run --rm $image authelia crypto hash generate pbkdf2 --variant sha512 --password $plain
        $hash = ($uit | Select-String '^Digest: ').Line -replace '^Digest: ', ''
        if (-not $hash) { throw "Hashen mislukt: $uit" }
        [IO.File]::WriteAllText($digest, $hash)
        Write-Host 'Aangemaakt: oidc_mealie_secret.digest'
    }
} else { Write-Host 'Let op: geen .env gevonden; maak eerst .env aan en draai dit script opnieuw.' }

# Redis-wachtwoord: Redis krijgt het uit .env, Authelia uit secrets\redis_password
if (Test-Path $envfile) {
    $regel = Get-Content $envfile | Where-Object { $_ -match '^AUTHELIA_REDIS_PASSWORD=.+' } | Select-Object -Last 1
    if ($regel) { $rpw = $regel -replace '^AUTHELIA_REDIS_PASSWORD=', '' } else {
        $rpw = -join ((New-Secret).ToCharArray() | Where-Object { $_ -match '[A-Za-z0-9]' })
        $rest = Get-Content $envfile | Where-Object { $_ -notmatch '^AUTHELIA_REDIS_PASSWORD=' }
        [IO.File]::WriteAllLines($envfile, @($rest + "AUTHELIA_REDIS_PASSWORD=$rpw"))
        Write-Host 'Aangemaakt: AUTHELIA_REDIS_PASSWORD in .env'
    }
    [IO.File]::WriteAllText((Join-Path $dir 'redis_password'), $rpw)
    Write-Host 'Bijgewerkt: redis_password (zelfde als in .env)'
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
    $uit = docker run --rm $image authelia crypto hash generate argon2 --password $wachtwoord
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
