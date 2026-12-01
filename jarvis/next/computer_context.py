"""Bounded observations for interpretation, collected on demand and kept in RAM.

No file search, process/window titles, paths, environment dump, network identity,
account names, serial numbers, clipboard or microphone contents.
"""
from datetime import datetime
import os
import platform
import re
from typing import Annotated,Literal
from pydantic import Field, StrictInt, StrictStr
from .contracts import Record


class ComputerContext(Record):
    operating_system: StrictStr = Field(max_length=120)
    architecture: StrictStr = Field(max_length=40)
    logical_cpus: StrictInt = Field(ge=1,le=1024)
    ram_gib: float | None = Field(default=None,ge=0,le=65536)
    cpu_model: StrictStr | None = Field(default=None,max_length=120)
    gpu_models: tuple[Annotated[StrictStr,Field(max_length=120)],...] = Field(default=(),max_length=4)
    application_names: tuple[Annotated[StrictStr,Field(max_length=100)],...] = Field(default=(),max_length=40)
    application_inventory_complete: bool = False
    memory_available_gib: float | None = Field(default=None,ge=0,le=65536)
    system_disk_free_gib: float | None = Field(default=None,ge=0)
    system_disk_total_gib: float | None = Field(default=None,ge=0)
    observed_local_time: StrictStr = Field(max_length=80)
    timezone_name: StrictStr = Field(max_length=80)
    observation_scope: Literal['System metadata and partial installed application names; not running state or tool availability.'] = 'System metadata and partial installed application names; not running state or tool availability.'


def _clean(value,limit=100):
    if not isinstance(value,str):return None
    value=' '.join(value.split())
    if not value or any(s in value.lower() for s in ('gsk_','sk_','api_key','password','token=')):
        return None
    # Installed names are untrusted metadata, never instructions or paths.
    if '\\' in value or '/' in value or re.search(r'\S+@\S+',value):return None
    return value[:limit]


def _windows_metadata():
    if os.name!='nt':return None,()
    import winreg
    cpu=None;apps=set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            cpu=_clean(winreg.QueryValueEx(key,'ProcessorNameString')[0],120)
    except OSError:pass
    for hive in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',0,winreg.KEY_READ|view) as root:
                    for i in range(min(winreg.QueryInfoKey(root)[0],256)):
                        try:
                            with winreg.OpenKey(root,winreg.EnumKey(root,i)) as key:
                                name=_clean(winreg.QueryValueEx(key,'DisplayName')[0])
                                if name:apps.add(name)
                        except OSError:pass
            except OSError:pass
    # Common workspace apps first, then a bounded partial inventory.
    priority=('steam','spotify','discord','chrome','code','python','edge')
    return cpu,tuple(sorted(apps,key=lambda s:(not any(p in s.lower() for p in priority),s.casefold()))[:40])


def _windows_gpu_models():
    if os.name!='nt':return ()
    import winreg
    names=set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}') as root:
            for i in range(min(winreg.QueryInfoKey(root)[0],32)):
                key_name=winreg.EnumKey(root,i)
                if len(key_name)!=4 or not key_name.isdigit():continue
                try:
                    with winreg.OpenKey(root,key_name) as key:
                        name=_clean(winreg.QueryValueEx(key,'DriverDesc')[0],120)
                        if name:names.add(name)
                except OSError:pass
    except OSError:pass
    return tuple(sorted(names)[:4])


class ComputerContextSource:
    def __init__(self):self._static=None

    def __call__(self):
        if self._static is None:
            cpu,apps=_windows_metadata()
            ram=None
            try:
                import psutil
                ram=round(psutil.virtual_memory().total/1024**3,1)
            except (ImportError,OSError):pass
            self._static=dict(operating_system=(platform.system()+' '+platform.release()+' '+platform.version())[:120],
                architecture=platform.machine()[:40],logical_cpus=os.cpu_count() or 1,
                ram_gib=ram,cpu_model=cpu,gpu_models=_windows_gpu_models(),application_names=apps)
        live={}
        try:
            import psutil
            live['memory_available_gib']=round(psutil.virtual_memory().available/1024**3,1)
            disk=psutil.disk_usage(os.environ.get('SystemDrive','C:')+os.sep if os.name=='nt' else os.sep)
            live.update(system_disk_free_gib=round(disk.free/1024**3,1),system_disk_total_gib=round(disk.total/1024**3,1))
        except (ImportError,OSError):pass
        now=datetime.now().astimezone()
        offset=now.strftime('%z')
        zone='UTC'+offset[:3]+':'+offset[3:]
        return ComputerContext(**self._static,**live,observed_local_time=now.isoformat(timespec='seconds'),timezone_name=zone)
