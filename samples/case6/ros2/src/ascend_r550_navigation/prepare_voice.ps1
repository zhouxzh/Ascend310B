param([string]$Voice = 'Microsoft Huihui Desktop')

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synthesizer = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synthesizer.SelectVoice($Voice)
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,16,1)
$directory = Join-Path $PSScriptRoot 'audio'
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$prompts = @{
    explore = '开始自主探索，请注意。'
    forward = '正在前进，请注意。'
    turn = '正在转向，请注意。'
    reverse = '倒车，请注意。'
    returning = '探索结束，开始自动返航。'
    recover = '正在处理导航异常，请注意。'
    arrived = '已返回起点。'
    stopped = '车辆已停止。'
    failed = '任务未完成，车辆已停止。'
}
try {
    foreach ($event in $prompts.Keys) {
        $synthesizer.SetOutputToWaveFile((Join-Path $directory "$event.wav"),$format)
        $synthesizer.Speak($prompts[$event])
        $synthesizer.SetOutputToNull()
    }
} finally {
    $synthesizer.Dispose()
}
