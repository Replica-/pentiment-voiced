<#
Sets up voices for Pentiment next to your Steam copy, which is never modified.
Safe to run again: finished steps are skipped, so it carries on where it stopped.

  setup.cmd                              the normal way
  setup.cmd -GamePath "E:\...\Pentiment" if the game is not found by itself
  setup.cmd -Yes                         don't ask before starting
  setup.cmd -NoVoices                    everything except making the voices
#>
param([string]$GamePath, [switch]$Yes, [switch]$NoVoices)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # downloads are many times slower with the bar on
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
Set-Location $PSScriptRoot
$here = $PSScriptRoot

$bepUrl = 'https://builds.bepinex.dev/projects/bepinex_be/794/BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.794%2B54792c7.zip'
$bepHash = '0DB23E255F957D8C8E1EB5FA4C3A02487B14B9440EB2864ABF30E9EC76CA1F60'
$uvUrl = 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip'

function Stop-Setup($why) { Write-Host "`n$why" -ForegroundColor Yellow; exit 1 }
function Show-Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Invoke-Tool($what) {
    # Native programs don't raise errors by themselves.
    $exe, $rest = $args
    & $exe @rest
    if ($LASTEXITCODE -ne 0) { Stop-Setup "$what did not finish (code $LASTEXITCODE). Run setup again to carry on from here." }
}
function Get-Zip($url, $to, $hash) {
    $zip = Join-Path $here 'download.tmp.zip'
    Invoke-WebRequest $url -OutFile $zip -UseBasicParsing
    if ($hash -and (Get-FileHash $zip -Algorithm SHA256).Hash -ne $hash) { Stop-Setup "The download from $url is not the expected file, so it was not used." }
    Expand-Archive $zip $to -Force
    Remove-Item $zip
}

