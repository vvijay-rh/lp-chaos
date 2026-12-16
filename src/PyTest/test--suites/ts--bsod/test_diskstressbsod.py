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
        logs.info('Check VM connectivity after guest VM is ready')
        for i in range(5):
            result = testVM.ssh.RunShell('whoami')
            if result.success:
                logs.info("VM remote command execution is working")
                logs.info(f'{result.stdout.strip()}')
                break
            logs.info("VM remote command execution failed, retry...")
            time.sleep(10)        
        #Check driver verifier is enabled if not enable and reboot
        if ws.winVM.IsVerifierEnabled():
            logs.info('Driver verifier already enabled, skipping')
        else:
            result = ws.winVM.EnableVerifier()
            logs.info(f'Driver verifier enabled {result}')
        status = VirtualMachine.getVMReadyStatus(oc=oc, vmName=testVM.name, ns=ns)
        if status:
            logs.info('Initial VM Ready status: %s', status)
        if not ws.RebootAndVerify():
                raise RuntimeError('VM did not reboot and come back up')
 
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
        rbdExec = (
            f"rbd bench --io-type read --io-size 64K --io-threads 8 "
            f"--io-total 20G {pvPoolImage[0]}/{pvPoolImage[1]} "
            f"</dev/null > /tmp/rbd-bench.log 2>&1 &"
        )
        ceph = fxtODF.storClusters[0]
        toolsPod = ceph._FindToolsPod(60)
        result = oc.Run(
            'exec',toolsPod,'--', 'sh', '-c', rbdExec, 
            n='openshift-storage', spPars={'timeout': 60},
        )
        assert result.success, 'Unable to initiate rbd benchmark'
        chk = "ps aux | grep -c '[b]ench' || true"
        for _ in range(10):
            result = oc.Run(
                'exec', toolsPod, '--', 'sh', '-c', chk,
                n='openshift-storage', spPars={'timeout': 60},
            )
            if not result.success:
                raise RuntimeError(f'Unable to check rbd benchmark status: {result.stderr}')
            if int(result.stdout.strip() or '0') == 0:
                logs.info('rbd benchmark completed')
                break
            logs.info('rbd benchmark is in-progress')
            time.sleep(10)
        else:
            raise RuntimeError('rbd benchmark did not complete within the expected time')
        time.sleep(30)
        #Reboot while disk stress is running in the guest
        if not ws.RebootAndVerify():
                raise RuntimeError('VM did not reboot and come back up')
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