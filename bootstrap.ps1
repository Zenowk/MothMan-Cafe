# Called by studio.cmd bootstrap with project-local temp, home and cache directories.
param([switch]$Kitten)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Assert-Hash($Path, $Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) {
        throw "SHA-256 mismatch: $Path. Check the file and remove it before retrying."
    }
}

function Download($Url, $Path, $Hash) {
    Write-Host "Downloading $Url"
    curl.exe --fail --location --silent --show-error --proto '=https' --output $Path $Url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $Url" }
    Assert-Hash $Path $Hash
}

$temp = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
try {
    $uvHash = '45c687af6312f73abf226c5ac9f5cb982511106ffd129e1116126db670feb607'
    if ($Kitten) {
        $release = 'https://huggingface.co/KittenML/kitten-tts-mini-0.8/resolve/c02725660cea441db4c383af69f1f26f5cd00947'
        $models = @{
            'kitten_tts_mini_v0_8.onnx' = '0f5bbae4fc4800c98dbc544a87ecfa79510de2fb8222db30d12e5bfe9177df91'
            'voices.npz' = '40ad2638952b77b7b2f30127e2608e169fc69dd256b53bd8aaa3409a33193c42'
        }
    } elseif (Test-Path -LiteralPath '.tools\uv.exe') {
        Assert-Hash '.tools\uv.exe' $uvHash
    } else {
        $zip = Join-Path $temp.FullName 'uv.zip'
        Download 'https://github.com/astral-sh/uv/releases/download/0.13.15/uv-x86_64-pc-windows-msvc.zip' $zip 'acd56d3aa1f34368c52f7f5d3230abdf3e17f43247c396c0096821f5219b5c6c'
        Expand-Archive -LiteralPath $zip -DestinationPath $temp.FullName
        $exe = Join-Path $temp.FullName 'uv.exe'
        Assert-Hash $exe $uvHash
        Move-Item -LiteralPath $exe -Destination '.tools\uv.exe'
    }

    if (!$Kitten) {
        $release = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0'
        $models = @{
            'kokoro-v1.0.onnx' = '7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5'
            'voices-v1.0.bin' = 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d'
        }
    }
    New-Item -ItemType Directory -Force -Path 'assets\voice' | Out-Null
    foreach ($name in $models.Keys) {
        $dest = Join-Path 'assets\voice' $name
        if (Test-Path -LiteralPath $dest) {
            Assert-Hash $dest $models[$name]
        } else {
            $file = Join-Path $temp.FullName $name
            Download "$release/$name" $file $models[$name]
            Move-Item -LiteralPath $file -Destination $dest
        }
    }
} finally {
    Remove-Item -LiteralPath $temp.FullName -Recurse -Force
}
