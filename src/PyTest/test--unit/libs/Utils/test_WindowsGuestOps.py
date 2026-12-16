from pathlib import Path
from typing import NamedTuple
from unittest import mock

import pytest

import libs.Utils.WindowsGuestOps as MUT
from libs.Utils.CmdExec import CmdRes


class GuestOpsContext(NamedTuple):
    guestOps: MUT.WindowsGuestOps
    vm: mock.Mock


def NewGuestOps() -> GuestOpsContext:
    vm = mock.Mock(name='vm')
    vm.ssh = mock.Mock(name='ssh')
    guestOps = MUT.WindowsGuestOps(vm)
    return GuestOpsContext(guestOps, vm)


@pytest.fixture(name='guestOps')
def GuestOps() -> GuestOpsContext:
    return NewGuestOps()


def test_Init_StoresVM() -> None:
    vm = mock.Mock(name='vm')

    guestOps = MUT.WindowsGuestOps(vm)

    assert (guestOps.vm is vm)


def test_DownloadUtility_SkipsDirectoryCreationWhenAlreadyExists_AndSucceeds(
    guestOps: GuestOpsContext,
) -> None:
    dirExists = CmdRes('True\n', '', 0, True)
    downloadOk = CmdRes('', '', 0, True)
    verifyOk = CmdRes('True\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [dirExists, downloadOk, verifyOk]

    result = guestOps.guestOps.DownloadUtility(
        'https://example.com/file.zip', 'C:\\DiskSpd',
    )

    assert (result is True)
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 3)
    downloadCall = guestOps.vm.ssh.RunPowerShell.call_args_list[1].args[0]
    assert ('https://example.com/file.zip' in downloadCall)
    assert ('C:\\DiskSpd' in downloadCall)


def test_DownloadUtility_CreatesDirectoryWhenMissing_AndSucceeds(
    guestOps: GuestOpsContext,
) -> None:
    dirMissing = CmdRes('False\n', '', 0, True)
    createOk = CmdRes('', '', 0, True)
    downloadOk = CmdRes('', '', 0, True)
    verifyOk = CmdRes('True\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [
        dirMissing, createOk, downloadOk, verifyOk,
    ]

    result = guestOps.guestOps.DownloadUtility(
        'https://example.com/file.zip', 'C:\\DiskSpd',
    )

    assert (result is True)
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 4)


def test_DownloadUtility_ReturnsFalseWhenDirectoryCreationFails(
    guestOps: GuestOpsContext,
) -> None:
    dirMissing = CmdRes('False\n', '', 0, True)
    createFailed = CmdRes('', 'boom', 1, False)
    guestOps.vm.ssh.RunPowerShell.side_effect = [dirMissing, createFailed]

    result = guestOps.guestOps.DownloadUtility(
        'https://example.com/file.zip', 'C:\\DiskSpd',
    )

    assert (result is False)
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 2)


def test_DownloadUtility_ReturnsFalseWhenDownloadCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    dirExists = CmdRes('True\n', '', 0, True)
    downloadFailed = CmdRes('', 'boom', 1, False)
    guestOps.vm.ssh.RunPowerShell.side_effect = [dirExists, downloadFailed]

    result = guestOps.guestOps.DownloadUtility(
        'https://example.com/file.zip', 'C:\\DiskSpd',
    )

    assert (result is False)


def test_DownloadUtility_ReturnsFalseWhenVerificationCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    dirExists = CmdRes('True\n', '', 0, True)
    downloadOk = CmdRes('', '', 0, True)
    verifyFailed = CmdRes('', 'boom', 1, False)
    guestOps.vm.ssh.RunPowerShell.side_effect = [dirExists, downloadOk, verifyFailed]

    result = guestOps.guestOps.DownloadUtility(
        'https://example.com/file.zip', 'C:\\DiskSpd',
    )

    assert (result is False)


