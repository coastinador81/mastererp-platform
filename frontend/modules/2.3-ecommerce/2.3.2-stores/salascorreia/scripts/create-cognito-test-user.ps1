param(
  [string]$Email = 'tienda.prueba@tumandaito.com',
  [string]$Password = 'TuMandaito!Prueba2026#',
  [string]$Region = 'us-west-1',
  [string]$UserPoolName = 'mastererp-dev-users'
)

$ErrorActionPreference = 'Stop'

function Get-UserPoolId {
  param([string]$Name, [string]$AwsRegion)
  $token = $null
  do {
    $args = @('cognito-idp', 'list-user-pools', '--max-results', '60', '--region', $AwsRegion, '--output', 'json')
    if ($token) { $args += @('--next-token', $token) }
    $json = aws @args | ConvertFrom-Json
    $hit = $json.UserPools | Where-Object { $_.Name -eq $Name } | Select-Object -First 1
    if ($hit) { return $hit.Id }
    $token = $json.NextToken
  } while ($token)
  throw "No se encontró el user pool '$Name' en $AwsRegion."
}

Write-Host "Buscando pool Cognito $UserPoolName..." -ForegroundColor Cyan
$poolId = Get-UserPoolId -Name $UserPoolName -AwsRegion $Region
Write-Host "UserPoolId: $poolId"

$exists = $false
try {
  aws cognito-idp admin-get-user --user-pool-id $poolId --username $Email --region $Region --output json | Out-Null
  $exists = $true
  Write-Host "El usuario $Email ya existe; se actualizará la contraseña." -ForegroundColor Yellow
} catch {
  $exists = $false
}

if (-not $exists) {
  aws cognito-idp admin-create-user `
    --user-pool-id $poolId `
    --username $Email `
    --message-action SUPPRESS `
    --user-attributes Name=email,Value=$Email Name=email_verified,Value=true `
    --region $Region | Out-Null
  Write-Host "Usuario creado." -ForegroundColor Green
}

aws cognito-idp admin-set-user-password `
  --user-pool-id $poolId `
  --username $Email `
  --password $Password `
  --permanent `
  --region $Region | Out-Null

Write-Host ""
Write-Host "Listo. Prueba en https://tienda-dev.uonify.com" -ForegroundColor Green
Write-Host "  Email:    $Email"
Write-Host "  Password: $Password"
Write-Host ""
Write-Host "Cliente storefront (auth-config.json): pkkrco5kfpt1jsjkftlef1pcs"
Write-Host "Login: https://mastererp-dev-uonify-277352717693.auth.us-west-1.amazoncognito.com"
Write-Host ""
Write-Host "Requiere AWS CLI con acceso a la cuenta 277352717693 (us-west-1)."