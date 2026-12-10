"""Integration check: mock the real snapshot schema, forward via UDP OSC,
then receive the same values over the artwork's browser WebSocket."""
import asyncio
import json
import pathlib
import socket
import sys
import unittest
import websockets
from forward_osc import extract, send
from pythonosc.osc_packet import OscPacket

ROOT = pathlib.Path(__file__).resolve().parent
SNAPSHOT = {"simulate":True,"bridge":{"running":True},"eeg":{"connected":True,"alpha":.21,"beta":.74,"theta":.37,"delta":.86,"gain":1},"pulse":{"bpm":83,"valid":True,"connected":True,"beat_count":172},"motion":{"acc_connected":True,"roll":.65,"pitch":.5,"energy":.3}}

def free_port(kind):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

class TestEncoding(unittest.TestCase):
    def test_encoding(self):
        class Sink:
            def send(self, packet):
                self.data=packet.dgram
        sink=Sink()
        values=extract(SNAPSHOT)
        send(sink,values)
        decoded={x.message.address:x.message.params[0] for x in OscPacket(sink.data).messages}
        self.assertEqual(set(values),set(decoded))
        for address in values:
            self.assertAlmostEqual(values[address],decoded[address],places=5)
        self.assertEqual(decoded["/neuro/pulse/beat_count"],172)

class TestOSC(unittest.IsolatedAsyncioTestCase):
    async def test_full_path(self):
        async def snapshots(ws):
            try:
                while True:
                    await ws.send(json.dumps(SNAPSHOT))
                    await asyncio.sleep(.05)
            except websockets.exceptions.ConnectionClosed:
                pass
        async with websockets.serve(snapshots,"127.0.0.1",0) as source:
            source_port=source.sockets[0].getsockname()[1]
            udp, dest = free_port(socket.SOCK_DGRAM), free_port(socket.SOCK_STREAM)
            relay=await asyncio.create_subprocess_exec(sys.executable,str(ROOT/"bridge.py"),"--port",str(udp),"--ws-port",str(dest))
            sender=await asyncio.create_subprocess_exec(sys.executable,str(ROOT/"forward_osc.py"),"--port",str(udp),"--ws",f"ws://127.0.0.1:{source_port}")
            try:
                ws=None
                for _ in range(30):
                    try:
                        ws=await websockets.connect(f"ws://127.0.0.1:{dest}")
                        break
                    except OSError:
                        await asyncio.sleep(.1)
                self.assertIsNotNone(ws)
                try:
                    packet=json.loads(await asyncio.wait_for(ws.recv(),5))
                    for k,v in extract(SNAPSHOT).items():
                        self.assertAlmostEqual(packet["values"][k],v,places=5)
                        self.assertLess(packet["ages"][k],2)
                    self.assertEqual(packet["values"]["/neuro/connected"],1)
                finally:
                    await ws.close()
                print("PASS: NeuroTone snapshot -> OSC UDP -> browser WebSocket")
            finally:
                for proc in (sender,relay):
                    if proc.returncode is None:
                        proc.terminate()
                    await proc.wait()

if __name__=="__main__":
    unittest.main()