def test_DownloadUtility_ReturnsFalseWhenVerificationReportsFileMissing(
    guestOps: GuestOpsContext,
) -> None:
    dirExists = CmdRes('True\n', '', 0, True)
    downloadOk = CmdRes('', '', 0, True)
    verifyMissing = CmdRes('False\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [dirExists, downloadOk, verifyMissing]

    result = guestOps.guestOps.DownloadUtility(
        'https://example.com/file.zip', 'C:\\DiskSpd',
    )

    assert (result is False)


def test_DownloadUtility_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    result = guestOps.guestOps.DownloadUtility(
        'https://example.com/file.zip', 'C:\\DiskSpd',
    )

    assert (result is False)


def test_ExtractArchive_ReturnsFalseWhenArchiveMissing(
    guestOps: GuestOpsContext,
) -> None:
    missing = CmdRes('False\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.return_value = missing

    result = guestOps.guestOps.ExtractArchive('C:\\DiskSpd\\DiskSpd.zip')

    assert (result is False)
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 1)


def test_ExtractArchive_ExtractsSuccessfullyWhenArchiveExists(
    guestOps: GuestOpsContext,
) -> None:
    exists = CmdRes('True\n', '', 0, True)
    extracted = CmdRes('Extracted\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [exists, extracted]

    result = guestOps.guestOps.ExtractArchive('C:\\DiskSpd\\DiskSpd.zip')

    assert (result is True)


def test_ExtractArchive_ReturnsFalseWhenExtractionCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    exists = CmdRes('True\n', '', 0, True)
    extractFailed = CmdRes('', 'boom', 1, False)
    guestOps.vm.ssh.RunPowerShell.side_effect = [exists, extractFailed]

    result = guestOps.guestOps.ExtractArchive('C:\\DiskSpd\\DiskSpd.zip')

    assert (result is False)


def test_ExtractArchive_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    result = guestOps.guestOps.ExtractArchive('C:\\DiskSpd\\DiskSpd.zip')

    assert (result is False)


def test_VerifyFileHash_ReturnsTrueWhenHashMatches(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('ABCD1234\n', '', 0, True)

    result = guestOps.guestOps.VerifyFileHash('C:\\DiskSpd\\DiskSpd.zip', 'abcd1234')

    assert (result is True)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        '(Get-FileHash -Path "C:\\DiskSpd\\DiskSpd.zip" -Algorithm SHA256).Hash'
    )


def test_VerifyFileHash_ReturnsFalseWhenHashMismatches(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('DEADBEEF\n', '', 0, True)

    result = guestOps.guestOps.VerifyFileHash('C:\\DiskSpd\\DiskSpd.zip', 'abcd1234')

    assert (result is False)


def test_VerifyFileHash_ReturnsFalseWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    result = guestOps.guestOps.VerifyFileHash('C:\\DiskSpd\\DiskSpd.zip', 'abcd1234')

    assert (result is False)


def test_VerifyFileHash_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    result = guestOps.guestOps.VerifyFileHash('C:\\DiskSpd\\DiskSpd.zip', 'abcd1234')

    assert (result is False)


def test_RegisterAndStartTask_SendsExactCommandAndReturnsResult(
    guestOps: GuestOpsContext,
) -> None:
    taskName = 'DiskSpd'
    scriptPath = 'C:\\DiskSpd\\diskspd--stress.ps1'
    args = '-Threads 8 -DiskSpdExePath `"C:\\DiskSpd\\amd64\\diskspd.exe`"'
    expected = (
        'try { '
        '  $ErrorActionPreference = "Stop"; '
        '  $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date); '
        '  $action = New-ScheduledTaskAction -Execute "powershell.exe" '
        f'  -Argument "-NoProfile -File `"{scriptPath}`" {args}"; '
        f'  Register-ScheduledTask -TaskName "{taskName}" -Trigger $trigger -Action $action -Force | Out-Null; '
        f'  Start-ScheduledTask -TaskName "{taskName}"; '
        '  Write-Output "task-start-accepted"; '
        '  exit 0; '
        '} catch { '
        f'  [Console]::Error.WriteLine("Scheduledtask failed for {taskName}: $($_.Exception.Message)"); '
        '  exit 1;'
        '}'
    )
    expectedResult = CmdRes('task-start-accepted\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.return_value = expectedResult

    result = guestOps.guestOps.RegisterAndStartTask(taskName, scriptPath, args)

    assert (result is expectedResult)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(expected)


@pytest.mark.parametrize('cmdRes,expected', [
    (CmdRes('True\n', '', 0, True), True),
    (CmdRes('False\n', '', 0, True), False),
    (CmdRes('', 'boom', 1, False), None),
])
def test_TaskExists_ReflectsCommandOutcome(
    guestOps: GuestOpsContext,
    cmdRes: CmdRes,
    expected: bool | None,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = cmdRes

    assert (guestOps.guestOps.TaskExists('DiskSpd') is expected)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'try { '
        '  $exists = [bool](Get-ScheduledTask -ErrorAction Stop | '
        '    Where-Object { $_.TaskName -eq "DiskSpd" }); '
        '  Write-Output $exists; '
        '} catch { '
        '  Write-Error "Task lookup failed: $_"; '
        '  exit 1; '
        '}'
    )


def test_StopAndUnregisterTask_ReturnsTrueWhenTaskDoesNotExist(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskExists = mock.Mock(return_value=False)
    monkeypatch.setattr(guestOps.guestOps, 'TaskExists', taskExists)

    assert (guestOps.guestOps.StopAndUnregisterTask('DiskSpd') is True)
    taskExists.assert_called_once_with('DiskSpd')
    guestOps.vm.ssh.RunPowerShell.assert_not_called()


def test_StopAndUnregisterTask_ReturnsFalseWhenInitialLookupFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskExists = mock.Mock(return_value=None)
    monkeypatch.setattr(guestOps.guestOps, 'TaskExists', taskExists)

    assert (guestOps.guestOps.StopAndUnregisterTask('DiskSpd') is False)
    taskExists.assert_called_once_with('DiskSpd')
    guestOps.vm.ssh.RunPowerShell.assert_not_called()


def test_StopAndUnregisterTask_ReturnsFalseWhenDeleteCommandFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskExists = mock.Mock(return_value=True)
    monkeypatch.setattr(guestOps.guestOps, 'TaskExists', taskExists)
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.StopAndUnregisterTask('DiskSpd') is False)
    taskExists.assert_called_once_with('DiskSpd')
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Stop-ScheduledTask -TaskName "DiskSpd" -ErrorAction Stop; '
        'Unregister-ScheduledTask -TaskName "DiskSpd" -Confirm:$false'
    )


def test_StopAndUnregisterTask_ReturnsFalseWhenVerificationLookupFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskExists = mock.Mock(side_effect=[True, None])
    monkeypatch.setattr(guestOps.guestOps, 'TaskExists', taskExists)
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.StopAndUnregisterTask('DiskSpd') is False)
    assert (taskExists.call_count == 2)


def test_StopAndUnregisterTask_ReturnsFalseWhenTaskStillExistsAfterDeletion(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskExists = mock.Mock(side_effect=[True, True])
    monkeypatch.setattr(guestOps.guestOps, 'TaskExists', taskExists)
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.StopAndUnregisterTask('DiskSpd') is False)
    assert (taskExists.call_count == 2)


def test_StopAndUnregisterTask_ReturnsTrueWhenSuccessfullyDeleted(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskExists = mock.Mock(side_effect=[True, False])
    monkeypatch.setattr(guestOps.guestOps, 'TaskExists', taskExists)
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.StopAndUnregisterTask('DiskSpd') is True)
    assert (taskExists.call_count == 2)


def test_GetTaskLastResult_ReturnsExitCodeOnSuccess(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('0\n', '', 0, True)

    result = guestOps.guestOps.GetTaskLastResult('DiskSpd')

    assert (result == 0)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        '(Get-ScheduledTaskInfo -TaskName "DiskSpd" '
        '-ErrorAction Stop).LastTaskResult'
    )


def test_GetTaskLastResult_ReturnsNonZeroExitCode(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('267011\n', '', 0, True)

    assert (guestOps.guestOps.GetTaskLastResult('DiskSpd') == 267011)


def test_GetTaskLastResult_ReturnsNoneWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.GetTaskLastResult('DiskSpd') is None)


def test_GetTaskLastResult_ReturnsNoneWhenOutputBlank(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.GetTaskLastResult('DiskSpd') is None)


def test_GetTaskLastResult_ReturnsNoneOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.GetTaskLastResult('DiskSpd') is None)


def test_IsProcRunning_ReturnsTrueWhenProcessFoundUsingStem(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('1234\n', '', 0, True)

    assert (guestOps.guestOps.IsProcRunning('diskspd.exe') is True)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Get-Process -Name diskspd -ErrorAction SilentlyContinue | Select-Object -First 1',
    )


def test_IsProcRunning_ReturnsFalseWhenProcessNotFound(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.IsProcRunning('diskspd.exe') is False)


def test_IsProcRunning_ReturnsFalseWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.IsProcRunning('diskspd.exe') is False)


