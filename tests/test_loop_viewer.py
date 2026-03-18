from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from loop_viewer.graph import load_loop_collection
from loop_viewer.parser import parse_bnd


FIXTURE = """Program Version,EnergyPlus, Version 24.2.0
 #Nodes,4
 Node,1,PUMP INLET NODE,Water,1
 Node,2,PUMP OUTLET NODE,Water,1
 Node,3,COIL INLET NODE,Water,1
 Node,4,COIL OUTLET NODE,Water,1
 Non-Parent Node Connection,PUMP INLET NODE,PUMP:VARIABLESPEED,MAIN PUMP,Inlet,1
 Non-Parent Node Connection,PUMP OUTLET NODE,PUMP:VARIABLESPEED,MAIN PUMP,Outlet,1
 Non-Parent Node Connection,COIL INLET NODE,COIL:HEATING:WATER,LOAD COIL,Inlet,1
 Non-Parent Node Connection,COIL OUTLET NODE,COIL:HEATING:WATER,LOAD COIL,Outlet,1
 Plant Loop Supply Connection,HW LOOP,PUMP OUTLET NODE,COIL INLET NODE
 Plant Loop Return Connection,HW LOOP,COIL OUTLET NODE,PUMP INLET NODE
"""


class LoopViewerTest(unittest.TestCase):
    def _write_fixture(self) -> Path:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        path = Path(tempdir.name) / "fixture.bnd"
        path.write_text(FIXTURE, encoding="utf-8")
        return path

    def test_parse_bnd(self) -> None:
        bnd = parse_bnd(self._write_fixture())
        self.assertEqual(len(bnd.nodes), 4)
        self.assertEqual(len(bnd.node_connections), 4)

    def test_build_loop_collection(self) -> None:
        loop_collection = load_loop_collection(self._write_fixture())
        self.assertEqual(len(loop_collection.loops), 1)
        self.assertEqual(loop_collection.loops[0].name, "HW LOOP")
        self.assertEqual(loop_collection.loops[0].kind, "plant")
        self.assertEqual(len(loop_collection.components), 2)
        self.assertEqual(len(loop_collection.connections), 2)


if __name__ == "__main__":
    unittest.main()
