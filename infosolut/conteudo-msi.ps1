# Assina os .exe e .dll que estão DENTRO de um MSI pronto, no próprio arquivo, só com o que vem no Windows
# (sem WiX nem Visual Studio). Assinar o MSI em si fica para quem chama, depois.
#   . .\infosolut\conteudo-msi.ps1
#   Assinar-ConteudoMsi C:\caminho\x.msi { param($f) <assina o arquivo $f> }
# Teste sem certificado: infosolut\conteudo-msi.teste.ps1 -Msi <msi>.

function Com($objeto, [string]$tipo, [string]$nome, [object[]]$argumentos) {
    # O COM recusa valor embrulhado pelo PowerShell (o que vem de Join-Path, por exemplo).
    if ($argumentos) { $argumentos = [object[]]@($argumentos | ForEach-Object { if ($null -ne $_) { $_.PSObject.BaseObject } else { $null } }) }
    $objeto.GetType().InvokeMember($nome, $tipo, $null, $objeto, $argumentos)
}

function Msi-Consulta($banco, [string]$sql, $registro) {
    $v = Com $banco InvokeMethod OpenView @($sql)
    [void](Com $v InvokeMethod Execute @($registro))
    $v
}

# Linhas de um SELECT; cada linha é um array de textos com $colunas itens.
function Msi-Linhas($banco, [string]$sql, [int]$colunas) {
    $v = Msi-Consulta $banco $sql
    while ($r = Com $v InvokeMethod Fetch) { , @(1..$colunas | ForEach-Object { Com $r GetProperty StringData @([int]$_) }) }
    [void](Com $v InvokeMethod Close)
}

function Msi-SalvarStream($banco, [string]$sql, [string]$destino) {
    $v = Msi-Consulta $banco $sql
    $r = Com $v InvokeMethod Fetch
    if (-not $r) { throw "não achei no MSI: $sql" }
    $falta = [int](Com $r GetProperty DataSize @(1))
    $saida = [IO.File]::Create($destino)
    try {
        while ($falta -gt 0) {
            $n = [Math]::Min($falta, 1MB)
            # 3 = bytes crus, dois por caractere. Copia caractere a caractere: Encoding trocaria pares inválidos.
            $c = (Com $r InvokeMethod ReadStream @(1, [int]$n, 3)).ToCharArray()
            $b = New-Object byte[] ($c.Length * 2)
            [Buffer]::BlockCopy($c, 0, $b, 0, $b.Length)
            if ($b.Length -lt $n) { throw "leitura incompleta do MSI ($sql)" }
            $saida.Write($b, 0, $n)
            $falta -= $n
        }
    } finally { $saida.Close(); [void](Com $v InvokeMethod Close) }
}

function Msi-GravarStream($banco, [string]$sql, [string]$origem) {
    $v = Msi-Consulta $banco $sql
    $r = Com $v InvokeMethod Fetch
    if (-not $r) { throw "não achei no MSI: $sql" }
    [void](Com $r InvokeMethod SetStream @(1, $origem))
    [void](Com $v InvokeMethod Modify @(2, $r))  # 2 = atualizar
    [void](Com $v InvokeMethod Close)
}

