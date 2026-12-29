# Prova do conteudo-msi.ps1 numa CÓPIA do MSI, com assinatura de mentira (bytes a mais no fim). Não usa
# certificado, não instala nada e não muda o MSI informado.
#   powershell -ExecutionPolicy Bypass -File .\infosolut\conteudo-msi.teste.ps1 -Msi C:\caminho\x.msi
param([Parameter(Mandatory)][string]$Msi)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'conteudo-msi.ps1')
$tmp = Join-Path $env:TEMP "teste-conteudo-msi-$([guid]::NewGuid())"
[void](New-Item -ItemType Directory $tmp)

# Abre o MSI e devolve, por arquivo: tamanho e soma reais (do cab) e os guardados nas tabelas.
function Retrato([string]$m, [string]$id) {
    $i = New-Object -ComObject WindowsInstaller.Installer
    $b = Com $i InvokeMethod OpenDatabase @($m, 0)
    $d = Join-Path $tmp $id; [void](New-Item -ItemType Directory $d)
    $cab = (Msi-Linhas $b 'SELECT `DiskId`, `Cabinet` FROM `Media`' 2)[1].Substring(1)
    Msi-SalvarStream $b "SELECT ``Data`` FROM ``_Streams`` WHERE ``Name`` = '$cab'" "$tmp\$id.cab"
    $ordem = @(& "$env:SystemRoot\System32\expand.exe" -D "$tmp\$id.cab" | Where-Object { $_ -match '\.cab: (.+)$' } | ForEach-Object { $Matches[1].Trim() })
    & "$env:SystemRoot\System32\expand.exe" "$tmp\$id.cab" '-F:*' $d | Out-Null
    $somas = @{}
    Msi-Linhas $b 'SELECT `File_`, `HashPart1`, `HashPart2`, `HashPart3`, `HashPart4` FROM `MsiFileHash`' 5 | ForEach-Object { $somas[$_[0]] = $_[1..4] -join ',' }
    $linhas = @(Msi-Linhas $b 'SELECT `File`, `FileName`, `FileSize`, `Sequence` FROM `File`' 4 | Sort-Object { [int]$_[3] })
    $r = [ordered]@{}
    foreach ($l in $linhas) {
        $f = Join-Path $d $l[0]
        $h = Com $i InvokeMethod FileHash @($f, 0)
        $r[$l[0]] = [pscustomobject]@{ Nome = $l[1].Split('|')[-1]; Tamanho = [int]$l[2]; Real = (Get-Item -LiteralPath $f).Length
            Soma = $somas[$l[0]]; SomaReal = (1..4 | ForEach-Object { Com $h GetProperty IntegerData @([int]$_) }) -join ','; Hash = (Get-FileHash -LiteralPath $f).Hash }
    }
    $acao = "$tmp\$id-acao.dll"; Msi-SalvarStream $b "SELECT ``Data`` FROM ``Binary`` WHERE ``Name`` = 'Custom_Actions_Dll'" $acao
    Fechar-Com $b
    [pscustomobject]@{ Arquivos = $r; Ordem = $ordem -join '|'; Esperada = ($linhas | ForEach-Object { $_[0] }) -join '|'; Acao = (Get-Item $acao).Length }
}
function Exigir($ok, [string]$texto) { if (-not $ok) { throw "FALHOU: $texto" } }

try {
    $copia = Join-Path $tmp 'copia.msi'
    Copy-Item -LiteralPath $Msi $copia
    $antes = Retrato $copia 'antes'
    $script:marcados = @()
    Assinar-ConteudoMsi $copia { param($f) $script:marcados += Split-Path $f -Leaf
        $s = [IO.File]::Open($f, 'Append'); try { $s.Write((New-Object byte[] 1501), 0, 1501) } finally { $s.Close() } }
    $depois = Retrato $copia 'depois'

    Exigir ($depois.Ordem -eq $depois.Esperada) 'ordem do cab diferente da tabela File'
    Exigir ($antes.Arquivos.Count -eq $depois.Arquivos.Count) 'quantidade de arquivos'
    Exigir ($depois.Acao -eq $antes.Acao + 1501) 'CustomActions.dll não foi trocada'
    foreach ($k in $antes.Arquivos.Keys) {
        $a = $antes.Arquivos[$k]; $d = $depois.Arquivos[$k]
        Exigir ($d.Tamanho -eq $d.Real) "FileSize de $($a.Nome)"
        Exigir (-not $d.Soma -or $d.Soma -eq $d.SomaReal) "MsiFileHash de $($a.Nome)"
        if ($script:marcados -contains $a.Nome) { Exigir ($d.Real -eq $a.Real + 1501) "$($a.Nome) não foi trocado" }
        else { Exigir ($d.Hash -eq $a.Hash) "$($a.Nome) mudou sem ser assinado" }
    }
    Exigir ($script:marcados -contains 'InfosolutPeerToPeer.exe' -and $script:marcados -contains 'librustdesk.dll') 'programa principal fora da lista'
    Exigir ($script:marcados -notcontains 'usbmmIdd.dll') 'driver de terceiro foi reassinado'
    Write-Host "PASSOU: $($script:marcados.Count) assinados, $($antes.Arquivos.Count) conferidos."
} finally { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