def test_IsProcRunning_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.IsProcRunning('diskspd.exe') is False)


def test_FindProcessIdsByCommandLine_ReturnsMatchingPids(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('1234\n5678\n', '', 0, True)

    result = guestOps.guestOps.FindProcessIdsByCommandLine('diskspd.exe', 'aabbccdd')

    assert (result == ['1234', '5678'])
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Get-CimInstance Win32_Process -Filter "Name = \'diskspd.exe\'" | '
        'Where-Object { $_.CommandLine -like "*aabbccdd*" } | '
        'Select-Object -ExpandProperty ProcessId',
    )


def test_FindProcessIdsByCommandLine_ReturnsEmptyListWhenNoMatch(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (
        guestOps.guestOps.FindProcessIdsByCommandLine('diskspd.exe', 'aabbccdd') == []
    )


def test_FindProcessIdsByCommandLine_ReturnsNoneWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (
        guestOps.guestOps.FindProcessIdsByCommandLine('diskspd.exe', 'aabbccdd') is None
    )


def test_FindProcessIdsByCommandLine_ReturnsNoneOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (
        guestOps.guestOps.FindProcessIdsByCommandLine('diskspd.exe', 'aabbccdd') is None
    )


def test_StopProcessById_ReturnsTrueOnSuccess(guestOps: GuestOpsContext) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.StopProcessById('1234') is True)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Stop-Process -Id 1234 -Force -ErrorAction Stop',
    )


