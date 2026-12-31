from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from capture_prox_linux import control
from test_free_usb import Transport, stream, active
import prox_usb as usb

class TestLinux(unittest.TestCase):
    def test_busy(self):
        core,util,dev=Mock(),Mock(),Mock()
        core.find.return_value=[dev]
        dev.is_kernel_driver_active.return_value=True
        with self.assertRaises(ValueError):
            with control(core,util):self.fail("Device busy")
        util.claim_interface.assert_not_called()
        dev.detach_kernel_driver.assert_not_called()
        dev.write.assert_not_called()
        util.dispose_resources.assert_called_once_with(dev)

    def test_control(self):
        core,util,dev=Mock(),Mock(),Mock()
        core.find.return_value=[dev]
        dev.is_kernel_driver_active.return_value=False
        dev.get_active_configuration.return_value={(1,0):[
            SimpleNamespace(bEndpointAddress=i,bmAttributes=2,wMaxPacketSize=64) for i in (1,129)]}
        t=Transport(stream(active()))
        dev.read.side_effect=lambda ep,n,timeout:t.read()
        dev.write.side_effect=lambda ep,q,timeout:len(q)
        with control(core,util) as io:cap=usb.Reader(io,lambda:False).capture()
        self.assertEqual(cap,usb.restore(cap.inbound))
        util.claim_interface.assert_called_once_with(dev,1)
        util.release_interface.assert_called_once_with(dev,1)
        dev.reset.assert_not_called()
        dev.set_configuration.assert_not_called()
        self.assertTrue(all(c.args[0]==129 for c in dev.read.call_args_list))
        self.assertTrue(all(c.args[0]==1 for c in dev.write.call_args_list))
