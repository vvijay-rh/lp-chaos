'''
Windows guest operations over SSH/PowerShell: file transfer, downloads and
archive extraction, scheduled task management, and process monitoring.
'''
import logging
from pathlib import Path
from pathlib import PureWindowsPath

from libs.OpenShift.LP.Virt.VM.VM import VM
from libs.Utils.CmdExec import CmdRes

logs = logging.getLogger(__name__)

class WindowsGuestOps:
    '''
    Windows guest operations over a VM's SSH/PowerShell session: file
    transfer, downloads/archives, path handling, scheduled tasks, and
    process monitoring.
    '''
    
    def __init__(self, vm: VM) -> None:
        '''
        :param vm: VM object for SSH command execution.
        '''
        self.vm = vm

    def DownloadUtility(self, url: str, destDir: str) -> bool:
        '''
        Download the utility.
        :return: True downloaded is successfull; False otherwise.
        '''    
        try:
            logs.info('Checking if directory already exists...')
            result = self.vm.ssh.RunPowerShell(
                f'Test-Path -Path "{destDir}" -PathType Container'
            )
            if result.success and result.stdout.strip().lower() != 'true':
                logs.info(f'Directory not found, creating: {destDir}')
                result = self.vm.ssh.RunPowerShell(
                        f'New-Item -Path "{destDir}" -ItemType Directory -Force'
                    )
                if not result.success:
                    logs.error(f'Failed to create directory: {result.stderr}')
                    return False
            result = self.vm.ssh.RunPowerShell(
                f'$destDir = "{destDir}"; '
                f'$url = "{url}"; '
                '$filename = Split-Path -Leaf $url; '
                '$outFile = Join-Path $destDir $filename; '
                'try { '
                '  Invoke-WebRequest '
                '  -Uri $url '
                '  -OutFile $outFile -TimeoutSec 300 -ErrorAction Stop; '
                '} catch { '
                '  Write-Error "Download failed: $_"; '
                '  exit 1; '
                '}'
            )
            if not result.success :
                logs.error(f'Download failed: {result.stderr}')
                return False
            result = self.vm.ssh.RunPowerShell(
                f'$filename = Split-Path -Leaf "{url}"; '
                f'$filePath = Join-Path "{destDir}" $filename; '
                'Test-Path -Path $filePath -PathType Leaf'
            )
            if not result.success or result.stdout.strip().lower() != 'true':
                logs.error(f'Download verification failed: file not found in {destDir}')
                return False
        except Exception as error:
                logs.error(f'Unexpected error downloading DiskSpd: {error}')
                return False
        logs.info(f'Successfully downloaded to {destDir}')
        return True
    
    def ExtractArchive(self, archivePath: str) -> bool:
        '''
        Extract ZIP archive to its parent directory.

        :param archivePath: Path to ZIP archive.
        :return:            True if extraction successful; False otherwise.
        '''
        try:
            logs.info(f'Checking if {archivePath} exists...')
            result = self.vm.ssh.RunPowerShell(
                    f'Test-Path -Path "{archivePath}" -PathType Leaf'
            )
            if result.success and result.stdout.strip().lower() != 'true':
                logs.error(f'File not found, failed to extract {archivePath}: {result.stderr}')
                return False
            logs.info('Extracting {archivePath}...')
            result = self.vm.ssh.RunPowerShell(
                f'try {{ '
                f'  $extractPath = Split-Path "{archivePath}"; '
                f'  Expand-Archive -Path "{archivePath}" -DestinationPath $extractPath -Force -ErrorAction Stop; '
                f'  Write-Output "Extracted"; '
                f'}} catch {{ '
                f'  Write-Error "Extraction failed: $_"; '
                f'  exit 1; '
                f'}}'
            )
            if not result.success:
                logs.error(f'Failed to extract {archivePath}: {result.stderr}')
                return False
            logs.info('Archive extracted successfully')
            return True
        except Exception as error:
            logs.error(f'Unexpected error during extraction: {error}')
            return False

    def VerifyFileHash(self, filePath: str, expectedSHA256: str) -> bool:
        '''
        Verify a guest file's SHA-256 hash against a trusted expected value.

        :param filePath:        Path to the file on the guest.
        :param expectedSHA256:  Expected SHA-256 hash (case-insensitive hex).
        :return:
            True if the file's hash matches `expectedSHA256`; False
            otherwise, or if the hash could not be computed.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                f'(Get-FileHash -Path "{filePath}" -Algorithm SHA256).Hash'
            )
            if not result.success:
                logs.error(f'Failed to hash {filePath}: {result.stderr}')
                return False
            actual = result.stdout.strip().lower()
            expected = expectedSHA256.strip().lower()
            if actual != expected:
                logs.error(
                    f'Hash mismatch for {filePath}: expected {expected}, '
                    f'got {actual}'
                )
                return False
            return True
        except Exception as error:
            logs.error(f'Unexpected error hashing {filePath}: {error}')
            return False

    def RegisterAndStartTask(self, taskName: str, scriptPath: str, args: str) -> CmdRes:
        '''
        Create and immediately start a scheduled task.

        :param taskName:    Name for the scheduled task.
        :param args:        PowerShell arguments.
        :return:            CmdRes from task creation.
        '''
        logs.info(f'Creating scheduled task: {taskName}, args: {args}')
        result = self.vm.ssh.RunPowerShell(
                f'try {{ '
                f'  $ErrorActionPreference = "Stop"; '
                f'  $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date); '
                f'  $action = New-ScheduledTaskAction -Execute "powershell.exe" '
                f'  -Argument "-NoProfile -File `"{scriptPath}`" {args}"; '
                f'  Register-ScheduledTask -TaskName "{taskName}" -Trigger $trigger -Action $action -Force | Out-Null; '
                f'  Start-ScheduledTask -TaskName "{taskName}"; '
                f'  Write-Output "task-start-accepted"; '
                f'  exit 0; '
                f'}} catch {{ '
                f'  [Console]::Error.WriteLine("Scheduledtask failed for {taskName}: $($_.Exception.Message)"); '
                f'  exit 1;'
                f'}}'
            )
        return result
   
    def TaskExists(self, taskName: str) -> bool | None:
        '''
        Check if scheduled task exists.

        Lists all tasks and filters client-side, rather than filtering via
        `-TaskName` (which raises a non-terminating "not found" error that
        `-ErrorAction` would otherwise conflate with a real scheduler
        failure). "Not found" is a normal, successful outcome of this
        query (explicit `True`/`False` output); only a genuine lookup
        failure (e.g. the Task Scheduler service unreachable) is an error.

        :param taskName:    Task name to check.
        :return:
            True if the task exists; False if confirmed absent; None if
            the lookup itself failed and existence could not be determined.
        '''
        result = self.vm.ssh.RunPowerShell(
            f'try {{ '
            f'  $exists = [bool](Get-ScheduledTask -ErrorAction Stop | '
            f'    Where-Object {{ $_.TaskName -eq "{taskName}" }}); '
            f'  Write-Output $exists; '
            f'}} catch {{ '
            f'  Write-Error "Task lookup failed: $_"; '
            f'  exit 1; '
            f'}}'
        )
        if not result.success:
            return None
        return (result.stdout.strip().lower() == 'true')

    def StopAndUnregisterTask(self, taskName: str) -> bool:
        '''
        Delete scheduled task if it exists.

        A failed existence lookup (SSH/PowerShell error) is never treated
        as "task absent": that would report success without ever stopping
        or unregistering a task that may still be running.

        :param taskName:    Task name to delete.
        :return:
            True if deletion succeeded or the task was confirmed absent;
            False on error, including when existence could not be
            determined either before or after deletion.
        '''
        exists = self.TaskExists(taskName)
        if exists is None:
            logs.error(f'Unable to determine whether task exists: {taskName}')
            return False
        if not exists:
            logs.info(f'Task does not exist: {taskName}')
            return True
        logs.info(f'Stop and Unregister task: {taskName}')
        result = self.vm.ssh.RunPowerShell(
            f'Stop-ScheduledTask -TaskName "{taskName}" -ErrorAction Stop; '
            f'Unregister-ScheduledTask -TaskName "{taskName}" -Confirm:$false'
        )
        if not result.success:
            logs.error(f'Failed to unregister task {taskName}: {result.stderr}')
            return False
        exists = self.TaskExists(taskName)
        if exists is None:
            logs.error(f'Unable to verify task was removed: {taskName}')
            return False
        if exists:
            logs.error(f'Task:{taskName} still exists after unregistering')
            return False
        logs.info(f'Task stopped and unregistered successfully {taskName}')
        return True

    def GetTaskLastResult(self, taskName: str) -> int | None:
        '''
        Get a scheduled task's last recorded exit code.

        A short-lived task action can finish between polls for a live
        process; this reports its recorded outcome instead, so a
        fast-completing run isn't mistaken for one that never started.

        :param taskName:    Task name to check.
        :return:
            The task action's last exit code (`0` indicates success), or
            `None` if the task has never run, doesn't exist, or the lookup
            failed.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                f'(Get-ScheduledTaskInfo -TaskName "{taskName}" '
                f'-ErrorAction Stop).LastTaskResult'
            )
            if not result.success:
                return None
            output = result.stdout.strip()
            if not output:
                return None
            return int(output)
        except Exception as error:
            logs.error(f'Failed to get last task result for {taskName}: {error}')
            return None

    def IsProcRunning(self, procName: str) -> bool:
        '''
        Check if process is currently running.

        :param procName:    Process name.
        :return:            True if running; False otherwise.
        '''
        try:
            name = Path(procName).stem
            result = self.vm.ssh.RunPowerShell(
                f'Get-Process -Name {name} -ErrorAction SilentlyContinue | Select-Object -First 1'
            )
            return result.success and bool(result.stdout.strip())
        except Exception as error:
            logs.error(f'Failed to check process status {procName}: {error}')
            return False

    def FindProcessIdsByCommandLine(
        self, procName: str, commandLineContains: str,
    ) -> list[str] | None:
        '''
        Find process IDs for a named process whose command line contains a
        given marker.

        :param procName:             Process name to match (e.g. 'diskspd.exe').
        :param commandLineContains:  Substring that must appear in the
                                     process's command line.
        :return:
            List of matching process IDs (empty if none found); `None` if
            the lookup command itself failed.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                f'Get-CimInstance Win32_Process -Filter "Name = \'{procName}\'" | '
                f'Where-Object {{ $_.CommandLine -like "*{commandLineContains}*" }} | '
                f'Select-Object -ExpandProperty ProcessId'
            )
            if not result.success:
                logs.error(
                    f'Failed to look up {procName} matching {commandLineContains!r}: '
                    f'{result.stderr}'
                )
                return None
            return [line.strip() for line in result.stdout.splitlines() if line.strip()]
        except Exception as error:
            logs.error(f'Unexpected error finding {procName}: {error}')
            return None

    def StopProcessById(self, pid: str) -> bool:
        '''
        Forcibly stop a single process by ID.

        :param pid:     Process ID to stop.
        :return:        True if stopped, or already gone; False on error.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                f'Stop-Process -Id {pid} -Force -ErrorAction Stop'
            )
            if not result.success:
                logs.error(f'Failed to stop process {pid}: {result.stderr}')
                return False
            logs.info(f'Process {pid} stopped')
            return True
        except Exception as error:
            logs.error(f'Unexpected error stopping process {pid}: {error}')
            return False

    def StopProcessByCommandLine(self, procName: str, commandLineContains: str) -> bool:
        '''
        Stop only the process whose command line contains a given marker,
        leaving other same-named processes alone.

        :param procName:             Process name to match (e.g. 'diskspd.exe').
        :param commandLineContains:  Substring that must appear in the
                                     process's command line to identify it
                                     as the targeted instance.
        :return:
            True if all matching processes were stopped, or none was found
            (nothing to stop counts as success); False on error.
        '''
        pids = self.FindProcessIdsByCommandLine(procName, commandLineContains)
        if pids is None:
            return False
        if not pids:
            logs.info(f'No {procName} process matching {commandLineContains!r} found')
            return True
        return all(self.StopProcessById(pid) for pid in pids)

    def ResolvePath(self, destPath: str) -> str | None:
        # Expand environment variables in destination path
        logs.info('Resolving the destination path...')
        result = self.vm.ssh.RunPowerShell(
            f'Write-Output ([Environment]::ExpandEnvironmentVariables("{destPath}"))'
        )
        if not result.success or not result.stdout.strip():
            logs.error(f'Failed to expand path: {destPath}')
            return None
        return result.stdout.strip()

    def EnsurePath(self, destPath: str, isFile: bool = False) -> str | None:
        '''
        Expand environment variables, verify path exists, and create if needed.

        :param destPath:    Path with potential $env: variables (file or folder).
        :param isFile:      If True, treat as file path and create parent directory.
                            If False, treat as folder path and create it.
        :return:            Expanded path if successful; None if failed.
        '''
        try:
            logs.info(f'Resolving {"file" if isFile else "folder"} path: {destPath}')

            expandedPath = self.ResolvePath(destPath)
            if not expandedPath :
                return None

            logs.info(f'Expanded: {destPath} -> {expandedPath}')

            if isFile:
                # For file path, check/create parent directory
                checkPath = str(PureWindowsPath(expandedPath).parent)
                pathType = 'Directory (parent of file)'
            else:
                # For folder path, check/create the path itself
                checkPath = expandedPath
                pathType = 'Directory'

            result = self.vm.ssh.RunPowerShell(
                f'Test-Path -Path "{checkPath}" -PathType Container'
            )

            if result.success and result.stdout.strip().lower() == 'true':
                logs.info(f'{pathType} already exists: {expandedPath}')
                return expandedPath

            logs.info(f'{pathType} does not exist, creating: {expandedPath}')
            if isFile:
                # Create parent directory for file
                result = self.vm.ssh.RunPowerShell(
                    f'try {{ '
                    f'  $parentDir = Split-Path -Path "{expandedPath}" -Parent; '
                    f'  New-Item -Path $parentDir -ItemType Directory -Force -ErrorAction Stop | Out-Null; '
                    f'  Write-Output "Created"; '
                    f'}} catch {{ '
                    f'  Write-Error "Creation failed: $_"; exit 1; '
                    f'}}'
                )
            else:
                # Create directory
                result = self.vm.ssh.RunPowerShell(
                    f'try {{ '
                    f'  New-Item -Path "{expandedPath}" -ItemType Directory -Force -ErrorAction Stop | Out-Null; '
                    f'  Write-Output "Created"; '
                    f'}} catch {{ '
                    f'  Write-Error "Creation failed: $_"; exit 1; '
                    f'}}'
                )

            if not result.success or 'Created' not in result.stdout:
                logs.error(f'Failed to create {pathType}: {expandedPath}')
                return None

            logs.info(f'{pathType} created successfully: {expandedPath}')
            return expandedPath

        except Exception as error:
            logs.error(f'Unexpected error resolving path: {error}')
            return None

    def SendFile(self, sourceFilePath: Path, destFilePath: str, verify: bool = True) -> bool:
        '''
        Send file from host to VM destination folder.

        :param sourceFilePath:  Path to source file on host (absolute or expandable).
        :param destPath:        Destination file path on VM.
        :param verify:          Verify file exists on VM after transfer.
        :return:                True if transfer successful; False otherwise.
        '''
        #import os
        #from pathlib import Path
        try:
            # Expand and validate source file
            #sourcePath = Path(os.path.expanduser(sourceFilePath)).resolve()
            sourcePath = sourceFilePath.expanduser().resolve()
            if not sourcePath.is_file():
                logs.error(f'Source file not found: {sourcePath}')
                return False

            fileSize = sourcePath.stat().st_size
            logs.info(f'Sending {sourcePath.name} ({fileSize} bytes) to VM: {destFilePath}')

            # Ensure destination directory exists on VM
            resolvedFilePath = self.EnsurePath(destPath=destFilePath, isFile=True)
            if not resolvedFilePath:
                return False

            # Send file using VM's SSH connection
            logs.info(f'Transferring file to: {resolvedFilePath}')
            result = self.vm.ssh.Send(sourcePath, resolvedFilePath)

            if not result.success:
                logs.error(f'Failed to send file: {sourcePath.name}')
                return False

            logs.info(f'File sent successfully: {resolvedFilePath}')

            # Verify file on VM
            if verify:
                logs.info(f'Verifying file on VM: {resolvedFilePath}')
                result = self.vm.ssh.RunPowerShell(
                    f'Test-Path -Path "{resolvedFilePath}" -PathType Leaf'
                )
                if not result.success or result.stdout.strip().lower() != 'true':
                    logs.error(f'File verification failed: {resolvedFilePath}')
                    return False

                # Check file size matches
                result = self.vm.ssh.RunPowerShell(
                    f'(Get-Item "{resolvedFilePath}").Length'
                )
                if not result.success:
                    logs.error(f'File size verification failed: {resolvedFilePath}')
                    return False
                remoteSize = int(result.stdout.strip())
                if remoteSize != fileSize:
                    logs.error(
                        f'File size mismatch: local={fileSize}, remote={remoteSize}'
                    )
                    return False

                logs.info(f'File verified on VM: {resolvedFilePath}')
            return True
        except Exception as error:
            logs.error(f'Unexpected error sending file: {error}')
            return False

    def RemoveDirectory(self, destPath: str) -> bool:
        '''
        Recursively remove a directory on the VM, if it exists.

        :param destPath:    Directory path to remove.
        :return:            True if removed or already absent; False on error.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                f'Test-Path -Path "{destPath}" -PathType Container'
            )
            if result.success and result.stdout.strip().lower() == 'false':
                logs.info(f'{destPath} does not exist')
                return True
            result = self.vm.ssh.RunPowerShell(
                f'try {{ '
                f'  Remove-Item -Path "{destPath}" -Recurse -Force -ErrorAction Stop; '
                f'}} catch {{ '
                f'  Write-Error "Removal failed: $_"; exit 1; '
                f'}}'
            )
            if not result.success:
                logs.error(f'Failed to remove directory {destPath}: {result.stderr}')
                return False
            return True
        except Exception as error:
            logs.error(f'Unexpected error while deleting directory {destPath}: {error}')
            return False

    def Reboot(self) -> bool:
        '''
        Forcibly restart the Windows guest, without waiting for it to come
        back up.

        :return:    True if the restart command was accepted; False on error.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                'Restart-Computer -Force -Confirm:$false'
            )
            if not result.success:
                logs.error(f'Failed to reboot: {result.stderr}')
                return False
            return True
        except Exception as error:
            logs.error(f'Unexpected error while rebooting the guest: {error}')
            return False

    def GetBootTime(self) -> str | None:
        '''
        Get the guest's current boot timestamp.

        Used to confirm an actual reboot occurred (the timestamp changes),
        as opposed to a transient connectivity interruption that merely
        looks like one from the cluster's Ready condition.

        :return:
            An ISO-8601 boot timestamp string, or `None` on failure.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString('o')"
            )
            if not result.success:
                logs.error(f'Failed to get boot time: {result.stderr}')
                return None
            bootTime = result.stdout.strip()
            if not bootTime:
                logs.error('Failed to get boot time: empty response')
                return None
            return bootTime
        except Exception as error:
            logs.error(f'Unexpected error getting boot time: {error}')
            return None

    def HadBugcheck(self, sinceBootTime: str) -> bool | None:
        '''
        Check whether the guest recorded a bugcheck (BSOD) at or after a
        given time.

        A clean reboot/ready cycle (e.g. after `RebootAndVerify()`) does
        not prove the guest avoided a crash — only that it eventually came
        back up. This checks the System event log for the bugcheck summary
        event (`Microsoft-Windows-WER-SystemErrorReporting`, ID 1001)
        recorded by Windows Error Reporting after an unexpected restart.

        `Get-WinEvent` raises when no events match, which would otherwise
        be indistinguishable from a real lookup failure; this explicitly
        treats only that specific "no events found" condition as a
        confirmed-clean result, so a genuine error (e.g. the log itself
        being inaccessible) is not misreported as "no bugcheck".

        :param sinceBootTime:
            ISO-8601 timestamp (e.g. from `GetBootTime()`) marking the
            start of the window to check.
        :return:
            True if a bugcheck event was found; False if confirmed none
            were found; None if the check itself failed.
        '''
        try:
            result = self.vm.ssh.RunPowerShell(
                f'try {{ '
                f'  $since = [datetime]::Parse("{sinceBootTime}"); '
                f'  Get-WinEvent -FilterHashtable @{{ '
                f'    LogName="System"; '
                f'    ProviderName="Microsoft-Windows-WER-SystemErrorReporting"; '
                f'    Id=1001; StartTime=$since '
                f'  }} -ErrorAction Stop | Out-Null; '
                f'  Write-Output "True"; '
                f'}} catch {{ '
                f'  if ($_.Exception.Message -like "*No events were found*") {{ '
                f'    Write-Output "False"; '
                f'  }} else {{ '
                f'    Write-Error "Bugcheck check failed: $_"; '
                f'    exit 1; '
                f'  }} '
                f'}}'
            )
            if not result.success:
                logs.error(f'Failed to check for bugcheck events: {result.stderr}')
                return None
            output = result.stdout.strip().lower()
            if output not in ('true', 'false'):
                logs.error(f'Unexpected bugcheck check output: {output!r}')
                return None
            return (output == 'true')
        except Exception as error:
            logs.error(f'Unexpected error checking for bugcheck: {error}')
            return None

    def EnableVerifier(self) -> bool:
        '''
        Enable Windows Driver Verifier with standard checks on all drivers.

        Runs `verifier /standard /all`; takes effect after the guest's
        next reboot. `verifier.exe` is known to return a non-zero exit
        status even when the settings are applied successfully, so success
        is confirmed via `IsVerifierEnabled()` rather than the command's
        exit status.

        :return:    True if the Standard flags were applied; False on error.
        '''
        try:
            result = self.vm.ssh.RunShell('verifier /standard /all')
            if result.exitStat != 2:
                return False
            logs.info('Driver verifier settings applied, reboot is required')
            return self.IsVerifierEnabled(settingsStaged=True)
        except Exception as error:
            logs.error(f'Unexpected error while enabling driver verifier in the guest: {error}')
            return False

    def IsVerifierEnabled(self, settingsStaged: bool = False) -> bool:
        '''
        Check whether Windows Driver Verifier is configured with the
        expected Standard flags (as set by `EnableVerifier()`'s `/standard`
        option).

        By default, runs `verifier /query`, which reports Verifier's
        currently *active* configuration — only reflects a change after the
        guest has rebooted into it. Pass `settingsStaged=True` to instead
        run `verifier /querysettings`, which reports the *persisted*
        configuration that will take effect on the next boot; this is
        present as soon as `EnableVerifier()` has been run, even before the
        guest reboots to apply it.

        :param settingsStaged:
            Check the persisted (not-yet-applied) configuration via
            `/querysettings` instead of the active one via `/query`
            (default: `False`).

        :return:    True if the Standard flags are configured; False
                    otherwise, or if the check itself failed.
        '''
        try:
            option = '/query'
            if settingsStaged:
                option = '/querysettings'
            result = self.vm.ssh.RunPowerShell(
                rf'verifier {option} | Select-String -Pattern "Flags:\s*0x001209bb" -Quiet'
            )
            if not result.success:
                return False
            return (result.stdout.strip() == 'True')
        except Exception as error:
            logs.error(f'Unexpected error while checking driver verifier status: {error}')
            return False