"""Read GPX 1.1 track geometry and export a reduced copy."""

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from decimal import Decimal
from xml.parsers import expat

GPX_NAMESPACE = "http://www.topografix.com/GPX/1/1"
MAX_INPUT_BYTES = 16 * 1024 * 1024
MAX_XML_DEPTH = 64
EARTH_RADIUS_M = 6_371_008.8
DECIMAL_TEXT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


class GPXError(ValueError):
    """The GPX input or redaction settings are invalid for this tool."""


@dataclass(frozen=True)
class TrackSummary:
    tracks: int
    segments: int
    points: int
    distance_m: float


@dataclass(frozen=True)
class Point:
    latitude: Decimal
    longitude: Decimal


def _xml_root(data: bytes) -> ET.Element:
    if len(data) > MAX_INPUT_BYTES:
        raise GPXError("GPX input exceeds 16 MiB")

    builder = ET.TreeBuilder()
    parser = expat.ParserCreate(namespace_separator="}")
    depth = 0

    def qualified(name: str) -> str:
        return "{" + name if "}" in name else name

    def start(name: str, attrs: dict[str, str]) -> None:
        nonlocal depth
        depth += 1
        if depth > MAX_XML_DEPTH:
            raise GPXError("GPX XML is nested too deeply")
        builder.start(qualified(name), {qualified(key): value for key, value in attrs.items()})

    def end(name: str) -> None:
        nonlocal depth
        builder.end(qualified(name))
        depth -= 1

    def reject_dtd(*_args: object) -> None:
        raise GPXError("GPX input cannot contain a DOCTYPE declaration")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = builder.data
    parser.StartDoctypeDeclHandler = reject_dtd
    try:
        parser.Parse(data, True)
    except expat.ExpatError as error:
        raise GPXError(f"Malformed GPX XML at line {error.lineno}, column {error.offset}") from error
    except GPXError:
        raise
    except (LookupError, ValueError) as error:
        raise GPXError("Unsupported GPX XML encoding") from error
    return builder.close()


def _coordinate(value: str, name: str, point_number: int) -> Decimal:
    value = value.strip()
    if not DECIMAL_TEXT.fullmatch(value):
        raise GPXError(f"Track point {point_number} has an invalid {name}")
    return Decimal(value)


def _read_tracks(data: bytes) -> list[list[list[Point]]]:
    root = _xml_root(data)
    ns = f"{{{GPX_NAMESPACE}}}"
    if root.tag != f"{ns}gpx" or root.get("version") != "1.1":
        raise GPXError("Expected a GPX 1.1 document with the official namespace")

    tracks = []
    point_number = 0
    for track in root.findall(f"{ns}trk"):
        segments = []
        for segment in track.findall(f"{ns}trkseg"):
            points = []
            for element in segment.findall(f"{ns}trkpt"):
                point_number += 1
                lat = _coordinate(element.get("lat", ""), "latitude", point_number)
                lon = _coordinate(element.get("lon", ""), "longitude", point_number)
                if not -90 <= lat <= 90 or not -180 <= lon < 180:
                    raise GPXError(f"Track point {point_number} is outside the GPX coordinate bounds")
                points.append(Point(lat, lon))
            if points:
                segments.append(points)
        if segments:
            tracks.append(segments)

    if not tracks:
        raise GPXError("No track points found. Routes and waypoints are outside this tool's scope")
    return tracks


def _distance(a: Point, b: Point) -> float:
    lat_a = math.radians(a.latitude)
    lat_b = math.radians(b.latitude)
    delta_lon = math.radians(b.longitude - a.longitude)
    haversine = math.sin((lat_b - lat_a) / 2) ** 2
    haversine += math.cos(lat_a) * math.cos(lat_b) * math.sin(delta_lon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(min(1.0, haversine)))


def inspect_gpx(data: bytes) -> TrackSummary:
    """Report track counts and approximate distance across points within segments."""
    tracks = _read_tracks(data)
    segments = [segment for track in tracks for segment in track]
    distance_m = math.fsum(
        _distance(a, b) for segment in segments for a, b in zip(segment, segment[1:])
    )
    return TrackSummary(len(tracks), len(segments), sum(map(len, segments)), distance_m)


def _clear_edge(
    radii_before: tuple[float, float], radii_after: tuple[float, float], edge_m: float, radius_m: float
) -> bool:
    # By the triangle inequality, touching a protected circle would require
    # an edge at least as long as the sum of the endpoints' distances to it.
    threshold = edge_m + 2 * radius_m
    return all(before + after > threshold for before, after in zip(radii_before, radii_after))


def redact_gpx(data: bytes, radius_m: float = 500) -> bytes:
    """Make a geometry-only copy of one GPX track with protected endpoints."""
    if not math.isfinite(radius_m) or radius_m <= 0:
        raise GPXError("Redaction radius must be a finite positive number of meters")
    tracks = _read_tracks(data)
    if len(tracks) != 1:
        raise GPXError("Redaction expects one track. Export each track separately before redacting")

    segments = tracks[0]
    start, finish = segments[0][0], segments[-1][-1]
    root = ET.Element("gpx", xmlns=GPX_NAMESPACE, version="1.1", creator="gpx-privacy")
    output_track = ET.SubElement(root, "trk")
    for segment in segments:
        output_segment = None
        previous_point = None
        previous_radii = (0.0, 0.0)
        for point in segment:
            radii = (_distance(start, point), _distance(finish, point))
            if min(radii) <= radius_m:
                output_segment = None
                previous_point = None
                continue
            if previous_point is not None and not _clear_edge(
                previous_radii, radii, _distance(previous_point, point), radius_m
            ):
                output_segment = None
            if output_segment is None:
                output_segment = ET.SubElement(output_track, "trkseg")
            ET.SubElement(
                output_segment, "trkpt", lat=format(point.latitude, "f"), lon=format(point.longitude, "f")
            )
            previous_point, previous_radii = point, radii

    # An isolated point reveals a coordinate without providing a track to share.
    for segment in list(output_track):
        if len(segment) < 2:
            output_track.remove(segment)
    if len(output_track) == 0:
        raise GPXError("No shareable track segment remains with this radius and sampling")

    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