def test_StopProcessById_ReturnsFalseWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.StopProcessById('1234') is False)


def test_StopProcessById_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.StopProcessById('1234') is False)


def test_StopProcessByCommandLine_ReturnsFalseWhenLookupFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'FindProcessIdsByCommandLine', mock.Mock(return_value=None),
    )

    assert (
        guestOps.guestOps.StopProcessByCommandLine('diskspd.exe', 'aabbccdd') is False
    )


def test_StopProcessByCommandLine_ReturnsTrueWhenNoMatchFound(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'FindProcessIdsByCommandLine', mock.Mock(return_value=[]),
    )
    stopProcessById = mock.Mock()
    monkeypatch.setattr(guestOps.guestOps, 'StopProcessById', stopProcessById)

    assert (
        guestOps.guestOps.StopProcessByCommandLine('diskspd.exe', 'aabbccdd') is True
    )
    stopProcessById.assert_not_called()


def test_StopProcessByCommandLine_StopsEachMatchingPid(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'FindProcessIdsByCommandLine',
        mock.Mock(return_value=['1234', '5678']),
    )
    stopProcessById = mock.Mock(return_value=True)
    monkeypatch.setattr(guestOps.guestOps, 'StopProcessById', stopProcessById)

    assert (
        guestOps.guestOps.StopProcessByCommandLine('diskspd.exe', 'aabbccdd') is True
    )
    assert (stopProcessById.call_args_list == [mock.call('1234'), mock.call('5678')])