function Find-Game {
    $steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if (-not $steam) { return }
    $libraries = @($steam)
    $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
    if (Test-Path $vdf) {
        $libraries += [regex]::Matches((Get-Content $vdf -Raw), '"path"\s+"([^"]+)"') | ForEach-Object { $_.Groups[1].Value -replace '\\\\', '\' }
    }
    foreach ($lib in $libraries) {
        $manifest = Join-Path $lib 'steamapps\appmanifest_1205520.acf'
        if ((Test-Path $manifest) -and (Get-Content $manifest -Raw) -match '"installdir"\s+"([^"]+)"') {
            $dir = Join-Path $lib "steamapps\common\$($Matches[1])"
            if (Test-Path (Join-Path $dir 'Pentiment.exe')) { return $dir }
        }
    }
}

# --- Look before doing anything -------------------------------------------------
if (-not $GamePath) { $GamePath = Find-Game }
if (-not $GamePath -or -not (Test-Path (Join-Path $GamePath 'Pentiment_Data\StreamingAssets'))) {
    Stop-Setup 'Could not find Pentiment. Install it with Steam, or run: setup.cmd -GamePath "X:\path\to\Pentiment"'
}
if (-not (Test-Path (Join-Path $GamePath 'GameAssembly.dll'))) { Stop-Setup "$GamePath does not look like the Steam version of Pentiment." }
$GamePath = (Resolve-Path $GamePath).Path.TrimEnd('\')
if ($here.StartsWith($GamePath, 'OrdinalIgnoreCase')) { Stop-Setup 'Please unpack this somewhere outside the game folder.' }

if (-not $NoVoices) {
    $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $smi) { Stop-Setup 'Making the voices needs an NVIDIA graphics card with its driver installed. None was found.' }
    $gpu = (& $smi.Source --query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits | Select-Object -First 1) -split ',\s*'
    $gb = [math]::Round([int]$gpu[1] / 1024, 1)
    $driver = [int]($gpu[2] -split '\.')[0]
    Write-Host "Graphics card: $($gpu[0]), $gb GB, driver $($gpu[2])"
    if ($gpu[0] -notmatch 'RTX' -or $gb -lt 7.8) { Stop-Setup 'Making the voices needs an NVIDIA RTX card with at least 8 GB of memory.' }
    if ($driver -lt 580) { Stop-Setup 'Please update your NVIDIA driver to version 580 or newer, then run setup again.' }
}
$free = (Get-Item $here).PSDrive.Free / 1GB
$need = if ($NoVoices) { 1 } elseif (Test-Path '.venv\ready') { 6 } else { 20 }
if ((Test-Path 'models\base\ready') -and (Test-Path '.venv\ready')) { $need = 1 }
if ($free -lt $need) { Stop-Setup ("This drive has {0:n0} GB free; setup needs about {1} GB. Move this folder to a roomier drive." -f $free, $need) }

Write-Host "Game:          $GamePath (will not be changed)"
Write-Host "Setting up in: $here"
if (-not $NoVoices) {
    Write-Host 'This downloads BepInEx, Python, PyTorch and the Qwen3-TTS voice model (roughly 8 GB in all),'
    Write-Host 'then makes the voice lines on your graphics card, which can take several hours.'
}
if (-not $Yes -and (Read-Host 'Start? (y/n)') -notmatch '^\s*y') { exit 0 }

# --- Launch folder: links to the Steam files, so the install stays as it is --------
Show-Step 'Launch folder'
New-Item -ItemType Directory -Force game | Out-Null
$sameDrive = (Get-Item $here).PSDrive.Name -eq (Get-Item $GamePath).PSDrive.Name
foreach ($f in Get-ChildItem $GamePath -File) {
    $to = Join-Path "$here\game" $f.Name
    $old = Get-Item $to -ErrorAction SilentlyContinue
    if ($old -and $old.Length -eq $f.Length -and $old.LastWriteTimeUtc -eq $f.LastWriteTimeUtc) { continue }
    if ($old) { Remove-Item $to -Force }   # the game was updated
    if ($sameDrive) { New-Item -ItemType HardLink -Path $to -Target $f.FullName | Out-Null } else { Copy-Item $f.FullName $to }
}
if (-not (Test-Path 'game\Pentiment_Data')) {
    New-Item -ItemType Junction -Path 'game\Pentiment_Data' -Target "$GamePath\Pentiment_Data" | Out-Null
}
Set-Content 'game\steam_appid.txt' '1205520' -NoNewline -Encoding ascii
Write-Host 'Ready.'

Show-Step 'BepInEx and the voice plugin'
if (-not (Test-Path 'game\BepInEx\core\BepInEx.Unity.IL2CPP.dll')) { Get-Zip $bepUrl "$here\game" $bepHash }
$plugins = 'game\BepInEx\plugins\PentimentVoice'
if (Test-Path 'plugin\PentimentVoice.dll') {
    New-Item -ItemType Directory -Force $plugins | Out-Null
    Copy-Item 'plugin\PentimentVoice.dll', 'plugin\NVorbis.dll' $plugins -Force
} elseif (-not (Test-Path "$plugins\PentimentVoice.dll")) {
    Write-Host 'This is the source version: start play.cmd once, then run  dotnet build plugin\PentimentVoice -c Release' -ForegroundColor Yellow
}
Write-Host 'Ready.'
if ($NoVoices) { exit 0 }

# --- Voice tools. Every cache stays in this folder, so nothing piles up on C: ------
$env:UV_CACHE_DIR = "$here\cache\uv"; $env:UV_PYTHON_INSTALL_DIR = "$here\cache\python"
$env:HF_HOME = "$here\cache\hf"; $env:HF_HUB_DISABLE_TELEMETRY = '1'; $env:PYTHONUTF8 = '1'
$python = "$here\.venv\Scripts\python.exe"
if (-not (Test-Path '.venv\ready')) {
    Show-Step 'Python and PyTorch (a large download)'
    if (-not (Test-Path 'cache\uv.exe')) { Get-Zip $uvUrl "$here\cache" }
    $uv = "$here\cache\uv.exe"
    if (-not (Test-Path $python)) { Invoke-Tool 'Installing Python' $uv venv --python 3.12 .venv }
    Invoke-Tool 'Installing PyTorch' $uv pip install --python $python torch==2.11.0 torchaudio==2.11.0 --index-url "https://download.pytorch.org/whl/cu130"
    Invoke-Tool 'Installing the voice tools' $uv pip install --python $python -r requirements.txt
    Invoke-Tool 'Checking the graphics card' $python -c "import torch; assert torch.cuda.is_available(), 'PyTorch cannot use this graphics card'; print(torch.ones(2, device='cuda').sum().item() == 2.0)"
    Set-Content '.venv\ready' 'ok'
}
if (-not (Test-Path 'models\base\ready')) {
    Show-Step 'Voice model (4.3 GB)'
    Invoke-Tool 'Downloading the voice model' "$here\.venv\Scripts\hf.exe" download Qwen/Qwen3-TTS-12Hz-1.7B-Base --local-dir models/base
    Set-Content 'models\base\ready' 'ok'
}

if (-not (Test-Path 'models\whisper-base.en\ready')) {
    Show-Step 'Speech checker, which picks the best tries (0.3 GB)'
    Invoke-Tool 'Downloading the speech checker' "$here\.venv\Scripts\hf.exe" download openai/whisper-base.en model.safetensors config.json generation_config.json preprocessor_config.json tokenizer.json tokenizer_config.json vocab.json merges.txt normalizer.json added_tokens.json special_tokens_map.json --local-dir models/whisper-base.en
    Set-Content 'models\whisper-base.en\ready' 'ok'
}

Show-Step 'Reading the dialogue from your copy of the game'
Invoke-Tool 'Reading the dialogue' $python tools\extract.py "$GamePath\Pentiment_Data\StreamingAssets" data | Out-Null
# Voices already chosen on this computer are kept.
foreach ($f in Get-ChildItem cast -Recurse -File) {
    $to = Join-Path "$here\voices\cast" $f.FullName.Substring("$here\cast\".Length)
    if (-not (Test-Path -LiteralPath $to)) {
        New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
        Copy-Item -LiteralPath $f.FullName $to
    }
}

Show-Step 'Making the voices'
Write-Host 'You can stop at any time with Ctrl+C and run setup again later; finished lines are kept.'
Write-Host 'progress.cmd shows more detail in your browser.'
Invoke-Tool 'Making the voices' $python -u tools\install_voices.py
Write-Host "`nDone. Start Steam, then play.cmd. The first start takes a few minutes." -ForegroundColor Green
