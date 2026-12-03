# Instala o agente do laboratorio no Windows (host fisico). Executar no PowerShell, na pasta Downloads:
#   powershell -ExecutionPolicy Bypass -File instalar-agente.ps1
$ErrorActionPreference = 'Stop'
$dest = 'C:\lab-agente'
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item "$PSScriptRoot\agente_lab.py" $dest -Force
if (-not (Test-Path "$dest\agente.json")) { Copy-Item "$PSScriptRoot\agente.json.example" "$dest\agente.json" }
if (Test-Path "$PSScriptRoot\lab-agente.key") { Move-Item "$PSScriptRoot\lab-agente.key" "$dest\lab-agente.key" -Force }
if (-not (Test-Path "$dest\lab-agente.key")) { throw "Falta a chave: traga /home/pedro/lab-agente.key do Debian com scp para $PSScriptRoot" }
# chave legivel so pelo usuario atual
icacls "$dest\lab-agente.key" /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
Write-Host "Agente instalado em $dest. Para iniciar:  py -3 $dest\agente_lab.py"
Write-Host "Regra de firewall (rodar UMA vez num PowerShell COMO ADMINISTRADOR):"
Write-Host "  New-NetFirewallRule -DisplayName 'Agente Lab (console-n2)' -Direction Inbound -Protocol TCP -LocalPort 8765 -LocalAddress 192.168.56.1 -RemoteAddress 192.168.56.10 -Action Allow"