def test_StopProcessByCommandLine_ReturnsFalseWhenAnyStopFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'FindProcessIdsByCommandLine',
        mock.Mock(return_value=['1234', '5678']),
    )
    monkeypatch.setattr(
        guestOps.guestOps, 'StopProcessById', mock.Mock(side_effect=[True, False]),
    )

    assert (
        guestOps.guestOps.StopProcessByCommandLine('diskspd.exe', 'aabbccdd') is False
    )


def test_ResolvePath_ReturnsExpandedPath(guestOps: GuestOpsContext) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('C:\\DiskSpd\n', '', 0, True)

    assert (guestOps.guestOps.ResolvePath('$env:HOMEDRIVE\\DiskSpd') == 'C:\\DiskSpd')


def test_ResolvePath_ReturnsNoneWhenCommandFails(guestOps: GuestOpsContext) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.ResolvePath('$env:HOMEDRIVE\\DiskSpd') is None)


def test_ResolvePath_ReturnsNoneWhenStdoutEmpty(guestOps: GuestOpsContext) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.ResolvePath('$env:HOMEDRIVE\\DiskSpd') is None)


def test_EnsurePath_ReturnsNoneWhenResolveFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(guestOps.guestOps, 'ResolvePath', mock.Mock(return_value=None))

    assert (guestOps.guestOps.EnsurePath('$env:HOMEDRIVE\\DiskSpd') is None)
    guestOps.vm.ssh.RunPowerShell.assert_not_called()


def test_EnsurePath_ReturnsExistingPathForFolder_WithoutCreating(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'ResolvePath', mock.Mock(return_value='C:\\DiskSpd'),
    )
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('True\n', '', 0, True)

    result = guestOps.guestOps.EnsurePath('$env:HOMEDRIVE\\DiskSpd', isFile=False)

    assert (result == 'C:\\DiskSpd')
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Test-Path -Path "C:\\DiskSpd" -PathType Container',
    )


def test_EnsurePath_CreatesFolderWhenMissing_AndReturnsPath(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'ResolvePath', mock.Mock(return_value='C:\\DiskSpd'),
    )
    missing = CmdRes('False\n', '', 0, True)
    created = CmdRes('Created\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [missing, created]

    result = guestOps.guestOps.EnsurePath('$env:HOMEDRIVE\\DiskSpd', isFile=False)

    assert (result == 'C:\\DiskSpd')
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 2)


def test_EnsurePath_ReturnsNoneWhenFolderCreationCommandFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'ResolvePath', mock.Mock(return_value='C:\\DiskSpd'),
    )
    missing = CmdRes('False\n', '', 0, True)
    createFailed = CmdRes('', 'boom', 1, False)
    guestOps.vm.ssh.RunPowerShell.side_effect = [missing, createFailed]

    assert (guestOps.guestOps.EnsurePath('$env:HOMEDRIVE\\DiskSpd', isFile=False) is None)


def test_EnsurePath_ReturnsNoneWhenCreationOutputMissingCreatedMarker(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'ResolvePath', mock.Mock(return_value='C:\\DiskSpd'),
    )
    missing = CmdRes('False\n', '', 0, True)
    noMarker = CmdRes('something-else\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [missing, noMarker]

    assert (guestOps.guestOps.EnsurePath('$env:HOMEDRIVE\\DiskSpd', isFile=False) is None)


def test_EnsurePath_ReturnsExistingParentForFile_WithoutCreating(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'ResolvePath',
        mock.Mock(return_value='C:\\DiskSpd\\diskspd--stress.ps1'),
    )
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('True\n', '', 0, True)

    result = guestOps.guestOps.EnsurePath(
        '$env:HOMEDRIVE\\diskspd--stress.ps1', isFile=True,
    )

    assert (result == 'C:\\DiskSpd\\diskspd--stress.ps1')
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Test-Path -Path "C:\\DiskSpd" -PathType Container',
    )


