"""Windows control-only adapter. Does not install drivers or open audio devices."""
import ctypes as c
from ctypes import wintypes as w
import uuid
import winreg
from contextlib import ExitStack
from dataclasses import dataclass
from prox_usb import VID, PID, CTRL, UP, DOWN

# Use documented Configuration Manager enumeration and WinUSB functions.
USB_DEVICE='{A5DCBF10-6530-11D2-901F-00C04FB951ED}'
PRODUCT=rf'USB\VID_{VID:04X}&PID_{PID:04X}'
ENUM=r'SYSTEM\CurrentControlSet\Enum' + chr(92)
P=c.c_void_p
B=c.c_ubyte
U=c.c_uint32
H=w.HANDLE

def api(dll,name,result,*arguments):
    fn=getattr(dll,name)
    fn.argtypes=arguments
    fn.restype=result
    return fn

def system(library):
    return c.WinDLL(library,use_last_error=True,winmode=0x800)

@dataclass(frozen=True)
class Node:
    instance:str
    service:str
    guids:tuple
    @property
    def ready(self):return self.service.casefold()=='winusb'

def nodes():
    """Only the currently present whole Pro X and its control function qualify."""
    locate=api(system('cfgmgr32.dll'),'CM_Locate_DevNodeW',U,c.POINTER(U),w.LPCWSTR,U)
    found=[]
    for prefix in (PRODUCT,PRODUCT+'&MI_01'):
        try:key=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,ENUM+prefix)
        except FileNotFoundError:continue
        with key:
            for j in range(winreg.QueryInfoKey(key)[0]):
                leaf=winreg.EnumKey(key,j)
                instance=prefix+'\\'+leaf
                if locate(c.byref(U()),instance,0)!=0:continue
                with winreg.OpenKey(key,leaf) as k:
                    try:service=winreg.QueryValueEx(k,'Service')[0]
                    except FileNotFoundError:service=''
                    guids=[]
                    try:
                        with winreg.OpenKey(k,'Device Parameters') as cfg:
                            for field in ('DeviceInterfaceGUIDs','DeviceInterfaceGUID'):
                                try:val=winreg.QueryValueEx(cfg,field)[0]
                                except FileNotFoundError:continue
                                guids.extend(val if isinstance(val,list) else [val])
                    except FileNotFoundError:pass
                    if prefix==PRODUCT:
                        if service.lower()=='usbccgp':continue
                        guids.append(USB_DEVICE)
                    found.append(Node(instance,service,tuple(dict.fromkeys(guids))))
    return found

def identify():
    choices=nodes()
    if not choices:raise ValueError("No HD Pro X control device found. Check power and USB.")
    if len(choices)!=1:raise ValueError("Connect only one HD Pro X to read.")
    one=choices[0]
    if not one.ready:
        title="Line 6" if one.service.upper()=='L6PODHDPROSE' else one.service or 'Unassigned'
        raise ValueError(f"HD Pro X detected  /  {title} driver. Free HD USB needs WinUSB. No device opened.")
    return one

def paths(node):
    cfg=system('cfgmgr32.dll')
    size=api(cfg,'CM_Get_Device_Interface_List_SizeW',U,c.POINTER(U),P,w.LPCWSTR,U)
    read=api(cfg,'CM_Get_Device_Interface_ListW',U,P,w.LPCWSTR,w.LPWSTR,U,U)
    expected='\\\\?\\'+node.instance.replace('\\','#').casefold()+'#'
    for name in node.guids:
        guid=c.create_string_buffer(uuid.UUID(name).bytes_le)
        n=U()
        if size(c.byref(n),guid,node.instance,0)!=0 or not 1<n.value<=65536:continue
        buf=c.create_unicode_buffer(n.value)
        if read(guid,node.instance,buf,n,0)!=0:continue
        for path in buf[:].split('\0'):
            if path.casefold().startswith(expected):yield path

class Pipe(c.Structure):
    _fields_=[('kind',c.c_int),('id',B),('packet',c.c_uint16),('interval',B)]

class WinUSB:
    def __init__(self):
        self.cleanup=ExitStack()
        self.usb=system('winusb.dll')
        self.kernel=system('kernel32.dll')
        self.free=api(self.usb,'WinUsb_Free',w.BOOL,H)
        self.handle=None
    def call(self,name,*types):
        return api(self.usb,'WinUsb_'+name,w.BOOL,*types)
    def __enter__(self):
        try:
            node=identify()
            reason=None
            for path in paths(node):
                try:
                    self.open(path)
                    return self
                except OSError as e:
                    self.cleanup.close()
                    self.handle=None
                    reason=e
            if reason:raise reason
            raise ValueError("WinUSB is bound but Windows exposes no matching device path. Check its interface GUID.")
        except BaseException:
            self.cleanup.close()
            raise
    def __exit__(self,*exc):
        self.cleanup.close()
        self.handle=None
    def open(self,path):
        create=api(self.kernel,'CreateFileW',H,w.LPCWSTR,U,U,P,U,U,H)
        file=create(path,0xc0000000,3,None,3,0x40000080,None)
        if file in (None,H(-1).value):raise c.WinError(c.get_last_error())
        self.cleanup.callback(api(self.kernel,'CloseHandle',w.BOOL,H),file)
        parent=H()
        if not self.call('Initialize',H,P)(file,c.byref(parent)):
            raise c.WinError(c.get_last_error())
        self.cleanup.callback(self.free,parent)
        settings=self.call('QueryInterfaceSettings',H,B,P)
        query=self.call('QueryPipe',H,B,B,P)
        assoc=self.call('GetAssociatedInterface',H,B,P)
        for n in range(-1,8):
            h=parent
            if n>=0:
                h=H()
                if not assoc(parent,n,c.byref(h)):break
                self.cleanup.callback(self.free,h)
            desc=(B*9)()
            if not settings(h,0,desc) or desc[2]!=CTRL:continue
            pipes={}
            for j in range(desc[4]):
                pipe=Pipe()
                if not query(h,0,j,c.byref(pipe)):raise c.WinError(c.get_last_error())
                if pipe.kind==2:pipes[pipe.id]=pipe.packet
            if not {UP,DOWN}<=pipes.keys() or not all(16<=pipes[k]<=1024 for k in (UP,DOWN)):
                raise ValueError("Unexpected USB control endpoints. No queries sent.")
            self.length=max(256,pipes[UP])
            timeout=U(1000)
            for ep in (UP,DOWN):
                if not self.call('SetPipePolicy',H,B,U,U,P)(h,ep,3,4,c.byref(timeout)):
                    raise c.WinError(c.get_last_error())
            self.handle=h
            return
        raise ValueError("Control interface 1 is unavailable. No queries sent.")
    def transfer(self,op,ep,buf):
        done=U()
        if not self.call(op,H,B,P,U,P,P)(self.handle,ep,buf,len(buf),c.byref(done),None):
            raise c.WinError(c.get_last_error())
        return done.value
    def read(self):
        buf=(B*self.length)()
        return bytes(buf[:self.transfer('ReadPipe',UP,buf)])
    def write(self,request):
        from prox_usb import query
        reads=[query(0,-1),*(query(0x21,n) for n in (0,8,9)),*(query(0x28,n) for n in range(8))]
        if request not in reads:raise ValueError("Only read requests are allowed.")
        if self.transfer('WritePipe',DOWN,(B*len(request)).from_buffer_copy(request))!=len(request):
            raise OSError("Short USB write. Read stopped.")
