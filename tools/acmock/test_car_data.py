"""Exercise car-data lookup from a non-default Assetto Corsa installation."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]


class CarDataPathsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = Path(tmp.name) / "Custom Library" / "assettocorsa"
        self.data = self.game / "content" / "cars" / "test_car" / "data"
        self.data.mkdir(parents=True)
        self.csv = self.game / "lap.csv"
        self.csv.write_text(
            "t,carName,tyreCompound,RideHeight_F,RideHeight_R\n"
            "0,test_car,Soft,0.05,0.05\n"
        )

    def preview(self, name):
        app = self.game / "apps" / "python" / name / (name + ".py")
        app.parent.mkdir(parents=True)
        shutil.copyfile(REPO / "python" / name / app.name, app)
        output = subprocess.check_output(
            [sys.executable, "-S", "-m", "tools.acmock.run", str(app),
             "--csv", str(self.csv), "--headless", "--frames", "1"],
            cwd=REPO,
        )
        scene = json.loads(output)
        self.assertNotIn("raised:", "\n".join(scene["console"]))
        return scene

    def test_lift_lag_reads_both_height_tables(self):
        # At 0.05 the front is below its peak and the diffuser is above it.
        (self.data / "height_front_CL.lut").write_text("0|0.6\n0.1|0.7\n")
        (self.data / "height_diffuser_CL.lut").write_text("0|0.7\n0.1|0.6\n")
        colors = [rect["color"] for rect in self.preview("liftLag")["rects"]]
        self.assertIn("#0000ff", colors)
        self.assertIn("#ff0000", colors)

    def test_scrubometer_reads_tyre_limits(self):
        (self.data / "tyres.ini").write_text(
            "[FRONT]\nSHORT_NAME=Soft\nFRICTION_LIMIT_ANGLE=6.5\n"
            "[REAR]\nSHORT_NAME=Soft\nFRICTION_LIMIT_ANGLE=7.5\n"
        )
        labels = [label["text"] for label in self.preview("scrubometer")["labels"]]
        self.assertIn("6.5", labels)
        self.assertIn("7.5", labels)