def test_EnsurePath_CreatesParentDirectoryForFile_WhenMissing(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'ResolvePath',
        mock.Mock(return_value='C:\\DiskSpd\\diskspd--stress.ps1'),
    )
    missing = CmdRes('False\n', '', 0, True)
    created = CmdRes('Created\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [missing, created]

    result = guestOps.guestOps.EnsurePath(
        '$env:HOMEDRIVE\\diskspd--stress.ps1', isFile=True,
    )

    assert (result == 'C:\\DiskSpd\\diskspd--stress.ps1')
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 2)


def test_EnsurePath_ReturnsNoneOnUnexpectedException(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        guestOps.guestOps, 'ResolvePath', mock.Mock(return_value='C:\\DiskSpd'),
    )
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.EnsurePath('$env:HOMEDRIVE\\DiskSpd') is None)


def test_SendFile_ReturnsFalseWhenSourceFileMissing(
    guestOps: GuestOpsContext,
    tmp_path: Path,
) -> None:
    missingFile = tmp_path / 'absent.ps1'

    result = guestOps.guestOps.SendFile(missingFile, 'C:\\DiskSpd\\absent.ps1')

    assert (result is False)
    guestOps.vm.ssh.RunPowerShell.assert_not_called()


def test_SendFile_ReturnsFalseWhenEnsurePathFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    ensurePath = mock.Mock(return_value=None)
    monkeypatch.setattr(guestOps.guestOps, 'EnsurePath', ensurePath)

    result = guestOps.guestOps.SendFile(sourceFile, 'C:\\DiskSpd\\script.ps1')

    assert (result is False)
    ensurePath.assert_called_once_with(destPath='C:\\DiskSpd\\script.ps1', isFile=True)
    guestOps.vm.ssh.Send.assert_not_called()


def test_SendFile_ReturnsFalseWhenSendFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    monkeypatch.setattr(
        guestOps.guestOps, 'EnsurePath',
        mock.Mock(return_value='C:\\DiskSpd\\script.ps1'),
    )
    guestOps.vm.ssh.Send.return_value = CmdRes('', 'boom', 1, False)

    result = guestOps.guestOps.SendFile(sourceFile, 'C:\\DiskSpd\\script.ps1')

    assert (result is False)
    guestOps.vm.ssh.RunPowerShell.assert_not_called()


