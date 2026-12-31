"""Optional Linux capture helper. No driver detach, resets or configuration changes."""
from contextlib import contextmanager
from pathlib import Path
import argparse
import sys

from prox_usb import Reader, VID, PID, CTRL, UP, DOWN, restore

class EndpointPair:
    def __init__(self,device,packet):
        self.device=device
        self.length=max(256,packet)
    def read(self):
        return bytes(self.device.read(UP,self.length,timeout=1000))
    def write(self,query):
        if self.device.write(DOWN,query,timeout=1000)!=len(query):
            raise OSError("Short USB transfer.")

@contextmanager
def control(core,util):
    devices=list(core.find(find_all=True,idVendor=VID,idProduct=PID))
    if len(devices)!=1:
        raise ValueError("Connect exactly one POD HD Pro X.")
    dev=devices[0]
    claimed=False
    try:
        cfg=dev.get_active_configuration()
        if dev.is_kernel_driver_active(CTRL):
            raise ValueError("Another driver owns the control interface. No change made.")
        endpoints={e.bEndpointAddress:e.wMaxPacketSize for e in cfg[(CTRL,0)] if (e.bmAttributes & 3)==2}
        if not {UP,DOWN}<=endpoints.keys() or not all(16<=endpoints[x]<=1024 for x in (UP,DOWN)):
            raise ValueError("Unexpected control endpoints.")
        util.claim_interface(dev,CTRL)
        claimed=True
        yield EndpointPair(dev,endpoints[UP])
    finally:
        try:
            if claimed:util.release_interface(dev,CTRL)
        finally:util.dispose_resources(dev)

def main():
    parser=argparse.ArgumentParser(description="Read one active preset from an available Pro X control interface on Linux.")
    parser.add_argument('--read',type=Path,required=True,metavar='NEW_FILE.gbci')
    dest=parser.parse_args().read
    if not sys.platform.startswith('linux'):parser.error("Linux capture helper only. On Windows use Free HD USB.")
    if dest.suffix.lower()!='.gbci' or dest.exists():parser.error("Use a new .gbci filename.")
    import usb.core
    import usb.util
    with control(usb.core,usb.util) as io:
        cap=Reader(io,lambda:False).capture()
    if restore(cap.inbound)!=cap:raise ValueError("Capture verification failed.")
    with dest.open("xb") as output:output.write(cap.inbound)
    print(f"Saved {dest} for Free HD USB. Check {cap.selection.tone!r} on the front panel.")

if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError,ImportError,RuntimeError) as error:
        raise SystemExit(str(error))