function Assinar-ConteudoMsi([string]$msi, [scriptblock]$assinar) {
    $ErrorActionPreference = 'Stop'
    $msi = (Resolve-Path -LiteralPath $msi).Path
    $tmp = Join-Path $env:TEMP "conteudo-msi-$([guid]::NewGuid())"
    $pasta = Join-Path $tmp 'arquivos'
    [void](New-Item -ItemType Directory -Force $pasta)
    $instalador = New-Object -ComObject WindowsInstaller.Installer
    $banco = $null
    try {
        # Trabalha numa cópia: se algo falhar no meio, o MSI original fica como estava.
        $copia = Join-Path $tmp 'novo.msi'
        Copy-Item -LiteralPath $msi $copia
        $banco = Com $instalador InvokeMethod OpenDatabase @($copia, 1)

        $midias = @(Msi-Linhas $banco 'SELECT `DiskId`, `Cabinet` FROM `Media`' 2)
        if ($midias.Count -ne 1 -or $midias[0][1] -notlike '#*') { throw 'esperava um MSI com um só cab embutido' }
        $cab = $midias[0][1].Substring(1)
        $sqlCab = "SELECT ``Data`` FROM ``_Streams`` WHERE ``Name`` = '$cab'"
        Msi-SalvarStream $banco $sqlCab "$tmp\velho.cab"
        & "$env:SystemRoot\System32\expand.exe" "$tmp\velho.cab" '-F:*' $pasta | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'expand.exe falhou' }

        $arquivos = @(Msi-Linhas $banco 'SELECT `File`, `FileName`, `FileSize`, `Sequence` FROM `File`' 4 | Sort-Object { [int]$_[3] })
        if (@(Get-ChildItem -LiteralPath $pasta -File).Count -ne $arquivos.Count) { throw 'o cab não tem os mesmos arquivos da tabela File' }

        # Monitor virtual e driver de impressora já vêm assinados pelo fabricante: só entra o que não tem assinatura.
        $feitos = 0
        foreach ($a in $arquivos) {
            $f = Join-Path $pasta $a[0]
            $nome = $a[1].Split('|')[-1]
            if ($nome -notmatch '\.(exe|dll)$') { continue }
            # O nome dentro do cab não tem extensão, e é por ela que o Windows sabe como assinar.
            $comNome = Join-Path $tmp $nome
            Move-Item -LiteralPath $f $comNome
            if ((Get-AuthenticodeSignature -LiteralPath $comNome).Status -eq 'NotSigned') {
                & $assinar $comNome
                $feitos++
                [void](Msi-Consulta $banco "UPDATE ``File`` SET ``FileSize`` = $((Get-Item -LiteralPath $comNome).Length) WHERE ``File`` = '$($a[0])'")
                # Arquivo sem versão tem a soma guardada; com a soma velha, "reparar" trocaria o arquivo sempre.
                $h = Com $instalador InvokeMethod FileHash @($comNome, 0)
                $p = 1..4 | ForEach-Object { Com $h GetProperty IntegerData @([int]$_) }
                [void](Msi-Consulta $banco "UPDATE ``MsiFileHash`` SET ``HashPart1`` = $($p[0]), ``HashPart2`` = $($p[1]), ``HashPart3`` = $($p[2]), ``HashPart4`` = $($p[3]) WHERE ``File_`` = '$($a[0])'")
            }
            Move-Item -LiteralPath $comNome $f
        }
        if (-not $feitos) { throw 'nada para assinar dentro deste MSI: ele já passou por aqui?' }

        # DLL que o instalador roda durante a instalação (fica fora do cab).
        $sqlAcao = "SELECT ``Data`` FROM ``Binary`` WHERE ``Name`` = 'Custom_Actions_Dll'"
        $acao = Join-Path $tmp 'CustomActions.dll'
        Msi-SalvarStream $banco $sqlAcao $acao
        if ((Get-AuthenticodeSignature -LiteralPath $acao).Status -eq 'NotSigned') {
            & $assinar $acao
            Msi-GravarStream $banco $sqlAcao $acao
        }

        # O cab precisa sair na ordem de Sequence.
        $ddf = @('.Set CabinetNameTemplate=novo.cab', ".Set DiskDirectoryTemplate=""$tmp""", '.Set MaxDiskSize=0', '.Set UniqueFiles=OFF',
            '.Set Cabinet=ON', '.Set Compress=ON', '.Set CompressionType=LZX', '.Set CompressionMemory=21',
            ".Set RptFileName=""$tmp\rpt""", ".Set InfFileName=""$tmp\inf""")
        $ddf += $arquivos | ForEach-Object { """$pasta\$($_[0])"" ""$($_[0])""" }
        [IO.File]::WriteAllLines("$tmp\cab.ddf", $ddf, [Text.Encoding]::Default)
        & "$env:SystemRoot\System32\makecab.exe" /V0 /F "$tmp\cab.ddf" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'makecab.exe falhou' }
        Msi-GravarStream $banco $sqlCab "$tmp\novo.cab"

        # Conteúdo diferente pede código de pacote diferente (propriedade 9), senão o Windows confunde os dois.
        $resumo = Com $banco GetProperty SummaryInformation @(1)
        [void](Com $resumo SetProperty Property @(9, [guid]::NewGuid().ToString('B').ToUpper()))
        [void](Com $resumo InvokeMethod Persist)
        [void](Com $banco InvokeMethod Commit)
        Fechar-Com $resumo, $banco
        $banco = $null
        Copy-Item -LiteralPath $copia $msi -Force
        Write-Host "$feitos arquivo(s) assinados dentro de $(Split-Path $msi -Leaf)."
    } finally {
        if ($banco) { Fechar-Com $banco }
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# Solta o arquivo do MSI: enquanto o COM não é liberado, ele fica preso.
function Fechar-Com([object[]]$objetos) {
    $objetos | Where-Object { $_ } | ForEach-Object { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($_) }
    [GC]::Collect(); [GC]::WaitForPendingFinalizers()
}