def test_SendFile_ReturnsTrueWithoutVerificationWhenVerifyFalse(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    monkeypatch.setattr(
        guestOps.guestOps, 'EnsurePath',
        mock.Mock(return_value='C:\\DiskSpd\\script.ps1'),
    )
    guestOps.vm.ssh.Send.return_value = CmdRes('', '', 0, True)

    result = guestOps.guestOps.SendFile(
        sourceFile, 'C:\\DiskSpd\\script.ps1', verify=False,
    )

    assert (result is True)
    guestOps.vm.ssh.RunPowerShell.assert_not_called()


def test_SendFile_ReturnsFalseWhenVerifyTestPathFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    monkeypatch.setattr(
        guestOps.guestOps, 'EnsurePath',
        mock.Mock(return_value='C:\\DiskSpd\\script.ps1'),
    )
    guestOps.vm.ssh.Send.return_value = CmdRes('', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('False\n', '', 0, True)

    result = guestOps.guestOps.SendFile(sourceFile, 'C:\\DiskSpd\\script.ps1')

    assert (result is False)
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 1)


def test_SendFile_ReturnsFalseWhenSizeCommandFails(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    monkeypatch.setattr(
        guestOps.guestOps, 'EnsurePath',
        mock.Mock(return_value='C:\\DiskSpd\\script.ps1'),
    )
    guestOps.vm.ssh.Send.return_value = CmdRes('', '', 0, True)
    pathOk = CmdRes('True\n', '', 0, True)
    sizeFailed = CmdRes('', 'boom', 1, False)
    guestOps.vm.ssh.RunPowerShell.side_effect = [pathOk, sizeFailed]

    result = guestOps.guestOps.SendFile(sourceFile, 'C:\\DiskSpd\\script.ps1')

    assert (result is False)


def test_SendFile_ReturnsFalseWhenSizeMismatch(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    monkeypatch.setattr(
        guestOps.guestOps, 'EnsurePath',
        mock.Mock(return_value='C:\\DiskSpd\\script.ps1'),
    )
    guestOps.vm.ssh.Send.return_value = CmdRes('', '', 0, True)
    pathOk = CmdRes('True\n', '', 0, True)
    wrongSize = CmdRes(f'{sourceFile.stat().st_size + 1}\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [pathOk, wrongSize]

    result = guestOps.guestOps.SendFile(sourceFile, 'C:\\DiskSpd\\script.ps1')

    assert (result is False)


def test_SendFile_ReturnsTrueWhenVerifiedSuccessfully(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    ensurePath = mock.Mock(return_value='C:\\DiskSpd\\script.ps1')
    monkeypatch.setattr(guestOps.guestOps, 'EnsurePath', ensurePath)
    guestOps.vm.ssh.Send.return_value = CmdRes('', '', 0, True)
    pathOk = CmdRes('True\n', '', 0, True)
    matchingSize = CmdRes(f'{sourceFile.stat().st_size}\n', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [pathOk, matchingSize]

    result = guestOps.guestOps.SendFile(sourceFile, 'C:\\DiskSpd\\script.ps1')

    assert (result is True)
    ensurePath.assert_called_once_with(destPath='C:\\DiskSpd\\script.ps1', isFile=True)
    guestOps.vm.ssh.Send.assert_called_once_with(
        sourceFile.resolve(), 'C:\\DiskSpd\\script.ps1',
    )


def test_SendFile_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sourceFile = tmp_path / 'script.ps1'
    sourceFile.write_text('test-content')
    monkeypatch.setattr(
        guestOps.guestOps, 'EnsurePath', mock.Mock(side_effect=RuntimeError('boom')),
    )

    result = guestOps.guestOps.SendFile(sourceFile, 'C:\\DiskSpd\\script.ps1')

    assert (result is False)


def test_RemoveDirectory_ReturnsTrueWhenDirectoryDoesNotExist(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('False\n', '', 0, True)

    assert (guestOps.guestOps.RemoveDirectory('C:\\DiskSpd') is True)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Test-Path -Path "C:\\DiskSpd" -PathType Container',
    )


def test_RemoveDirectory_ReturnsTrueWhenRemovedSuccessfully(
    guestOps: GuestOpsContext,
) -> None:
    exists = CmdRes('True\n', '', 0, True)
    removed = CmdRes('', '', 0, True)
    guestOps.vm.ssh.RunPowerShell.side_effect = [exists, removed]

    assert (guestOps.guestOps.RemoveDirectory('C:\\DiskSpd') is True)
    assert (guestOps.vm.ssh.RunPowerShell.call_count == 2)


def test_RemoveDirectory_ReturnsFalseWhenRemovalCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    exists = CmdRes('True\n', '', 0, True)
    removeFailed = CmdRes('', 'boom', 1, False)
    guestOps.vm.ssh.RunPowerShell.side_effect = [exists, removeFailed]

    assert (guestOps.guestOps.RemoveDirectory('C:\\DiskSpd') is False)


def test_RemoveDirectory_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.RemoveDirectory('C:\\DiskSpd') is False)


def test_Reboot_ReturnsTrueOnSuccess(guestOps: GuestOpsContext) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.Reboot() is True)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'Restart-Computer -Force -Confirm:$false',
    )


def test_Reboot_ReturnsFalseWhenCommandFails(guestOps: GuestOpsContext) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.Reboot() is False)


def test_Reboot_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.Reboot() is False)


def test_GetBootTime_ReturnsTimestampOnSuccess(guestOps: GuestOpsContext) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes(
        '2026-12-11T08:00:00.0000000+00:00\n', '', 0, True,
    )

    result = guestOps.guestOps.GetBootTime()

    assert (result == '2026-12-11T08:00:00.0000000+00:00')
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString('o')"
    )


