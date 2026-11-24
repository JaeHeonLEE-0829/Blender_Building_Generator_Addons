param([string]$Blender='D:\SteamLibrary\steamapps\common\Blender\blender.exe',[string[]]$Labels=@(),[string]$FixtureSuffix='082-final',[string]$StarterFixtureSuffix='')
$ErrorActionPreference='Stop'
$bcRoot=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$bcOut=Join-Path $bcRoot '.local/environment-v1'
$bcStamp=Get-Date -Format 'yyyyMMdd-HHmmss'
if (-not $StarterFixtureSuffix) { $StarterFixtureSuffix=$FixtureSuffix }
$bcCases=@(
    @('move-3',('starter-input-'+$StarterFixtureSuffix+'/starter-selection.blend'),'environment_async_gui.py'),
    @('brush-3',('starter-input-'+$StarterFixtureSuffix+'/starter-selection.blend'),'environment_brush_benchmark.py'),
    @('move-25',('scale-25-'+$FixtureSuffix+'.blend'),'environment_async_gui.py'),
    @('move-100',('scale-100-'+$FixtureSuffix+'.blend'),'environment_async_gui.py'),
    @('brush-25',('scale-25-'+$FixtureSuffix+'.blend'),'environment_brush_benchmark.py'),
    @('brush-100',('scale-100-'+$FixtureSuffix+'.blend'),'environment_brush_benchmark.py'),
    @('material-25',('scale-25-'+$FixtureSuffix+'.blend'),'material_benchmark.py'),
    @('material-100',('scale-100-'+$FixtureSuffix+'.blend'),'material_benchmark.py'),
    @('material-3',('starter-input-'+$StarterFixtureSuffix+'/starter-selection.blend'),'material_benchmark.py'),
    @('move-400',('scale-400-'+$FixtureSuffix+'.blend'),'environment_async_gui.py')
)
foreach ($bcCase in $bcCases) {
    if ($Labels.Count -and $bcCase[0] -notin $Labels) { continue }
    if (-not (Test-Path -LiteralPath (Join-Path $bcOut $bcCase[1]) -PathType Leaf)) {
        throw ('Missing benchmark fixture: '+$bcCase[1])
    }
}
foreach ($bcCase in $bcCases) {
    $bcLabel=$bcCase[0]
    if ($Labels.Count -and $bcLabel -notin $Labels) { continue }
    $bcLog=Join-Path $bcOut ($bcLabel+'-'+$bcStamp)
    Write-Output ('RUN '+$bcLabel)
    $bcArgs=@('--factory-startup',('"'+(Join-Path $bcOut $bcCase[1])+'"'),'--python-exit-code','1',
        '--python',('"'+(Join-Path $PSScriptRoot $bcCase[2])+'"'),'--','--output',$bcLabel)
    $bcProcess=Start-Process -FilePath $Blender -ArgumentList $bcArgs -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput ($bcLog+'.log') -RedirectStandardError ($bcLog+'.err')
    if (-not $bcProcess.WaitForExit(900000)) {
        Stop-Process -Id $bcProcess.Id
        throw ('Private benchmark timed out: '+$bcLabel)
    }
    $bcProcess.Refresh()
    Write-Output ('DONE '+$bcLabel+' exit '+$bcProcess.ExitCode+' log '+$bcLog)
    if ($bcProcess.ExitCode -ne 0) { throw ('Benchmark failed: '+$bcLabel) }
}
