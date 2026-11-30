import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from gpx_privacy import GPXError, inspect_gpx, redact_gpx
from gpx_privacy.cli import main

NS = "{http://www.topografix.com/GPX/1/1}"


def activity(*tracks):
    root = ET.Element("gpx", xmlns=NS[1:-1], version="1.1", creator="Test device")
    ET.SubElement(ET.SubElement(root, "metadata"), "name").text = "Private route"
    ET.SubElement(root, "wpt", lat="0", lon="0")
    for track in tracks:
        trk = ET.SubElement(root, "trk")
        for segment in track:
            trkseg = ET.SubElement(trk, "trkseg")
            for lat, lon in segment:
                point = ET.SubElement(trkseg, "trkpt", lat=str(lat), lon=str(lon))
                ET.SubElement(point, "ele").text = "120"
                ET.SubElement(point, "time").text = "2026-01-01T00:00:00Z"
    return ET.tostring(root, encoding="utf-8")


SIMPLE = activity([[(0, 0), (0, 0.01), (0, 0.02), (0, 0.03)]])


def longitudes(data):
    return [
        [float(point.attrib["lon"]) for point in segment]
        for segment in ET.fromstring(data).findall(f"{NS}trk/{NS}trkseg")
    ]


class TrackTests(unittest.TestCase):
    def test_inspect_excludes_gaps_between_segments_and_tracks(self):
        data = activity([[(0, 0), (0, 0.01)], [(10, 10)]], [[(20, 20)]])
        summary = inspect_gpx(data)
        self.assertEqual((summary.tracks, summary.segments, summary.points), (2, 3, 4))
        self.assertAlmostEqual(summary.distance_m, 1111.95, places=2)

    def test_inspect_counts_short_distance_across_antimeridian(self):
        data = activity([[(0, 179.99), (0, -179.99)]])
        self.assertAlmostEqual(inspect_gpx(data).distance_m, 2223.90, places=2)

    def test_redact_removes_later_visits_and_all_non_geometry(self):
        data = activity([[(0, lon) for lon in [0, 0.01, 0.02, 0.001, -0.01, -0.02, 0]]])
        result = redact_gpx(data)
        self.assertEqual(longitudes(result), [[0.01, 0.02], [-0.01, -0.02]])
        root = ET.fromstring(result)
        self.assertEqual({node.tag for node in root.iter()}, {NS + name for name in ("gpx", "trk", "trkseg", "trkpt")})
        self.assertNotIn(b"Test device", result)

    def test_redact_splits_sparse_edges_that_may_cross_the_protected_area(self):
        data = activity([[(0, lon) for lon in [0, 0.01, 0.02, -0.02, -0.01, 0]]])
        self.assertEqual(longitudes(redact_gpx(data)), [[0.01, 0.02], [-0.02, -0.01]])

    def test_redact_preserves_input_segment_boundaries(self):
        data = activity([[(0, 0), (0, 0.01), (0, 0.02)], [(0, 0.03), (0, 0.04), (0, 0.05)]])
        self.assertEqual(longitudes(redact_gpx(data)), [[0.01, 0.02], [0.03, 0.04]])

    def test_rejects_missing_and_invalid_geometry(self):
        inputs = [activity(), activity([[(91, 0)]]), activity([[(0, 180)]]), activity([[(0, "nan")]]), b"<gpx>"]
        for data in inputs:
            with self.subTest(data=data), self.assertRaises(GPXError):
                inspect_gpx(data)

    def test_rejects_document_types_in_utf8_and_utf16(self):
        data = '<!DOCTYPE gpx [<!ENTITY text "private">]><gpx>&text;</gpx>'
        for encoding in ("utf-8", "utf-16"):
            with self.subTest(encoding=encoding), self.assertRaisesRegex(GPXError, "DOCTYPE"):
                inspect_gpx(data.encode(encoding))

    def test_reports_unsupported_xml_encodings(self):
        for encoding in ("unknown-encoding", "shift_jis"):
            data = f'<?xml version="1.0" encoding="{encoding}"?><gpx/>'.encode()
            with self.subTest(encoding=encoding), self.assertRaisesRegex(GPXError, "encoding"):
                inspect_gpx(data)

    def test_redact_requires_one_track_and_two_connected_points(self):
        with self.assertRaisesRegex(GPXError, "one track"):
            redact_gpx(activity([[(0, 0)]], [[(0, 0.01)]]))
        with self.assertRaisesRegex(GPXError, "No shareable"):
            redact_gpx(SIMPLE, radius_m=1500)
        for radius in (0, -1, float("inf"), float("nan")):
            with self.subTest(radius=radius), self.assertRaisesRegex(GPXError, "radius"):
                redact_gpx(SIMPLE, radius)

    def test_cli_prints_json_and_protects_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.gpx"
            output = Path(directory) / "output.gpx"
            source.write_bytes(SIMPLE)
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(main(["inspect", str(source)]), 0)
            self.assertEqual(json.loads(stdout.getvalue())["points"], 4)
            self.assertEqual(main(["redact", str(source), str(output)]), 0)
            prior_output = output.read_bytes()
            with redirect_stderr(StringIO()) as stderr:
                self.assertEqual(main(["redact", str(source), str(output)]), 1)
            self.assertIn("already exists", stderr.getvalue())
            self.assertEqual(output.read_bytes(), prior_output)
            self.assertEqual(source.read_bytes(), SIMPLE)


if __name__ == "__main__":
    unittest.main()