def test_GetBootTime_ReturnsNoneWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.GetBootTime() is None)


def test_GetBootTime_ReturnsNoneWhenOutputBlank(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', '', 0, True)

    assert (guestOps.guestOps.GetBootTime() is None)


def test_GetBootTime_ReturnsNoneOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.GetBootTime() is None)


def test_HadBugcheck_ReturnsTrueWhenBugcheckEventFound(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('True\n', '', 0, True)

    assert (guestOps.guestOps.HadBugcheck('2026-01-01T00:00:00') is True)


def test_HadBugcheck_ReturnsFalseWhenNoEventsFound(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('False\n', '', 0, True)

    assert (guestOps.guestOps.HadBugcheck('2026-01-01T00:00:00') is False)


def test_HadBugcheck_ReturnsNoneWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.HadBugcheck('2026-01-01T00:00:00') is None)


def test_HadBugcheck_ReturnsNoneWhenOutputUnrecognized(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('garbage\n', '', 0, True)

    assert (guestOps.guestOps.HadBugcheck('2026-01-01T00:00:00') is None)


def test_HadBugcheck_ReturnsNoneOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.HadBugcheck('2026-01-01T00:00:00') is None)


def test_EnableVerifier_ReturnsTrueWhenExitCode2AndVerifierConfirmed(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    guestOps.vm.ssh.RunShell.return_value = CmdRes('', '', 2, False)
    monkeypatch.setattr(
        guestOps.guestOps, 'IsVerifierEnabled', mock.Mock(return_value=True),
    )

    assert (guestOps.guestOps.EnableVerifier() is True)
    guestOps.vm.ssh.RunShell.assert_called_once_with('verifier /standard /all')


def test_EnableVerifier_ReturnsFalseWhenExitCode2ButVerifierNotConfirmed(
    guestOps: GuestOpsContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    guestOps.vm.ssh.RunShell.return_value = CmdRes('', '', 2, False)
    monkeypatch.setattr(
        guestOps.guestOps, 'IsVerifierEnabled', mock.Mock(return_value=False),
    )

    assert (guestOps.guestOps.EnableVerifier() is False)


def test_EnableVerifier_ReturnsFalseWhenExitCodeIsNot2(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.EnableVerifier() is False)


def test_EnableVerifier_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.EnableVerifier() is False)


def test_IsVerifierEnabled_ReturnsTrueWhenFlagsMatch(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('True\n', '', 0, True)

    assert (guestOps.guestOps.IsVerifierEnabled() is True)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'verifier /query | Select-String -Pattern "Flags:\\s*0x001209bb" -Quiet',
    )


def test_IsVerifierEnabled_UsesQuerySettingsWhenSettingsStaged(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('True\n', '', 0, True)

    assert (guestOps.guestOps.IsVerifierEnabled(settingsStaged=True) is True)
    guestOps.vm.ssh.RunPowerShell.assert_called_once_with(
        'verifier /querysettings | Select-String -Pattern "Flags:\\s*0x001209bb" -Quiet',
    )


def test_IsVerifierEnabled_ReturnsFalseWhenFlagsDoNotMatch(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('False\n', '', 0, True)

    assert (guestOps.guestOps.IsVerifierEnabled() is False)


def test_IsVerifierEnabled_ReturnsFalseWhenCommandFails(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.return_value = CmdRes('', 'boom', 1, False)

    assert (guestOps.guestOps.IsVerifierEnabled() is False)


def test_IsVerifierEnabled_ReturnsFalseOnUnexpectedException(
    guestOps: GuestOpsContext,
) -> None:
    guestOps.vm.ssh.RunPowerShell.side_effect = RuntimeError('boom')

    assert (guestOps.guestOps.IsVerifierEnabled() is False)
