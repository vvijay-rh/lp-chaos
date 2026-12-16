import os
import re
from pathlib import Path
from typing import TYPE_CHECKING
import logging
import time
import pytest

from libs.CustomTypes import NamedDict
from libs.Utils.DiskSpdWorkload import DiskSpdWorkload
from libs.OpenShift.LP.Virt.Resources import VirtualMachine

if TYPE_CHECKING:
    from fixtures.VM import FxtObjVM
    from fixtures.ODF import FxtObjODF

logs = logging.getLogger()

class TestDiskStressBSOD():
    '''Template-based VM creation and guest connectivity example.'''

    @pytest.mark.bsod
    @pytest.mark.diskstressbsod
    @pytest.mark.parametrize(
        'fxtVM,',
        [({
            'ns': 'vm-diskstress',
            'fxtInf': NamedDict(
                vmCfg=NamedDict(
                    namePfx='vm-diskstress',
                    ctxData={
                        'vmStorageClass':'ocs-storagecluster-ceph-rbd-virtualization',
                        'vmReadinessProbe': {},
                    }
                ),
                gstCfg=NamedDict(imgSrc=NamedDict(CDI=NamedDict._TypeReplace(
                    NamedDict(
                        type='AWS-S3',
                        credType='K8s',
                        credInfo=NamedDict(
                            name='s3-credentials',
                            vaultType='LocalFile',
                            vaultInfo={
                                'file--AccKeyId':
                                    '~/secretMount/secretFileForAccKeyId',
                                'file--AccKeySecret': (
                                    '~/secretMount/secretFileFoAccKeySecret'
                                    ),
                                },
                        ),
                        url=os.getenv(
                            (
                                'IENG_PYTEST____TS__EXAMPLE__VM____'
                                'FXT_CFG__GSTCFG_IMGSRC_CDI_URL'
                            ),
                            (
                                'https://ieng--vm-image--windows--us-east-1.s3.us-east-1.amazonaws.com/'
                                'win11/dist/win11-26H2--template--base.qcow2'
                            ),
                        ),
                    ),
                )),
                usrCrd=NamedDict(
                    sshKey=NamedDict(prv=str(Path.home() / '.ssh' / 'openshift-qe.pem'), pub=str(Path.home() / '.ssh' / 'openshift-qe.pub')),
                ),
                ),
            ),
            'testPars': NamedDict(
                WinStress=NamedDict(
                    diskspdDir='$env:HOMEDRIVE\\DiskSpd',
                    diskspdExe='diskspd.exe',
                    diskspdArchive='DiskSpd.zip',
                    diskspdUrl='https://github.com/microsoft/diskspd/releases/download/v2.3/DiskSpd.ZIP',
                    diskspdArchiveSHA256='18609981e8b04b4f645f1fd182ad0541615fe71722de36a9a933c54f747218a3',
                    diskspdScript='diskspd--stress.ps1',
                    taskName='DiskSpd',
                    taskArgs='-Continuous',
                )
            ),
        },)],
        indirect=True,
    )
    def test_DiskStressBSOD(self, fxtVM: 'FxtObjVM', fxtODF: 'FxtObjODF', request) -> None:
        '''Check a PowerShell response from the fixture-started VM via SSH.'''
        assert (len(fxtVM.vmList) == 1)
        testVM = fxtVM.vmList[0]
        fxtcfg = fxtVM.fxtCfg
        oc = testVM.cli.oc
        ns = fxtcfg.ns
        time.sleep(120)
        ws = DiskSpdWorkload(vm=testVM, fxtCfg=fxtcfg)
        logs.info('Check VM readiness after creation')
        for i in range(7):
            status = VirtualMachine.getVMReadyStatus(oc=testVM.cli.oc, vmName=testVM.name, ns=fxtcfg.ns)
            if status is True:
                logs.info("Guest VM is ready")
                break
            logs.info("Waiting for guest VM to be ready....")
            time.sleep(10)
        else:
            raise RuntimeError('Guest VM did not become ready in time')
        logs.info('Check VM connectivity after guest VM is ready')
        for i in range(5):
            result = testVM.ssh.RunShell('whoami')
            if result.success:
                logs.info("VM remote command execution is working")
                logs.info(f'{result.stdout.strip()}')
                break
            logs.info("VM remote command execution failed, retry...")
            time.sleep(10)
        else:
            raise RuntimeError('Unable to run remote commands on guest VM')
        #Check driver verifier is enabled if not enable and reboot
        if ws.winVM.IsVerifierEnabled():
            logs.info('Driver verifier already enabled, skipping')
        else:
            if not ws.winVM.EnableVerifier():
                raise RuntimeError('Failed to enable Driver Verifier')
            logs.info('Driver verifier enabled')
        status = VirtualMachine.getVMReadyStatus(oc=oc, vmName=testVM.name, ns=ns)
        if status:
            logs.info('Initial VM Ready status: %s', status)
        if not ws.RebootAndVerify():
                raise RuntimeError('VM did not reboot and come back up')
        if not ws.winVM.IsVerifierEnabled():
            raise RuntimeError('Driver Verifier is not active after reboot')
 
        #Check guest VM remote command execution is working fine after reboot
        logs.info('Check VM connectivity after reboot')
        result = ws.winVM.vm.ssh.RunShell('hostname')
        if not result.success:
            raise RuntimeError('Not able to do remote connection after reboot')

        #Start disk stress in the guest VM
        localScriptPath = (request.config.rootpath / 'scripts' / fxtcfg.testPars.WinStress.diskspdScript)
        check, context = ws.RunDiskSpd(localScriptPath)
        assert check, 'Not able start disk stress in the guest'
        #wait for disk stress 
        time.sleep(60)
        dv = VirtualMachine.getDV(oc=oc, vmName=testVM.name, ns=ns)
        pvc = VirtualMachine.getPVC(oc=oc, dvName=dv, ns=ns)
        pvPoolImage = VirtualMachine.getPVPoolImage(oc=oc, pvcName=pvc, ns=ns)
        # Not capped to a tight duration: rbd bench's actual run time depends
        # on cluster throughput (worse under concurrent VM/disk stress), and
        # a tight bound would kill a benchmark that was still legitimately
        # progressing. This timeout is only a safety net against a hang.
        rbdBenchSafetyNetTO = 1800
        rbdExec = (
            f"rbd bench --io-type read --io-size 64K --io-threads 8 "
            f"--io-total 20G {pvPoolImage[0]}/{pvPoolImage[1]} "
            f"</dev/null > /tmp/rbd-bench-{context.runId}.log 2>&1"
        )
        ceph = fxtODF.storClusters[0]
        toolsPod = ceph._FindToolsPod(60)
        result = oc.Run(
            'exec', toolsPod, '--', 'sh', '-c', rbdExec,
            n='openshift-storage', spPars={'timeout': rbdBenchSafetyNetTO},
        )
        if not result.success:
            rbdLog = oc.Run(
                'exec', toolsPod, '--', 'sh', '-c', f'cat /tmp/rbd-bench-{context.runId}.log',
                n='openshift-storage', spPars={'timeout': 60},
            )
            if rbdLog.success:
                logDetail = f'log: {rbdLog.stdout.strip()}'
            else:
                logDetail = f'log unavailable: {(rbdLog.stderr or "").strip()}'
            raise RuntimeError(
                f'rbd benchmark failed (exit {result.exitStat}): '
                f'{(result.stderr or "").strip()}; {logDetail}'
            )
        logs.info('rbd benchmark completed successfully')
        #Reboot while disk stress is running in the guest
        activePids = ws.winVM.FindProcessIdsByCommandLine(
            procName=ws.cfg.diskspdExe,
            commandLineContains=context.runId,
        )
        if not activePids:
            raise RuntimeError(
                'DiskSpd is no longer running in the guest; refusing to '
                'reboot since the I/O-stress-under-reboot scenario would '
                'not be exercised'
            )
        logs.info(f'DiskSpd still active before reboot, pid(s): {activePids}')
        bootTimeBeforeStressReboot = ws.winVM.GetBootTime()
        if bootTimeBeforeStressReboot is None:
            raise RuntimeError('Unable to read boot time before stress reboot')
        if not ws.RebootAndVerify():
                raise RuntimeError('VM did not reboot and come back up')
        # Bugcheck event check after reboot.
        lastCheck = None
        for attempt in range(6):
            lastCheck = ws.winVM.HadBugcheck(bootTimeBeforeStressReboot)
            if lastCheck is True:
                break
            if attempt < 5:
                time.sleep(10)

        if lastCheck is True:
            assert False, 'Guest recorded a bugcheck (BSOD) during disk stress'
        elif lastCheck is False:
            logs.info('No bugcheck detected after disk stress')
        else:
            raise RuntimeError('Unable to determine whether the guest bugchecked')
        #After above reboot the guest might go in to BSOD, here guest VM BSOD check is to be done
        #If BSOD is generated then cleanup is not possible
        #Also since everytime when this test runs a new VM is spawnned so cleanup is not needed
        #for operation, cleanup in (
        #    ('delete DiskSpd task', lambda: ws.DeleteDiskSpdTask(context)),
        #    ('stop DiskSpd', lambda: ws.StopDiskSpd(context)),
        #    ('clean up DiskSpd directory', lambda: ws.CleanupDiskSpd(context)),
        #):
        #    try:
        #        if not cleanup():
        #            logs.warning('DiskSpd cleanup could not %s', operation)
        #    except Exception:
        #            logs.exception('DiskSpd cleanup failed to %s', operation)