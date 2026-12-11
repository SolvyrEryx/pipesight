$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$directory = (New-Item -ItemType Directory -Force (Join-Path $root 'demo-assets')).FullName
$source = Join-Path $directory 'marblehead-cctv.mp4'
$edited = Join-Path $directory 'visibility-edited-demo.mp4'
if (!(Test-Path -LiteralPath $source)) {
    $partial = "$source.part"
    Invoke-WebRequest 'https://resump.org/wp-content/uploads/2021/01/CCTV.mp4' -OutFile $partial
    Move-Item -LiteralPath $partial -Destination $source
}
ffmpeg -nostdin -y -v error -i $source -vf "eq=brightness=-0.75:enable='gte(t,2)*lt(t,5)',gblur=sigma=14:enable='gte(t,6)*lt(t,9)'" -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart $edited
if ($LASTEXITCODE) { throw 'FFmpeg could not prepare the visibility fixture.' }
$lines = @('timestamp_sec,distance_m') + (0..12 | ForEach-Object { "$_,$(12 + 2 * $_)" })
Set-Content -Encoding ascii -LiteralPath (Join-Path $directory 'simulated-camera-distance.csv') -Value $lines
Write-Output "Demo fixtures are in $directory. Mark the distance log as simulated when importing it."
