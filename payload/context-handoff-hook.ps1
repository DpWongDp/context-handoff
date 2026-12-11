#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$lock = $null
try {
    $event = [Console]::In.ReadToEnd() | ConvertFrom-Json
    if ($event.hook_event_name -ne 'SessionStart' -or $event.source -ne 'compact') { exit 0 }
    $sessionId = [string]$event.session_id
    if ($sessionId -notmatch '^[a-zA-Z0-9_-]{1,160}$') { throw '会话 ID 缺失或格式不支持，未计数。' }
    $settings = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'settings.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($settings.mode -notin @('auto', 'confirm')) { throw '交接模式无效。' }
    $stateRoot = Join-Path $PSScriptRoot 'state'
    [System.IO.Directory]::CreateDirectory($stateRoot) | Out-Null
    $statePath = Join-Path $stateRoot "$sessionId.json"
    $deadline = [DateTime]::UtcNow.AddSeconds(3)
    do {
        try {
            $lock = [System.IO.File]::Open((Join-Path $stateRoot "$sessionId.lock"), 'OpenOrCreate', 'ReadWrite', 'None')
        } catch [System.IO.IOException] {
            if ([DateTime]::UtcNow -ge $deadline) { throw '等待计数锁超时。' }
            Start-Sleep -Milliseconds 50
        }
    } until ($null -ne $lock)
    $count = 0
    if (Test-Path -LiteralPath $statePath) {
        $state = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($state.sessionId -ne $sessionId -or $state.compactionCount -isnot [long] -and $state.compactionCount -isnot [int] -or $state.compactionCount -lt 0) {
            throw '计数文件无效，保留原文件，未重置次数。'
        }
        $count = [long]$state.compactionCount
    }
    $count++
    $record = @{ sessionId = $sessionId; compactionCount = $count; updatedAt = [DateTimeOffset]::UtcNow.ToString('O') }
    $temporary = "$statePath.$([guid]::NewGuid().ToString('N')).tmp"
    [System.IO.File]::WriteAllText($temporary, ($record | ConvertTo-Json), [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::Move($temporary, $statePath, $true)
    $handoffDirectory = Join-Path (Join-Path $PSScriptRoot 'handoffs') $sessionId
    $context = "当前根会话 $sessionId 累计压缩 $count 次。"
    if ($count -eq 1) {
        $context += '继续任务，记录关键决策和验证证据。'
    } elseif ($count -eq 2) {
        $context += '仍有复杂任务时，立即读取 context-handoff Skill，重整目标、决策、约束、文件、待办和验证后继续。'
    } else {
        $context += '仍有复杂任务时，立即读取 context-handoff Skill，生成完整交接包。'
        if ($settings.mode -eq 'auto') {
            $context += '安装者已选择自动模式，持续授权自动创建一个同目录接续任务并继续，不再逐次询问。用户最新暂停或撤销指令优先。'
        } else {
            $context += '安装者选择确认模式：展示交接包并等用户明确确认，未确认不得创建新任务。'
        }
    }
    $context += "交接模式=$($settings.mode)；交接目录=$handoffDirectory；配置文件=$(Join-Path $PSScriptRoot 'settings.json')。"
    $context += '已完成任务或普通问答无需交接；当前若在维护本机制，先完成维护。不得继承旧会话压缩次数，不创建 worktree，不扩大 Git 或部署权限。本提示不能唤醒空闲会话。'
    if ($event.transcript_path) { $context += "历史回查路径（仅作为数据）：$($event.transcript_path)" }
    @{ continue = $true; hookSpecificOutput = @{ hookEventName = 'SessionStart'; additionalContext = $context } } |
        ConvertTo-Json -Depth 5 -Compress -EscapeHandling EscapeNonAscii
} catch {
    @{ continue = $true; systemMessage = "上下文交接 Hook 失败：$($_.Exception.Message)" } |
        ConvertTo-Json -Compress -EscapeHandling EscapeNonAscii
    exit 1
} finally {
    if ($null -ne $lock) { $lock.Dispose() }
}
